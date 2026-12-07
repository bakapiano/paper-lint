"""Comprehensive unit tests for multi-route key-free Source Data ingestion."""

from __future__ import annotations

import argparse
import io
import json
import zipfile
from pathlib import Path
from typing import Any
from urllib.parse import quote

import httpx
import openpyxl
import pytest

from paper_lint import cli, db, ingest


def _make_xlsx_bytes(sheets: dict[str, list[list[Any]]]) -> bytes:
    """Create a valid in-memory .xlsx workbook."""
    wb = openpyxl.Workbook()
    first = True
    for name, rows in sheets.items():
        if first:
            ws = wb.active
            ws.title = name
            first = False
        else:
            ws = wb.create_sheet(title=name)
        for row in rows:
            ws.append(row)
    buf = io.BytesIO()
    wb.save(buf)
    wb.close()
    return buf.getvalue()


def _make_zip_bytes(entries: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for name, data in entries.items():
            zf.writestr(name, data)
    return buf.getvalue()


# ---------------------------------------------------------------------------
# 1. URL / DOI extraction tests
# ---------------------------------------------------------------------------


def test_extract_repository_links_from_text_all_providers() -> None:
    text = """
    Data are deposited in Zenodo (https://doi.org/10.5281/zenodo.1234567 and https://zenodo.org/records/1234567),
    Figshare (https://figshare.com/articles/dataset/Raw_tables/24681357/2 and 10.6084/m9.figshare.9988776.v1),
    Dryad (https://datadryad.org/stash/dataset/doi:10.5061/dryad.51m8c58.),
    and Mendeley Data (https://data.mendeley.com/datasets/vjcrmzxxj7/1, DOI: 10.17632/abc123def4.2).
    """
    links = ingest.extract_repository_links_from_text(text, origin="unit")
    by_key = {(item["provider"], item["id"]): item for item in links}

    # Zenodo deduplicated across DOI and URL
    assert ("zenodo", "1234567") in by_key
    assert sum(1 for item in links if item["provider"] == "zenodo") == 1

    # Figshare both URL and DOI
    assert ("figshare", "24681357") in by_key
    assert by_key[("figshare", "24681357")]["version"] == "2"
    assert ("figshare", "9988776") in by_key
    assert by_key[("figshare", "9988776")]["version"] == "1"

    # Dryad strips trailing period
    assert ("dryad", "10.5061/dryad.51m8c58") in by_key

    # Mendeley Data both URL and DOI
    assert ("mendeley_data", "vjcrmzxxj7") in by_key
    assert by_key[("mendeley_data", "vjcrmzxxj7")]["version"] == "1"
    assert ("mendeley_data", "abc123def4") in by_key
    assert by_key[("mendeley_data", "abc123def4")]["version"] == "2"


def test_extract_repository_links_from_epmc_xml_prioritizes_data_avail_and_excludes_refs() -> None:
    xml_doc = """<?xml version="1.0" encoding="UTF-8"?>
    <article xmlns:xlink="http://www.w3.org/1999/xlink">
      <body>
        <sec sec-type="methods">
          <title>Methods</title>
          <p>See code at <ext-link xlink:href="https://zenodo.org/records/5555555">Zenodo</ext-link>.</p>
        </sec>
      </body>
      <back>
        <sec sec-type="data-availability">
          <title>Data Availability</title>
          <p>Source data are at <ext-link xlink:href="https://data.mendeley.com/datasets/vjcrmzxxj7/1">Mendeley</ext-link>
             and Dryad doi:10.5061/dryad.gqnk98sqv.</p>
        </sec>
        <ref-list>
          <title>References</title>
          <ref id="r1">
            <mixed-citation>Unrelated cited paper dataset 10.5281/zenodo.9999999 and 10.17632/zzzz999999.1</mixed-citation>
          </ref>
        </ref-list>
      </back>
    </article>
    """
    links = ingest.extract_repository_links_from_epmc_xml(xml_doc)
    ids = [(x["provider"], x["id"]) for x in links]

    # Data Availability links come first
    assert ("mendeley_data", "vjcrmzxxj7") in ids[:2]
    assert ("dryad", "10.5061/dryad.gqnk98sqv") in ids[:2]
    # Body ext-link also captured
    assert ("zenodo", "5555555") in ids
    # Bibliography references excluded!
    assert ("zenodo", "9999999") not in ids
    assert ("mendeley_data", "zzzz999999") not in ids


def test_extract_repository_links_from_crossref() -> None:
    crossref = {
        "relation": {
            "is-supplemented-by": [
                {"id-type": "doi", "id": "10.5061/dryad.7rh4625", "asserted-by": "subject"},
                {"id-type": "doi", "id": "10.17632/rd5bprwysk.1", "asserted-by": "subject"},
            ]
        },
        "link": [
            {"URL": "https://zenodo.org/records/4938799", "content-type": "unspecified"},
        ],
    }
    links = ingest.extract_repository_links_from_crossref(crossref)
    ids = {(x["provider"], x["id"]) for x in links}
    assert ids == {
        ("dryad", "10.5061/dryad.7rh4625"),
        ("mendeley_data", "rd5bprwysk"),
        ("zenodo", "4938799"),
    }


# ---------------------------------------------------------------------------
# 2. ZIP extraction, nested ZIP, zip-slip & size guard tests
# ---------------------------------------------------------------------------


def test_extract_tabular_from_zip_nested_and_zip_slip_protection(tmp_path: Path) -> None:
    xlsx_bytes = _make_xlsx_bytes({"Fig1": [["x", "y"], [1, 2], [3, 4]]})
    csv_bytes = b"sample,value\nA,1.5\nB,2.5\n"
    nested_zip = _make_zip_bytes(
        {
            "inner/Source_Data_Fig2.csv": csv_bytes,
            "../../evil_nested.csv": b"pwned",
        }
    )
    outer_zip = _make_zip_bytes(
        {
            "Source_Data_Fig1.xlsx": xlsx_bytes,
            "nested_bundle.zip": nested_zip,
            "../../escape.xlsx": xlsx_bytes,
            "/abs/root.csv": b"nope",
            "X:/bad_drive/bad.csv": b"nope",
            "__MACOSX/._Source_Data_Fig1.xlsx": b"junk",
            "Supplementary_Note.pdf": b"%PDF-1.4",
            "duplicate_copy.csv": csv_bytes,  # same sha256 as inner/Source_Data_Fig2.csv
        }
    )

    out_dir = tmp_path / "source_data"
    files, warnings = ingest.extract_tabular_from_zip(
        outer_zip,
        out_dir,
        source_route="europe_pmc_suppl",
        source_url="https://example.org/suppl.zip",
    )

    # Only the 2 unique valid tabular files extracted (xlsx + 1 unique csv from nested zip)
    assert len(files) == 2
    names = {f["filename"] for f in files}
    assert "Source_Data_Fig1.xlsx" in names
    assert "Source_Data_Fig2.csv" in names

    # Workbook summary populated for xlsx
    xlsx_rec = next(f for f in files if f["filename"] == "Source_Data_Fig1.xlsx")
    assert xlsx_rec["workbook"]["sheet_count"] == 1
    assert xlsx_rec["workbook"]["sheets"][0]["name"] == "Fig1"
    assert xlsx_rec["workbook"]["sheets"][0]["max_row"] == 3

    # Zip-slip paths rejected and never created outside out_dir
    assert any("traversal" in w.lower() or "absolute" in w.lower() for w in warnings)
    assert not (tmp_path / "escape.xlsx").exists()
    assert not (tmp_path / "evil_nested.csv").exists()


def test_extract_tabular_from_zip_enforces_max_bytes(tmp_path: Path) -> None:
    big_csv = b"a,b\n" + b"1,2\n" * 5000  # ~20 KB
    zbytes = _make_zip_bytes({"big.csv": big_csv})

    files, warnings = ingest.extract_tabular_from_zip(
        zbytes,
        tmp_path / "source_data",
        max_bytes=1024,  # 1 KB cap
    )
    assert files == []
    assert any("skipped" in w.lower() or "oversized" in w.lower() or "1024" in w for w in warnings)


# ---------------------------------------------------------------------------
# 3. Route 1 (Europe PMC) mocked HTTP tests
# ---------------------------------------------------------------------------


def test_fetch_epmc_supplementary_and_xml_mocked(tmp_path: Path) -> None:
    xlsx_bytes = _make_xlsx_bytes({"TableS1": [["gene", "fc"], ["TP53", 2.1]]})
    zip_payload = _make_zip_bytes({"Table_S1.xlsx": xlsx_bytes, "notes.pdf": b"%PDF"})
    xml_payload = """<article xmlns:xlink="http://www.w3.org/1999/xlink">
      <back><sec sec-type="data-availability"><title>Data availability</title>
        <p><ext-link xlink:href="https://zenodo.org/records/4938799">Zenodo</ext-link></p>
      </sec></back></article>"""

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/PMC123456/supplementaryFiles"):
            assert "*/*" in request.headers.get("accept", "")
            return httpx.Response(200, content=zip_payload, headers={"content-type": "application/zip"})
        if request.url.path.endswith("/PMC123456/fullTextXML"):
            return httpx.Response(200, text=xml_payload, headers={"content-type": "application/xml"})
        return httpx.Response(404)

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        files, route_sup = ingest.fetch_epmc_supplementary_files(
            "PMC123456",
            tmp_path / "source_data",
            client=client,
        )
        repo_links, route_xml = ingest.fetch_epmc_fulltext_repo_links("PMC123456", client=client)

    assert route_sup["status"] == "ok"
    assert len(files) == 1
    assert files[0]["filename"] == "Table_S1.xlsx"
    assert files[0]["source_route"] == "europe_pmc_suppl"
    assert files[0]["workbook"]["sheet_count"] == 1

    assert route_xml["status"] == "ok"
    assert repo_links[0]["provider"] == "zenodo"
    assert repo_links[0]["id"] == "4938799"


def test_fetch_epmc_supplementary_skips_oversized_archive(tmp_path: Path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            content=b"0" * 2048,
            headers={"content-type": "application/zip", "content-length": str(90 * 1024 * 1024)},
        )

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        files, route = ingest.fetch_epmc_supplementary_files(
            "PMC999999",
            tmp_path / "source_data",
            client=client,
            max_archive_bytes=80 * 1024 * 1024,
        )

    assert files == []
    assert route["status"] == "skipped_too_large"


# ---------------------------------------------------------------------------
# 4. Route 3 (Zenodo, Figshare, Dryad, Mendeley Data) mocked HTTP tests
# ---------------------------------------------------------------------------


def test_fetch_zenodo_files_mocked(tmp_path: Path) -> None:
    xlsx_bytes = _make_xlsx_bytes({"Fig2": [["a", "b"], [10, 20]]})
    zip_bytes = _make_zip_bytes({"extra.tsv": b"k\tv\nx\t1\n"})

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url == "https://zenodo.org/api/records/4938799":
            return httpx.Response(
                200,
                json={
                    "id": 4938799,
                    "files": [
                        {
                            "key": "Figure2 - Source Data 1.xlsx",
                            "size": len(xlsx_bytes),
                            "links": {"self": "https://zenodo.org/api/records/4938799/files/fig2.xlsx/content"},
                        },
                        {
                            "key": "bundle.zip",
                            "size": len(zip_bytes),
                            "links": {"self": "https://zenodo.org/api/records/4938799/files/bundle.zip/content"},
                        },
                        {
                            "key": "huge.csv",
                            "size": 100 * 1024 * 1024,
                            "links": {"self": "https://zenodo.org/api/records/4938799/files/huge.csv/content"},
                        },
                    ],
                },
            )
        if url.endswith("/fig2.xlsx/content"):
            return httpx.Response(200, content=xlsx_bytes)
        if url.endswith("/bundle.zip/content"):
            return httpx.Response(200, content=zip_bytes)
        return httpx.Response(404)

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        files, route = ingest.fetch_zenodo_files("4938799", tmp_path / "source_data", client=client)

    assert route["status"] == "ok"
    assert len(files) == 2
    assert {f["extension"] for f in files} == {".xlsx", ".tsv"}
    assert any("oversized" in w.lower() for w in route.get("warnings", []))


def test_fetch_figshare_files_mocked(tmp_path: Path) -> None:
    csv_bytes = b"col1,col2\n1,2\n3,4\n"

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url == "https://api.figshare.com/v2/articles/24681357":
            return httpx.Response(
                200,
                json={
                    "id": 24681357,
                    "files": [
                        {"name": "SourceData_Fig3.csv", "size": len(csv_bytes), "download_url": "https://ndownloader.figshare.com/files/777"},
                        {"name": "Readme.pdf", "size": 100, "download_url": "https://ndownloader.figshare.com/files/778"},
                    ],
                },
            )
        if url == "https://ndownloader.figshare.com/files/777":
            return httpx.Response(200, content=csv_bytes)
        return httpx.Response(404)

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        files, route = ingest.fetch_figshare_files("24681357", tmp_path / "source_data", client=client)

    assert route["status"] == "ok"
    assert len(files) == 1
    assert files[0]["filename"] == "SourceData_Fig3.csv"
    assert files[0]["source_route"] == "figshare"


def test_fetch_dryad_files_mocked_with_double_encode_fallback(tmp_path: Path) -> None:
    xlsx_bytes = _make_xlsx_bytes({"DryadSheet": [["id", "val"], [1, 42]]})
    dryad_doi = "10.5061/dryad.51m8c58"
    enc1 = quote(f"doi:{dryad_doi}", safe="")
    enc2 = quote(enc1, safe="")

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url == f"https://datadryad.org/api/v2/datasets/{enc1}":
            # Simulate 404 on single-encoded to exercise double-encoded fallback
            return httpx.Response(404)
        if url == f"https://datadryad.org/api/v2/datasets/{enc2}":
            return httpx.Response(
                200,
                json={"_links": {"stash:version": {"href": "/api/v2/versions/888"}}},
            )
        if url == "https://datadryad.org/api/v2/versions/888":
            return httpx.Response(
                200,
                json={"_links": {"stash:files": {"href": "/api/v2/versions/888/files"}}},
            )
        if url.startswith("https://datadryad.org/api/v2/versions/888/files"):
            return httpx.Response(
                200,
                json={
                    "_embedded": {
                        "stash:files": [
                            {
                                "path": "Dryad_Source_Data.xlsx",
                                "size": len(xlsx_bytes),
                                "_links": {"stash:download": {"href": "/api/v2/files/999/download"}},
                            }
                        ]
                    },
                    "_links": {},
                },
            )
        if url == "https://datadryad.org/api/v2/files/999/download":
            return httpx.Response(200, content=xlsx_bytes)
        return httpx.Response(404)

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        files, route = ingest.fetch_dryad_files(dryad_doi, tmp_path / "source_data", client=client)

    assert route["status"] == "ok"
    assert len(files) == 1
    assert files[0]["filename"] == "Dryad_Source_Data.xlsx"
    assert files[0]["source_route"] == "dryad"
    assert files[0]["workbook"]["sheet_count"] == 1


def test_fetch_dryad_files_falls_back_to_version_zip_on_file_401(tmp_path: Path) -> None:
    xlsx_bytes = _make_xlsx_bytes({"Fig1": [["a", "b"], [1, 2]]})
    zip_bytes = _make_zip_bytes({"Figure1 - Source Data 1.xlsx": xlsx_bytes})
    dryad_doi = "10.5061/dryad.51m8c58"
    enc1 = quote(f"doi:{dryad_doi}", safe="")

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url == f"https://datadryad.org/api/v2/datasets/{enc1}":
            return httpx.Response(
                200,
                json={"storageSize": len(zip_bytes), "_links": {"stash:version": {"href": "/api/v2/versions/5649"}}},
            )
        if url == "https://datadryad.org/api/v2/versions/5649":
            return httpx.Response(
                200,
                json={
                    "_links": {
                        "stash:files": {"href": "/api/v2/versions/5649/files"},
                        "stash:download": {"href": "/api/v2/versions/5649/download"},
                    }
                },
            )
        if url.startswith("https://datadryad.org/api/v2/versions/5649/files"):
            return httpx.Response(
                200,
                json={
                    "_embedded": {
                        "stash:files": [
                            {
                                "path": "Figure1 - Source Data 1.xlsx",
                                "size": len(xlsx_bytes),
                                "_links": {"stash:download": {"href": "/api/v2/files/29555/download"}},
                            }
                        ]
                    },
                    "_links": {},
                },
            )
        if url == "https://datadryad.org/api/v2/files/29555/download":
            return httpx.Response(401, json={"error": "unauthorized"})
        if url == "https://datadryad.org/api/v2/versions/5649/download":
            return httpx.Response(200, content=zip_bytes, headers={"content-type": "application/zip"})
        return httpx.Response(404)

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        files, route = ingest.fetch_dryad_files(dryad_doi, tmp_path / "source_data", client=client)

    assert route["status"] == "ok"
    assert len(files) == 1
    assert files[0]["filename"] == "Figure1 - Source Data 1.xlsx"
    assert files[0]["source_route"] == "dryad"


def test_fetch_epmc_fulltext_falls_back_to_ncbi_efetch(tmp_path: Path) -> None:
    xml_payload = """<pmc-articleset><article><back><sec sec-type="data-availability">
      <title>Data Availability</title><p>10.5281/zenodo.19892784</p>
    </sec></back></article></pmc-articleset>"""

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "europepmc/webservices/rest" in url:
            raise httpx.ReadTimeout("simulated EPMC timeout")
        if "eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi" in url:
            return httpx.Response(200, text=xml_payload, headers={"content-type": "application/xml"})
        return httpx.Response(404)

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        links, route = ingest.fetch_epmc_fulltext_repo_links("PMC13722109", client=client)

    assert route["status"] == "ok"
    assert len(links) == 1
    assert links[0]["provider"] == "zenodo"
    assert links[0]["id"] == "19892784"


def test_fetch_mendeley_files_mocked_and_fallback(tmp_path: Path) -> None:
    xlsx_bytes = _make_xlsx_bytes({"Figure 1": [["group", "succinate"], ["ctrl", 12.4]]})
    s3_url = "https://prod-dcd-datasets-public-files-eu-west-1.s3.eu-west-1.amazonaws.com/fake-uuid"

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url == "https://data.mendeley.com/api/datasets/vjcrmzxxj7/files?version=1":
            return httpx.Response(
                200,
                json=[
                    {
                        "filename": "Source data.xlsx",
                        "id": "file-uuid-1",
                        "size": len(xlsx_bytes),
                        "content_details": {
                            "download_url": "https://data.mendeley.com/public-files/datasets/vjcrmzxxj7/files/file-uuid-1/file_downloaded"
                        },
                    }
                ],
            )
        if url == "https://data.mendeley.com/public-api/datasets/vjcrmzxxj7/files/file-uuid-1/file_downloaded":
            return httpx.Response(200, json={"status": "OK", "url": s3_url})
        if url == s3_url:
            return httpx.Response(200, content=xlsx_bytes)
        return httpx.Response(404)

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        files, route = ingest.fetch_mendeley_files(
            "vjcrmzxxj7",
            tmp_path / "source_data",
            client=client,
            version="1",
        )

    assert route["status"] == "ok"
    assert len(files) == 1
    assert files[0]["filename"] == "Source data.xlsx"
    assert files[0]["source_route"] == "mendeley_data"
    assert files[0]["workbook"]["sheets"][0]["name"] == "Figure 1"


def test_repo_blocked_403_records_clean_error_without_raising(tmp_path: Path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(403, text="Access Denied", headers={"content-type": "text/html"})

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        files, route = ingest.fetch_zenodo_files("111", tmp_path / "source_data", client=client)

    assert files == []
    assert route["status"] == "blocked"
    assert "403" in route["error"]


# ---------------------------------------------------------------------------
# 5. Unified routing & backward compatibility tests
# ---------------------------------------------------------------------------


def test_fetch_paper_source_data_cell_routes_epmc_and_mendeley(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cell_doi = "10.1016/j.cell.2025.01.001"
    epmc_xlsx = _make_xlsx_bytes({"TableS1": [["a", "b"], [1, 2]]})
    mendeley_xlsx = _make_xlsx_bytes({"Fig1A": [["c", "d"], [3, 4]]})
    epmc_zip = _make_zip_bytes({"TableS1.xlsx": epmc_xlsx})
    s3_url = "https://prod-dcd-datasets-public-files-eu-west-1.s3.eu-west-1.amazonaws.com/cell-obj"

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "api.crossref.org/works/" in url:
            return httpx.Response(
                200,
                json={
                    "message": {
                        "title": ["Test Cell Paper"],
                        "container-title": ["Cell"],
                        "published-online": {"date-parts": [[2025, 1, 15]]},
                        "URL": "https://doi.org/10.1016/j.cell.2025.01.001",
                        "relation": {},
                    }
                },
            )
        if "europepmc/webservices/rest/search" in url:
            return httpx.Response(
                200,
                json={"resultList": {"result": [{"pmcid": "PMC7770001", "isOpenAccess": "Y"}]}},
            )
        if url.endswith("/PMC7770001/supplementaryFiles"):
            return httpx.Response(200, content=epmc_zip, headers={"content-type": "application/zip"})
        if url.endswith("/PMC7770001/fullTextXML"):
            return httpx.Response(
                200,
                text='<article><back><sec sec-type="data-availability"><title>Data</title><p>10.17632/abc9876543.1</p></sec></back></article>',
                headers={"content-type": "application/xml"},
            )
        if url == "https://data.mendeley.com/api/datasets/abc9876543/files?version=1":
            return httpx.Response(
                200,
                json=[{"filename": "Cell_Source_Data.xlsx", "id": "u1", "size": len(mendeley_xlsx), "content_details": {}}],
            )
        if url == "https://data.mendeley.com/public-api/datasets/abc9876543/files/u1/file_downloaded":
            return httpx.Response(200, json={"status": "OK", "url": s3_url})
        if url == s3_url:
            return httpx.Response(200, content=mendeley_xlsx)
        return httpx.Response(404)

    monkeypatch.setattr(
        ingest,
        "_build_client",
        lambda timeout=30.0: httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=True),
    )

    out_dir = tmp_path / "paper_cell"
    manifest = ingest.fetch_paper_source_data(cell_doi, out_dir, delay_seconds=0.0)

    assert manifest["source_data_status"] == "downloaded"
    assert manifest["file_count"] == 2
    routes = {f["source_route"] for f in manifest["files"]}
    assert routes == {"europe_pmc_suppl", "mendeley_data"}
    assert (out_dir / "manifest.json").exists()
    assert (out_dir / "metadata.json").exists()
    assert any(r["route"] == "mendeley_data" and r["status"] == "ok" for r in manifest["routes_tried"])


def test_fetch_paper_source_data_nature_fallback_to_epmc_and_crossref_repo(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    nat_doi = "10.1038/s41467-026-99999-1"
    csv_bytes = b"x,y\n1,2\n"

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "api.crossref.org/works/" in url:
            return httpx.Response(
                200,
                json={
                    "message": {
                        "title": ["Test Nat Commun Paper"],
                        "container-title": ["Nature Communications"],
                        "relation": {
                            "is-supplemented-by": [{"id-type": "doi", "id": "10.6084/m9.figshare.5551234"}]
                        },
                    }
                },
            )
        if "europepmc/webservices/rest/search" in url:
            return httpx.Response(200, json={"resultList": {"result": []}})
        if url == "https://www.nature.com/articles/s41467-026-99999-1":
            # Nature article page with 0 source data links -> triggers fallback
            return httpx.Response(
                200,
                text="<html><body><article><h1>No source data</h1></article></body></html>",
                headers={"content-type": "text/html"},
            )
        if url == "https://api.figshare.com/v2/articles/5551234":
            return httpx.Response(
                200,
                json={
                    "id": 5551234,
                    "files": [
                        {
                            "name": "fig_data.csv",
                            "size": len(csv_bytes),
                            "download_url": "https://ndownloader.figshare.com/files/1",
                        }
                    ],
                },
            )
        if url == "https://ndownloader.figshare.com/files/1":
            return httpx.Response(200, content=csv_bytes)
        return httpx.Response(404)

    monkeypatch.setattr(
        ingest,
        "_build_client",
        lambda timeout=30.0: httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=True),
    )

    out_dir = tmp_path / "paper_nat"
    manifest = ingest.fetch_paper_source_data(nat_doi, out_dir, delay_seconds=0.0)

    assert manifest["source_data_status"] == "downloaded"
    assert manifest["file_count"] == 1
    assert manifest["files"][0]["source_route"] == "figshare"
    route_names = [r["route"] for r in manifest["routes_tried"]]
    assert route_names[0] == "nature_web"
    assert "figshare" in route_names


def test_fetch_nature_source_data_backward_compat_rejects_non_nature(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="10.1038/"):
        ingest.fetch_nature_source_data("10.1016/j.cell.2025.01.001", tmp_path)


def test_cli_cmd_fetch_uses_unified_fetcher(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    called: dict[str, Any] = {}

    def fake_fetch(doi: str, out_dir: Path, **kwargs: Any) -> dict[str, Any]:
        called["doi"] = doi
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "source_data").mkdir(exist_ok=True)
        (out_dir / "metadata.json").write_text(
            json.dumps({"title": "Mock Science", "journal": "Science", "authors": []}),
            encoding="utf-8",
        )
        return {
            "doi": doi,
            "doi_slug": ingest.doi_to_slug(doi),
            "title": "Mock Science",
            "journal": "Science",
            "published_date": "2026-01-01",
            "source_data_status": "downloaded",
            "pubpeer_search_url": ingest.pubpeer_search_url(doi),
            "pubpeer_url": None,
            "file_count": 1,
            "files": [],
        }

    upserted: list[dict[str, Any]] = []
    monkeypatch.setattr(cli, "fetch_paper_source_data", fake_fetch)
    monkeypatch.setattr(db, "upsert_paper", lambda rec: upserted.append(rec))

    args = argparse.Namespace(
        doi="https://doi.org/10.1126/science.aeg4791",
        out_dir=tmp_path / "sci",
        delay=0.0,
        pubpeer_url=None,
        skip_existing=False,
    )
    rc = cli.cmd_fetch(args)
    assert rc == 0
    assert called["doi"] == "10.1126/science.aeg4791"
    assert len(upserted) == 1
    assert upserted[0]["file_count"] == 1


# ---------------------------------------------------------------------------
# 6. Science & Cell Key-Free Upgrades (Crossref refs, Elsevier CDN, DataCite, Backoff)
# ---------------------------------------------------------------------------


def test_extract_repository_links_from_crossref_references_own_paper_gating() -> None:
    crossref = {
        "title": ["Compute-in-physics with a memristor dynamic system for combinatorial optimization"],
        "published-online": {"date-parts": [[2026, 12, 3]]},
        "author": [
            {"given": "Mingrui", "family": "Jiang"},
            {"given": "Bo", "family": "Li"},
        ],
        "reference": [
            # Own paper Zenodo deposit (matches author surname 'Jiang' + year 2026)
            {
                "key": "ref63",
                "unstructured": "M. Jiang, Data for: Compute-in-physics with a memristor dynamic system, Zenodo (2026); https://doi.org/10.5281/zenodo.22932908",
            },
            # Own paper Dryad deposit (matches 2-char surname 'Li' + title words, no year)
            {
                "key": "ref64",
                "DOI": "10.5061/dryad.xgxd254wx",
                "unstructured": "B. Li et al., Memristor combinatorial optimization dataset, Dryad",
            },
            # Own paper Figshare deposit matched via >=2 title words (even without author name)
            {
                "key": "ref65",
                "URL": "https://figshare.com/articles/dataset/memristor_combinatorial/88776655/1",
                "unstructured": "Memristor combinatorial dataset (2025)",
            },
            # REJECT: Unrelated older bibliography Zenodo dataset (old year 2021 + different author)
            {
                "key": "ref12",
                "unstructured": "A. Smith, Older benchmark dataset, Zenodo (2021); https://doi.org/10.5281/zenodo.1111111",
            },
            # REJECT: Unrelated 2026 dataset by different authors and different topic
            {
                "key": "ref15",
                "unstructured": "J. Doe, Climate rainfall archives, Zenodo (2026); https://doi.org/10.5281/zenodo.2222222",
            },
            # REJECT: Same author surname 'Li' but old 2020 deposit (< pub_year - 2)
            {
                "key": "ref16",
                "unstructured": "B. Li, Legacy archive, Zenodo (2020); https://doi.org/10.5281/zenodo.3333333",
            },
        ],
    }
    links = ingest.extract_repository_links_from_crossref(
        crossref,
        authors=crossref["author"],
        title=crossref["title"][0],
        pub_year=2026,
    )
    ids = {(x["provider"], x["id"]) for x in links}
    assert ids == {
        ("zenodo", "22932908"),
        ("dryad", "10.5061/dryad.xgxd254wx"),
        ("figshare", "88776655"),
    }
    assert all(x["origin"] == "crossref_reference" for x in links)


def test_extract_tabular_from_zip_bounded_files_and_hidden_skip(tmp_path: Path) -> None:
    entries: dict[str, bytes] = {
        ".hidden.csv": b"a,b\n1,2\n",
        ".git/secret.csv": b"a,b\n3,4\n",
        "../traversal.csv": b"evil,1\n",
    }
    for i in range(6):
        entries[f"table_{i}.csv"] = f"x,y\n{i},{i * 2}\n".encode("utf-8")

    zbytes = _make_zip_bytes(entries)
    out_dir = tmp_path / "source_data"
    files, warnings = ingest.extract_tabular_from_zip(
        zbytes,
        out_dir,
        max_extracted_files=3,
    )
    assert len(files) == 3
    assert not any(f["filename"].startswith(".") for f in files)
    assert not (tmp_path / "traversal.csv").exists()
    assert any("max_extracted_files" in w for w in warnings)


def test_fetch_elsevier_cdn_files_probing_early_stop_and_block(tmp_path: Path) -> None:
    pii = "S0092867426012857"
    assert ingest.extract_elsevier_pii({"alternative-id": [pii]}) == pii
    assert ingest.extract_elsevier_pii({"alternative-id": ["not-a-pii"]}) is None

    xlsx_2 = _make_xlsx_bytes({"Table S1": [["id", "val"], [1, 10.5], [2, 20.5]]})
    csv_3 = b"gene,expr\nA,1.2\nB,3.4\n"

    seen_urls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        seen_urls.append(f"{request.method} {url}")
        if url.endswith(f"{pii}-mmc2.xlsx"):
            if request.method == "HEAD":
                return httpx.Response(200, headers={"content-type": "application/excel", "content-length": str(len(xlsx_2))})
            return httpx.Response(200, content=xlsx_2, headers={"content-type": "application/excel"})
        if url.endswith(f"{pii}-mmc3.csv"):
            if request.method == "HEAD":
                return httpx.Response(200, headers={"content-type": "text/csv", "content-length": str(len(csv_3))})
            return httpx.Response(200, content=csv_3, headers={"content-type": "text/csv"})
        if url.endswith(f"{pii}-mmc4.xlsx"):
            # Oversized file (>80 MB) -> skipped cleanly without counting as miss
            return httpx.Response(200, headers={"content-type": "application/excel", "content-length": str(95 * 1024 * 1024)})
        return httpx.Response(404)

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        files, route = ingest.fetch_elsevier_cdn_files(pii, tmp_path / "source_data", client=client)

    assert route["status"] == "ok"
    assert len(files) == 2
    assert {f["extension"] for f in files} == {".xlsx", ".csv"}
    assert all(f["source_route"] == "elsevier_cdn" for f in files)
    assert any("oversized" in w.lower() for w in route.get("warnings", []))
    # Should stop after 2 consecutive misses at mmc5 & mmc6 (never probing mmc7..mmc12)
    assert not any("mmc7" in u for u in seen_urls)

    # Verify 403 block stops immediately without raising
    def block_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(403, text="Forbidden")

    with httpx.Client(transport=httpx.MockTransport(block_handler)) as client:
        b_files, b_route = ingest.fetch_elsevier_cdn_files(pii, tmp_path / "blocked", client=client)
    assert b_files == []
    assert b_route["status"] == "blocked"


def test_fetch_datacite_reverse_repo_links_filters_target_and_ignores_pdb() -> None:
    target_doi = "10.1016/j.cell.2026.10.040"

    def handler(request: httpx.Request) -> httpx.Response:
        if "api.datacite.org/dois" in str(request.url):
            return httpx.Response(
                200,
                json={
                    "data": [
                        {
                            "id": "10.5281/zenodo.24297962",
                            "attributes": {
                                "publisher": "Zenodo",
                                "url": "https://zenodo.org/records/24297962",
                                "relatedIdentifiers": [
                                    {"relatedIdentifier": f"https://doi.org/{target_doi}", "relationType": "IsSupplementTo"}
                                ],
                            },
                        },
                        {
                            # Ignore PDB record even if linked
                            "id": "10.2210/pdb9abc/pdb",
                            "attributes": {
                                "publisher": "Worldwide Protein Data Bank",
                                "relatedIdentifiers": [{"relatedIdentifier": target_doi}],
                            },
                        },
                        {
                            # Ignore unrelated Zenodo record not referencing target_doi
                            "id": "10.5281/zenodo.99999999",
                            "attributes": {
                                "publisher": "Zenodo",
                                "relatedIdentifiers": [{"relatedIdentifier": "10.1016/j.cell.2020.01.001"}],
                            },
                        },
                    ]
                },
            )
        return httpx.Response(404)

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        links, route = ingest.fetch_datacite_reverse_repo_links(target_doi, client=client)

    assert route["status"] == "ok"
    assert len(links) == 1
    assert links[0]["provider"] == "zenodo"
    assert links[0]["id"] == "24297962"
    assert links[0]["origin"] == "datacite_reverse"


def test_fetch_metadata_retries_on_429(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ingest, "_RETRY_BACKOFF_SECONDS", (0.0, 0.0))
    cr_calls = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "api.crossref.org/works/" in url:
            cr_calls["count"] += 1
            if cr_calls["count"] == 1:
                return httpx.Response(429, text="Too Many Requests")
            return httpx.Response(
                200,
                json={"message": {"title": ["Recovered Paper"], "container-title": ["Science"]}},
            )
        if "europepmc/webservices/rest/search" in url:
            return httpx.Response(200, json={"resultList": {"result": []}})
        if "pmc.ncbi.nlm.nih.gov/tools/idconv" in url:
            return httpx.Response(200, json={"records": []})
        return httpx.Response(404)

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        meta = ingest.fetch_metadata("10.1126/science.test429", client=client)

    assert cr_calls["count"] == 2
    assert meta["title"] == "Recovered Paper"


def test_fetch_paper_source_data_science_crossref_ref_and_tabular_quality(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(ingest, "_RETRY_BACKOFF_SECONDS", (0.0, 0.0))
    sci_doi = "10.1126/science.aec6049"
    xlsx_bytes = _make_xlsx_bytes({"Fig2": [["x", "y"]] + [[i, i * 1.5] for i in range(12)]})

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "api.crossref.org/works/" in url:
            return httpx.Response(
                200,
                json={
                    "message": {
                        "title": ["A universal platform for semiconducting hydrogels"],
                        "container-title": ["Science"],
                        "published-online": {"date-parts": [[2026, 12, 3]]},
                        "author": [{"given": "Xin", "family": "Pan"}],
                        "relation": {},
                        "reference": [
                            {"unstructured": "X. Pan et al., Zenodo (2026); https://doi.org/10.5281/zenodo.24301582"}
                        ],
                    }
                },
            )
        if "europepmc/webservices/rest/search" in url:
            return httpx.Response(200, json={"resultList": {"result": []}})
        if "pmc.ncbi.nlm.nih.gov/tools/idconv" in url:
            return httpx.Response(200, json={"records": []})
        if url == "https://zenodo.org/api/records/24301582":
            return httpx.Response(
                200,
                json={
                    "id": 24301582,
                    "files": [
                        {"key": "Fig.2.xlsx", "size": len(xlsx_bytes), "links": {"self": "https://zenodo.org/dl/fig2.xlsx"}}
                    ],
                },
            )
        if url == "https://zenodo.org/dl/fig2.xlsx":
            return httpx.Response(200, content=xlsx_bytes)
        return httpx.Response(404)

    monkeypatch.setattr(
        ingest,
        "_build_client",
        lambda timeout=30.0: httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=True),
    )

    manifest = ingest.fetch_paper_source_data(sci_doi, tmp_path / "sci_test", delay_seconds=0.0)
    assert manifest["source_data_status"] == "downloaded"
    assert manifest["file_count"] == 1
    assert manifest["files"][0]["source_route"] == "zenodo"
    assert manifest["tabular_quality"]["has_quantitative_tables"] is True
    assert manifest["tabular_quality"]["sampled_numeric_cells"] >= 20
