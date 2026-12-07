"""Batch discovery, polite Source Data fetching, concurrent blind auditing, and triage export."""

from __future__ import annotations

import csv
import json
import os
import queue
import re
import shutil
import threading
import time
import uuid
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote

import httpx

from paper_lint import db
from paper_lint.eval_set import load_eval_manifest
from paper_lint.ingest import (
    DEFAULT_USER_AGENT,
    doi_to_slug,
    fetch_metadata,
    fetch_nature_source_data,
    fetch_paper_source_data,
    normalize_doi,
    pubpeer_search_url,
)
from paper_lint.runner import (
    DEFAULT_BASE_URL,
    DEFAULT_MODEL,
    prepare_blind_workspace,
    run_audit,
    run_deterministic_gate,
)

PUBMED_ESEARCH_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
PUBMED_EFETCH_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi"

NOTICE_TYPES = {
    "retraction",
    "retracted",
    "expression-of-concern",
    "expression_of_concern",
    "correction",
    "erratum",
    "corrigendum",
}

NOTICE_TITLE_RE = re.compile(
    r"^\s*(retracted\s+article|author\s+correction|publisher\s+correction|"
    r"editorial\s+expression\s+of\s+concern|corrigendum|erratum)\s*:",
    flags=re.IGNORECASE,
)

TRANSIENT_ERROR_RE = re.compile(
    r"(429|rate[\s_-]*limit|too many requests|timeout|timed out|"
    r"500|502|503|504|bad gateway|service unavailable|connection|"
    r"temporarily unavailable|remoteprotocolerror|readerror|connecterror)",
    flags=re.IGNORECASE,
)

DEFAULT_INPUT_PRICE_PER_M = 4.0
DEFAULT_OUTPUT_PRICE_PER_M = 15.0
DEFAULT_IN_FLIGHT_RESERVE_USD = 5.0

MONTH_MAP = {
    "jan": 1,
    "feb": 2,
    "mar": 3,
    "apr": 4,
    "may": 5,
    "jun": 6,
    "jul": 7,
    "aug": 8,
    "sep": 9,
    "oct": 10,
    "nov": 11,
    "dec": 12,
}


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _parse_iso_utc(raw: str | None) -> datetime | None:
    if not raw or not str(raw).strip():
        return None
    s = str(raw).strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except ValueError:
        return None


def estimate_tokens_cost_usd(
    prompt_tokens: int,
    completion_tokens: int,
    *,
    input_price_per_m: float = DEFAULT_INPUT_PRICE_PER_M,
    output_price_per_m: float = DEFAULT_OUTPUT_PRICE_PER_M,
) -> float:
    """Estimate conservative USD cost from prompt and completion token counts."""
    pt = max(0, int(prompt_tokens or 0))
    ct = max(0, int(completion_tokens or 0))
    cost = (pt / 1_000_000.0) * float(input_price_per_m) + (ct / 1_000_000.0) * float(output_price_per_m)
    return round(cost, 6)


def sum_tokens_since(
    since_iso: str,
    *,
    model: str | None = None,
    db_path: Path | str | None = None,
) -> tuple[int, int]:
    """Sum (prompt_tokens, completion_tokens) across DB runs with started_at >= since_iso."""
    db.init_db(db_path)
    since_dt = _parse_iso_utc(since_iso)
    query = "SELECT started_at, prompt_tokens, completion_tokens, total_tokens FROM runs"
    params: list[Any] = []
    if model:
        query += " WHERE model = ?"
        params.append(model)

    prompt_sum = 0
    completion_sum = 0
    with db.connect(db_path) as conn:
        rows = conn.execute(query, params).fetchall()
    for row in rows:
        started_raw = row["started_at"]
        if since_dt is not None:
            row_dt = _parse_iso_utc(started_raw)
            if row_dt is None or row_dt < since_dt:
                continue
        elif started_raw is None or str(started_raw) < str(since_iso):
            continue
        pt = int(row["prompt_tokens"] or 0)
        ct = int(row["completion_tokens"] or 0)
        tt = int(row["total_tokens"] or 0)
        if pt == 0 and ct == 0 and tt > 0:
            pt = tt
        prompt_sum += pt
        completion_sum += ct
    return (prompt_sum, completion_sum)


def _matches_affiliation_filter(
    affiliations: list[str] | str | None,
    *,
    country: str | None = None,
    affiliation: str | None = None,
) -> bool:
    """Check whether affiliation text satisfies optional PubMed country/affiliation filters."""
    if not country and not affiliation:
        return True
    if isinstance(affiliations, str):
        haystack = affiliations.lower()
    else:
        haystack = " | ".join(str(a) for a in (affiliations or [])).lower()
    if not haystack:
        return False
    if country and country.strip().lower() not in haystack:
        return False
    if affiliation and affiliation.strip().lower() not in haystack:
        return False
    return True


def _parse_month(raw: str | None) -> int:
    if not raw:
        return 1
    s = raw.strip()
    if s.isdigit():
        return max(1, min(12, int(s)))
    return MONTH_MAP.get(s[:3].lower(), 1)


def _extract_pubmed_date(article_el: ET.Element) -> str:
    # Prefer electronic ArticleDate when present
    for ad in article_el.findall("./ArticleDate"):
        y = ad.findtext("Year")
        if y and y.isdigit():
            m = _parse_month(ad.findtext("Month"))
            d_raw = ad.findtext("Day")
            d = int(d_raw) if (d_raw and d_raw.isdigit()) else 1
            return f"{int(y):04d}-{m:02d}-{max(1, min(31, d)):02d}"
    pub_date = article_el.find("./Journal/JournalIssue/PubDate")
    if pub_date is not None:
        y = pub_date.findtext("Year")
        if y and y.isdigit():
            m = _parse_month(pub_date.findtext("Month"))
            d_raw = pub_date.findtext("Day")
            d = int(d_raw) if (d_raw and d_raw.isdigit()) else 1
            return f"{int(y):04d}-{m:02d}-{max(1, min(31, d)):02d}"
    return "0000-00-00"


def parse_pubmed_articles_xml(xml_text: str) -> list[dict[str, Any]]:
    """Parse PubMed efetch XML into structured candidate records."""
    root = ET.fromstring(xml_text)
    records: list[dict[str, Any]] = []
    for pa in root.findall(".//PubmedArticle"):
        pmid = (pa.findtext("./MedlineCitation/PMID") or "").strip()
        article = pa.find("./MedlineCitation/Article")
        if article is None:
            continue

        title = "".join(article.find("./ArticleTitle").itertext()).strip() if article.find("./ArticleTitle") is not None else ""
        doi: str | None = None
        for aid in pa.findall("./PubmedData/ArticleIdList/ArticleId"):
            if (aid.attrib.get("IdType") or "").lower() == "doi" and aid.text:
                doi = normalize_doi(aid.text)
                break
        if not doi:
            continue

        authors = article.findall("./AuthorList/Author")
        first_affs: list[str] = []
        last_affs: list[str] = []
        all_affs: list[str] = []
        if authors:
            first_affs = [
                (el.text or "").strip()
                for el in authors[0].findall("./AffiliationInfo/Affiliation")
                if (el.text or "").strip()
            ]
            last_affs = [
                (el.text or "").strip()
                for el in authors[-1].findall("./AffiliationInfo/Affiliation")
                if (el.text or "").strip()
            ]
            for au in authors:
                for el in au.findall("./AffiliationInfo/Affiliation"):
                    txt = (el.text or "").strip()
                    if txt and txt not in all_affs:
                        all_affs.append(txt)

        records.append(
            {
                "pmid": pmid,
                "doi": doi,
                "slug": doi_to_slug(doi),
                "title": title,
                "pub_date": _extract_pubmed_date(article),
                "first_affiliations": first_affs,
                "last_affiliations": last_affs,
                "institutions_sample": all_affs[:6],
                "pubpeer_search_url": pubpeer_search_url(doi),
            }
        )
    return records


def discover_journal_candidates(
    *,
    journal: str = "Nature",
    days: int = 365,
    country: str | None = None,
    affiliation: str | None = None,
    author_role: str = "any",
    exclude_eval: bool = True,
    max_pmids: int = 500,
    client: httpx.Client | None = None,
) -> list[dict[str, Any]]:
    """Discover recent original research articles in a PubMed journal via E-utilities.

    By default (`country=None`, `affiliation=None`), discovery is strictly global and unbiased.
    Optional `country` and `affiliation` parameters map to standard PubMed `[Affiliation]` filters.
    """
    now = datetime.now(timezone.utc)
    start_dt = now - timedelta(days=max(1, int(days)))
    from_str = start_dt.strftime("%Y/%m/%d")
    to_str = now.strftime("%Y/%m/%d")
    journal_name = (journal or "Nature").strip() or "Nature"

    term_parts = [
        f'"{journal_name}"[Journal]',
        f'("{from_str}"[PDAT] : "{to_str}"[PDAT])',
        '"Journal Article"[Publication Type]',
        'NOT "Comment"[Publication Type]',
        'NOT "News"[Publication Type]',
        'NOT "Editorial"[Publication Type]',
        'NOT "Letter"[Publication Type]',
        'NOT "Review"[Publication Type]',
        'NOT "Published Erratum"[Publication Type]',
    ]
    clean_country = country.replace('"', "").strip() if country else None
    clean_affiliation = affiliation.replace('"', "").strip() if affiliation else None
    if clean_country:
        term_parts.append(f'AND "{clean_country}"[Affiliation]')
    if clean_affiliation:
        term_parts.append(f'AND "{clean_affiliation}"[Affiliation]')

    term = " ".join(
        part if part.startswith(("AND ", "NOT ")) or idx == 0 else f"AND {part}"
        for idx, part in enumerate(term_parts)
    )

    eval_dois: set[str] = set()
    if exclude_eval:
        try:
            eval_dois = {normalize_doi(item["doi"]).lower() for item in load_eval_manifest() if item.get("doi")}
        except Exception:
            eval_dois = set()

    owns_client = client is None
    if client is None:
        client = httpx.Client(
            headers={"User-Agent": DEFAULT_USER_AGENT},
            timeout=30.0,
            follow_redirects=True,
        )

    def _request_with_retry(method: str, url: str, **kwargs: Any) -> httpx.Response:
        for attempt in range(3):
            resp = client.get(url, **kwargs) if method == "GET" else client.post(url, **kwargs)
            status_code = getattr(resp, "status_code", 200)
            if status_code in (429, 503) and attempt < 2:
                time.sleep(1.5 * (attempt + 1))
                continue
            resp.raise_for_status()
            return resp
        resp.raise_for_status()
        return resp

    try:
        es_resp = _request_with_retry(
            "GET",
            PUBMED_ESEARCH_URL,
            params={
                "db": "pubmed",
                "retmode": "json",
                "retmax": str(max_pmids),
                "term": term,
            },
        )
        pmids: list[str] = es_resp.json().get("esearchresult", {}).get("idlist", [])
        if not pmids:
            return []

        raw_records: list[dict[str, Any]] = []
        chunk_size = 200
        for i in range(0, len(pmids), chunk_size):
            chunk = pmids[i : i + chunk_size]
            if i > 0:
                time.sleep(0.4)
            ef_resp = _request_with_retry(
                "POST",
                PUBMED_EFETCH_URL,
                data={"db": "pubmed", "retmode": "xml", "id": ",".join(chunk)},
            )
            raw_records.extend(parse_pubmed_articles_xml(ef_resp.text))
    finally:
        if owns_client:
            client.close()

    filtered: list[dict[str, Any]] = []
    seen_dois: set[str] = set()
    role = (author_role or "any").lower().strip()
    has_aff_filter = bool(clean_country or clean_affiliation)
    is_nature_main = journal_name.lower() == "nature"
    for rec in raw_records:
        doi_lower = rec["doi"].lower()
        # For Nature main journal, exclude sub-journals / news items outside `10.1038/s41586-*`
        if is_nature_main and not doi_lower.startswith("10.1038/s41586-"):
            continue
        if doi_lower in seen_dois or doi_lower in eval_dois:
            continue
        if NOTICE_TITLE_RE.search(rec.get("title") or ""):
            continue
        if has_aff_filter:
            first_ok = _matches_affiliation_filter(
                rec.get("first_affiliations"),
                country=clean_country,
                affiliation=clean_affiliation,
            )
            last_ok = _matches_affiliation_filter(
                rec.get("last_affiliations"),
                country=clean_country,
                affiliation=clean_affiliation,
            )
            if role == "first_or_last" and not (first_ok or last_ok):
                continue
            if role == "last" and not last_ok:
                continue
        rec["journal"] = journal_name
        seen_dois.add(doi_lower)
        filtered.append(rec)

    # Newest first (highest pub_date, then highest numeric PMID)
    def _sort_key(item: dict[str, Any]) -> tuple[str, int]:
        pmid_num = int(item["pmid"]) if str(item.get("pmid") or "").isdigit() else 0
        return (str(item.get("pub_date") or "0000-00-00"), pmid_num)

    filtered.sort(key=_sort_key, reverse=True)
    return filtered


def detect_crossref_notice(metadata: dict[str, Any], manifest: dict[str, Any] | None = None) -> str | None:
    """Return a non-empty reason if Crossref metadata/manifest indicates retraction/EoC/correction."""
    title = str(metadata.get("title") or (manifest or {}).get("title") or "")
    if NOTICE_TITLE_RE.search(title):
        return f"notice_title:{title[:60]}"

    for container in (metadata, manifest or {}):
        upd_status = str(container.get("crossref_update_status") or "").strip().lower()
        if upd_status and (
            upd_status in NOTICE_TYPES or any(k in upd_status for k in ("retract", "concern", "correct", "errat"))
        ):
            return f"crossref_update_status:{upd_status}"

    raw_cr = (metadata.get("raw") or {}).get("crossref") or {}
    if not isinstance(raw_cr, dict):
        return None

    update_to = raw_cr.get("update-to") or []
    if isinstance(update_to, list) and update_to:
        types = [str(u.get("type") or "update").lower() for u in update_to if isinstance(u, dict)]
        return f"crossref_update_to:{','.join(types)}"

    updated_by = raw_cr.get("updated-by") or []
    if isinstance(updated_by, list):
        for item in updated_by:
            if not isinstance(item, dict):
                continue
            utype = str(item.get("type") or "").lower()
            if utype in NOTICE_TYPES or any(k in utype for k in ("retract", "concern", "correct", "errat")):
                return f"crossref_updated_by:{utype}"
    return None


def _extract_source_providers(paper_manifest: dict[str, Any]) -> list[str]:
    """Extract deduplicated provider/route names that supplied tabular files in a paper manifest."""
    providers: list[str] = []
    for f in paper_manifest.get("files") or []:
        if isinstance(f, dict):
            route = str(f.get("source_route") or "").strip()
            if route and route not in providers:
                providers.append(route)
    if not providers:
        for r in paper_manifest.get("routes_tried") or []:
            if isinstance(r, dict) and int(r.get("files_added") or 0) > 0:
                route = str(r.get("route") or "").strip()
                if route and route not in providers:
                    providers.append(route)
    return providers


def _format_routes_tried(paper_manifest: dict[str, Any]) -> list[str]:
    out: list[str] = []
    for r in paper_manifest.get("routes_tried") or []:
        if isinstance(r, dict):
            route = str(r.get("route") or "unknown").strip()
            status = str(r.get("status") or "unknown").strip()
            out.append(f"{route}:{status}")
    return out


def _extract_institutions(authors: list[dict[str, Any]]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for author in authors or []:
        for aff in author.get("affiliations") or []:
            aff_s = str(aff).strip()
            if aff_s and aff_s not in seen:
                seen.add(aff_s)
                out.append(aff_s)
    return out


def fetch_batch_papers(
    candidates: list[dict[str, Any]],
    *,
    batch_dir: Path,
    target_count: int = 50,
    max_candidates: int | None = None,
    journal: str | None = None,
    delay_seconds: float = 1.5,
    db_path: Path | str | None = None,
    on_selected: Any | None = None,
    stop_event: threading.Event | None = None,
) -> dict[str, Any]:
    """Serially fetch Source Data via unified multi-journal routes until target_count tabular papers are collected."""
    db.init_db(db_path)
    batch_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = batch_dir / "batch_manifest.json"

    selected: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    seen_selected: set[str] = set()

    candidates_to_probe = (
        candidates[: max(0, int(max_candidates))] if max_candidates is not None else candidates
    )

    def _save_manifest() -> dict[str, Any]:
        provider_counts: dict[str, int] = {}
        for item in selected:
            for prov in item.get("source_providers") or ["unknown"]:
                provider_counts[prov] = provider_counts.get(prov, 0) + 1
        probed = len(selected) + len(skipped)
        payload = {
            "updated_at": _utc_now_iso(),
            "journal": journal,
            "target_count": target_count,
            "max_candidates": max_candidates,
            "probed_count": probed,
            "selected_count": len(selected),
            "skipped_count": len(skipped),
            "hit_rate": round(len(selected) / probed, 4) if probed > 0 else 0.0,
            "provider_counts": provider_counts,
            "selected": selected,
            "skipped": skipped,
        }
        manifest_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        return payload

    for idx, cand in enumerate(candidates_to_probe, start=1):
        if stop_event is not None and stop_event.is_set():
            print("[fetch] Stop signal received (budget cap); halting further fetches.", flush=True)
            break
        if len(selected) >= target_count:
            break
        doi = normalize_doi(cand["doi"])
        if doi.lower() in seen_selected:
            continue

        slug = doi_to_slug(doi)
        paper_dir = db.PROJECT_ROOT / "data" / "papers" / slug
        existing_manifest_path = paper_dir / "manifest.json"
        existing_meta_path = paper_dir / "metadata.json"
        fallback_journal = cand.get("journal") or journal or "Nature"

        # Fast-path reuse if already downloaded with source data files
        if existing_manifest_path.exists():
            try:
                paper_manifest = json.loads(existing_manifest_path.read_text(encoding="utf-8"))
                metadata = (
                    json.loads(existing_meta_path.read_text(encoding="utf-8"))
                    if existing_meta_path.exists()
                    else {}
                )
                notice = detect_crossref_notice(metadata, paper_manifest)
                if notice:
                    skipped.append(
                        {
                            "doi": doi,
                            "reason": notice,
                            "source_data_status": paper_manifest.get("source_data_status"),
                            "source_providers": _extract_source_providers(paper_manifest),
                            "routes_tried": _format_routes_tried(paper_manifest),
                        }
                    )
                    _save_manifest()
                    continue
                providers = _extract_source_providers(paper_manifest)
                sd_status = paper_manifest.get("source_data_status") or (
                    "downloaded" if int(paper_manifest.get("file_count") or 0) > 0 else "no_source_data_found"
                )
                if int(paper_manifest.get("file_count") or 0) > 0:
                    authors = metadata.get("authors") or []
                    db.upsert_paper(
                        {
                            "doi": doi,
                            "slug": slug,
                            "title": paper_manifest.get("title") or cand.get("title"),
                            "journal": paper_manifest.get("journal") or fallback_journal,
                            "pub_date": paper_manifest.get("published_date") or cand.get("pub_date"),
                            "authors": authors,
                            "institutions": _extract_institutions(authors) or cand.get("institutions_sample") or [],
                            "pubpeer_url": paper_manifest.get("pubpeer_url") or paper_manifest.get("pubpeer_search_url"),
                            "source_data_dir": str((paper_dir / "source_data").resolve()),
                            "file_count": int(paper_manifest.get("file_count") or 0),
                        },
                        db_path=db_path,
                    )
                    entry = {
                        **cand,
                        "file_count": int(paper_manifest.get("file_count") or 0),
                        "paper_dir": str(paper_dir),
                        "source_providers": providers,
                        "source_data_status": sd_status,
                        "reused": True,
                    }
                    selected.append(entry)
                    seen_selected.add(doi.lower())
                    prov_tag = ",".join(providers) if providers else "cached"
                    print(
                        f"[fetch {len(selected):02d}/{target_count}] REUSE {doi} "
                        f"({entry['file_count']} files via {prov_tag}) | {cand.get('pub_date')} | {cand.get('title', '')[:60]}",
                        flush=True,
                    )
                    _save_manifest()
                    if on_selected is not None:
                        on_selected(entry, list(selected))
                    continue
                else:
                    skipped.append(
                        {
                            "doi": doi,
                            "reason": "cached_no_source_data",
                            "source_data_status": sd_status,
                            "source_providers": providers,
                            "routes_tried": _format_routes_tried(paper_manifest),
                        }
                    )
                    _save_manifest()
                    continue
            except Exception:
                pass

        # Download Source Data politely via unified multi-journal fetcher (Nature / Europe PMC / Zenodo / Figshare / Dryad / Mendeley)
        try:
            paper_manifest = fetch_paper_source_data(
                doi,
                paper_dir,
                delay_seconds=delay_seconds,
                skip_existing=True,
            )
        except Exception as exc:
            skipped.append(
                {
                    "doi": doi,
                    "reason": f"fetch_error:{type(exc).__name__}:{exc}",
                    "source_data_status": "error",
                    "source_providers": [],
                }
            )
            print(f"[skip #{idx}] {doi} -> fetch_error: {exc}", flush=True)
            _save_manifest()
            continue

        metadata = (
            json.loads(existing_meta_path.read_text(encoding="utf-8"))
            if existing_meta_path.exists()
            else {}
        )
        providers = _extract_source_providers(paper_manifest)
        sd_status = paper_manifest.get("source_data_status") or (
            "downloaded" if int(paper_manifest.get("file_count") or 0) > 0 else "no_source_data_found"
        )
        routes_summary = _format_routes_tried(paper_manifest)

        notice = detect_crossref_notice(metadata, paper_manifest)
        if notice:
            skipped.append(
                {
                    "doi": doi,
                    "reason": notice,
                    "source_data_status": sd_status,
                    "source_providers": providers,
                    "routes_tried": routes_summary,
                }
            )
            print(f"[skip #{idx}] {doi} -> {notice}", flush=True)
            _save_manifest()
            continue

        file_count = int(paper_manifest.get("file_count") or 0)
        authors = metadata.get("authors") or []
        db.upsert_paper(
            {
                "doi": doi,
                "slug": slug,
                "title": paper_manifest.get("title") or cand.get("title"),
                "journal": paper_manifest.get("journal") or fallback_journal,
                "pub_date": paper_manifest.get("published_date") or cand.get("pub_date"),
                "authors": authors,
                "institutions": _extract_institutions(authors) or cand.get("institutions_sample") or [],
                "pubpeer_url": paper_manifest.get("pubpeer_url") or paper_manifest.get("pubpeer_search_url"),
                "source_data_dir": str((paper_dir / "source_data").resolve()),
                "file_count": file_count,
            },
            db_path=db_path,
        )

        if file_count <= 0:
            skipped.append(
                {
                    "doi": doi,
                    "reason": "no_source_data",
                    "source_data_status": sd_status,
                    "source_providers": providers,
                    "routes_tried": routes_summary,
                }
            )
            print(
                f"[skip #{idx}] {doi} -> 0 source data files (status={sd_status}, routes={','.join(routes_summary) or '-'})",
                flush=True,
            )
            _save_manifest()
            continue

        entry = {
            **cand,
            "file_count": file_count,
            "paper_dir": str(paper_dir),
            "source_providers": providers,
            "source_data_status": sd_status,
            "reused": False,
        }
        selected.append(entry)
        seen_selected.add(doi.lower())
        prov_tag = ",".join(providers) if providers else "unknown"
        print(
            f"[fetch {len(selected):02d}/{target_count}] OK    {doi} "
            f"({file_count} files via {prov_tag}) | {cand.get('pub_date')} | {cand.get('title', '')[:60]}",
            flush=True,
        )
        _save_manifest()
        if on_selected is not None:
            on_selected(entry, list(selected))

    return _save_manifest()


def _is_transient_error(err: str | None) -> bool:
    return bool(err and TRANSIENT_ERROR_RE.search(err))


def _is_assembly_error_row(row: dict[str, Any]) -> bool:
    sig = str(row.get("signal_class") or "").strip().lower()
    tier = str(row.get("evidence_tier") or "").strip().lower()
    skeptic = str(row.get("skeptic_verdict") or "").strip().lower()
    return sig == "systematic_assembly_error" or skeptic == "reclassified_assembly_error" or tier == "tier_2"


def _triage_sort_key(row: dict[str, Any]) -> tuple[int, int, int, str]:
    risk = str(row.get("overall_risk") or "").lower()
    sig = str(row.get("signal_class") or "").strip().lower()
    tier = str(row.get("evidence_tier") or "").strip().lower()
    skeptic = str(row.get("skeptic_verdict") or "").strip().lower()
    status = str(row.get("status") or "").lower()
    is_assembly = _is_assembly_error_row(row)

    if is_assembly:
        prio = 4
        sig_rank = 0
    elif risk == "high" and skeptic == "upheld":
        if tier == "tier_1a":
            prio = 0
        elif tier == "tier_1b":
            prio = 1
        else:
            prio = 2
        sig_rank = 0 if sig == "selective_or_reuse_signal" else 1
    elif risk == "high":
        prio = 3
        if tier == "tier_1a":
            sig_rank = 0
        elif tier == "tier_1b":
            sig_rank = 1
        elif sig == "selective_or_reuse_signal":
            sig_rank = 2
        else:
            sig_rank = 3
    elif risk == "medium":
        prio = 5
        sig_rank = 0 if sig == "selective_or_reuse_signal" else 1
    elif risk == "low":
        prio = 6
        sig_rank = 0
    elif status == "done":
        prio = 7
        sig_rank = 0
    elif status == "error":
        prio = 8
        sig_rank = 0
    else:
        prio = 9
        sig_rank = 0

    verify_rank = 0 if row.get("verify_exit_code") == 0 else 1
    return (prio, sig_rank, verify_rank, str(row.get("doi") or ""))


def export_batch_triage(
    batch_dir: Path,
    selected: list[dict[str, Any]],
    *,
    model: str,
    db_path: Path | str | None = None,
) -> dict[str, Any]:
    """Export live CSV & Markdown triage reports from SQLite runs for this batch."""
    rows: list[dict[str, Any]] = []
    for item in selected:
        doi = normalize_doi(item["doi"])
        runs = db.list_runs(doi=doi, model=model, limit=20, db_path=db_path)
        chosen = next((r for r in runs if r.get("status") == "done"), runs[0] if runs else None)
        paper = db.get_paper(doi, db_path=db_path) or {}
        insts = paper.get("institutions") or item.get("institutions_sample") or []
        inst_preview = "; ".join(str(x) for x in insts[:2])
        if len(inst_preview) > 120:
            inst_preview = inst_preview[:117] + "..."

        audit_dir = chosen.get("audit_dir") if chosen else ""
        pp_raw = paper.get("pubpeer_comment_count")
        pp_count = int(pp_raw) if pp_raw is not None else None
        pp_checked = paper.get("pubpeer_last_checked_at") or ""
        pp_url = paper.get("pubpeer_url") or pubpeer_search_url(doi)
        if pp_count is not None and pp_count > 0:
            pp_status = f"P1 ({pp_count})"
        elif pp_count == 0 and pp_checked:
            pp_status = "P0 (0)"
        else:
            pp_status = "unchecked"
        rows.append(
            {
                "doi": doi,
                "pub_date": paper.get("pub_date") or item.get("pub_date") or "",
                "title": paper.get("title") or item.get("title") or "",
                "institutions": inst_preview,
                "file_count": item.get("file_count") or paper.get("file_count") or 0,
                "status": chosen.get("status") if chosen else "pending",
                "overall_risk": (chosen.get("overall_risk") or "") if chosen else "",
                "evidence_tier": (chosen.get("evidence_tier") or "") if chosen else "",
                "signal_class": (chosen.get("signal_class") or "") if chosen else "",
                "conclusion_impact": (chosen.get("conclusion_impact") or "") if chosen else "",
                "skeptic_verdict": (chosen.get("skeptic_verdict") or "") if chosen else "",
                "verify_exit_code": chosen.get("verify_exit_code") if chosen else "",
                "turns": chosen.get("turns") if chosen else 0,
                "total_tokens": chosen.get("total_tokens") if chosen else 0,
                "duration_s": round((chosen.get("duration_ms") or 0) / 1000.0, 1) if chosen else 0.0,
                "run_id": chosen.get("id") if chosen else "",
                "audit_dir": audit_dir or "",
                "error_message": (chosen.get("error_message") or "") if chosen else "",
                "pubpeer_status": pp_status,
                "pubpeer_comment_count": "" if pp_count is None else pp_count,
                "pubpeer_url": pp_url,
                "pubpeer_search_url": pubpeer_search_url(doi),
            }
        )

    rows.sort(key=_triage_sort_key)

    csv_path = batch_dir / "summary.csv"
    fieldnames = [
        "doi",
        "pub_date",
        "title",
        "institutions",
        "file_count",
        "status",
        "overall_risk",
        "evidence_tier",
        "signal_class",
        "conclusion_impact",
        "skeptic_verdict",
        "verify_exit_code",
        "turns",
        "total_tokens",
        "duration_s",
        "run_id",
        "audit_dir",
        "error_message",
        "pubpeer_status",
        "pubpeer_comment_count",
        "pubpeer_url",
        "pubpeer_search_url",
    ]
    with csv_path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    done_rows = [r for r in rows if r["status"] == "done"]
    assembly_err_all = [r for r in done_rows if _is_assembly_error_row(r)]
    integrity_high_upheld = [
        r
        for r in done_rows
        if r["overall_risk"] == "high" and r["skeptic_verdict"] == "upheld" and not _is_assembly_error_row(r)
    ]
    tier_1a_all = [r for r in done_rows if r["evidence_tier"] == "tier_1a"]
    tier_1b_all = [r for r in done_rows if r["evidence_tier"] == "tier_1b"]
    tier_2_all = [r for r in done_rows if r["evidence_tier"] == "tier_2"]
    high_all = [r for r in done_rows if r["overall_risk"] == "high" and not _is_assembly_error_row(r)]
    med_all = [r for r in done_rows if r["overall_risk"] == "medium" and not _is_assembly_error_row(r)]
    low_all = [r for r in done_rows if r["overall_risk"] == "low" and not _is_assembly_error_row(r)]
    p0_leads = [r for r in high_all if str(r.get("pubpeer_status") or "").startswith("P0")]
    p1_leads = [r for r in high_all if str(r.get("pubpeer_status") or "").startswith("P1")]
    err_all = [r for r in rows if r["status"] == "error"]
    total_tokens = sum(int(r["total_tokens"] or 0) for r in done_rows)
    verify_pass = sum(1 for r in done_rows if r["verify_exit_code"] == 0)

    md_lines = [
        f"# Batch Linting Triage Report ({batch_dir.name})",
        "",
        f"- **Updated (UTC):** `{_utc_now_iso()}`",
        f"- **Model:** `{model}`",
        f"- **Progress:** `{len(done_rows)} / {len(rows)}` completed (`{len(err_all)}` errors, `{len(rows) - len(done_rows) - len(err_all)}` pending)",
        (
            f"- **Risk Breakdown:** **Integrity High (Upheld): {len(integrity_high_upheld)}** | "
            f"High Total: {len(high_all)} | Assembly Error: {len(assembly_err_all)} | "
            f"Medium: {len(med_all)} | Low: {len(low_all)}"
        ),
        (
            f"- **Evidence Tiers:** **Tier 1A: {len(tier_1a_all)}** | "
            f"**Tier 1B: {len(tier_1b_all)}** | Tier 2: {len(tier_2_all)}"
        ),
        (
            f"- **PubPeer Triage (High):** **P0 (No PubPeer): {len(p0_leads)}** | "
            f"**P1 (Existing PubPeer): {len(p1_leads)}**"
        ),
        f"- **Reproducibility (`verify.py` exit 0):** `{verify_pass} / {len(done_rows)}`",
        f"- **Total Tokens (completed):** `{total_tokens:,}`",
        "",
        "## Priority Triage Queue",
        "",
        "| Priority | DOI | Date | Risk | Tier | Signal Class | Impact | Skeptic | Verify | Tokens | Time(s) | PubPeer | Report |",
        "| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | ---: | ---: | :---: | :--- |",
    ]

    for idx, r in enumerate(rows, start=1):
        risk = r["overall_risk"] or r["status"]
        tier = r["evidence_tier"] or "—"
        sig_class = r["signal_class"] or "—"
        impact = r["conclusion_impact"] or "—"
        skeptic = r["skeptic_verdict"] or "—"
        verify = str(r["verify_exit_code"]) if r["verify_exit_code"] != "" else "—"
        report_link = ""
        if r["audit_dir"]:
            rep = Path(r["audit_dir"]) / "report.md"
            report_link = f"[report.md](file:///{rep.as_posix()})"
        pp_st = r["pubpeer_status"]
        if pp_st.startswith("P1"):
            pp_cell = f"[**{pp_st}**]({r['pubpeer_url']})"
        elif pp_st.startswith("P0"):
            pp_cell = f"`P0 · 0` ([Search]({r['pubpeer_search_url']}))"
        else:
            pp_cell = f"[Search PubPeer]({r['pubpeer_search_url']})"
        md_lines.append(
            f"| {idx} | `{r['doi']}` | {r['pub_date']} | **{risk}** | `{tier}` | `{sig_class}` | {impact} | {skeptic} | `{verify}` | "
            f"{int(r['total_tokens'] or 0):,} | {r['duration_s']} | "
            f"{pp_cell} | {report_link} |"
        )

    md_path = batch_dir / "triage.md"
    md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")

    return {
        "total": len(rows),
        "done": len(done_rows),
        "high_upheld": len(integrity_high_upheld),
        "integrity_high_upheld": len(integrity_high_upheld),
        "tier_1a": len(tier_1a_all),
        "tier_1b": len(tier_1b_all),
        "tier_2": len(tier_2_all),
        "high": len(high_all),
        "p0_no_pubpeer": len(p0_leads),
        "p1_on_pubpeer": len(p1_leads),
        "assembly_error": len(assembly_err_all),
        "medium": len(med_all),
        "low": len(low_all),
        "errors": len(err_all),
        "total_tokens": total_tokens,
        "csv_path": str(csv_path),
        "md_path": str(md_path),
    }


def _post_batch_pubpeer_sync(
    batch_dir: Path,
    selected: list[dict[str, Any]],
    *,
    model: str,
    db_path: Path | str | None = None,
) -> None:
    """Best-effort post-batch PubPeer sync for flagged papers + report/audit enrichment."""
    try:
        from paper_lint import pubpeer as pubpeer_mod

        pubpeer_mod.sync_pubpeer_status(
            batch_name=batch_dir.name,
            only_flagged=True,
            db_path=db_path,
        )
        for item in selected:
            doi = normalize_doi(item["doi"])
            runs = db.list_runs(doi=doi, model=model, limit=10, db_path=db_path)
            latest = next((r for r in runs if r.get("status") == "done"), None)
            if not latest or not latest.get("audit_dir"):
                continue
            if (
                str(latest.get("overall_risk") or "").lower() == "high"
                or str(latest.get("evidence_tier") or "").lower() in ("tier_1a", "tier_1b")
            ):
                pubpeer_mod.attach_pubpeer_status_to_audit(latest["audit_dir"], doi, db_path=db_path)
    except Exception as exc:
        print(f"  [pubpeer-sync] skipped/non-fatal: {exc}", flush=True)


class _BudgetTracker:
    """Thread-safe conservative USD budget circuit breaker across DB runs and in-flight workers."""

    def __init__(
        self,
        *,
        max_budget_usd: float | None,
        budget_since: str | None,
        model: str | None,
        input_price_per_m: float = DEFAULT_INPUT_PRICE_PER_M,
        output_price_per_m: float = DEFAULT_OUTPUT_PRICE_PER_M,
        in_flight_reserve_usd: float = DEFAULT_IN_FLIGHT_RESERVE_USD,
        db_path: Path | str | None = None,
    ) -> None:
        self.max_budget_usd = float(max_budget_usd) if max_budget_usd is not None else None
        self.budget_since = budget_since or _utc_now_iso()
        self.model = model
        self.input_price_per_m = float(input_price_per_m)
        self.output_price_per_m = float(output_price_per_m)
        self.in_flight_reserve_usd = float(in_flight_reserve_usd)
        self.db_path = db_path
        self._lock = threading.Lock()
        self.stop_event = threading.Event()
        self.in_flight = 0
        self.skipped_count = 0
        base_pt, base_ct = sum_tokens_since(self.budget_since, model=self.model, db_path=self.db_path)
        self._baseline_pt = base_pt
        self._baseline_ct = base_ct
        self._local_pt = 0
        self._local_ct = 0

    def current_actual_cost_usd(self) -> float:
        db_pt, db_ct = sum_tokens_since(self.budget_since, model=self.model, db_path=self.db_path)
        pt = max(db_pt, self._baseline_pt + self._local_pt)
        ct = max(db_ct, self._baseline_ct + self._local_ct)
        return estimate_tokens_cost_usd(
            pt,
            ct,
            input_price_per_m=self.input_price_per_m,
            output_price_per_m=self.output_price_per_m,
        )

    def try_acquire(self, doi: str) -> bool:
        """Atomically check budget cap & reserve an in-flight slot before starting a paper."""
        with self._lock:
            if self.max_budget_usd is not None:
                if self.stop_event.is_set():
                    self.skipped_count += 1
                    return False
                actual = self.current_actual_cost_usd()
                projected = actual + self.in_flight * self.in_flight_reserve_usd
                if actual >= self.max_budget_usd or projected >= self.max_budget_usd:
                    self.stop_event.set()
                    self.skipped_count += 1
                    print(
                        f"[BUDGET-CAP] Stopping new dispatches before {doi}: "
                        f"actual=${actual:.2f}, in_flight={self.in_flight}, "
                        f"projected=${projected:.2f} >= cap=${self.max_budget_usd:.2f} "
                        f"(since={self.budget_since})",
                        flush=True,
                    )
                    return False
            self.in_flight += 1
            return True

    def release(self, result: dict[str, Any] | None = None) -> float:
        """Release an in-flight slot, update fallback counters, and trip cap if exceeded."""
        with self._lock:
            self.in_flight = max(0, self.in_flight - 1)
            if isinstance(result, dict):
                pt = int(result.get("prompt_tokens") or 0)
                ct = int(result.get("completion_tokens") or 0)
                tt = int(result.get("total_tokens") or 0)
                if pt == 0 and ct == 0 and tt > 0:
                    pt = tt
                self._local_pt += pt
                self._local_ct += ct
            actual = self.current_actual_cost_usd()
            if self.max_budget_usd is not None and actual >= self.max_budget_usd and not self.stop_event.is_set():
                self.stop_event.set()
                print(
                    f"[BUDGET-CAP] Cap reached: actual=${actual:.2f} >= cap=${self.max_budget_usd:.2f} "
                    f"(since={self.budget_since})",
                    flush=True,
                )
            return actual


def run_batch_audits(
    batch_dir: Path,
    *,
    model: str = DEFAULT_MODEL,
    base_url: str = DEFAULT_BASE_URL,
    concurrency: int = 6,
    blind_mode: bool = True,
    max_turns: int = 25,
    resume: bool = True,
    max_retries: int = 2,
    sync_pubpeer: bool = False,
    max_budget_usd: float | None = None,
    budget_since: str | None = None,
    input_price_per_m: float = DEFAULT_INPUT_PRICE_PER_M,
    output_price_per_m: float = DEFAULT_OUTPUT_PRICE_PER_M,
    db_path: Path | str | None = None,
) -> dict[str, Any]:
    """Run concurrent blind numerical audits for all selected papers in batch_manifest.json."""
    db.init_db(db_path)
    manifest_path = batch_dir / "batch_manifest.json"
    if not manifest_path.exists():
        raise FileNotFoundError(f"Missing batch manifest: {manifest_path}")

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    selected: list[dict[str, Any]] = manifest.get("selected") or []
    total = len(selected)
    if total == 0:
        raise ValueError("No selected papers in batch_manifest.json")

    pending: list[dict[str, Any]] = []
    skipped_done = 0
    for item in selected:
        doi = normalize_doi(item["doi"])
        if resume:
            existing = db.list_runs(doi=doi, model=model, limit=20, db_path=db_path)
            if any(r.get("status") == "done" for r in existing):
                skipped_done += 1
                continue
        pending.append(item)

    budget = _BudgetTracker(
        max_budget_usd=max_budget_usd,
        budget_since=budget_since,
        model=model,
        input_price_per_m=input_price_per_m,
        output_price_per_m=output_price_per_m,
        db_path=db_path,
    )

    budget_tag = f", max_budget_usd=${max_budget_usd:.2f} (since={budget.budget_since})" if max_budget_usd is not None else ""
    print(
        f"=== Batch Audit Start: {batch_dir.name} | total={total}, already_done={skipped_done}, "
        f"to_run={len(pending)}, concurrency={concurrency}, model={model}{budget_tag} ===",
        flush=True,
    )

    # Export initial triage table (includes any already-done runs)
    export_batch_triage(batch_dir, selected, model=model, db_path=db_path)

    lock = threading.Lock()
    completed_count = skipped_done
    t0 = time.perf_counter()

    def _audit_one(item: dict[str, Any]) -> dict[str, Any]:
        doi = normalize_doi(item["doi"])
        if not budget.try_acquire(doi):
            return {"doi": doi, "status": "budget_skipped"}

        last_res: dict[str, Any] = {}
        try:
            for attempt in range(max_retries + 1):
                try:
                    res = run_audit(
                        doi,
                        model=model,
                        base_url=base_url,
                        blind_mode=blind_mode,
                        max_turns=max_turns,
                        db_path=db_path,
                    )
                    last_res = res
                    if res.get("status") == "done":
                        return res
                    err = str(res.get("error_message") or "")
                    if attempt < max_retries and not budget.stop_event.is_set() and _is_transient_error(err):
                        backoff = 15 * (2**attempt)
                        print(
                            f"  [retry {attempt + 1}/{max_retries}] {doi} hit transient error ({err[:80]}), "
                            f"sleeping {backoff}s...",
                            flush=True,
                        )
                        time.sleep(backoff)
                        continue
                    return res
                except Exception as exc:
                    err = f"{type(exc).__name__}: {exc}"
                    last_res = {"doi": doi, "status": "error", "error_message": err}
                    if attempt < max_retries and not budget.stop_event.is_set() and _is_transient_error(err):
                        backoff = 15 * (2**attempt)
                        print(
                            f"  [retry {attempt + 1}/{max_retries}] {doi} exception ({err[:80]}), "
                            f"sleeping {backoff}s...",
                            flush=True,
                        )
                        time.sleep(backoff)
                        continue
                    return last_res
            return last_res
        finally:
            budget.release(last_res)

    with ThreadPoolExecutor(max_workers=max(1, int(concurrency))) as pool:
        futures = {pool.submit(_audit_one, item): item for item in pending}
        for fut in as_completed(futures):
            item = futures[fut]
            doi = normalize_doi(item["doi"])
            try:
                res = fut.result()
            except Exception as exc:
                res = {"doi": doi, "status": "error", "error_message": str(exc)}

            if res.get("status") == "budget_skipped":
                continue

            with lock:
                completed_count += 1
                summary = export_batch_triage(batch_dir, selected, model=model, db_path=db_path)
                elapsed_min = (time.perf_counter() - t0) / 60.0
                est_usd = budget.current_actual_cost_usd()
                print(
                    f"[{completed_count:02d}/{total}] {doi} -> status={res.get('status')} "
                    f"risk={res.get('overall_risk')} skeptic={res.get('skeptic_verdict') or '-'} "
                    f"verify={res.get('verify_exit_code')} tokens={int(res.get('total_tokens') or 0):,} "
                    f"dur={round((res.get('duration_ms') or 0) / 1000.0, 1)}s | "
                    f"elapsed={elapsed_min:.1f}m | est=${est_usd:.2f} | high_upheld={summary['high_upheld']}",
                    flush=True,
                )

    if sync_pubpeer:
        _post_batch_pubpeer_sync(batch_dir, selected, model=model, db_path=db_path)

    final_summary = export_batch_triage(batch_dir, selected, model=model, db_path=db_path)
    final_summary["budget_stop_triggered"] = budget.stop_event.is_set()
    final_summary["budget_skipped"] = budget.skipped_count
    final_summary["estimated_cost_usd"] = round(budget.current_actual_cost_usd(), 4)
    final_summary["max_budget_usd"] = max_budget_usd
    final_summary["budget_since"] = budget.budget_since
    print(f"=== Batch Audit Finished: {json.dumps(final_summary, ensure_ascii=False)} ===", flush=True)
    return final_summary


def run_batch_streaming(
    candidates: list[dict[str, Any]],
    *,
    batch_dir: Path,
    target_count: int = 50,
    max_candidates: int | None = None,
    journal: str | None = None,
    delay_seconds: float = 1.0,
    model: str = DEFAULT_MODEL,
    base_url: str = DEFAULT_BASE_URL,
    concurrency: int = 6,
    blind_mode: bool = True,
    max_turns: int = 25,
    resume: bool = True,
    max_retries: int = 2,
    sync_pubpeer: bool = False,
    max_budget_usd: float | None = None,
    budget_since: str | None = None,
    input_price_per_m: float = DEFAULT_INPUT_PRICE_PER_M,
    output_price_per_m: float = DEFAULT_OUTPUT_PRICE_PER_M,
    db_path: Path | str | None = None,
) -> dict[str, Any]:
    """Producer-consumer pipeline: fetch multi-journal Source Data serially while auditing concurrently as each arrives."""
    db.init_db(db_path)
    batch_dir.mkdir(parents=True, exist_ok=True)

    budget = _BudgetTracker(
        max_budget_usd=max_budget_usd,
        budget_since=budget_since,
        model=model,
        input_price_per_m=input_price_per_m,
        output_price_per_m=output_price_per_m,
        db_path=db_path,
    )

    work_q: queue.Queue[dict[str, Any] | None] = queue.Queue()
    lock = threading.Lock()
    selected_snapshot: list[dict[str, Any]] = []
    completed_count = 0
    t0 = time.perf_counter()

    def _audit_one(item: dict[str, Any]) -> dict[str, Any]:
        doi = normalize_doi(item["doi"])
        if not budget.try_acquire(doi):
            return {"doi": doi, "status": "budget_skipped"}

        last_res: dict[str, Any] = {}
        try:
            for attempt in range(max_retries + 1):
                try:
                    res = run_audit(
                        doi,
                        model=model,
                        base_url=base_url,
                        blind_mode=blind_mode,
                        max_turns=max_turns,
                        db_path=db_path,
                    )
                    last_res = res
                    if res.get("status") == "done":
                        return res
                    err = str(res.get("error_message") or "")
                    if attempt < max_retries and not budget.stop_event.is_set() and _is_transient_error(err):
                        backoff = 15 * (2**attempt)
                        print(
                            f"  [retry {attempt + 1}/{max_retries}] {doi} hit transient error ({err[:80]}), "
                            f"sleeping {backoff}s...",
                            flush=True,
                        )
                        time.sleep(backoff)
                        continue
                    return res
                except Exception as exc:
                    err = f"{type(exc).__name__}: {exc}"
                    last_res = {"doi": doi, "status": "error", "error_message": err}
                    if attempt < max_retries and not budget.stop_event.is_set() and _is_transient_error(err):
                        backoff = 15 * (2**attempt)
                        print(
                            f"  [retry {attempt + 1}/{max_retries}] {doi} exception ({err[:80]}), "
                            f"sleeping {backoff}s...",
                            flush=True,
                        )
                        time.sleep(backoff)
                        continue
                    return last_res
            return last_res
        finally:
            budget.release(last_res)

    def _consumer(worker_idx: int) -> None:
        nonlocal completed_count
        while True:
            item = work_q.get()
            if item is None:
                work_q.task_done()
                return
            doi = normalize_doi(item["doi"])
            if budget.stop_event.is_set():
                with budget._lock:
                    budget.skipped_count += 1
                work_q.task_done()
                continue
            print(f"[audit-start w{worker_idx}] {doi}", flush=True)
            res = _audit_one(item)
            if res.get("status") == "budget_skipped":
                work_q.task_done()
                continue
            with lock:
                completed_count += 1
                snap = list(selected_snapshot)
                summary = export_batch_triage(batch_dir, snap, model=model, db_path=db_path)
                elapsed_min = (time.perf_counter() - t0) / 60.0
                est_usd = budget.current_actual_cost_usd()
                print(
                    f"[audit {completed_count:02d}/{target_count}] {doi} -> status={res.get('status')} "
                    f"risk={res.get('overall_risk')} skeptic={res.get('skeptic_verdict') or '-'} "
                    f"verify={res.get('verify_exit_code')} tokens={int(res.get('total_tokens') or 0):,} "
                    f"dur={round((res.get('duration_ms') or 0) / 1000.0, 1)}s | "
                    f"elapsed={elapsed_min:.1f}m | est=${est_usd:.2f} | fetched={len(snap)}/{target_count} | high_upheld={summary['high_upheld']}",
                    flush=True,
                )
            work_q.task_done()

    num_workers = max(1, int(concurrency))
    workers = [
        threading.Thread(target=_consumer, args=(i + 1,), name=f"audit-worker-{i + 1}", daemon=True)
        for i in range(num_workers)
    ]
    for w in workers:
        w.start()

    budget_tag = f", max_budget_usd=${max_budget_usd:.2f} (since={budget.budget_since})" if max_budget_usd is not None else ""
    print(
        f"=== Streaming Batch Start: {batch_dir.name} | target={target_count}, "
        f"concurrency={num_workers}, model={model}{budget_tag} ===",
        flush=True,
    )

    def _on_selected(entry: dict[str, Any], current_selected: list[dict[str, Any]]) -> None:
        nonlocal completed_count
        doi = normalize_doi(entry["doi"])
        with lock:
            selected_snapshot.clear()
            selected_snapshot.extend(current_selected)
        if resume:
            existing = db.list_runs(doi=doi, model=model, limit=20, db_path=db_path)
            if any(r.get("status") == "done" for r in existing):
                with lock:
                    completed_count += 1
                    export_batch_triage(batch_dir, list(selected_snapshot), model=model, db_path=db_path)
                print(f"[audit-skip] {doi} already done for model={model}", flush=True)
                return
        if budget.stop_event.is_set():
            return
        work_q.put(entry)

    try:
        fetch_manifest = fetch_batch_papers(
            candidates,
            batch_dir=batch_dir,
            target_count=target_count,
            max_candidates=max_candidates,
            journal=journal,
            delay_seconds=delay_seconds,
            db_path=db_path,
            on_selected=_on_selected,
            stop_event=budget.stop_event,
        )
        print(
            f"=== Fetch Complete: {fetch_manifest['selected_count']}/{target_count} selected "
            f"(skipped {fetch_manifest['skipped_count']}); waiting for remaining audits... ===",
            flush=True,
        )
    finally:
        for _ in range(num_workers):
            work_q.put(None)
        for w in workers:
            w.join()

    if sync_pubpeer:
        _post_batch_pubpeer_sync(batch_dir, list(selected_snapshot), model=model, db_path=db_path)

    final_summary = export_batch_triage(batch_dir, list(selected_snapshot), model=model, db_path=db_path)
    final_summary["budget_stop_triggered"] = budget.stop_event.is_set()
    final_summary["budget_skipped"] = budget.skipped_count
    final_summary["estimated_cost_usd"] = round(budget.current_actual_cost_usd(), 4)
    final_summary["max_budget_usd"] = max_budget_usd
    final_summary["budget_since"] = budget.budget_since
    print(f"=== Streaming Batch Finished: {json.dumps(final_summary, ensure_ascii=False)} ===", flush=True)
    return final_summary


def _acquire_file_lock(lock_path: Path, timeout_s: float = 30.0) -> int:
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + timeout_s
    while True:
        try:
            fd = os.open(str(lock_path), os.O_CREAT | os.O_EXCL | os.O_RDWR)
            os.write(fd, f"{os.getpid()} {_utc_now_iso()}\n".encode("utf-8"))
            return fd
        except FileExistsError:
            # Break stale locks older than 120s
            try:
                if lock_path.exists() and (time.time() - lock_path.stat().st_mtime) > 120:
                    lock_path.unlink(missing_ok=True)
                    continue
            except OSError:
                pass
            if time.monotonic() >= deadline:
                raise TimeoutError(f"Could not acquire lock {lock_path} within {timeout_s}s")
            time.sleep(0.15)


def _release_file_lock(fd: int, lock_path: Path) -> None:
    try:
        os.close(fd)
    finally:
        lock_path.unlink(missing_ok=True)


def swarm_claim_next_paper(
    batch_dir: Path,
    *,
    worker_name: str,
    model: str = DEFAULT_MODEL,
    db_path: Path | str | None = None,
) -> dict[str, Any]:
    """Atomically claim the next unclaimed paper and prepare a strictly blind workspace."""
    db.init_db(db_path)
    manifest_path = batch_dir / "batch_manifest.json"
    if not manifest_path.exists():
        return {"claimed": False, "reason": "no_manifest_yet", "selected_count": 0}

    lock_path = batch_dir / ".swarm_claim.lock"
    fd = _acquire_file_lock(lock_path)
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        selected: list[dict[str, Any]] = manifest.get("selected") or []
        target_count = int(manifest.get("target_count") or len(selected))

        done_count = 0
        active_count = 0
        chosen_item: dict[str, Any] | None = None
        chosen_slot = 0

        for idx, item in enumerate(selected, start=1):
            doi = normalize_doi(item["doi"])
            runs = db.list_runs(doi=doi, model=model, limit=20, db_path=db_path)
            statuses = {str(r.get("status") or "").lower() for r in runs}
            if "done" in statuses:
                done_count += 1
                continue
            if "auditing" in statuses or "skeptic" in statuses or "queued" in statuses:
                active_count += 1
                continue
            if chosen_item is None:
                chosen_item = item
                chosen_slot = idx

        if chosen_item is None:
            return {
                "claimed": False,
                "reason": "all_claimed_or_done",
                "target_count": target_count,
                "selected_count": len(selected),
                "done_count": done_count,
                "active_count": active_count,
            }

        doi = normalize_doi(chosen_item["doi"])
        paper_dir = Path(chosen_item["paper_dir"]).resolve()
        run_id = uuid.uuid4().hex[:12]
        audit_dir = (db.PROJECT_ROOT / "data" / "runs" / run_id).resolve()
        audit_dir.mkdir(parents=True, exist_ok=True)

        temp_blind = prepare_blind_workspace(paper_dir, audit_dir)
        blind_dir = (db.PROJECT_ROOT / "data" / "blind" / run_id).resolve()
        if blind_dir.exists():
            shutil.rmtree(blind_dir, ignore_errors=True)
        blind_dir.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(temp_blind, blind_dir)
        shutil.rmtree(temp_blind, ignore_errors=True)

        src_dir = blind_dir / "source_data"
        rel_files = sorted(
            f"source_data/{p.name}" for p in src_dir.iterdir() if p.is_file()
        )

        db.create_run(
            id=run_id,
            doi=doi,
            model=model,
            base_url=f"swarm:{worker_name}",
            blind_mode=True,
            status="auditing",
            current_stage="Stage 1",
            audit_dir=str(audit_dir),
            db_path=db_path,
        )
        db.append_event(
            run_id,
            "run_start",
            stage="Stage 1",
            payload={"worker": worker_name, "batch": batch_dir.name, "slot": chosen_slot, "blind_mode": True},
            db_path=db_path,
        )

        return {
            "claimed": True,
            "slot": chosen_slot,
            "target_count": target_count,
            "selected_count": len(selected),
            "run_id": run_id,
            "worker": worker_name,
            "blind_dir": str(blind_dir),
            "audit_dir": str(audit_dir),
            "file_count": len(rel_files),
            "files": rel_files,
        }
    finally:
        _release_file_lock(fd, lock_path)


def swarm_commit_audit(
    batch_dir: Path,
    *,
    run_id: str,
    model: str = DEFAULT_MODEL,
    db_path: Path | str | None = None,
) -> dict[str, Any]:
    """Run the 0-token Deterministic Gate on a Swarm worker's audit artifacts and commit to SQLite."""
    db.init_db(db_path)
    run = db.get_run(run_id, db_path=db_path)
    if run is None:
        raise ValueError(f"Run not found: {run_id}")

    audit_dir = Path(run["audit_dir"]).resolve()
    blind_dir = (db.PROJECT_ROOT / "data" / "blind" / run_id).resolve()
    if not blind_dir.exists():
        raise FileNotFoundError(f"Blind workspace missing for run {run_id}: {blind_dir}")

    gate = run_deterministic_gate(audit_dir, blind_dir)
    if not gate["passed"]:
        db.append_event(
            run_id,
            "gate_failed",
            stage="Verification Gate",
            payload={
                "verify_exit_code": gate["verify_exit_code"],
                "errors": gate["errors"],
                "stderr": gate["verify_stderr"][:1000],
            },
            db_path=db_path,
        )
        return {
            "passed": False,
            "run_id": run_id,
            "verify_exit_code": gate["verify_exit_code"],
            "errors": gate["errors"],
            "verify_stderr": gate["verify_stderr"][:2000],
            "verify_stdout": gate["verify_stdout"][:1000],
        }

    audit_data = gate["audit_data"] or {}
    overall_risk = str(audit_data.get("overall_risk") or "low").lower()
    signal_class = audit_data.get("signal_class")
    evidence_tier = audit_data.get("evidence_tier")
    conclusion_impact = audit_data.get("conclusion_impact")
    started_at = run.get("started_at")
    duration_ms = int(gate.get("duration_ms") or 0)
    if started_at:
        try:
            t0 = datetime.fromisoformat(str(started_at).replace("Z", "+00:00"))
            duration_ms = max(duration_ms, int((datetime.now(timezone.utc) - t0).total_seconds() * 1000))
        except Exception:
            pass

    needs_skeptic = overall_risk == "high"
    db.update_run(
        run_id,
        status="skeptic" if needs_skeptic else "done",
        current_stage="Skeptic Review" if needs_skeptic else "Done",
        overall_risk=overall_risk,
        signal_class=signal_class,
        evidence_tier=evidence_tier,
        conclusion_impact=conclusion_impact,
        verify_exit_code=0,
        verify_stdout=gate["verify_stdout"],
        duration_ms=duration_ms,
        finished_at=None if needs_skeptic else _utc_now_iso(),
        db_path=db_path,
    )
    db.append_event(
        run_id,
        "gate_passed",
        stage="Verification Gate",
        payload={
            "overall_risk": overall_risk,
            "signal_class": signal_class,
            "evidence_tier": evidence_tier,
            "conclusion_impact": conclusion_impact,
            "needs_skeptic": needs_skeptic,
        },
        db_path=db_path,
    )

    # Keep blind_dir if Skeptic needs to inspect it; clean up otherwise
    if not needs_skeptic:
        shutil.rmtree(blind_dir, ignore_errors=True)

    manifest_path = batch_dir / "batch_manifest.json"
    if manifest_path.exists():
        selected = json.loads(manifest_path.read_text(encoding="utf-8")).get("selected") or []
        export_batch_triage(batch_dir, selected, model=run.get("model") or model, db_path=db_path)

    return {
        "passed": True,
        "run_id": run_id,
        "overall_risk": overall_risk,
        "signal_class": signal_class,
        "evidence_tier": evidence_tier,
        "conclusion_impact": conclusion_impact,
        "needs_skeptic": needs_skeptic,
        "blind_dir": str(blind_dir) if needs_skeptic else None,
        "audit_dir": str(audit_dir),
        "verify_exit_code": 0,
    }


def swarm_commit_skeptic(
    batch_dir: Path,
    *,
    run_id: str,
    model: str = DEFAULT_MODEL,
    db_path: Path | str | None = None,
) -> dict[str, Any]:
    """Validate skeptic.json written by the Skeptic worker, finalize run, and refresh triage."""
    db.init_db(db_path)
    run = db.get_run(run_id, db_path=db_path)
    if run is None:
        raise ValueError(f"Run not found: {run_id}")

    audit_dir = Path(run["audit_dir"]).resolve()
    skeptic_path = audit_dir / "skeptic.json"
    if not skeptic_path.exists():
        raise FileNotFoundError(f"Missing skeptic.json at {skeptic_path}")

    sdata = json.loads(skeptic_path.read_text(encoding="utf-8"))
    verdict = str(sdata.get("verdict") or "").strip().lower()
    if verdict not in ("upheld", "reclassified_assembly_error", "downgraded"):
        raise ValueError(
            f"skeptic.json verdict must be 'upheld', 'reclassified_assembly_error', or 'downgraded', got {verdict!r}"
        )

    overall_risk = str(run.get("overall_risk") or "high").lower()
    signal_class = sdata.get("signal_class") or run.get("signal_class")
    evidence_tier = sdata.get("evidence_tier") or run.get("evidence_tier")
    conclusion_impact = sdata.get("conclusion_impact") or run.get("conclusion_impact")

    audit_json_path = audit_dir / "audit.json"
    if verdict == "reclassified_assembly_error":
        overall_risk = "medium"
        signal_class = "systematic_assembly_error"
        evidence_tier = "tier_2"
        if audit_json_path.exists():
            adata = json.loads(audit_json_path.read_text(encoding="utf-8"))
            adata["overall_risk"] = overall_risk
            adata["signal_class"] = signal_class
            adata["evidence_tier"] = evidence_tier
            if conclusion_impact:
                adata["conclusion_impact"] = conclusion_impact
            adata["skeptic_review"] = sdata
            audit_json_path.write_text(json.dumps(adata, indent=2, ensure_ascii=False), encoding="utf-8")
    elif verdict == "downgraded" and overall_risk == "high":
        revised_risk = str(sdata.get("revised_overall_risk") or "medium").strip().lower()
        overall_risk = revised_risk if revised_risk in ("low", "medium") else "medium"
        if overall_risk == "low":
            evidence_tier = "none"
        if audit_json_path.exists():
            adata = json.loads(audit_json_path.read_text(encoding="utf-8"))
            adata["overall_risk"] = overall_risk
            if signal_class:
                adata["signal_class"] = signal_class
            if evidence_tier:
                adata["evidence_tier"] = evidence_tier
            if conclusion_impact:
                adata["conclusion_impact"] = conclusion_impact
            adata["skeptic_review"] = sdata
            audit_json_path.write_text(json.dumps(adata, indent=2, ensure_ascii=False), encoding="utf-8")
    elif verdict == "upheld" and audit_json_path.exists() and (sdata.get("evidence_tier") or sdata.get("signal_class")):
        adata = json.loads(audit_json_path.read_text(encoding="utf-8"))
        if signal_class:
            adata["signal_class"] = signal_class
        if evidence_tier:
            adata["evidence_tier"] = evidence_tier
        if conclusion_impact:
            adata["conclusion_impact"] = conclusion_impact
        adata["skeptic_review"] = sdata
        audit_json_path.write_text(json.dumps(adata, indent=2, ensure_ascii=False), encoding="utf-8")

    started_at = run.get("started_at")
    duration_ms = int(run.get("duration_ms") or 0)
    if started_at:
        try:
            t0 = datetime.fromisoformat(str(started_at).replace("Z", "+00:00"))
            duration_ms = max(duration_ms, int((datetime.now(timezone.utc) - t0).total_seconds() * 1000))
        except Exception:
            pass

    db.update_run(
        run_id,
        status="done",
        current_stage="Done",
        overall_risk=overall_risk,
        signal_class=signal_class,
        evidence_tier=evidence_tier,
        conclusion_impact=conclusion_impact,
        skeptic_ran=True,
        skeptic_verdict=verdict,
        duration_ms=duration_ms,
        finished_at=_utc_now_iso(),
        db_path=db_path,
    )
    db.append_event(
        run_id,
        "skeptic_complete",
        stage="Skeptic Review",
        payload={
            "verdict": verdict,
            "overall_risk": overall_risk,
            "signal_class": signal_class,
            "evidence_tier": evidence_tier,
            "conclusion_impact": conclusion_impact,
        },
        db_path=db_path,
    )

    blind_dir = (db.PROJECT_ROOT / "data" / "blind" / run_id).resolve()
    shutil.rmtree(blind_dir, ignore_errors=True)

    manifest_path = batch_dir / "batch_manifest.json"
    if manifest_path.exists():
        selected = json.loads(manifest_path.read_text(encoding="utf-8")).get("selected") or []
        export_batch_triage(batch_dir, selected, model=run.get("model") or model, db_path=db_path)

    return {
        "committed": True,
        "run_id": run_id,
        "verdict": verdict,
        "overall_risk": overall_risk,
        "signal_class": signal_class,
        "evidence_tier": evidence_tier,
        "conclusion_impact": conclusion_impact,
    }

