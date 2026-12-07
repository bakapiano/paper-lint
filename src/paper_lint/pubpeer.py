"""Polite, read-only PubPeer status checker using the PubPeer Zotero plugin v3 API protocol.

Reference implementation: https://github.com/PubPeerFoundation/pubpeer_zotero_plugin (content/pubpeer.ts)
- Endpoint: POST {base}/v3/publications?devkey=PubPeerZotero
- Payload:  {"dois": [<lowercased DOI>, ...]} with Content-Type: application/json;charset=UTF-8
- Pacing:   10 DOIs/request every 3.5s (~17 req/min, <=170 DOIs/min; under PubPeer's 20 req/min & 200 DOIs/min IP limits)
- Retries:  Up to 3 attempts per chunk, honoring HTTP 429 Retry-After (default 60s backoff)
- Cache:    24h TTL for papers with comments, 7 days (168h) for papers without comments
"""

from __future__ import annotations

import json
import os
import re
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlsplit, urlunsplit

import httpx
from dotenv import load_dotenv

from paper_lint import db
from paper_lint.ingest import DEFAULT_USER_AGENT, normalize_doi, pubpeer_search_url

DEFAULT_PUBPEER_BASE_URL = "https://pubpeer.com"
DEFAULT_PUBPEER_API_URL = "https://pubpeer.com/v3/publications"
DEFAULT_PUBPEER_DEVKEY = "PubPeerZotero"
DEFAULT_CHUNK_SIZE = 10
MAX_CHUNK_SIZE = 50
DEFAULT_REQUEST_INTERVAL_SECONDS = 3.5
MIN_POLITE_DELAY_SECONDS = 3.5
MAX_ATTEMPTS = 3
DEFAULT_RETRY_AFTER_SECONDS = 60
TTL_COMMENTED_HOURS = 24.0
TTL_UNCOMMENTED_HOURS = 24.0 * 7


class PubPeerConfigError(RuntimeError):
    """Raised when PubPeer client configuration is invalid."""


class PubPeerAPIError(RuntimeError):
    """Raised when the PubPeer API rejects or fails a request."""


def _utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def _utc_now_iso() -> str:
    return _utc_now().isoformat().replace("+00:00", "Z")


def _resolve_api_url(raw_url: str | None) -> str:
    """Resolve either a base URL (https://pubpeer.com) or full endpoint (.../v3/publications)."""
    cleaned = (raw_url or "").strip().rstrip("/")
    if not cleaned:
        raise PubPeerConfigError("PUBPEER_API_URL cannot be empty.")

    parts = urlsplit(cleaned)
    if not parts.scheme or not parts.netloc:
        raise PubPeerConfigError(f"Invalid PUBPEER_API_URL: {raw_url!r}")

    if parts.path in ("", "/"):
        return urlunsplit((parts.scheme, parts.netloc, "/v3/publications", parts.query, parts.fragment))
    return cleaned


def _parse_headers_json(raw: str | None) -> dict[str, str]:
    if not raw or not raw.strip():
        return {}
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise PubPeerConfigError(f"PUBPEER_HEADERS is not valid JSON: {exc}") from exc
    if not isinstance(parsed, dict):
        raise PubPeerConfigError("PUBPEER_HEADERS must be a JSON object mapping header names to strings.")
    return {str(k): str(v) for k, v in parsed.items()}


def _parse_users(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(u).strip() for u in value if str(u).strip()]
    if isinstance(value, str):
        return [u.strip() for u in re.split(r"\s*,\s*", value) if u.strip()]
    return []


def _normalize_last_commented_at(value: Any) -> str | None:
    """Normalize PubPeer `last_commented_at` (`Y-m-d H:i:s` UTC string or `{date: ...}`) to ISO-8601 UTC."""
    raw = value.get("date") if isinstance(value, dict) else value
    if not isinstance(raw, str) or not raw.strip():
        return None
    cleaned = raw.strip()
    candidate = re.sub(r"\.\d+$", "", cleaned.replace(" ", "T"))
    if candidate.endswith("Z"):
        candidate = candidate[:-1] + "+00:00"
    elif not re.search(r"[+-]\d{2}:?\d{2}$", candidate):
        candidate = f"{candidate}+00:00"
    try:
        dt = datetime.fromisoformat(candidate).astimezone(timezone.utc).replace(microsecond=0)
        return dt.isoformat().replace("+00:00", "Z")
    except ValueError:
        return cleaned


def _parse_retry_after(value: str | None) -> int:
    if value is None:
        return DEFAULT_RETRY_AFTER_SECONDS
    try:
        parsed = int(str(value).strip())
    except ValueError:
        return DEFAULT_RETRY_AFTER_SECONDS
    return max(parsed, 1)


def load_pubpeer_config(env_path: Path | str | None = None) -> dict[str, Any]:
    """Load PubPeer configuration from `.env` and environment variables.

    Defaults match `PubPeerFoundation/pubpeer_zotero_plugin`:
    - `devkey`: `PubPeerZotero` (overridable via `PUBPEER_DEVKEY` or `PUBPEER_API_KEY`)
    - `api_url`: `https://pubpeer.com/v3/publications` (accepts base URL or full path via `PUBPEER_API_URL`)
    - `delay_seconds`: `3.5` (enforced minimum `3.5`s to stay below PubPeer's 20 req/min IP limit)
    - `headers`: optional JSON object from `PUBPEER_HEADERS`
    """
    target_env = Path(env_path) if env_path is not None else (db.PROJECT_ROOT / ".env")
    if target_env.exists():
        load_dotenv(dotenv_path=target_env, override=False)

    devkey = (
        os.environ.get("PUBPEER_DEVKEY")
        or os.environ.get("PUBPEER_API_KEY")
        or DEFAULT_PUBPEER_DEVKEY
    ).strip() or DEFAULT_PUBPEER_DEVKEY

    api_url = _resolve_api_url(os.environ.get("PUBPEER_API_URL") or DEFAULT_PUBPEER_BASE_URL)
    headers = _parse_headers_json(os.environ.get("PUBPEER_HEADERS"))

    try:
        delay = float(os.environ.get("PUBPEER_DELAY_SECONDS") or str(DEFAULT_REQUEST_INTERVAL_SECONDS))
    except ValueError:
        delay = DEFAULT_REQUEST_INTERVAL_SECONDS

    return {
        "devkey": devkey,
        "api_key": devkey,
        "api_url": api_url,
        "headers": headers,
        "delay_seconds": max(MIN_POLITE_DELAY_SECONDS, delay),
        "env_path": str(target_env),
    }


def parse_pubpeer_response(payload: Any, requested_dois: list[str]) -> dict[str, dict[str, Any]]:
    """Normalize PubPeer v3 API response JSON (`feedbacks`) into per-DOI status records."""
    now_iso = _utc_now_iso()
    results: dict[str, dict[str, Any]] = {}
    for raw_doi in requested_dois:
        doi = normalize_doi(raw_doi)
        results[doi.lower()] = {
            "doi": doi,
            "title": "",
            "has_comments": False,
            "comment_count": 0,
            "pubpeer_url": None,
            "users": [],
            "last_commented_at": None,
            "updates": [],
            "last_checked_at": now_iso,
        }

    items: list[dict[str, Any]] = []
    if isinstance(payload, list):
        items = [x for x in payload if isinstance(x, dict)]
    elif isinstance(payload, dict):
        for key in ("feedbacks", "publications", "results", "data"):
            val = payload.get(key)
            if isinstance(val, list):
                items = [x for x in val if isinstance(x, dict)]
                break

    for item in items:
        raw_id = item.get("id") or item.get("doi") or item.get("DOI") or ""
        if not raw_id:
            continue
        doi = normalize_doi(str(raw_id))
        key = doi.lower()
        total_comments = item.get("total_comments")
        if total_comments is None:
            total_comments = item.get("comment_count", item.get("comments_count", 0))
        try:
            count = max(0, int(total_comments or 0))
        except (TypeError, ValueError):
            count = 0

        url = item.get("url") or item.get("pubpeer_url")
        if url is not None:
            url = str(url).strip() or None
        if not url and count > 0 and item.get("pubpeer_id"):
            url = f"https://pubpeer.com/publications/{item['pubpeer_id']}"

        raw_updates = item.get("updates")
        updates = [u for u in raw_updates if isinstance(u, dict)] if isinstance(raw_updates, list) else []

        results[key] = {
            "doi": results[key]["doi"] if key in results else doi,
            "title": str(item.get("title") or "").strip(),
            "has_comments": count > 0,
            "comment_count": count,
            "pubpeer_url": url if count > 0 else None,
            "users": _parse_users(item.get("users")),
            "last_commented_at": _normalize_last_commented_at(item.get("last_commented_at")),
            "updates": updates,
            "last_checked_at": now_iso,
        }

    return results


def check_pubpeer_dois(
    dois: list[str],
    *,
    devkey: str | None = None,
    api_key: str | None = None,
    api_url: str | None = None,
    headers: dict[str, str] | None = None,
    delay_seconds: float | None = None,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    max_attempts: int = MAX_ATTEMPTS,
    env_path: Path | str | None = None,
    client: httpx.Client | None = None,
) -> dict[str, dict[str, Any]]:
    """Query PubPeer v3 API politely in small chunks following the PubPeer Zotero plugin protocol."""
    cfg = load_pubpeer_config(env_path=env_path)

    explicit_key = devkey if devkey is not None else api_key
    if explicit_key is not None:
        resolved_key = explicit_key.strip()
        if not resolved_key:
            raise PubPeerConfigError("PubPeer devkey cannot be empty when explicitly specified.")
    else:
        resolved_key = cfg["devkey"]

    resolved_url = _resolve_api_url(api_url) if api_url is not None else cfg["api_url"]
    resolved_delay = max(
        MIN_POLITE_DELAY_SECONDS,
        float(delay_seconds if delay_seconds is not None else cfg["delay_seconds"]),
    )
    resolved_chunk = max(1, min(MAX_CHUNK_SIZE, int(chunk_size)))
    resolved_max_attempts = max(1, int(max_attempts))

    merged_headers: dict[str, str] = {
        "User-Agent": DEFAULT_USER_AGENT,
        "Accept": "application/json",
    }
    merged_headers.update(cfg["headers"])
    if headers:
        merged_headers.update({str(k): str(v) for k, v in headers.items()})
    merged_headers["Content-Type"] = "application/json;charset=UTF-8"

    deduped: list[str] = []
    seen: set[str] = set()
    for d in dois:
        norm = normalize_doi(d)
        if norm and norm.lower() not in seen:
            seen.add(norm.lower())
            deduped.append(norm)

    if not deduped:
        return {}

    existing_query_keys = {k.lower() for k, _ in parse_qsl(urlsplit(resolved_url).query)}
    req_params = None if "devkey" in existing_query_keys else {"devkey": resolved_key}

    owns_client = client is None
    if client is None:
        client = httpx.Client(
            timeout=30.0,
            follow_redirects=True,
        )

    next_slot: float | None = None

    def wait_for_slot() -> None:
        nonlocal next_slot
        now = time.monotonic()
        at = now if next_slot is None else max(now, next_slot)
        next_slot = at + resolved_delay
        if at > now:
            time.sleep(at - now)

    combined: dict[str, dict[str, Any]] = {}
    try:
        for idx in range(0, len(deduped), resolved_chunk):
            batch_dois = deduped[idx : idx + resolved_chunk]
            payload_bytes = json.dumps({"dois": [d.lower() for d in batch_dois]}).encode("utf-8")

            for attempt in range(1, resolved_max_attempts + 1):
                wait_for_slot()
                resp = client.post(
                    resolved_url,
                    params=req_params,
                    headers=merged_headers,
                    content=payload_bytes,
                )
                if resp.status_code in (401, 403):
                    raise PubPeerAPIError(
                        f"PubPeer API rejected authorization (HTTP {resp.status_code}). "
                        f"Verify your PubPeer devkey."
                    )
                if resp.status_code == 429:
                    retry_after_raw = resp.headers.get("Retry-After")
                    backoff = _parse_retry_after(retry_after_raw)
                    backoff_until = time.monotonic() + backoff
                    next_slot = backoff_until if next_slot is None else max(next_slot, backoff_until)
                    if attempt < resolved_max_attempts:
                        continue
                    raise PubPeerAPIError(
                        f"PubPeer API rate-limited this request after {resolved_max_attempts} attempts "
                        f"(HTTP 429, Retry-After={retry_after_raw!r}). "
                        f"Increase PUBPEER_DELAY_SECONDS and try again later."
                    )
                resp.raise_for_status()
                parsed = parse_pubpeer_response(resp.json(), batch_dois)
                combined.update(parsed)
                break
    finally:
        if owns_client:
            client.close()

    return combined


def _is_fresh_check(last_checked_at: str | None, max_age_hours: float) -> bool:
    if not last_checked_at or max_age_hours <= 0:
        return False
    try:
        ts = datetime.fromisoformat(str(last_checked_at).replace("Z", "+00:00"))
        return (_utc_now() - ts) < timedelta(hours=max_age_hours)
    except Exception:
        return False


def _paper_ttl_hours(paper: dict[str, Any], max_age_hours: float | None) -> float:
    """Resolve cache TTL in hours: explicit override, or Zotero plugin's 24h (commented) / 7d (uncommented)."""
    if max_age_hours is not None:
        return max_age_hours
    count = int(paper.get("pubpeer_comment_count") or 0)
    return TTL_COMMENTED_HOURS if count > 0 else TTL_UNCOMMENTED_HOURS


def sync_pubpeer_status(
    *,
    dois: list[str] | None = None,
    batch_name: str | None = None,
    only_flagged: bool = True,
    max_age_hours: float | None = None,
    force: bool = False,
    dry_run: bool = False,
    delay_seconds: float | None = None,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    devkey: str | None = None,
    api_key: str | None = None,
    api_url: str | None = None,
    headers: dict[str, str] | None = None,
    max_attempts: int = MAX_ATTEMPTS,
    env_path: Path | str | None = None,
    db_path: Path | str | None = None,
    client: httpx.Client | None = None,
) -> dict[str, Any]:
    """Sync PubPeer comment counts & URLs into SQLite and compute 4-quadrant P0/P1 triage."""
    db.init_db(db_path)

    target_dois: list[str] = []
    if dois:
        target_dois = [normalize_doi(d) for d in dois if str(d).strip()]
    elif batch_name:
        manifest_path = db.PROJECT_ROOT / "data" / "batches" / batch_name / "batch_manifest.json"
        if not manifest_path.exists():
            raise FileNotFoundError(f"Batch manifest not found: {manifest_path}")
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        target_dois = [normalize_doi(item["doi"]) for item in (manifest.get("selected") or []) if item.get("doi")]
    else:
        target_dois = [p["doi"] for p in db.list_papers(limit=1000, db_path=db_path) if p.get("doi")]

    # Inspect latest completed run per DOI to know flagged status
    flagged_by_doi: dict[str, dict[str, Any]] = {}
    for doi in target_dois:
        runs = db.list_runs(doi=doi, limit=20, db_path=db_path)
        latest = next((r for r in runs if r.get("status") == "done"), None)
        is_flagged = bool(
            latest
            and (
                str(latest.get("overall_risk") or "").lower() == "high"
                or str(latest.get("evidence_tier") or "").lower() in ("tier_1a", "tier_1b")
            )
        )
        flagged_by_doi[doi.lower()] = {
            "is_flagged": is_flagged,
            "overall_risk": latest.get("overall_risk") if latest else None,
            "signal_class": latest.get("signal_class") if latest else None,
            "evidence_tier": latest.get("evidence_tier") if latest else None,
            "skeptic_verdict": latest.get("skeptic_verdict") if latest else None,
        }

    filtered_dois = [
        d for d in target_dois if (not only_flagged or flagged_by_doi[d.lower()]["is_flagged"])
    ]

    to_query: list[str] = []
    cached_skipped = 0
    for d in filtered_dois:
        paper = db.get_paper(d, db_path=db_path) or {}
        ttl_hours = _paper_ttl_hours(paper, max_age_hours)
        if not force and _is_fresh_check(paper.get("pubpeer_last_checked_at"), ttl_hours):
            cached_skipped += 1
            continue
        to_query.append(d)

    if dry_run:
        return {
            "dry_run": True,
            "candidate_count": len(filtered_dois),
            "to_query_count": len(to_query),
            "cached_skipped": cached_skipped,
            "dois_to_query": to_query,
        }

    queried_results: dict[str, dict[str, Any]] = {}
    if to_query:
        queried_results = check_pubpeer_dois(
            to_query,
            devkey=devkey,
            api_key=api_key,
            api_url=api_url,
            headers=headers,
            delay_seconds=delay_seconds,
            chunk_size=chunk_size,
            max_attempts=max_attempts,
            env_path=env_path,
            client=client,
        )
        for rec in queried_results.values():
            db.upsert_paper(
                {
                    "doi": rec["doi"],
                    "pubpeer_url": rec["pubpeer_url"] or pubpeer_search_url(rec["doi"]),
                    "pubpeer_comment_count": rec["comment_count"],
                    "pubpeer_last_checked_at": rec["last_checked_at"],
                },
                db_path=db_path,
            )

    p0_new_leads: list[dict[str, Any]] = []
    p1_already_on_pubpeer: list[dict[str, Any]] = []
    p2_clean_on_pubpeer: list[dict[str, Any]] = []
    clean_zero: list[str] = []

    for d in filtered_dois:
        paper = db.get_paper(d, db_path=db_path) or {}
        count = int(paper.get("pubpeer_comment_count") or 0)
        finfo = flagged_by_doi[d.lower()]
        item = {
            "doi": d,
            "title": paper.get("title") or "",
            "pub_date": paper.get("pub_date") or "",
            "overall_risk": finfo["overall_risk"],
            "evidence_tier": finfo["evidence_tier"],
            "pubpeer_comment_count": count,
            "pubpeer_url": paper.get("pubpeer_url") or pubpeer_search_url(d),
        }
        if finfo["is_flagged"] and count == 0:
            p0_new_leads.append(item)
        elif finfo["is_flagged"] and count > 0:
            p1_already_on_pubpeer.append(item)
        elif not finfo["is_flagged"] and count > 0:
            p2_clean_on_pubpeer.append(item)
        else:
            clean_zero.append(d)

    return {
        "checked_count": len(queried_results),
        "cached_skipped": cached_skipped,
        "total_evaluated": len(filtered_dois),
        "p0_new_leads_count": len(p0_new_leads),
        "p1_already_on_pubpeer_count": len(p1_already_on_pubpeer),
        "p2_clean_on_pubpeer_count": len(p2_clean_on_pubpeer),
        "clean_zero_count": len(clean_zero),
        "p0_new_leads": p0_new_leads,
        "p1_already_on_pubpeer": p1_already_on_pubpeer,
        "p2_clean_on_pubpeer": p2_clean_on_pubpeer,
    }


PUBPEER_REPORT_MARKER = "<!-- pubpeer-status-section -->"


def format_pubpeer_markdown_section(
    doi: str,
    *,
    comment_count: int | None,
    pubpeer_url: str | None,
    last_checked_at: str | None,
) -> str:
    """Build a concise, idempotent Markdown section reporting external PubPeer discussion status."""
    norm_doi = normalize_doi(doi)
    search_url = pubpeer_search_url(norm_doi)
    checked_str = last_checked_at or _utc_now_iso()

    if comment_count is not None and int(comment_count) > 0:
        url = pubpeer_url or search_url
        body = (
            f"- **Status:** `P1 — Existing PubPeer Discussion` (`{int(comment_count)}` comment(s))\n"
            f"- **PubPeer Thread:** [{url}]({url})\n"
            f"- **Checked (UTC):** `{checked_str}`\n"
        )
    elif comment_count is not None:
        body = (
            f"- **Status:** `P0 — No Existing PubPeer Discussion` (`0` comments)\n"
            f"- **PubPeer Search:** [{search_url}]({search_url})\n"
            f"- **Checked (UTC):** `{checked_str}`\n"
        )
    else:
        body = (
            f"- **Status:** `Unchecked`\n"
            f"- **PubPeer Search:** [{search_url}]({search_url})\n"
        )

    return (
        f"\n\n{PUBPEER_REPORT_MARKER}\n"
        f"---\n\n"
        f"## External PubPeer Discussion Status\n\n"
        f"{body}"
    )


def attach_pubpeer_status_to_audit(
    audit_dir: Path | str,
    doi: str,
    *,
    db_path: Path | str | None = None,
) -> dict[str, Any]:
    """Attach persisted PubPeer status from SQLite into `audit.json` and `report.md` (post-audit only)."""
    norm_doi = normalize_doi(doi)
    paper = db.get_paper(norm_doi, db_path=db_path) or {}
    raw_count = paper.get("pubpeer_comment_count")
    comment_count = int(raw_count) if raw_count is not None else None
    last_checked = paper.get("pubpeer_last_checked_at")
    url = paper.get("pubpeer_url") or pubpeer_search_url(norm_doi)

    status_obj: dict[str, Any] = {
        "checked": comment_count is not None,
        "has_comments": bool(comment_count and comment_count > 0),
        "comment_count": comment_count,
        "pubpeer_url": url,
        "pubpeer_search_url": pubpeer_search_url(norm_doi),
        "last_checked_at": last_checked,
        "triage_quadrant": (
            "P1" if (comment_count is not None and comment_count > 0) else ("P0" if comment_count == 0 else None)
        ),
    }

    ad = Path(audit_dir)
    audit_json_path = ad / "audit.json"
    if audit_json_path.exists():
        try:
            adata = json.loads(audit_json_path.read_text(encoding="utf-8"))
            adata["pubpeer_status"] = status_obj
            audit_json_path.write_text(json.dumps(adata, indent=2, ensure_ascii=False), encoding="utf-8")
        except Exception:
            pass

    report_md_path = ad / "report.md"
    if report_md_path.exists():
        try:
            existing = report_md_path.read_text(encoding="utf-8")
            if PUBPEER_REPORT_MARKER in existing:
                existing = existing.split(PUBPEER_REPORT_MARKER, 1)[0].rstrip()
            section = format_pubpeer_markdown_section(
                norm_doi,
                comment_count=comment_count,
                pubpeer_url=url,
                last_checked_at=last_checked,
            )
            report_md_path.write_text(existing.rstrip() + section, encoding="utf-8")
        except Exception:
            pass

    return status_obj


def enrich_run_with_pubpeer(
    doi: str,
    audit_dir: Path | str,
    *,
    db_path: Path | str | None = None,
    force: bool = False,
) -> dict[str, Any] | None:
    """Best-effort post-audit PubPeer check + report/audit attachment (never raises on missing config/API errors)."""
    try:
        sync_pubpeer_status(
            dois=[doi],
            only_flagged=False,
            force=force,
            db_path=db_path,
        )
    except Exception:
        # Non-fatal: still attach cached DB status if available
        pass
    try:
        return attach_pubpeer_status_to_audit(audit_dir, doi, db_path=db_path)
    except Exception:
        return None

