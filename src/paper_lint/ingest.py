"""Reusable scientific paper metadata and multi-route key-free Source Data ingestion."""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import time
import zipfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any
from urllib.parse import quote, urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

DEFAULT_CONTACT_EMAIL = os.getenv("PAPER_LINT_CONTACT_EMAIL", "paper-lint-user@example.org")
DEFAULT_USER_AGENT = (
    f"paper-lint/0.1.0 "
    f"(Automated spreadsheet verification; mailto:{DEFAULT_CONTACT_EMAIL})"
)

BLOCK_MARKERS = (
    "cf-turnstile",
    "g-recaptcha",
    "h-captcha",
    "captcha",
    "verify you are human",
    "just a moment...",
    "access denied",
    "bot detection",
)

TABULAR_EXTENSIONS = (".xlsx", ".xls", ".csv", ".tsv")
SUPPLEMENTARY_EXTENSIONS = (".xlsx", ".xls", ".csv", ".tsv", ".pdf", ".zip", ".txt", ".docx")

MAX_ARCHIVE_BYTES = 80 * 1024 * 1024  # 80 MB hard cap for archives and individual files
MAX_UNCOMPRESSED_ZIP_BYTES = 200 * 1024 * 1024  # 200 MB uncompressed total cap per ZIP extraction
MAX_ZIP_EXTRACTED_FILES = 50  # max tabular files extracted per ZIP archive
MAX_ZIP_DEPTH = 2
_RETRY_BACKOFF_SECONDS: tuple[float, ...] = (1.5, 3.5)

_TRAILING_PUNCT = ".,;:)]}>\"'"
_TITLE_STOPWORDS = frozenset(
    {
        "about", "above", "across", "after", "against", "along", "among", "around",
        "based", "before", "behind", "below", "beneath", "beside", "between", "beyond",
        "during", "from", "into", "near", "onto", "over", "past", "since", "that",
        "their", "there", "these", "this", "those", "through", "throughout", "toward",
        "towards", "under", "underneath", "until", "upon", "using", "with", "within",
        "without", "study", "analysis", "reveals", "revealed", "novel", "human",
        "mouse", "mice", "cells", "cell", "data", "code", "model", "models",
    }
)


class CaptchaOrBlockError(RuntimeError):
    """Raised when a remote endpoint returns a CAPTCHA, anti-bot gate, or access block."""


class FileTooLargeError(RuntimeError):
    """Raised when a remote file or archive exceeds the configured size cap."""


class UnsafeArchivePathError(ValueError):
    """Raised when a ZIP archive member contains an unsafe path (e.g., zip-slip)."""


def normalize_doi(doi: str) -> str:
    """Normalize a DOI string by stripping resolver prefixes and whitespace."""
    cleaned = doi.strip()
    cleaned = re.sub(r"^https?://(dx\.)?doi\.org/", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"^doi:\s*", "", cleaned, flags=re.IGNORECASE)
    return cleaned.strip()


def doi_to_slug(doi: str) -> str:
    """Convert a DOI into a filesystem-safe directory slug."""
    norm = normalize_doi(doi)
    return re.sub(r"[^A-Za-z0-9._-]+", "_", norm)


def pubpeer_search_url(doi: str) -> str:
    """Build a direct PubPeer search URL for manual verification."""
    norm = normalize_doi(doi)
    return f"https://pubpeer.com/search?q={quote(norm, safe='')}"


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _build_client(timeout: float = 30.0) -> httpx.Client:
    return httpx.Client(
        headers={
            "User-Agent": DEFAULT_USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,application/json;q=0.8,*/*;q=0.5",
            "Accept-Language": "en-US,en;q=0.9",
        },
        follow_redirects=True,
        timeout=timeout,
    )


def _check_for_block(response: httpx.Response, context: str) -> None:
    """Detect CAPTCHA/anti-bot challenges without attempting to bypass them."""
    content_type = response.headers.get("content-type", "").lower()
    if response.status_code in (401, 403, 429):
        snippet = response.text[:500].lower() if "text" in content_type or "html" in content_type else ""
        raise CaptchaOrBlockError(
            f"Blocked accessing {context} (HTTP {response.status_code}). "
            f"Snippet: {snippet[:200]!r}"
        )
    if "html" in content_type:
        head = response.text[:8000].lower()
        # Only flag if the page looks like an actual challenge gate rather than a normal article page.
        is_article_like = "nature.com" in str(response.url) and (
            "<article" in head or "c-article-title" in head or "prism.doi" in head
        )
        if not is_article_like:
            for marker in BLOCK_MARKERS:
                if marker in head:
                    raise CaptchaOrBlockError(
                        f"CAPTCHA or anti-bot challenge detected at {context} (marker={marker!r})."
                    )


def _check_for_block_stream(response: httpx.Response, context: str) -> None:
    """Block/CAPTCHA check safe for streaming responses (reads at most 8KB for HTML/error bodies)."""
    content_type = response.headers.get("content-type", "").lower()
    if response.status_code in (401, 403, 429):
        raw_head = b""
        if "text" in content_type or "html" in content_type or "json" in content_type:
            for chunk in response.iter_bytes(chunk_size=4096):
                raw_head += chunk
                if len(raw_head) >= 500:
                    break
        snippet = raw_head[:500].decode("utf-8", errors="ignore").lower()
        raise CaptchaOrBlockError(
            f"Blocked accessing {context} (HTTP {response.status_code}). "
            f"Snippet: {snippet[:200]!r}"
        )
    if "html" in content_type:
        raw_head = b""
        for chunk in response.iter_bytes(chunk_size=4096):
            raw_head += chunk
            if len(raw_head) >= 8000:
                break
        head = raw_head[:8000].decode("utf-8", errors="ignore").lower()
        for marker in BLOCK_MARKERS:
            if marker in head:
                raise CaptchaOrBlockError(
                    f"CAPTCHA or anti-bot challenge detected at {context} (marker={marker!r})."
                )


def _stream_download_bytes(
    client: httpx.Client,
    url: str,
    *,
    max_bytes: int = MAX_ARCHIVE_BYTES,
    timeout: float = 60.0,
    headers: dict[str, str] | None = None,
) -> tuple[bytes, str]:
    """Stream-download a URL into memory with strict max_bytes guard and block detection.

    Returns (payload_bytes, content_type).
    """
    req_headers = {"Accept": "*/*"}
    if headers:
        req_headers.update(headers)

    with client.stream("GET", url, headers=req_headers, timeout=timeout) as resp:
        _check_for_block_stream(resp, url)
        resp.raise_for_status()

        cl_header = resp.headers.get("content-length")
        if cl_header is not None:
            try:
                declared_size = int(cl_header)
                if declared_size > max_bytes:
                    raise FileTooLargeError(
                        f"Remote file {url} declares {declared_size} bytes (> limit {max_bytes})"
                    )
            except ValueError:
                pass

        buf = bytearray()
        for chunk in resp.iter_bytes(chunk_size=65536):
            if not chunk:
                continue
            buf.extend(chunk)
            if len(buf) > max_bytes:
                raise FileTooLargeError(
                    f"Remote file {url} exceeded {max_bytes} byte limit during download"
                )

        content_type = resp.headers.get("content-type", "").lower()
        return bytes(buf), content_type


def _stream_download_to_file(
    client: httpx.Client,
    url: str,
    dest: Path,
    *,
    max_bytes: int = MAX_ARCHIVE_BYTES,
    timeout: float = 60.0,
    headers: dict[str, str] | None = None,
) -> tuple[int, str]:
    """Stream-download a URL directly to `dest` via a temp file with strict max_bytes guard.

    Returns (bytes_written, content_type).
    """
    req_headers = {"Accept": "*/*"}
    if headers:
        req_headers.update(headers)

    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = dest.with_name(f".{dest.name}.part")

    try:
        with client.stream("GET", url, headers=req_headers, timeout=timeout) as resp:
            _check_for_block_stream(resp, url)
            resp.raise_for_status()

            cl_header = resp.headers.get("content-length")
            if cl_header is not None:
                try:
                    declared_size = int(cl_header)
                    if declared_size > max_bytes:
                        raise FileTooLargeError(
                            f"Remote file {url} declares {declared_size} bytes (> limit {max_bytes})"
                        )
                except ValueError:
                    pass

            total = 0
            with tmp_path.open("wb") as fh:
                for chunk in resp.iter_bytes(chunk_size=65536):
                    if not chunk:
                        continue
                    total += len(chunk)
                    if total > max_bytes:
                        raise FileTooLargeError(
                            f"Remote file {url} exceeded {max_bytes} byte limit during download"
                        )
                    fh.write(chunk)

            content_type = resp.headers.get("content-type", "").lower()
        tmp_path.replace(dest)
        return total, content_type
    except Exception:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass
        raise


def _get_with_retry(
    client: httpx.Client,
    url: str,
    *,
    headers: dict[str, str] | None = None,
    params: dict[str, Any] | None = None,
    timeout: float = 15.0,
    retry_statuses: tuple[int, ...] = (429, 503),
    backoff: tuple[float, ...] | None = None,
) -> httpx.Response:
    """Perform an HTTP GET with polite bounded exponential backoff on 429/503 responses."""
    waits = _RETRY_BACKOFF_SECONDS if backoff is None else backoff
    resp = client.get(url, headers=headers, params=params, timeout=timeout)
    for wait_s in waits:
        if resp.status_code not in retry_statuses:
            return resp
        if wait_s > 0:
            time.sleep(wait_s)
        resp = client.get(url, headers=headers, params=params, timeout=timeout)
    return resp


def _extract_crossref_date(msg: dict[str, Any]) -> str | None:
    for key in ("published-online", "published-print", "published", "issued", "created"):
        parts = msg.get(key, {}).get("date-parts")
        if parts and isinstance(parts, list) and parts[0]:
            nums = [int(x) for x in parts[0]]
            if len(nums) == 1:
                return f"{nums[0]:04d}"
            if len(nums) == 2:
                return f"{nums[0]:04d}-{nums[1]:02d}"
            return f"{nums[0]:04d}-{nums[1]:02d}-{nums[2]:02d}"
    return None


def fetch_metadata(doi: str, client: httpx.Client | None = None) -> dict[str, Any]:
    """Query Crossref and Europe PMC for structured bibliographic metadata."""
    norm_doi = normalize_doi(doi)
    own_client = client is None
    http = client or _build_client()

    crossref_url = f"https://api.crossref.org/works/{quote(norm_doi, safe='')}"
    epmc_url = (
        "https://www.ebi.ac.uk/europepmc/webservices/rest/search"
        f"?query=DOI:%22{quote(norm_doi, safe='')}%22&format=json&resultType=core"
    )

    crossref_data: dict[str, Any] = {}
    epmc_data: dict[str, Any] = {}
    errors: list[str] = []

    try:
        try:
            cr_resp = _get_with_retry(
                http,
                crossref_url,
                headers={"Accept": "application/json"},
                timeout=15.0,
            )
            _check_for_block(cr_resp, crossref_url)
            cr_resp.raise_for_status()
            crossref_data = cr_resp.json().get("message", {})
        except CaptchaOrBlockError:
            raise
        except Exception as exc:
            errors.append(f"crossref: {exc}")

        try:
            epmc_resp = _get_with_retry(
                http,
                epmc_url,
                headers={"Accept": "application/json"},
                timeout=15.0,
            )
            _check_for_block(epmc_resp, epmc_url)
            epmc_resp.raise_for_status()
            epmc_payload = epmc_resp.json()
            results = epmc_payload.get("resultList", {}).get("result", [])
            if results:
                epmc_data = results[0]
        except CaptchaOrBlockError:
            raise
        except Exception as exc:
            errors.append(f"europe_pmc: {exc}")

        if not epmc_data.get("pmcid"):
            idconv_url = (
                "https://pmc.ncbi.nlm.nih.gov/tools/idconv/api/v1/articles/"
                f"?ids={quote(norm_doi, safe='')}&format=json"
                f"&tool=paper-lint&email={quote(DEFAULT_CONTACT_EMAIL, safe='')}"
            )
            try:
                id_resp = _get_with_retry(
                    http,
                    idconv_url,
                    headers={"Accept": "application/json"},
                    timeout=10.0,
                )
                if id_resp.status_code == 200:
                    recs = id_resp.json().get("records") or []
                    if recs and isinstance(recs[0], dict):
                        if recs[0].get("pmcid"):
                            epmc_data.setdefault("pmcid", str(recs[0]["pmcid"]))
                        if recs[0].get("pmid") is not None:
                            epmc_data.setdefault("pmid", str(recs[0]["pmid"]))
            except Exception as exc:
                errors.append(f"ncbi_idconv: {exc}")
    finally:
        if own_client:
            http.close()

    title_list = crossref_data.get("title") or []
    title = title_list[0] if title_list else epmc_data.get("title") or ""
    journal_list = crossref_data.get("container-title") or []
    journal = (
        journal_list[0]
        if journal_list
        else epmc_data.get("journalInfo", {}).get("journal", {}).get("title")
        or epmc_data.get("journalTitle")
        or ""
    )

    epmc_affs_by_name: dict[tuple[str, str], list[str]] = {}
    epmc_authors_raw = epmc_data.get("authorList", {}).get("author", []) or []
    for ea in epmc_authors_raw:
        aff_list: list[str] = []
        details = ea.get("authorAffiliationDetailsList", {}).get("authorAffiliation", []) or []
        for item in details:
            if isinstance(item, dict) and item.get("affiliation"):
                aff_list.append(str(item["affiliation"]).strip())
        if not aff_list and ea.get("affiliation"):
            aff_list.append(str(ea["affiliation"]).strip())
        key = (
            str(ea.get("lastName", "")).strip().lower(),
            str(ea.get("firstName", "")).strip().lower(),
        )
        epmc_affs_by_name[key] = aff_list

    authors: list[dict[str, Any]] = []
    for idx, author in enumerate(crossref_data.get("author", [])):
        affs = [
            aff.get("name", "")
            for aff in author.get("affiliation", [])
            if isinstance(aff, dict) and aff.get("name")
        ]
        if not affs:
            key = (
                str(author.get("family", "")).strip().lower(),
                str(author.get("given", "")).strip().lower(),
            )
            affs = epmc_affs_by_name.get(key, [])
            if not affs and idx < len(epmc_authors_raw):
                ea = epmc_authors_raw[idx]
                if str(ea.get("lastName", "")).strip().lower() == key[0]:
                    details = ea.get("authorAffiliationDetailsList", {}).get("authorAffiliation", []) or []
                    affs = [
                        str(item["affiliation"]).strip()
                        for item in details
                        if isinstance(item, dict) and item.get("affiliation")
                    ]
        authors.append(
            {
                "given": author.get("given", ""),
                "family": author.get("family", ""),
                "orcid": author.get("ORCID"),
                "sequence": author.get("sequence"),
                "affiliations": affs,
            }
        )
    if not authors and epmc_authors_raw:
        for author in epmc_authors_raw:
            details = author.get("authorAffiliationDetailsList", {}).get("authorAffiliation", []) or []
            affs = [
                str(item["affiliation"]).strip()
                for item in details
                if isinstance(item, dict) and item.get("affiliation")
            ]
            if not affs and author.get("affiliation"):
                affs = [str(author["affiliation"]).strip()]
            authors.append(
                {
                    "given": author.get("firstName", ""),
                    "family": author.get("lastName", ""),
                    "orcid": None,
                    "sequence": None,
                    "affiliations": affs,
                }
            )

    updates: list[dict[str, Any]] = []
    for upd in crossref_data.get("update-to", []) or []:
        updates.append(upd)
    if crossref_data.get("relation"):
        for rel_type, rel_items in crossref_data["relation"].items():
            if any(k in rel_type.lower() for k in ("retract", "correct", "concern", "update")):
                updates.append({"relation": rel_type, "items": rel_items})

    published_date = (
        _extract_crossref_date(crossref_data)
        or epmc_data.get("firstPublicationDate")
        or epmc_data.get("pubYear")
    )

    is_oa_raw = epmc_data.get("isOpenAccess")
    is_open_access = None if is_oa_raw is None else str(is_oa_raw).upper() == "Y"

    return {
        "doi": norm_doi,
        "doi_slug": doi_to_slug(norm_doi),
        "title": title,
        "journal": journal,
        "publisher": crossref_data.get("publisher"),
        "published_date": published_date,
        "volume": crossref_data.get("volume") or epmc_data.get("journalInfo", {}).get("volume"),
        "issue": crossref_data.get("issue") or epmc_data.get("journalInfo", {}).get("issue"),
        "page": crossref_data.get("page") or epmc_data.get("pageInfo"),
        "url": crossref_data.get("URL") or f"https://doi.org/{norm_doi}",
        "authors": authors,
        "pmcid": epmc_data.get("pmcid"),
        "pmid": epmc_data.get("pmid"),
        "is_open_access": is_open_access,
        "crossref_update_status": updates,
        "pubpeer_search_url": pubpeer_search_url(norm_doi),
        "pubpeer_url": None,
        "fetched_at": _utc_now_iso(),
        "fetch_errors": errors,
        "sources": {
            "crossref_url": crossref_url,
            "europe_pmc_url": epmc_url,
            "crossref_found": bool(crossref_data),
            "europe_pmc_found": bool(epmc_data),
        },
        "raw": {
            "crossref": crossref_data,
            "europe_pmc": epmc_data,
        },
    }


def _extract_figure_ref(label: str) -> str | None:
    match = re.search(
        r"((?:Extended\s+Data\s+)?(?:Supplementary\s+)?Fig(?:ure)?\.?\s*\d+[A-Za-z]?|"
        r"(?:Extended\s+Data\s+|Supplementary\s+)?Table\s*(?:S?\d+[A-Za-z]?))",
        label,
        flags=re.IGNORECASE,
    )
    if match:
        return re.sub(r"\s+", " ", match.group(1)).strip()
    return None


def _clean_whitespace(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def _sanitize_filename(
    raw_name: str,
    fallback_stem: str,
    ext: str,
    used_filenames: set[str],
) -> str:
    """Produce a safe, flat, unique filename inside source_data/."""
    normalized = raw_name.replace("\\", "/")
    base = PurePosixPath(normalized).name
    # Remove unsafe filesystem characters
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", base).strip(" .")
    if not cleaned:
        cleaned = f"{fallback_stem}{ext}"

    stem = Path(cleaned).stem.strip(" .") or fallback_stem
    actual_ext = Path(cleaned).suffix.lower() or ext.lower()
    if len(stem) > 120:
        stem = stem[:120].rstrip(" ._")

    candidate = f"{stem}{actual_ext}"
    counter = 2
    while candidate.lower() in used_filenames:
        candidate = f"{stem}_{counter}{actual_ext}"
        counter += 1
    used_filenames.add(candidate.lower())
    return candidate


def _validate_zip_member_path(member_name: str) -> PurePosixPath:
    """Validate a ZIP member path against zip-slip traversal attacks."""
    if not member_name:
        raise UnsafeArchivePathError("Empty archive member path")
    normalized = member_name.replace("\\", "/")
    if normalized.startswith("/") or re.match(r"^[A-Za-z]:", normalized):
        raise UnsafeArchivePathError(f"Absolute archive member path rejected: {member_name!r}")
    posix = PurePosixPath(normalized)
    if ".." in posix.parts:
        raise UnsafeArchivePathError(f"Path traversal archive member rejected: {member_name!r}")
    return posix


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _inspect_xlsx_summary(path: Path) -> dict[str, Any]:
    """Return lightweight sheet names and dimensions for a downloaded .xlsx file."""
    import openpyxl

    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        sheets = []
        for name in wb.sheetnames:
            ws = wb[name]
            sheets.append(
                {
                    "name": name,
                    "max_row": ws.max_row,
                    "max_column": ws.max_column,
                }
            )
        return {"sheet_count": len(sheets), "sheets": sheets}
    finally:
        wb.close()


def _build_file_record(
    dest: Path,
    *,
    label: str,
    url: str,
    category: str,
    source_route: str,
    figure_ref: str | None = None,
    section_title: str | None = None,
    moesm_id: str | None = None,
    archive_member: str | None = None,
) -> dict[str, Any]:
    """Build a uniform manifest file record for a downloaded/extracted file."""
    ext = dest.suffix.lower()
    size_bytes = dest.stat().st_size
    sha256 = _sha256_file(dest)

    record: dict[str, Any] = {
        "label": label,
        "figure_ref": figure_ref if figure_ref is not None else _extract_figure_ref(label),
        "category": category,
        "section_title": section_title,
        "moesm_id": moesm_id,
        "source_route": source_route,
        "filename": dest.name,
        "local_path": f"source_data/{dest.name}",
        "extension": ext,
        "url": url,
        "size_bytes": size_bytes,
        "sha256": sha256,
        "downloaded": True,
    }
    if archive_member:
        record["archive_member"] = archive_member

    if ext == ".xlsx":
        try:
            record["workbook"] = _inspect_xlsx_summary(dest)
        except Exception as exc:
            record["workbook_error"] = str(exc)

    return record


def extract_tabular_from_zip(
    zip_source: bytes | Path,
    source_data_dir: Path,
    *,
    download_extensions: tuple[str, ...] = TABULAR_EXTENSIONS,
    max_bytes: int = MAX_ARCHIVE_BYTES,
    max_extracted_files: int = MAX_ZIP_EXTRACTED_FILES,
    max_uncompressed_bytes: int | None = None,
    source_route: str = "zip",
    source_url: str = "",
    used_filenames: set[str] | None = None,
    seen_sha256: set[str] | None = None,
    _depth: int = 0,
    _budget: list[int] | None = None,
    _file_budget: list[int] | None = None,
) -> tuple[list[dict[str, Any]], list[str]]:
    """Safely extract tabular files (and nested ZIPs up to MAX_ZIP_DEPTH) with zip-slip & size guards."""
    source_data_dir = Path(source_data_dir)
    source_data_dir.mkdir(parents=True, exist_ok=True)
    resolved_root = source_data_dir.resolve()

    if used_filenames is None:
        used_filenames = set()
    if seen_sha256 is None:
        seen_sha256 = set()
    if _budget is None:
        if max_uncompressed_bytes is not None:
            effective_uncompressed = max_uncompressed_bytes
        elif max_bytes == MAX_ARCHIVE_BYTES:
            effective_uncompressed = MAX_UNCOMPRESSED_ZIP_BYTES
        else:
            effective_uncompressed = max_bytes
        _budget = [effective_uncompressed]
    if _file_budget is None:
        _file_budget = [max_extracted_files]

    warnings: list[str] = []
    extracted: list[dict[str, Any]] = []
    norm_exts = {e.lower() for e in download_extensions}

    if isinstance(zip_source, Path):
        if zip_source.stat().st_size > max_bytes:
            warnings.append(f"Skipped archive > {max_bytes} bytes: {zip_source.name}")
            return extracted, warnings
        zf_input: Any = zip_source
    else:
        if len(zip_source) > max_bytes:
            warnings.append(f"Skipped archive > {max_bytes} bytes")
            return extracted, warnings
        zf_input = io.BytesIO(zip_source)

    try:
        zf_ctx = zipfile.ZipFile(zf_input, "r")
    except zipfile.BadZipFile as exc:
        warnings.append(f"Invalid ZIP archive: {exc}")
        return extracted, warnings

    with zf_ctx as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            if _file_budget[0] <= 0:
                warnings.append(f"Reached max_extracted_files={max_extracted_files} cap for ZIP")
                break

            member_name = info.filename
            try:
                posix_path = _validate_zip_member_path(member_name)
            except UnsafeArchivePathError as exc:
                warnings.append(str(exc))
                continue

            # Ignore macOS Finder metadata and hidden dotfiles/directories
            if (
                "__MACOSX" in posix_path.parts
                or posix_path.name.startswith(".")
                or any(part.startswith(".") for part in posix_path.parts[:-1])
            ):
                continue

            ext = posix_path.suffix.lower()
            if info.file_size > max_bytes or info.file_size > _budget[0]:
                warnings.append(
                    f"Skipped oversized archive member {member_name!r} ({info.file_size} bytes)"
                )
                continue

            if ext in norm_exts:
                # Stream-read with actual byte budget check (guards against spoofed ZIP headers)
                buf = bytearray()
                overflow = False
                with zf.open(info, "r") as member_fh:
                    while True:
                        chunk = member_fh.read(65536)
                        if not chunk:
                            break
                        buf.extend(chunk)
                        if len(buf) > max_bytes or len(buf) > _budget[0]:
                            overflow = True
                            break
                if overflow:
                    warnings.append(f"Aborted oversized member stream {member_name!r} (> budget)")
                    continue
                if not buf:
                    continue

                sha = hashlib.sha256(buf).hexdigest()
                if sha in seen_sha256:
                    continue

                filename = _sanitize_filename(
                    posix_path.name,
                    fallback_stem=f"extracted_{len(extracted) + 1}",
                    ext=ext,
                    used_filenames=used_filenames,
                )
                dest = (source_data_dir / filename).resolve()
                if not dest.is_relative_to(resolved_root):
                    warnings.append(f"Resolved destination escaped source_data_dir: {member_name!r}")
                    continue

                dest.write_bytes(buf)
                _budget[0] -= len(buf)
                _file_budget[0] -= 1
                seen_sha256.add(sha)

                lower_name = member_name.lower()
                category = "source_data" if "source" in lower_name else "supplementary"
                rec = _build_file_record(
                    dest,
                    label=posix_path.name,
                    url=source_url,
                    category=category,
                    source_route=source_route,
                    archive_member=member_name,
                )
                extracted.append(rec)

            elif ext == ".zip" and _depth < MAX_ZIP_DEPTH:
                buf = bytearray()
                overflow = False
                with zf.open(info, "r") as member_fh:
                    while True:
                        chunk = member_fh.read(65536)
                        if not chunk:
                            break
                        buf.extend(chunk)
                        if len(buf) > max_bytes or len(buf) > _budget[0]:
                            overflow = True
                            break
                if overflow:
                    warnings.append(f"Skipped oversized nested ZIP {member_name!r}")
                    continue
                nested_files, nested_warnings = extract_tabular_from_zip(
                    bytes(buf),
                    source_data_dir,
                    download_extensions=download_extensions,
                    max_bytes=max_bytes,
                    max_extracted_files=max_extracted_files,
                    source_route=source_route,
                    source_url=source_url,
                    used_filenames=used_filenames,
                    seen_sha256=seen_sha256,
                    _depth=_depth + 1,
                    _budget=_budget,
                    _file_budget=_file_budget,
                )
                extracted.extend(nested_files)
                warnings.extend(nested_warnings)

    return extracted, warnings


# ---------------------------------------------------------------------------
# Repository link / DOI extraction (Zenodo, Figshare, Dryad, Mendeley Data)
# ---------------------------------------------------------------------------

_ZENODO_PATTERNS = (
    re.compile(r"10\.5281/zenodo\.(\d+)", re.IGNORECASE),
    re.compile(r"https?://(?:www\.)?zenodo\.org/records?/(\d+)", re.IGNORECASE),
    re.compile(r"https?://(?:www\.)?zenodo\.org/doi/10\.5281/zenodo\.(\d+)", re.IGNORECASE),
)

_FIGSHARE_PATTERNS = (
    re.compile(r"10\.6084/m9\.figshare\.(\d+)(?:\.v(\d+))?", re.IGNORECASE),
    re.compile(r"https?://(?:[a-z0-9-]+\.)?figshare\.com/articles/(?:[^/\s\"'<>]+/)*?(\d{4,})(?:/(\d+))?(?=[\s\"'<>.,;:)\]}]|$)", re.IGNORECASE),
    re.compile(r"https?://ndownloader\.figshare\.com/articles/(\d+)", re.IGNORECASE),
)

_DRYAD_PATTERNS = (
    re.compile(r"10\.5061/dryad\.([A-Za-z0-9._-]+)", re.IGNORECASE),
    re.compile(r"https?://(?:www\.)?datadryad\.org/(?:stash/)?dataset/doi:(10\.5061/dryad\.[A-Za-z0-9._-]+)", re.IGNORECASE),
)

_MENDELEY_PATTERNS = (
    re.compile(r"10\.17632/([a-z0-9]{6,20})(?:\.(\d+))?", re.IGNORECASE),
    re.compile(r"https?://data\.mendeley\.com/datasets/([a-z0-9]{6,20})(?:/(\d+))?", re.IGNORECASE),
)


def _strip_trailing_punct(value: str) -> str:
    return value.rstrip(_TRAILING_PUNCT)


def extract_repository_links_from_text(
    text: str,
    *,
    origin: str = "text",
) -> list[dict[str, Any]]:
    """Extract deduplicated Zenodo, Figshare, Dryad, and Mendeley Data targets from text/URLs."""
    if not text:
        return []

    found: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()

    def _add(entry: dict[str, Any]) -> None:
        key = (entry["provider"], entry["id"].lower())
        if key not in seen:
            seen.add(key)
            found.append(entry)

    # Zenodo
    for pat in _ZENODO_PATTERNS:
        for match in pat.finditer(text):
            rec_id = match.group(1)
            _add(
                {
                    "provider": "zenodo",
                    "id": rec_id,
                    "doi": f"10.5281/zenodo.{rec_id}",
                    "url": f"https://zenodo.org/records/{rec_id}",
                    "origin": origin,
                }
            )

    # Figshare
    for pat in _FIGSHARE_PATTERNS:
        for match in pat.finditer(text):
            art_id = match.group(1)
            version = match.group(2) if match.lastindex and match.lastindex >= 2 else None
            _add(
                {
                    "provider": "figshare",
                    "id": art_id,
                    "version": version,
                    "doi": f"10.6084/m9.figshare.{art_id}" + (f".v{version}" if version else ""),
                    "url": f"https://api.figshare.com/v2/articles/{art_id}",
                    "origin": origin,
                }
            )

    # Dryad
    for pat in _DRYAD_PATTERNS:
        for match in pat.finditer(text):
            raw = _strip_trailing_punct(match.group(1))
            if raw.lower().startswith("10.5061/dryad."):
                dryad_doi = raw
            else:
                dryad_doi = f"10.5061/dryad.{raw}"
            _add(
                {
                    "provider": "dryad",
                    "id": dryad_doi,
                    "doi": dryad_doi,
                    "url": f"https://datadryad.org/stash/dataset/doi:{dryad_doi}",
                    "origin": origin,
                }
            )

    # Mendeley Data
    for pat in _MENDELEY_PATTERNS:
        for match in pat.finditer(text):
            ds_id = _strip_trailing_punct(match.group(1)).lower()
            version = match.group(2) if match.lastindex and match.lastindex >= 2 else None
            _add(
                {
                    "provider": "mendeley_data",
                    "id": ds_id,
                    "version": version,
                    "doi": f"10.17632/{ds_id}" + (f".{version}" if version else ""),
                    "url": f"https://data.mendeley.com/datasets/{ds_id}" + (f"/{version}" if version else ""),
                    "origin": origin,
                }
            )

    return found


def _merge_repo_links(*groups: list[dict[str, Any]]) -> list[dict[str, Any]]:
    merged: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    for grp in groups:
        for item in grp:
            key = (str(item.get("provider", "")), str(item.get("id", "")).lower())
            if key not in seen:
                seen.add(key)
                merged.append(item)
    return merged


def extract_repository_links_from_epmc_xml(xml_text: str) -> list[dict[str, Any]]:
    """Parse Europe PMC fullTextXML for Data Availability, <ext-link>, and repository DOIs.

    Excludes <ref-list> bibliography citations to avoid downloading unrelated cited datasets.
    """
    if not xml_text:
        return []

    try:
        soup = BeautifulSoup(xml_text, "xml")
    except Exception:
        soup = BeautifulSoup(xml_text, "lxml")

    # Strip bibliography references so we only capture the paper's own datasets.
    for ref_list in soup.find_all("ref-list"):
        ref_list.decompose()

    priority_chunks: list[str] = []
    ext_link_chunks: list[str] = []

    # 1. Data Availability / Resource / Supplementary sections (highest signal)
    data_sec_keywords = (
        "data availability",
        "data and code",
        "code availability",
        "resource availability",
        "key resources",
        "supplementary",
        "source data",
        "data deposition",
        "accession",
    )
    for sec in soup.find_all(["sec", "notes", "fn-group"]):
        sec_type = str(sec.get("sec-type", "") or "").lower()
        title_tag = sec.find("title")
        sec_title = title_tag.get_text(" ", strip=True).lower() if title_tag else ""
        if any(kw in sec_type or kw in sec_title for kw in data_sec_keywords):
            priority_chunks.append(sec.get_text(" ", strip=True))
            for link in sec.find_all(["ext-link", "uri"]):
                for attr in ("xlink:href", "href"):
                    val = link.get(attr)
                    if val:
                        priority_chunks.append(str(val))
                priority_chunks.append(link.get_text(" ", strip=True))

    # 2. All <ext-link> and <uri> tags outside <ref-list>
    for link in soup.find_all(["ext-link", "uri"]):
        for attr in ("xlink:href", "href"):
            val = link.get(attr)
            if val:
                ext_link_chunks.append(str(val))
        txt = link.get_text(" ", strip=True)
        if txt:
            ext_link_chunks.append(txt)

    # 3. Remaining article body/back text (outside <ref-list>)
    body_text = soup.get_text(" ", strip=True)

    return _merge_repo_links(
        extract_repository_links_from_text("\n".join(priority_chunks), origin="epmc_xml_data_availability"),
        extract_repository_links_from_text("\n".join(ext_link_chunks), origin="epmc_xml_ext_link"),
        extract_repository_links_from_text(body_text, origin="epmc_xml_body"),
    )


def _extract_pub_year(pub_date: str | int | None, crossref_data: dict[str, Any] | None = None) -> int | None:
    if isinstance(pub_date, int):
        return pub_date
    if isinstance(pub_date, str):
        m = re.search(r"\b((?:19|20)\d{2})\b", pub_date)
        if m:
            return int(m.group(1))
    if crossref_data:
        dt = _extract_crossref_date(crossref_data)
        if dt:
            m = re.search(r"\b((?:19|20)\d{2})\b", dt)
            if m:
                return int(m.group(1))
    return None


def _is_own_paper_reference(
    ref: dict[str, Any],
    *,
    surnames: set[str],
    title_words: set[str],
    pub_year: int | None,
) -> bool:
    """Return True when a Crossref bibliography reference likely deposits this paper's own data."""
    text_parts = [
        str(ref.get("unstructured") or ""),
        str(ref.get("author") or ""),
        str(ref.get("article-title") or ""),
        str(ref.get("volume-title") or ""),
    ]
    ref_text = " ".join(p for p in text_parts if p)
    ref_lower = ref_text.lower()

    # Year gate: if a year is present in the citation and pub_year is known, require >= pub_year - 2
    if pub_year is not None:
        years: list[int] = []
        raw_year = ref.get("year")
        if raw_year is not None:
            for ym in re.findall(r"\b((?:19|20)\d{2})\b", str(raw_year)):
                years.append(int(ym))
        for ym in re.findall(r"\b((?:19|20)\d{2})\b", ref_text):
            years.append(int(ym))
        if years and max(years) < pub_year - 2:
            return False

    # Ownership gate: >= 1 paper author surname (len >= 2) OR >= 2 non-stopword title words (len >= 4)
    if surnames:
        for sn in surnames:
            if re.search(rf"\b{re.escape(sn)}\b", ref_lower):
                return True
    if title_words:
        matched_words = sum(1 for tw in title_words if re.search(rf"\b{re.escape(tw)}\b", ref_lower))
        if matched_words >= 2:
            return True
    return False


def extract_repository_links_from_crossref(
    crossref_data: dict[str, Any],
    *,
    authors: list[dict[str, Any]] | None = None,
    title: str | None = None,
    pub_year: int | str | None = None,
) -> list[dict[str, Any]]:
    """Extract repository links/DOIs from Crossref `relation`, `link`, and own-paper `reference` entries."""
    if not crossref_data:
        return []

    rel_chunks: list[str] = []
    relation = crossref_data.get("relation") or {}
    if isinstance(relation, dict):
        for _rel_type, items in relation.items():
            if not isinstance(items, list):
                continue
            for item in items:
                if not isinstance(item, dict):
                    continue
                val = item.get("id")
                if val:
                    rel_chunks.append(str(val))

    link_chunks: list[str] = []
    links = crossref_data.get("link") or []
    if isinstance(links, list):
        for item in links:
            if isinstance(item, dict) and item.get("URL"):
                link_chunks.append(str(item["URL"]))

    # Own-paper bibliography reference scan (captures AAAS Science Zenodo/Dryad/Figshare deposits)
    ref_links: list[dict[str, Any]] = []
    references = crossref_data.get("reference") or []
    if isinstance(references, list) and references:
        author_list = authors if authors is not None else (crossref_data.get("author") or [])
        surnames = {
            str(a.get("family") or "").strip().lower()
            for a in author_list
            if isinstance(a, dict) and len(str(a.get("family") or "").strip()) >= 2
        }
        resolved_title = title
        if resolved_title is None:
            t_list = crossref_data.get("title") or []
            resolved_title = str(t_list[0]) if t_list else ""
        title_words = {
            w.lower()
            for w in re.findall(r"[A-Za-z]{4,}", resolved_title or "")
            if w.lower() not in _TITLE_STOPWORDS
        }
        resolved_year = _extract_pub_year(pub_year, crossref_data)

        if surnames or len(title_words) >= 2:
            for ref in references:
                if not isinstance(ref, dict):
                    continue
                candidate_text = "\n".join(
                    str(ref.get(k) or "")
                    for k in ("DOI", "unstructured", "URL")
                    if ref.get(k)
                )
                if not candidate_text:
                    continue
                found = extract_repository_links_from_text(candidate_text, origin="crossref_reference")
                if not found:
                    continue
                if _is_own_paper_reference(
                    ref,
                    surnames=surnames,
                    title_words=title_words,
                    pub_year=resolved_year,
                ):
                    ref_links.extend(found)

    return _merge_repo_links(
        extract_repository_links_from_text("\n".join(rel_chunks), origin="crossref_relation"),
        extract_repository_links_from_text("\n".join(link_chunks), origin="crossref_link"),
        ref_links,
    )


def extract_elsevier_pii(crossref_data: dict[str, Any]) -> str | None:
    """Extract an Elsevier PII (e.g. `S0092867426013917`) from Crossref `alternative-id`."""
    if not isinstance(crossref_data, dict):
        return None
    alt_ids = crossref_data.get("alternative-id") or []
    if isinstance(alt_ids, str):
        alt_ids = [alt_ids]
    for raw in alt_ids:
        text = str(raw or "").strip()
        if re.match(r"^S[0-9A-Z]{10,}$", text, flags=re.IGNORECASE):
            return text.upper()
    return None


def fetch_elsevier_cdn_files(
    pii: str,
    source_data_dir: Path,
    *,
    client: httpx.Client,
    max_mmc: int = 12,
    max_archive_bytes: int = MAX_ARCHIVE_BYTES,
    used_filenames: set[str] | None = None,
    seen_sha256: set[str] | None = None,
    delay_seconds: float = 0.0,
    skip_existing: bool = False,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Probe public unauthenticated Elsevier supplementary CDN (`ars.els-cdn.com`) for tabular mmc files."""
    clean_pii = pii.strip().upper()
    base_prefix = f"https://ars.els-cdn.com/content/image/1-s2.0-{quote(clean_pii, safe='')}"
    route_info: dict[str, Any] = {
        "route": "elsevier_cdn",
        "target": clean_pii,
        "url": f"{base_prefix}-mmc2.xlsx",
        "status": "ok",
        "files_added": 0,
    }

    if used_filenames is None:
        used_filenames = set()
    if seen_sha256 is None:
        seen_sha256 = set()

    downloaded: list[dict[str, Any]] = []
    warnings: list[str] = []
    consecutive_misses_past_2 = 0
    blocked_err: str | None = None

    for n in range(1, max_mmc + 1):
        exts_to_try = (".xlsx", ".csv", ".xls") if n <= 4 else (".xlsx",)
        hit_for_n = False

        for ext in exts_to_try:
            url = f"{base_prefix}-mmc{n}{ext}"
            try:
                head_resp = client.head(url, timeout=10.0)
            except Exception as exc:
                warnings.append(f"HEAD failed for mmc{n}{ext}: {exc}")
                continue

            if head_resp.status_code in (401, 403, 429):
                blocked_err = f"Blocked accessing {url} (HTTP {head_resp.status_code})"
                break

            if head_resp.status_code != 200:
                continue

            ct = head_resp.headers.get("content-type", "").lower()
            if "html" in ct:
                continue

            cl_header = head_resp.headers.get("content-length")
            if cl_header is not None:
                try:
                    declared_size = int(cl_header)
                    if declared_size <= 0:
                        continue
                    if declared_size > max_archive_bytes:
                        warnings.append(f"Skipped oversized Elsevier file mmc{n}{ext} ({declared_size} bytes)")
                        hit_for_n = True
                        break
                except ValueError:
                    pass

            safe_name = _sanitize_filename(
                f"1-s2.0-{clean_pii}-mmc{n}{ext}",
                fallback_stem=f"mmc{n}",
                ext=ext,
                used_filenames=used_filenames,
            )
            dest = source_data_dir / safe_name

            if not (skip_existing and dest.exists() and dest.stat().st_size > 0):
                if delay_seconds > 0:
                    time.sleep(min(delay_seconds, 0.5))
                try:
                    bytes_written, dl_ct = _stream_download_to_file(
                        client,
                        url,
                        dest,
                        max_bytes=max_archive_bytes,
                        timeout=60.0,
                    )
                except CaptchaOrBlockError as exc:
                    blocked_err = str(exc)
                    break
                except Exception as exc:
                    warnings.append(f"Download failed for mmc{n}{ext}: {exc}")
                    continue

                if bytes_written <= 0 or "html" in dl_ct:
                    try:
                        dest.unlink(missing_ok=True)
                    except OSError:
                        pass
                    continue

            if not dest.exists() or dest.stat().st_size <= 0:
                continue

            sha = _sha256_file(dest)
            if sha in seen_sha256:
                try:
                    dest.unlink(missing_ok=True)
                except OSError:
                    pass
                hit_for_n = True
                break
            seen_sha256.add(sha)

            downloaded.append(
                _build_file_record(
                    dest,
                    label=f"Supplemental Table mmc{n}{ext}",
                    url=url,
                    category="supplementary",
                    source_route="elsevier_cdn",
                )
            )
            hit_for_n = True
            break

        if blocked_err is not None:
            break

        if hit_for_n:
            consecutive_misses_past_2 = 0
        elif n >= 3:
            consecutive_misses_past_2 += 1
            if consecutive_misses_past_2 >= 2:
                break

    route_info["files_added"] = len(downloaded)
    if warnings:
        route_info["warnings"] = warnings
    if blocked_err is not None and not downloaded:
        route_info["status"] = "blocked"
        route_info["error"] = blocked_err
    elif not downloaded:
        route_info["status"] = "no_tabular_files"
    return downloaded, route_info


def fetch_datacite_reverse_repo_links(
    doi: str,
    *,
    client: httpx.Client,
    timeout: float = 10.0,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Query public DataCite API for Zenodo/Dryad/Figshare/Mendeley datasets linked to `doi`."""
    norm_doi = normalize_doi(doi)
    norm_lower = norm_doi.lower()
    api_url = "https://api.datacite.org/dois"
    route_info: dict[str, Any] = {
        "route": "datacite_reverse",
        "target": norm_doi,
        "url": f"{api_url}?query={quote(norm_doi, safe='')}&page[size]=10",
        "status": "ok",
        "repo_links_found": 0,
    }

    try:
        resp = _get_with_retry(
            client,
            api_url,
            params={"query": norm_doi, "page[size]": 10},
            headers={"Accept": "application/json"},
            timeout=timeout,
        )
        _check_for_block(resp, route_info["url"])
        resp.raise_for_status()
        payload = resp.json()
    except CaptchaOrBlockError as exc:
        route_info["status"] = "blocked"
        route_info["error"] = str(exc)
        return [], route_info
    except httpx.HTTPStatusError as exc:
        route_info["status"] = f"http_{exc.response.status_code}"
        route_info["error"] = str(exc)
        return [], route_info
    except Exception as exc:
        route_info["status"] = "error"
        route_info["error"] = str(exc)
        return [], route_info

    found: list[dict[str, Any]] = []
    for item in payload.get("data") or []:
        if not isinstance(item, dict):
            continue
        item_doi = str(item.get("id") or "").strip()
        attrs = item.get("attributes") or {}
        publisher = str(attrs.get("publisher") or "").lower()
        # Ignore Protein Data Bank (PDB) structural records
        if item_doi.lower().startswith("10.2210/") or "protein data bank" in publisher or publisher == "pdb":
            continue

        rel_ids = attrs.get("relatedIdentifiers") or []
        references_target = False
        for rel in rel_ids:
            if not isinstance(rel, dict):
                continue
            rel_val = normalize_doi(str(rel.get("relatedIdentifier") or "")).lower()
            if rel_val == norm_lower:
                references_target = True
                break
        if not references_target:
            continue

        candidate_text = "\n".join(
            part for part in (item_doi, str(attrs.get("url") or "")) if part
        )
        extracted = extract_repository_links_from_text(candidate_text, origin="datacite_reverse")
        found.extend(extracted)

    merged = _merge_repo_links(found)
    route_info["repo_links_found"] = len(merged)
    if not merged:
        route_info["status"] = "no_repo_links"
    return merged, route_info


def assess_tabular_quality(
    files: list[dict[str, Any]],
    source_data_dir: Path,
) -> dict[str, Any]:
    """Lightweight check measuring numeric cell counts across downloaded tabular files (never discards files)."""
    total_files = len(files)
    total_numeric_cells = 0
    total_non_empty_cells = 0
    quantitative_files = 0
    per_file: list[dict[str, Any]] = []

    for rec in files:
        fname = rec.get("filename") or ""
        path = source_data_dir / fname
        if not path.is_file() or path.stat().st_size <= 0:
            continue
        ext = path.suffix.lower()
        num_cells = 0
        non_empty = 0

        try:
            if ext == ".xlsx":
                import openpyxl

                wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
                try:
                    for sheetname in wb.sheetnames[:10]:
                        ws = wb[sheetname]
                        for row_idx, row in enumerate(ws.iter_rows(values_only=True)):
                            if row_idx >= 300:
                                break
                            for val in row[:50]:
                                if val is None or (isinstance(val, str) and not val.strip()):
                                    continue
                                non_empty += 1
                                if isinstance(val, (int, float)) and not isinstance(val, bool):
                                    num_cells += 1
                finally:
                    wb.close()
            elif ext in (".csv", ".tsv"):
                delim = "\t" if ext == ".tsv" else ","
                with path.open("r", encoding="utf-8", errors="ignore") as fh:
                    for line_idx, line in enumerate(fh):
                        if line_idx >= 200:
                            break
                        for tok in line.strip().split(delim)[:50]:
                            s = tok.strip().strip('"').strip("'")
                            if not s:
                                continue
                            non_empty += 1
                            try:
                                float(s)
                                num_cells += 1
                            except ValueError:
                                pass
            else:
                # .xls or other tabular formats: treat as quantitative without heavy parsing
                num_cells = 10
                non_empty = 10
        except Exception:
            num_cells = 10
            non_empty = 10

        total_numeric_cells += num_cells
        total_non_empty_cells += non_empty
        is_quant = num_cells >= 10
        if is_quant:
            quantitative_files += 1
        per_file.append(
            {
                "filename": fname,
                "sampled_numeric_cells": num_cells,
                "sampled_non_empty_cells": non_empty,
                "is_quantitative": is_quant,
            }
        )

    numeric_ratio = round(total_numeric_cells / total_non_empty_cells, 4) if total_non_empty_cells > 0 else 0.0
    return {
        "total_files": total_files,
        "quantitative_files": quantitative_files,
        "sampled_numeric_cells": total_numeric_cells,
        "sampled_non_empty_cells": total_non_empty_cells,
        "numeric_density": numeric_ratio,
        "has_quantitative_tables": quantitative_files > 0 or total_numeric_cells >= 10,
        "files": per_file,
    }


# ---------------------------------------------------------------------------
# Route 1 — Europe PMC Key-Free REST API
# ---------------------------------------------------------------------------

def fetch_epmc_supplementary_files(
    pmcid: str,
    source_data_dir: Path,
    *,
    client: httpx.Client,
    download_extensions: tuple[str, ...] = TABULAR_EXTENSIONS,
    max_archive_bytes: int = MAX_ARCHIVE_BYTES,
    used_filenames: set[str] | None = None,
    seen_sha256: set[str] | None = None,
    delay_seconds: float = 0.0,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Download and extract tabular files from Europe PMC `{pmcid}/supplementaryFiles` ZIP."""
    url = f"https://www.ebi.ac.uk/europepmc/webservices/rest/{quote(pmcid, safe='')}/supplementaryFiles"
    route_info: dict[str, Any] = {
        "route": "europe_pmc_suppl",
        "target": pmcid,
        "url": url,
        "status": "ok",
        "files_added": 0,
    }

    if delay_seconds > 0:
        time.sleep(delay_seconds)

    try:
        zip_bytes, content_type = _stream_download_bytes(
            client,
            url,
            max_bytes=max_archive_bytes,
            timeout=60.0,
            headers={"Accept": "application/zip, application/octet-stream, */*"},
        )
    except CaptchaOrBlockError as exc:
        route_info["status"] = "blocked"
        route_info["error"] = str(exc)
        return [], route_info
    except FileTooLargeError as exc:
        route_info["status"] = "skipped_too_large"
        route_info["error"] = str(exc)
        return [], route_info
    except httpx.HTTPStatusError as exc:
        status_code = exc.response.status_code
        route_info["status"] = "not_found" if status_code == 404 else f"http_{status_code}"
        route_info["error"] = str(exc)
        return [], route_info
    except Exception as exc:
        route_info["status"] = "error"
        route_info["error"] = str(exc)
        return [], route_info

    if not zip_bytes:
        route_info["status"] = "empty"
        return [], route_info

    files, warnings = extract_tabular_from_zip(
        zip_bytes,
        source_data_dir,
        download_extensions=download_extensions,
        max_bytes=max_archive_bytes,
        source_route="europe_pmc_suppl",
        source_url=url,
        used_filenames=used_filenames,
        seen_sha256=seen_sha256,
    )
    route_info["files_added"] = len(files)
    if warnings:
        route_info["warnings"] = warnings
    if not files:
        route_info["status"] = "no_tabular_files"
    return files, route_info


def fetch_epmc_fulltext_repo_links(
    pmcid: str,
    *,
    client: httpx.Client,
    timeout: float = 15.0,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Fetch Europe PMC `{pmcid}/fullTextXML` (with NCBI PMC efetch fallback) and extract repo links."""
    url = f"https://www.ebi.ac.uk/europepmc/webservices/rest/{quote(pmcid, safe='')}/fullTextXML"
    ncbi_url = (
        "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi"
        f"?db=pmc&id={quote(pmcid, safe='')}&tool=paper-lint&email={quote(DEFAULT_CONTACT_EMAIL, safe='')}"
    )
    route_info: dict[str, Any] = {
        "route": "europe_pmc_xml",
        "target": pmcid,
        "url": url,
        "status": "ok",
        "repo_links_found": 0,
    }

    last_exc: Exception | None = None
    for candidate_url in (url, ncbi_url):
        try:
            resp = _get_with_retry(
                client,
                candidate_url,
                headers={"Accept": "application/xml, text/xml, */*"},
                timeout=timeout,
            )
            _check_for_block(resp, candidate_url)
            resp.raise_for_status()
            xml_text = resp.text
            if "<article" not in xml_text.lower() and "<pmc-articleset" not in xml_text.lower():
                last_exc = RuntimeError(f"Non-article XML returned from {candidate_url}")
                continue
            links = extract_repository_links_from_epmc_xml(xml_text)
            route_info["url"] = candidate_url
            route_info["repo_links_found"] = len(links)
            if not links:
                route_info["status"] = "no_repo_links"
            return links, route_info
        except CaptchaOrBlockError as exc:
            route_info["status"] = "blocked"
            route_info["error"] = str(exc)
            return [], route_info
        except Exception as exc:
            last_exc = exc
            continue

    if isinstance(last_exc, httpx.HTTPStatusError):
        status_code = last_exc.response.status_code
        route_info["status"] = "not_found" if status_code == 404 else f"http_{status_code}"
    else:
        route_info["status"] = "error"
    if last_exc is not None:
        route_info["error"] = str(last_exc)
    return [], route_info


# ---------------------------------------------------------------------------
# Route 3 — Key-Free Public Repository Downloaders
# ---------------------------------------------------------------------------

def _download_repo_file_list(
    entries: list[dict[str, Any]],
    source_data_dir: Path,
    *,
    client: httpx.Client,
    source_route: str,
    download_extensions: tuple[str, ...] = TABULAR_EXTENSIONS,
    max_archive_bytes: int = MAX_ARCHIVE_BYTES,
    max_files: int = 40,
    used_filenames: set[str] | None = None,
    seen_sha256: set[str] | None = None,
    delay_seconds: float = 0.0,
    skip_existing: bool = False,
) -> tuple[list[dict[str, Any]], list[str]]:
    """Shared bounded downloader for tabular files and <=80MB ZIPs returned by a repo API.

    Each entry dict expects: `filename`, `url`, optional `size` (int), optional `download_resolver` (callable).
    """
    if used_filenames is None:
        used_filenames = set()
    if seen_sha256 is None:
        seen_sha256 = set()

    norm_exts = {e.lower() for e in download_extensions}
    downloaded: list[dict[str, Any]] = []
    warnings: list[str] = []

    # Prioritize direct tabular files first, then .zip archives
    tabular_entries: list[dict[str, Any]] = []
    zip_entries: list[dict[str, Any]] = []
    for item in entries:
        fname = str(item.get("filename") or "")
        ext = Path(fname).suffix.lower()
        if ext in norm_exts:
            tabular_entries.append(item)
        elif ext == ".zip":
            zip_entries.append(item)

    for item in tabular_entries:
        if len(downloaded) >= max_files:
            warnings.append(f"Reached max_files={max_files} cap for {source_route}")
            break
        fname = str(item["filename"])
        ext = Path(fname).suffix.lower()
        size = item.get("size")
        if isinstance(size, int) and size > max_archive_bytes:
            warnings.append(f"Skipped oversized file {fname!r} ({size} bytes)")
            continue

        dl_url = item.get("url")
        resolver = item.get("download_resolver")
        if resolver is not None:
            try:
                resolved = resolver()
                if resolved:
                    dl_url = resolved
            except CaptchaOrBlockError:
                raise
            except Exception as exc:
                warnings.append(f"Resolver failed for {fname!r}: {exc}")

        if not dl_url:
            warnings.append(f"No download URL for {fname!r}")
            continue

        safe_name = _sanitize_filename(
            fname,
            fallback_stem=f"{source_route}_{len(downloaded) + 1}",
            ext=ext,
            used_filenames=used_filenames,
        )
        dest = source_data_dir / safe_name

        if not (skip_existing and dest.exists() and dest.stat().st_size > 0):
            if delay_seconds > 0:
                time.sleep(delay_seconds)
            try:
                _stream_download_to_file(
                    client,
                    dl_url,
                    dest,
                    max_bytes=max_archive_bytes,
                    timeout=60.0,
                )
            except CaptchaOrBlockError:
                raise
            except Exception as exc:
                warnings.append(f"Download failed for {fname!r}: {exc}")
                continue

        if not dest.exists() or dest.stat().st_size <= 0:
            try:
                dest.unlink(missing_ok=True)
            except OSError:
                pass
            warnings.append(f"Skipped empty 0-byte file {fname!r}")
            continue

        sha = _sha256_file(dest)
        if sha in seen_sha256:
            try:
                dest.unlink()
            except OSError:
                pass
            continue
        seen_sha256.add(sha)

        category = "source_data" if "source" in fname.lower() else "supplementary"
        downloaded.append(
            _build_file_record(
                dest,
                label=fname,
                url=dl_url,
                category=category,
                source_route=source_route,
            )
        )

    # Extract tabular files from <=80MB .zip files (limit to at most 3 zip files per repo)
    for item in zip_entries[:3]:
        if len(downloaded) >= max_files:
            break
        fname = str(item["filename"])
        size = item.get("size")
        if isinstance(size, int) and size > max_archive_bytes:
            warnings.append(f"Skipped oversized ZIP {fname!r} ({size} bytes)")
            continue

        dl_url = item.get("url")
        resolver = item.get("download_resolver")
        if resolver is not None:
            try:
                resolved = resolver()
                if resolved:
                    dl_url = resolved
            except CaptchaOrBlockError:
                raise
            except Exception as exc:
                warnings.append(f"Resolver failed for ZIP {fname!r}: {exc}")

        if not dl_url:
            continue

        if delay_seconds > 0:
            time.sleep(delay_seconds)
        try:
            zip_bytes, _ = _stream_download_bytes(
                client,
                dl_url,
                max_bytes=max_archive_bytes,
                timeout=60.0,
            )
        except CaptchaOrBlockError:
            raise
        except Exception as exc:
            warnings.append(f"ZIP download failed for {fname!r}: {exc}")
            continue

        extracted, z_warnings = extract_tabular_from_zip(
            zip_bytes,
            source_data_dir,
            download_extensions=download_extensions,
            max_bytes=max_archive_bytes,
            source_route=source_route,
            source_url=dl_url,
            used_filenames=used_filenames,
            seen_sha256=seen_sha256,
        )
        warnings.extend(z_warnings)
        remaining = max_files - len(downloaded)
        downloaded.extend(extracted[:remaining])

    return downloaded, warnings


def fetch_zenodo_files(
    record_id: str,
    source_data_dir: Path,
    *,
    client: httpx.Client,
    download_extensions: tuple[str, ...] = TABULAR_EXTENSIONS,
    max_archive_bytes: int = MAX_ARCHIVE_BYTES,
    max_files: int = 40,
    used_filenames: set[str] | None = None,
    seen_sha256: set[str] | None = None,
    delay_seconds: float = 0.0,
    skip_existing: bool = False,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Fetch tabular files from a public Zenodo record via `https://zenodo.org/api/records/{id}`."""
    api_url = f"https://zenodo.org/api/records/{quote(str(record_id), safe='')}"
    route_info: dict[str, Any] = {
        "route": "zenodo",
        "target": str(record_id),
        "url": api_url,
        "status": "ok",
        "files_added": 0,
    }

    try:
        resp = client.get(api_url, headers={"Accept": "application/json"}, timeout=20.0)
        _check_for_block(resp, api_url)
        resp.raise_for_status()
        payload = resp.json()
    except CaptchaOrBlockError as exc:
        route_info["status"] = "blocked"
        route_info["error"] = str(exc)
        return [], route_info
    except httpx.HTTPStatusError as exc:
        route_info["status"] = f"http_{exc.response.status_code}"
        route_info["error"] = str(exc)
        return [], route_info
    except Exception as exc:
        route_info["status"] = "error"
        route_info["error"] = str(exc)
        return [], route_info

    entries: list[dict[str, Any]] = []
    for fobj in payload.get("files") or []:
        if not isinstance(fobj, dict):
            continue
        fname = fobj.get("key") or fobj.get("filename") or ""
        links = fobj.get("links") or {}
        dl_url = links.get("self") or links.get("download")
        if fname and dl_url:
            entries.append(
                {
                    "filename": str(fname),
                    "url": str(dl_url),
                    "size": fobj.get("size"),
                }
            )

    try:
        files, warnings = _download_repo_file_list(
            entries,
            source_data_dir,
            client=client,
            source_route="zenodo",
            download_extensions=download_extensions,
            max_archive_bytes=max_archive_bytes,
            max_files=max_files,
            used_filenames=used_filenames,
            seen_sha256=seen_sha256,
            delay_seconds=delay_seconds,
            skip_existing=skip_existing,
        )
    except CaptchaOrBlockError as exc:
        route_info["status"] = "blocked"
        route_info["error"] = str(exc)
        return [], route_info

    route_info["files_added"] = len(files)
    if warnings:
        route_info["warnings"] = warnings
    if not files:
        route_info["status"] = "no_tabular_files"
    return files, route_info


def fetch_figshare_files(
    article_id: str,
    source_data_dir: Path,
    *,
    client: httpx.Client,
    download_extensions: tuple[str, ...] = TABULAR_EXTENSIONS,
    max_archive_bytes: int = MAX_ARCHIVE_BYTES,
    max_files: int = 40,
    used_filenames: set[str] | None = None,
    seen_sha256: set[str] | None = None,
    delay_seconds: float = 0.0,
    skip_existing: bool = False,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Fetch tabular files from a public Figshare article via `https://api.figshare.com/v2/articles/{id}`."""
    api_url = f"https://api.figshare.com/v2/articles/{quote(str(article_id), safe='')}"
    route_info: dict[str, Any] = {
        "route": "figshare",
        "target": str(article_id),
        "url": api_url,
        "status": "ok",
        "files_added": 0,
    }

    try:
        resp = client.get(api_url, headers={"Accept": "application/json"}, timeout=20.0)
        _check_for_block(resp, api_url)
        resp.raise_for_status()
        payload = resp.json()
    except CaptchaOrBlockError as exc:
        route_info["status"] = "blocked"
        route_info["error"] = str(exc)
        return [], route_info
    except httpx.HTTPStatusError as exc:
        route_info["status"] = f"http_{exc.response.status_code}"
        route_info["error"] = str(exc)
        return [], route_info
    except Exception as exc:
        route_info["status"] = "error"
        route_info["error"] = str(exc)
        return [], route_info

    entries: list[dict[str, Any]] = []
    for fobj in payload.get("files") or []:
        if not isinstance(fobj, dict):
            continue
        fname = fobj.get("name") or ""
        dl_url = fobj.get("download_url")
        if fname and dl_url:
            entries.append(
                {
                    "filename": str(fname),
                    "url": str(dl_url),
                    "size": fobj.get("size"),
                }
            )

    try:
        files, warnings = _download_repo_file_list(
            entries,
            source_data_dir,
            client=client,
            source_route="figshare",
            download_extensions=download_extensions,
            max_archive_bytes=max_archive_bytes,
            max_files=max_files,
            used_filenames=used_filenames,
            seen_sha256=seen_sha256,
            delay_seconds=delay_seconds,
            skip_existing=skip_existing,
        )
    except CaptchaOrBlockError as exc:
        route_info["status"] = "blocked"
        route_info["error"] = str(exc)
        return [], route_info

    route_info["files_added"] = len(files)
    if warnings:
        route_info["warnings"] = warnings
    if not files:
        route_info["status"] = "no_tabular_files"
    return files, route_info


def _normalize_dryad_identifier(dataset_doi: str) -> str:
    norm = normalize_doi(dataset_doi)
    return f"doi:{norm}"


def fetch_dryad_files(
    dataset_doi: str,
    source_data_dir: Path,
    *,
    client: httpx.Client,
    download_extensions: tuple[str, ...] = TABULAR_EXTENSIONS,
    max_archive_bytes: int = MAX_ARCHIVE_BYTES,
    max_files: int = 40,
    used_filenames: set[str] | None = None,
    seen_sha256: set[str] | None = None,
    delay_seconds: float = 0.0,
    skip_existing: bool = False,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Fetch tabular files from a public Dryad dataset via the Dryad v2 REST API."""
    dryad_id = _normalize_dryad_identifier(dataset_doi)
    encoded_once = quote(dryad_id, safe="")
    dataset_url = f"https://datadryad.org/api/v2/datasets/{encoded_once}"
    route_info: dict[str, Any] = {
        "route": "dryad",
        "target": dryad_id,
        "url": dataset_url,
        "status": "ok",
        "files_added": 0,
    }

    base_host = "https://datadryad.org"
    raw_files: list[dict[str, Any]] = []
    version_download_url: str | None = None
    storage_size: int | None = None

    try:
        ds_resp = client.get(dataset_url, headers={"Accept": "application/json"}, timeout=20.0)
        if ds_resp.status_code == 404:
            # Fallback: double-encoded DOI
            encoded_twice = quote(encoded_once, safe="")
            dataset_url = f"https://datadryad.org/api/v2/datasets/{encoded_twice}"
            route_info["url"] = dataset_url
            ds_resp = client.get(dataset_url, headers={"Accept": "application/json"}, timeout=20.0)
        _check_for_block(ds_resp, dataset_url)
        ds_resp.raise_for_status()
        ds_payload = ds_resp.json()
        if isinstance(ds_payload.get("storageSize"), int):
            storage_size = ds_payload["storageSize"]

        # Standard Dryad v2 HAL flow: dataset -> _links["stash:version"] -> _links["stash:files"]
        files_url: str | None = None
        ds_links = ds_payload.get("_links") or {}
        if "stash:files" in ds_links:
            files_url = urljoin(base_host, ds_links["stash:files"]["href"])
        elif "stash:version" in ds_links:
            ver_url = urljoin(base_host, ds_links["stash:version"]["href"])
            ver_resp = client.get(ver_url, headers={"Accept": "application/json"}, timeout=20.0)
            _check_for_block(ver_resp, ver_url)
            ver_resp.raise_for_status()
            ver_links = (ver_resp.json().get("_links") or {})
            if "stash:download" in ver_links:
                version_download_url = urljoin(base_host, ver_links["stash:download"]["href"])
            if "stash:files" in ver_links:
                files_url = urljoin(base_host, ver_links["stash:files"]["href"])
            else:
                files_url = f"{ver_url.rstrip('/')}/files"
        else:
            files_url = f"{dataset_url.rstrip('/')}/files"

        # Paginate up to 5 pages (per_page=100)
        next_url: str | None = f"{files_url}?per_page=100" if "?" not in files_url else files_url
        for _ in range(5):
            if not next_url:
                break
            f_resp = client.get(next_url, headers={"Accept": "application/json"}, timeout=20.0)
            _check_for_block(f_resp, next_url)
            f_resp.raise_for_status()
            f_payload = f_resp.json()
            embedded = (f_payload.get("_embedded") or {}).get("stash:files") or []
            raw_files.extend(embedded)
            next_href = ((f_payload.get("_links") or {}).get("next") or {}).get("href")
            next_url = urljoin(base_host, next_href) if next_href else None
    except CaptchaOrBlockError as exc:
        route_info["status"] = "blocked"
        route_info["error"] = str(exc)
        return [], route_info
    except httpx.HTTPStatusError as exc:
        route_info["status"] = f"http_{exc.response.status_code}"
        route_info["error"] = str(exc)
        return [], route_info
    except Exception as exc:
        route_info["status"] = "error"
        route_info["error"] = str(exc)
        return [], route_info

    entries: list[dict[str, Any]] = []
    for fobj in raw_files:
        if not isinstance(fobj, dict):
            continue
        fname = fobj.get("path") or fobj.get("filename") or ""
        dl_href = ((fobj.get("_links") or {}).get("stash:download") or {}).get("href")
        if fname and dl_href:
            entries.append(
                {
                    "filename": str(fname),
                    "url": urljoin(base_host, str(dl_href)),
                    "size": fobj.get("size"),
                }
            )

    files: list[dict[str, Any]] = []
    warnings: list[str] = []
    file_level_block: CaptchaOrBlockError | None = None
    try:
        files, warnings = _download_repo_file_list(
            entries,
            source_data_dir,
            client=client,
            source_route="dryad",
            download_extensions=download_extensions,
            max_archive_bytes=max_archive_bytes,
            max_files=max_files,
            used_filenames=used_filenames,
            seen_sha256=seen_sha256,
            delay_seconds=delay_seconds,
            skip_existing=skip_existing,
        )
    except CaptchaOrBlockError as exc:
        file_level_block = exc

    # Fallback: official Dryad version ZIP HAL link (`_links["stash:download"]` on version)
    # when per-file download returns 401/403 or 0 files and bundle <= max_archive_bytes.
    if not files and version_download_url:
        if storage_size is not None and storage_size > max_archive_bytes:
            warnings.append(
                f"Skipped oversized Dryad version bundle ({storage_size} bytes > {max_archive_bytes})"
            )
        else:
            try:
                zip_bytes, _ = _stream_download_bytes(
                    client,
                    version_download_url,
                    max_bytes=max_archive_bytes,
                    timeout=60.0,
                    headers={"Accept": "application/zip, application/octet-stream, */*"},
                )
                extracted, z_warnings = extract_tabular_from_zip(
                    zip_bytes,
                    source_data_dir,
                    download_extensions=download_extensions,
                    max_bytes=max_archive_bytes,
                    source_route="dryad",
                    source_url=version_download_url,
                    used_filenames=used_filenames,
                    seen_sha256=seen_sha256,
                )
                files.extend(extracted[:max_files])
                warnings.extend(z_warnings)
                file_level_block = None
            except CaptchaOrBlockError as exc:
                file_level_block = exc
            except Exception as exc:
                warnings.append(f"Dryad version bundle fallback failed: {exc}")

    if not files and file_level_block is not None:
        route_info["status"] = "blocked"
        route_info["error"] = str(file_level_block)
        if warnings:
            route_info["warnings"] = warnings
        return [], route_info

    route_info["files_added"] = len(files)
    if warnings:
        route_info["warnings"] = warnings
    if not files:
        route_info["status"] = "no_tabular_files"
    return files, route_info


def _resolve_mendeley_download_url(
    client: httpx.Client,
    dataset_id: str,
    file_id: str,
    fallback_url: str | None,
) -> str | None:
    """Resolve a Mendeley Data file UUID to a direct S3 download URL via public-api."""
    resolver_url = (
        f"https://data.mendeley.com/public-api/datasets/{quote(dataset_id, safe='')}"
        f"/files/{quote(file_id, safe='')}/file_downloaded"
    )
    for attempt in range(2):
        resp = client.get(resolver_url, headers={"Accept": "application/json"}, timeout=20.0)
        _check_for_block(resp, resolver_url)
        if resp.status_code == 200:
            ct = resp.headers.get("content-type", "").lower()
            if "json" in ct:
                try:
                    data = resp.json()
                    if isinstance(data, dict) and data.get("url"):
                        return str(data["url"])
                except Exception:
                    pass
        if resp.status_code in (502, 503, 504) and attempt == 0:
            time.sleep(1.0)
            continue
        break
    return fallback_url


def fetch_mendeley_files(
    dataset_id: str,
    source_data_dir: Path,
    *,
    client: httpx.Client,
    version: str | None = None,
    download_extensions: tuple[str, ...] = TABULAR_EXTENSIONS,
    max_archive_bytes: int = MAX_ARCHIVE_BYTES,
    max_files: int = 40,
    used_filenames: set[str] | None = None,
    seen_sha256: set[str] | None = None,
    delay_seconds: float = 0.0,
    skip_existing: bool = False,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Fetch tabular files from Mendeley Data using key-free public API endpoints.

    Lists files via `https://data.mendeley.com/api/datasets/{id}/files` (falling back to
    `https://data.mendeley.com/public-api/datasets/{id}`), and resolves each file's S3
    download URL via `https://data.mendeley.com/public-api/datasets/{id}/files/{file_id}/file_downloaded`.
    """
    ds_id = dataset_id.strip().lower()
    version_qs = f"?version={quote(str(version), safe='')}" if version else ""
    files_api_url = f"https://data.mendeley.com/api/datasets/{quote(ds_id, safe='')}/files{version_qs}"
    public_ds_url = f"https://data.mendeley.com/public-api/datasets/{quote(ds_id, safe='')}{version_qs}"

    route_info: dict[str, Any] = {
        "route": "mendeley_data",
        "target": ds_id,
        "url": files_api_url,
        "status": "ok",
        "files_added": 0,
    }

    raw_files: list[dict[str, Any]] = []
    last_error: str | None = None

    for candidate_url in (files_api_url, public_ds_url):
        try:
            resp = client.get(candidate_url, headers={"Accept": "application/json"}, timeout=20.0)
            _check_for_block(resp, candidate_url)
            if resp.status_code in (502, 503, 504):
                time.sleep(1.0)
                resp = client.get(candidate_url, headers={"Accept": "application/json"}, timeout=20.0)
                _check_for_block(resp, candidate_url)
            resp.raise_for_status()
            payload = resp.json()
            if isinstance(payload, list):
                raw_files = [x for x in payload if isinstance(x, dict)]
                route_info["url"] = candidate_url
                break
            if isinstance(payload, dict) and isinstance(payload.get("files"), list):
                raw_files = [x for x in payload["files"] if isinstance(x, dict)]
                route_info["url"] = candidate_url
                break
            last_error = f"Unexpected JSON shape from {candidate_url}"
        except CaptchaOrBlockError as exc:
            route_info["status"] = "blocked"
            route_info["error"] = str(exc)
            return [], route_info
        except Exception as exc:
            last_error = str(exc)
            continue

    if not raw_files and last_error:
        route_info["status"] = "error"
        route_info["error"] = last_error
        return [], route_info

    entries: list[dict[str, Any]] = []
    for fobj in raw_files:
        fname = fobj.get("filename") or fobj.get("name") or ""
        file_id = fobj.get("id")
        details = fobj.get("content_details") or {}
        fallback_url = details.get("download_url") or fobj.get("download_url")
        size = fobj.get("size") or details.get("size")
        if not fname:
            continue

        entry: dict[str, Any] = {
            "filename": str(fname),
            "url": str(fallback_url) if fallback_url else None,
            "size": size if isinstance(size, int) else None,
        }
        if file_id:
            fid = str(file_id)
            fb = str(fallback_url) if fallback_url else None
            entry["download_resolver"] = (
                lambda _fid=fid, _fb=fb: _resolve_mendeley_download_url(client, ds_id, _fid, _fb)
            )
        entries.append(entry)

    try:
        files, warnings = _download_repo_file_list(
            entries,
            source_data_dir,
            client=client,
            source_route="mendeley_data",
            download_extensions=download_extensions,
            max_archive_bytes=max_archive_bytes,
            max_files=max_files,
            used_filenames=used_filenames,
            seen_sha256=seen_sha256,
            delay_seconds=delay_seconds,
            skip_existing=skip_existing,
        )
    except CaptchaOrBlockError as exc:
        route_info["status"] = "blocked"
        route_info["error"] = str(exc)
        return [], route_info

    route_info["files_added"] = len(files)
    if warnings:
        route_info["warnings"] = warnings
    if not files:
        route_info["status"] = "no_tabular_files"
    return files, route_info


def fetch_repository_source_data(
    repo_link: dict[str, Any],
    source_data_dir: Path,
    *,
    client: httpx.Client,
    download_extensions: tuple[str, ...] = TABULAR_EXTENSIONS,
    max_archive_bytes: int = MAX_ARCHIVE_BYTES,
    max_files: int = 40,
    used_filenames: set[str] | None = None,
    seen_sha256: set[str] | None = None,
    delay_seconds: float = 0.0,
    skip_existing: bool = False,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Dispatch a single extracted repository link to its key-free downloader."""
    provider = str(repo_link.get("provider", "")).lower()
    target_id = str(repo_link.get("id", ""))

    if provider == "zenodo":
        return fetch_zenodo_files(
            target_id,
            source_data_dir,
            client=client,
            download_extensions=download_extensions,
            max_archive_bytes=max_archive_bytes,
            max_files=max_files,
            used_filenames=used_filenames,
            seen_sha256=seen_sha256,
            delay_seconds=delay_seconds,
            skip_existing=skip_existing,
        )
    if provider == "figshare":
        return fetch_figshare_files(
            target_id,
            source_data_dir,
            client=client,
            download_extensions=download_extensions,
            max_archive_bytes=max_archive_bytes,
            max_files=max_files,
            used_filenames=used_filenames,
            seen_sha256=seen_sha256,
            delay_seconds=delay_seconds,
            skip_existing=skip_existing,
        )
    if provider == "dryad":
        return fetch_dryad_files(
            target_id,
            source_data_dir,
            client=client,
            download_extensions=download_extensions,
            max_archive_bytes=max_archive_bytes,
            max_files=max_files,
            used_filenames=used_filenames,
            seen_sha256=seen_sha256,
            delay_seconds=delay_seconds,
            skip_existing=skip_existing,
        )
    if provider == "mendeley_data":
        return fetch_mendeley_files(
            target_id,
            source_data_dir,
            client=client,
            version=repo_link.get("version"),
            download_extensions=download_extensions,
            max_archive_bytes=max_archive_bytes,
            max_files=max_files,
            used_filenames=used_filenames,
            seen_sha256=seen_sha256,
            delay_seconds=delay_seconds,
            skip_existing=skip_existing,
        )

    return [], {
        "route": provider or "unknown_repo",
        "target": target_id,
        "status": "unsupported_provider",
        "files_added": 0,
    }


# ---------------------------------------------------------------------------
# Route 2 — Nature Portfolio (10.1038/*) public article scraper
# ---------------------------------------------------------------------------

def parse_nature_source_data_links(html: str, base_url: str) -> list[dict[str, Any]]:
    """Parse Source Data and Supplementary Information download links from a Nature article page."""
    soup = BeautifulSoup(html, "lxml")
    entries_by_url: dict[str, dict[str, Any]] = {}

    for anchor in soup.find_all("a", href=True):
        raw_href = anchor["href"].strip()
        if not raw_href or raw_href.startswith("#") or raw_href.startswith("javascript:"):
            continue
        abs_url = urljoin(base_url, raw_href)
        parsed = urlparse(abs_url)
        path_lower = parsed.path.lower()
        filename = Path(parsed.path).name
        ext = Path(path_lower).suffix

        is_springer_esm = "static-content.springer.com/esm/" in abs_url.lower()
        is_media_file = ext in SUPPLEMENTARY_EXTENSIONS

        link_text = _clean_whitespace(anchor.get_text(" ", strip=True))
        aria_label = _clean_whitespace(anchor.get("aria-label", ""))
        data_track_label = _clean_whitespace(anchor.get("data-track-label", ""))

        # Look for nearby section/item heading context
        context_text = ""
        parent_section = anchor.find_parent(["section", "div", "li", "article"])
        if parent_section:
            heading = parent_section.find(["h2", "h3", "h4", "strong", "span"])
            if heading:
                context_text = _clean_whitespace(heading.get_text(" ", strip=True))

        # Check enclosing Nature section title
        enclosing_section = anchor.find_parent("section")
        section_title = ""
        if enclosing_section:
            section_title = _clean_whitespace(
                enclosing_section.get("data-title", "")
                or (
                    enclosing_section.find(["h2", "h3"]).get_text(" ", strip=True)
                    if enclosing_section.find(["h2", "h3"])
                    else ""
                )
            )

        combined_text = " | ".join(
            part for part in (link_text, aria_label, data_track_label, context_text, section_title) if part
        )
        combined_lower = combined_text.lower()

        is_source_or_supp = (
            is_springer_esm
            or "source data" in combined_lower
            or "supplementary" in combined_lower
            or "reporting summary" in combined_lower
        )

        if not (is_source_or_supp and (is_springer_esm or is_media_file)):
            continue

        # Choose the cleanest human-readable label
        label = link_text or aria_label or context_text or filename
        label = re.sub(r"\(\s*download\s+[A-Za-z0-9]+\s*\)", "", label, flags=re.IGNORECASE)
        label = _clean_whitespace(label)
        if label.lower() in ("download", "download source data", "source data", "xlsx", "excel", "csv"):
            if context_text and context_text.lower() != label.lower():
                label = _clean_whitespace(
                    re.sub(r"\(\s*download\s+[A-Za-z0-9]+\s*\)", "", context_text, flags=re.IGNORECASE)
                )
            elif aria_label:
                label = _clean_whitespace(
                    re.sub(r"\(\s*download\s+[A-Za-z0-9]+\s*\)", "", aria_label, flags=re.IGNORECASE)
                )

        is_source_data = (
            "source data" in combined_lower
            or "source-data" in abs_url.lower()
            or "source_data" in abs_url.lower()
            or (is_springer_esm and ext in TABULAR_EXTENSIONS and "supplementary" not in label.lower())
        )
        category = "source_data" if is_source_data else "supplementary"

        moesm_match = re.search(r"(MOESM\d+)", filename, flags=re.IGNORECASE)
        moesm_id = moesm_match.group(1).upper() if moesm_match else None
        figure_ref = _extract_figure_ref(label) or _extract_figure_ref(combined_text)

        entry = {
            "label": label,
            "figure_ref": figure_ref,
            "category": category,
            "section_title": section_title or None,
            "moesm_id": moesm_id,
            "filename": filename,
            "extension": ext,
            "url": abs_url,
        }

        existing = entries_by_url.get(abs_url)
        if existing is None:
            entries_by_url[abs_url] = entry
        else:
            # Prefer richer label / figure_ref / source_data classification
            if (not existing["figure_ref"] and entry["figure_ref"]) or (
                len(entry["label"]) > len(existing["label"]) and "source data" in entry["label"].lower()
            ):
                existing["label"] = entry["label"]
                existing["figure_ref"] = entry["figure_ref"] or existing["figure_ref"]
            if entry["category"] == "source_data":
                existing["category"] = "source_data"

    return list(entries_by_url.values())


def _fetch_nature_web_files(
    norm_doi: str,
    source_data_dir: Path,
    *,
    client: httpx.Client,
    download_extensions: tuple[str, ...] = TABULAR_EXTENSIONS,
    delay_seconds: float = 1.0,
    skip_existing: bool = False,
    used_filenames: set[str] | None = None,
    seen_sha256: set[str] | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], str]:
    """Download Source Data tabular files from a public Nature Portfolio article page (`10.1038/*`)."""
    article_id = norm_doi.split("/", 1)[1]
    article_url = f"https://www.nature.com/articles/{article_id}"

    if used_filenames is None:
        used_filenames = set()
    if seen_sha256 is None:
        seen_sha256 = set()

    if delay_seconds > 0:
        time.sleep(delay_seconds)

    article_resp = client.get(article_url)
    _check_for_block(article_resp, article_url)
    article_resp.raise_for_status()

    links = parse_nature_source_data_links(article_resp.text, str(article_resp.url))

    downloaded_files: list[dict[str, Any]] = []
    other_links: list[dict[str, Any]] = []

    for link in links:
        ext = link["extension"].lower()
        should_download = ext in download_extensions and (
            link["category"] == "source_data" or "static-content.springer.com/esm/" in link["url"].lower()
        )
        if not should_download:
            other_links.append(link)
            continue

        filename = link["filename"] or f"file_{len(downloaded_files) + 1}{ext}"
        if filename.lower() in used_filenames:
            stem = Path(filename).stem
            filename = f"{stem}_{len(downloaded_files) + 1}{ext}"
        used_filenames.add(filename.lower())

        dest = source_data_dir / filename
        if not (skip_existing and dest.exists() and dest.stat().st_size > 0):
            if delay_seconds > 0:
                time.sleep(delay_seconds)

            file_resp = client.get(link["url"])
            _check_for_block(file_resp, link["url"])
            file_resp.raise_for_status()

            dest.write_bytes(file_resp.content)

        sha256 = _sha256_file(dest)
        seen_sha256.add(sha256)
        record = _build_file_record(
            dest,
            label=link["label"],
            url=link["url"],
            category=link["category"],
            source_route="nature_web",
            figure_ref=link["figure_ref"],
            section_title=link["section_title"],
            moesm_id=link["moesm_id"],
        )
        downloaded_files.append(record)

    return downloaded_files, other_links, article_url


def fetch_nature_source_data(
    doi: str,
    out_dir: Path | str,
    *,
    download_extensions: tuple[str, ...] = TABULAR_EXTENSIONS,
    delay_seconds: float = 1.0,
    known_pubpeer_url: str | None = None,
    skip_existing: bool = False,
) -> dict[str, Any]:
    """Fetch metadata and public Nature Source Data files for a Nature Portfolio DOI (`10.1038/...`)."""
    norm_doi = normalize_doi(doi)
    if not norm_doi.lower().startswith("10.1038/"):
        raise ValueError(f"Expected a Nature DOI starting with '10.1038/', got: {norm_doi!r}")

    out_path = Path(out_dir)
    source_data_dir = out_path / "source_data"
    source_data_dir.mkdir(parents=True, exist_ok=True)

    with _build_client(timeout=45.0) as client:
        metadata = fetch_metadata(norm_doi, client=client)
        if known_pubpeer_url:
            metadata["pubpeer_url"] = known_pubpeer_url

        metadata_path = out_path / "metadata.json"
        metadata_path.write_text(json.dumps(metadata, indent=2, ensure_ascii=False), encoding="utf-8")

        downloaded_files, other_links, article_url = _fetch_nature_web_files(
            norm_doi,
            source_data_dir,
            client=client,
            download_extensions=download_extensions,
            delay_seconds=delay_seconds,
            skip_existing=skip_existing,
        )

    status = "downloaded" if downloaded_files else "no_source_data_found"

    manifest: dict[str, Any] = {
        "doi": norm_doi,
        "doi_slug": doi_to_slug(norm_doi),
        "title": metadata.get("title", ""),
        "journal": metadata.get("journal", ""),
        "published_date": metadata.get("published_date"),
        "article_url": article_url,
        "fetched_at": _utc_now_iso(),
        "source_data_status": status,
        "pubpeer_search_url": metadata["pubpeer_search_url"],
        "pubpeer_url": metadata.get("pubpeer_url"),
        "file_count": len(downloaded_files),
        "files": downloaded_files,
        "other_supplementary_links": other_links,
        "routes_tried": [
            {
                "route": "nature_web",
                "target": norm_doi,
                "url": article_url,
                "status": "ok" if downloaded_files else "no_tabular_files",
                "files_added": len(downloaded_files),
            }
        ],
    }

    manifest_path = out_path / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")

    return manifest


# ---------------------------------------------------------------------------
# Unified Multi-Route Entrypoint (Nature Portfolio + Europe PMC + Public Repos)
# ---------------------------------------------------------------------------

def fetch_paper_source_data(
    doi: str,
    out_dir: Path | str,
    *,
    download_extensions: tuple[str, ...] = TABULAR_EXTENSIONS,
    delay_seconds: float = 1.0,
    known_pubpeer_url: str | None = None,
    skip_existing: bool = False,
    max_archive_bytes: int = MAX_ARCHIVE_BYTES,
    max_files_per_repo: int = 40,
) -> dict[str, Any]:
    """Unified key-free Source Data fetcher across Nature Portfolio, Europe PMC, and Public Repos.

    Routing order:
    - `10.1038/*`: Route 2 (Nature Portfolio public article page) first; if 0 tabular files are
      found, falls back to Route 1 (Europe PMC) + Crossref repo links -> Route 3 (Zenodo,
      Figshare, Dryad, Mendeley Data).
    - All other DOIs (`10.1016/j.cell.*`, `10.1126/science.*`, EMBO, eLife, direct repo DOIs, etc.):
      Route 1 (Europe PMC `supplementaryFiles` + `fullTextXML` repo links) + Crossref `relation`/`link`
      repo links -> Route 3 (Zenodo, Figshare, Dryad, Mendeley Data).
    """
    norm_doi = normalize_doi(doi)
    out_path = Path(out_dir)
    source_data_dir = out_path / "source_data"
    source_data_dir.mkdir(parents=True, exist_ok=True)

    is_nature = norm_doi.lower().startswith("10.1038/")
    article_url = (
        f"https://www.nature.com/articles/{norm_doi.split('/', 1)[1]}"
        if is_nature
        else f"https://doi.org/{norm_doi}"
    )

    downloaded_files: list[dict[str, Any]] = []
    other_links: list[dict[str, Any]] = []
    routes_tried: list[dict[str, Any]] = []
    repo_links: list[dict[str, Any]] = []
    used_filenames: set[str] = set()
    seen_sha256: set[str] = set()

    with _build_client(timeout=45.0) as client:
        metadata = fetch_metadata(norm_doi, client=client)
        if known_pubpeer_url:
            metadata["pubpeer_url"] = known_pubpeer_url
        if not is_nature and metadata.get("url"):
            article_url = str(metadata["url"])

        metadata_path = out_path / "metadata.json"
        metadata_path.write_text(json.dumps(metadata, indent=2, ensure_ascii=False), encoding="utf-8")

        # Route 2: Nature Portfolio public page first for 10.1038/*
        run_epmc_and_repos = True
        if is_nature:
            try:
                nat_files, nat_other, nat_url = _fetch_nature_web_files(
                    norm_doi,
                    source_data_dir,
                    client=client,
                    download_extensions=download_extensions,
                    delay_seconds=delay_seconds,
                    skip_existing=skip_existing,
                    used_filenames=used_filenames,
                    seen_sha256=seen_sha256,
                )
                article_url = nat_url
                downloaded_files.extend(nat_files)
                other_links.extend(nat_other)
                routes_tried.append(
                    {
                        "route": "nature_web",
                        "target": norm_doi,
                        "url": nat_url,
                        "status": "ok" if nat_files else "no_tabular_files",
                        "files_added": len(nat_files),
                    }
                )
                if nat_files:
                    run_epmc_and_repos = False
            except CaptchaOrBlockError as exc:
                routes_tried.append(
                    {
                        "route": "nature_web",
                        "target": norm_doi,
                        "url": article_url,
                        "status": "blocked",
                        "files_added": 0,
                        "error": str(exc),
                    }
                )
            except Exception as exc:
                routes_tried.append(
                    {
                        "route": "nature_web",
                        "target": norm_doi,
                        "url": article_url,
                        "status": "error",
                        "files_added": 0,
                        "error": str(exc),
                    }
                )

        if run_epmc_and_repos:
            # Direct repository DOI check (e.g., 10.5281/zenodo.*, 10.6084/..., 10.5061/dryad.*, 10.17632/*)
            direct_repo_links = extract_repository_links_from_text(norm_doi, origin="input_doi")

            # Route 1: Europe PMC supplementaryFiles + fullTextXML repo link extraction
            epmc_repo_links: list[dict[str, Any]] = []
            pmcid = metadata.get("pmcid")
            if pmcid:
                suppl_files, suppl_route = fetch_epmc_supplementary_files(
                    str(pmcid),
                    source_data_dir,
                    client=client,
                    download_extensions=download_extensions,
                    max_archive_bytes=max_archive_bytes,
                    used_filenames=used_filenames,
                    seen_sha256=seen_sha256,
                    delay_seconds=min(delay_seconds, 0.5),
                )
                downloaded_files.extend(suppl_files)
                routes_tried.append(suppl_route)

                epmc_repo_links, xml_route = fetch_epmc_fulltext_repo_links(
                    str(pmcid),
                    client=client,
                    timeout=15.0,
                )
                routes_tried.append(xml_route)
            elif not direct_repo_links:
                routes_tried.append(
                    {
                        "route": "europe_pmc",
                        "target": norm_doi,
                        "status": "no_pmcid",
                        "files_added": 0,
                    }
                )

            # Route 2b: Public unauthenticated Elsevier supplementary CDN (10.1016/*)
            crossref_raw = (metadata.get("raw") or {}).get("crossref") or {}
            if norm_doi.lower().startswith("10.1016/"):
                pii = extract_elsevier_pii(crossref_raw)
                if pii:
                    els_files, els_route = fetch_elsevier_cdn_files(
                        pii,
                        source_data_dir,
                        client=client,
                        max_archive_bytes=max_archive_bytes,
                        used_filenames=used_filenames,
                        seen_sha256=seen_sha256,
                        delay_seconds=min(delay_seconds, 0.5),
                        skip_existing=skip_existing,
                    )
                    downloaded_files.extend(els_files)
                    routes_tried.append(els_route)

            # Crossref relation / link / own-paper reference repo discovery
            pub_year = _extract_pub_year(metadata.get("published_date"), crossref_raw)
            crossref_repo_links = extract_repository_links_from_crossref(
                crossref_raw,
                authors=metadata.get("authors"),
                title=metadata.get("title"),
                pub_year=pub_year,
            )

            repo_links = _merge_repo_links(direct_repo_links, epmc_repo_links, crossref_repo_links)

            # DataCite reverse-link discovery when pmcid is absent and no repo links found yet
            if not pmcid and not repo_links:
                dc_links, dc_route = fetch_datacite_reverse_repo_links(
                    norm_doi,
                    client=client,
                    timeout=10.0,
                )
                routes_tried.append(dc_route)
                repo_links = _merge_repo_links(repo_links, dc_links)

            # Route 3: Public Repository Downloaders (Zenodo, Figshare, Dryad, Mendeley Data)
            for repo in repo_links:
                repo_files, repo_route = fetch_repository_source_data(
                    repo,
                    source_data_dir,
                    client=client,
                    download_extensions=download_extensions,
                    max_archive_bytes=max_archive_bytes,
                    max_files=max_files_per_repo,
                    used_filenames=used_filenames,
                    seen_sha256=seen_sha256,
                    delay_seconds=min(delay_seconds, 0.5),
                    skip_existing=skip_existing,
                )
                downloaded_files.extend(repo_files)
                routes_tried.append(repo_route)

    if downloaded_files:
        status = "downloaded"
    elif routes_tried and all(r.get("status") == "blocked" for r in routes_tried):
        status = "blocked"
    else:
        status = "no_source_data_found"

    tabular_quality = assess_tabular_quality(downloaded_files, source_data_dir) if downloaded_files else {
        "total_files": 0,
        "quantitative_files": 0,
        "sampled_numeric_cells": 0,
        "sampled_non_empty_cells": 0,
        "numeric_density": 0.0,
        "has_quantitative_tables": False,
        "files": [],
    }

    manifest: dict[str, Any] = {
        "doi": norm_doi,
        "doi_slug": doi_to_slug(norm_doi),
        "title": metadata.get("title", ""),
        "journal": metadata.get("journal", ""),
        "published_date": metadata.get("published_date"),
        "article_url": article_url,
        "fetched_at": _utc_now_iso(),
        "source_data_status": status,
        "pubpeer_search_url": metadata["pubpeer_search_url"],
        "pubpeer_url": metadata.get("pubpeer_url"),
        "file_count": len(downloaded_files),
        "files": downloaded_files,
        "tabular_quality": tabular_quality,
        "other_supplementary_links": other_links,
        "routes_tried": routes_tried,
        "repository_links": repo_links,
    }

    manifest_path = out_path / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")

    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Fetch Source Data and paper metadata (Nature Portfolio, Europe PMC, Zenodo, Figshare, Dryad, Mendeley Data)."
    )
    parser.add_argument("doi", help="Paper or dataset DOI (e.g. 10.1038/..., 10.1016/j.cell...., 10.1126/science....)")
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=None,
        help="Output directory (defaults to data/papers/<doi_slug>)",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=1.0,
        help="Polite delay in seconds between HTTP requests (default: 1.0)",
    )
    parser.add_argument(
        "--pubpeer-url",
        type=str,
        default=None,
        help="Optional known PubPeer thread URL to record in metadata and manifest",
    )
    parser.add_argument(
        "--skip-existing",
        action="store_true",
        help="Reuse already-downloaded source data files in out-dir/source_data if present",
    )
    args = parser.parse_args(argv)

    norm_doi = normalize_doi(args.doi)
    out_dir = args.out_dir or (Path("data") / "papers" / doi_to_slug(norm_doi))

    manifest = fetch_paper_source_data(
        norm_doi,
        out_dir,
        delay_seconds=args.delay,
        known_pubpeer_url=args.pubpeer_url,
        skip_existing=args.skip_existing,
    )
    print(
        f"Fetched {manifest['file_count']} source data file(s) for {norm_doi} -> {out_dir} "
        f"(status={manifest['source_data_status']})"
    )
    for item in manifest["files"]:
        print(f"  - [{item.get('source_route', 'unknown')}] {item['label']} -> {item['local_path']} ({item['size_bytes']} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
