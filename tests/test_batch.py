"""Unit tests for batch discovery, Crossref notice filtering, resume, budget caps, and triage export."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from paper_lint import batch, cli, db

SAMPLE_PUBMED_XML = """<?xml version="1.0" ?>
<PubmedArticleSet>
  <PubmedArticle>
    <MedlineCitation>
      <PMID>41000001</PMID>
      <Article>
        <Journal><JournalIssue><PubDate><Year>2026</Year><Month>Nov</Month><Day>20</Day></PubDate></JournalIssue></Journal>
        <ArticleTitle>Structural basis of membrane transport</ArticleTitle>
        <AuthorList>
          <Author><AffiliationInfo><Affiliation>Department of Biology, ETH Zurich, Switzerland.</Affiliation></AffiliationInfo></Author>
          <Author><AffiliationInfo><Affiliation>Department of Biology, Stanford University, USA.</Affiliation></AffiliationInfo></Author>
        </AuthorList>
      </Article>
    </MedlineCitation>
    <PubmedData>
      <ArticleIdList>
        <ArticleId IdType="doi">10.1038/s41586-026-99001-1</ArticleId>
      </ArticleIdList>
    </PubmedData>
  </PubmedArticle>
  <PubmedArticle>
    <MedlineCitation>
      <PMID>41000002</PMID>
      <Article>
        <Journal><JournalIssue><PubDate><Year>2026</Year><Month>Oct</Month><Day>05</Day></PubDate></JournalIssue></Journal>
        <ArticleTitle>International collaboration across three institutes</ArticleTitle>
        <AuthorList>
          <Author><AffiliationInfo><Affiliation>MIT, Cambridge, MA, USA.</Affiliation></AffiliationInfo></Author>
          <Author><AffiliationInfo><Affiliation>Max Planck Institute, Munich, Germany.</Affiliation></AffiliationInfo></Author>
          <Author><AffiliationInfo><Affiliation>University of Oxford, Oxford, UK.</Affiliation></AffiliationInfo></Author>
        </AuthorList>
      </Article>
    </MedlineCitation>
    <PubmedData>
      <ArticleIdList>
        <ArticleId IdType="doi">10.1038/s41586-026-99002-2</ArticleId>
      </ArticleIdList>
    </PubmedData>
  </PubmedArticle>
</PubmedArticleSet>
"""


def test_parse_pubmed_articles_xml() -> None:
    recs = batch.parse_pubmed_articles_xml(SAMPLE_PUBMED_XML)
    assert len(recs) == 2
    assert recs[0]["doi"] == "10.1038/s41586-026-99001-1"
    assert recs[0]["pub_date"] == "2026-11-20"
    assert recs[0]["first_affiliations"] == ["Department of Biology, ETH Zurich, Switzerland."]
    assert recs[0]["last_affiliations"] == ["Department of Biology, Stanford University, USA."]

    assert recs[1]["doi"] == "10.1038/s41586-026-99002-2"
    assert recs[1]["first_affiliations"] == ["MIT, Cambridge, MA, USA."]
    assert recs[1]["last_affiliations"] == ["University of Oxford, Oxford, UK."]
    assert len(recs[1]["institutions_sample"]) == 3


def test_detect_crossref_notice() -> None:
    assert batch.detect_crossref_notice({"title": "Normal paper", "raw": {"crossref": {}}}) is None
    assert batch.detect_crossref_notice({"title": "Author Correction: Foo", "raw": {"crossref": {}}}) is not None
    assert (
        batch.detect_crossref_notice(
            {"title": "Some paper", "raw": {"crossref": {"updated-by": [{"type": "retraction"}]}}}
        )
        is not None
    )
    assert (
        batch.detect_crossref_notice(
            {"title": "Some paper", "raw": {"crossref": {"update-to": [{"type": "correction"}]}}}
        )
        is not None
    )


def test_run_batch_audits_resume_and_triage(tmp_path: Path, monkeypatch: Any) -> None:
    db_path = tmp_path / "test.db"
    db.init_db(db_path)

    batch_dir = tmp_path / "batch"
    batch_dir.mkdir()
    selected = [
        {
            "doi": "10.1038/s41586-026-00001-1",
            "pub_date": "2026-11-20",
            "title": "Already Done Paper",
            "file_count": 5,
            "institutions_sample": ["Institute A"],
        },
        {
            "doi": "10.1038/s41586-026-00002-2",
            "pub_date": "2026-11-18",
            "title": "New High Risk Paper",
            "file_count": 8,
            "institutions_sample": ["Institute B"],
        },
    ]
    (batch_dir / "batch_manifest.json").write_text(
        json.dumps({"selected": selected}),
        encoding="utf-8",
    )

    # Seed paper 1 as already done in DB
    db.create_run(
        id="run_existing",
        doi="10.1038/s41586-026-00001-1",
        model="gpt-4.1",
        status="done",
        db_path=db_path,
    )
    db.update_run(
        "run_existing",
        overall_risk="low",
        verify_exit_code=0,
        total_tokens=1000,
        duration_ms=5000,
        db_path=db_path,
    )

    called_dois: list[str] = []

    def fake_run_audit(doi_or_dir: str, **kwargs: Any) -> dict[str, Any]:
        called_dois.append(doi_or_dir)
        db.create_run(
            id="run_new",
            doi=doi_or_dir,
            model=kwargs["model"],
            status="done",
            audit_dir=str(tmp_path / "audit_new"),
            db_path=kwargs["db_path"],
        )
        db.update_run(
            "run_new",
            overall_risk="high",
            skeptic_ran=True,
            skeptic_verdict="upheld",
            verify_exit_code=0,
            total_tokens=2000,
            duration_ms=8000,
            db_path=kwargs["db_path"],
        )
        return {
            "doi": doi_or_dir,
            "status": "done",
            "overall_risk": "high",
            "skeptic_verdict": "upheld",
            "verify_exit_code": 0,
            "total_tokens": 2000,
            "duration_ms": 8000,
        }

    monkeypatch.setattr(batch, "run_audit", fake_run_audit)

    summary = batch.run_batch_audits(
        batch_dir,
        model="gpt-4.1",
        concurrency=2,
        resume=True,
        sync_pubpeer=False,
        db_path=db_path,
    )

    # Only paper 2 should have been audited; paper 1 skipped via resume
    assert called_dois == ["10.1038/s41586-026-00002-2"]
    assert summary["done"] == 2
    assert summary["high_upheld"] == 1
    assert summary["low"] == 1
    assert Path(summary["csv_path"]).exists()
    triage_md = Path(summary["md_path"]).read_text(encoding="utf-8")
    # High+upheld paper must rank above low paper
    assert triage_md.index("10.1038/s41586-026-00002-2") < triage_md.index("10.1038/s41586-026-00001-1")


def test_triage_ranking_and_signal_class_export(tmp_path: Path) -> None:
    import csv

    db_path = tmp_path / "triage.db"
    db.init_db(db_path)
    batch_dir = tmp_path / "batch_sig"
    batch_dir.mkdir()

    selected = [
        {"doi": "10.1038/s41586-026-10001-1", "pub_date": "2026-11-01", "title": "Low Clean", "file_count": 2},
        {"doi": "10.1038/s41586-026-10002-2", "pub_date": "2026-11-02", "title": "Med Ambiguous", "file_count": 3},
        {"doi": "10.1038/s41586-026-10003-3", "pub_date": "2026-11-03", "title": "Assembly Reclassified", "file_count": 4},
        {"doi": "10.1038/s41586-026-10004-4", "pub_date": "2026-11-04", "title": "Assembly Uncalibrated High", "file_count": 4},
        {"doi": "10.1038/s41586-026-10005-5", "pub_date": "2026-11-05", "title": "Tier 1A Upheld", "file_count": 6},
        {"doi": "10.1038/s41586-026-10006-6", "pub_date": "2026-11-06", "title": "Tier 1B Upheld", "file_count": 5},
        {"doi": "10.1038/s41586-026-10007-7", "pub_date": "2026-11-07", "title": "High Unreviewed", "file_count": 5},
    ]
    specs = [
        ("r1", "10.1038/s41586-026-10001-1", "low", "none", "none", "invariant", None),
        ("r2", "10.1038/s41586-026-10002-2", "medium", "ambiguous", None, "unknown", None),
        ("r3", "10.1038/s41586-026-10003-3", "medium", "systematic_assembly_error", "tier_2", "invariant", "reclassified_assembly_error"),
        ("r4", "10.1038/s41586-026-10004-4", "high", "systematic_assembly_error", "tier_2", "self_harming", None),
        ("r5", "10.1038/s41586-026-10005-5", "high", "selective_or_reuse_signal", "tier_1a", "material", "upheld"),
        ("r6", "10.1038/s41586-026-10006-6", "high", "selective_or_reuse_signal", "tier_1b", "material", "upheld"),
        ("r7", "10.1038/s41586-026-10007-7", "high", "selective_or_reuse_signal", "tier_1b", "unknown", None),
    ]
    for rid, doi, risk, sc, tier, ci, sv in specs:
        db.create_run(id=rid, doi=doi, model="gpt-4.1", status="done", db_path=db_path)
        db.update_run(
            rid,
            overall_risk=risk,
            signal_class=sc,
            evidence_tier=tier,
            conclusion_impact=ci,
            skeptic_ran=bool(sv),
            skeptic_verdict=sv,
            verify_exit_code=0,
            total_tokens=1500,
            duration_ms=5000,
            db_path=db_path,
        )

    summary = batch.export_batch_triage(batch_dir, selected, model="gpt-4.1", db_path=db_path)
    assert summary["high_upheld"] == 2
    assert summary["integrity_high_upheld"] == 2
    assert summary["tier_1a"] == 1
    assert summary["tier_1b"] == 2
    assert summary["tier_2"] == 2
    assert summary["assembly_error"] == 2
    assert summary["medium"] == 1
    assert summary["low"] == 1

    # Check CSV columns & strict ordering: tier_1a (upheld) > tier_1b (upheld) > other high > tier_2/assembly > medium > low
    with Path(summary["csv_path"]).open("r", encoding="utf-8-sig", newline="") as f:
        csv_rows = list(csv.DictReader(f))
    assert "evidence_tier" in csv_rows[0]
    assert "signal_class" in csv_rows[0]
    assert "conclusion_impact" in csv_rows[0]
    ordered_dois = [r["doi"] for r in csv_rows]
    assert ordered_dois[0] == "10.1038/s41586-026-10005-5"  # tier_1a upheld
    assert ordered_dois[1] == "10.1038/s41586-026-10006-6"  # tier_1b upheld
    assert ordered_dois[2] == "10.1038/s41586-026-10007-7"  # other high
    assert set(ordered_dois[3:5]) == {"10.1038/s41586-026-10003-3", "10.1038/s41586-026-10004-4"}  # tier_2 / assembly
    assert ordered_dois[5] == "10.1038/s41586-026-10002-2"  # medium
    assert ordered_dois[6] == "10.1038/s41586-026-10001-1"  # low
    assert csv_rows[0]["evidence_tier"] == "tier_1a"
    assert csv_rows[0]["signal_class"] == "selective_or_reuse_signal"
    assert csv_rows[0]["conclusion_impact"] == "material"

    triage_md = Path(summary["md_path"]).read_text(encoding="utf-8")
    assert "Integrity High (Upheld): 2" in triage_md
    assert "Tier 1A: 1" in triage_md
    assert "Tier 1B: 2" in triage_md
    assert "Tier 2: 2" in triage_md
    assert "Assembly Error: 2" in triage_md
    assert "| Tier |" in triage_md
    assert "Signal Class" in triage_md
    assert "selective_or_reuse_signal" in triage_md
    assert "systematic_assembly_error" in triage_md


def test_swarm_commit_audit_and_skeptic_persists_signal_class(tmp_path: Path, monkeypatch: Any) -> None:
    db_path = tmp_path / "swarm.db"
    db.init_db(db_path)
    batch_dir = tmp_path / "batch_swarm"
    batch_dir.mkdir()
    (batch_dir / "batch_manifest.json").write_text(
        json.dumps({"selected": [{"doi": "10.1038/s41586-026-20001-1", "pub_date": "2026-11-10", "title": "Test"}]}),
        encoding="utf-8",
    )

    run_id = "swarm_test_run"
    audit_dir = tmp_path / "runs" / run_id
    audit_dir.mkdir(parents=True)
    blind_dir = tmp_path / "data" / "blind" / run_id
    blind_dir.mkdir(parents=True)
    monkeypatch.setattr(db, "PROJECT_ROOT", tmp_path)

    audit_payload = {
        "overall_risk": "high",
        "signal_class": "selective_or_reuse_signal",
        "evidence_tier": "tier_1a",
        "conclusion_impact": "invariant",
        "stages_completed": [1, 2, 3, 4, 5, 6],
        "findings": [],
    }
    (audit_dir / "audit.json").write_text(json.dumps(audit_payload), encoding="utf-8")

    db.create_run(
        id=run_id,
        doi="10.1038/s41586-026-20001-1",
        model="swarm-test",
        status="auditing",
        audit_dir=str(audit_dir),
        db_path=db_path,
    )

    monkeypatch.setattr(
        batch,
        "run_deterministic_gate",
        lambda _adir, _bdir: {
            "passed": True,
            "verify_exit_code": 0,
            "verify_stdout": "OK",
            "verify_stderr": "",
            "errors": [],
            "duration_ms": 120,
            "audit_data": audit_payload,
        },
    )

    commit_res = batch.swarm_commit_audit(batch_dir, run_id=run_id, model="swarm-test", db_path=db_path)
    assert commit_res["passed"] is True
    assert commit_res["needs_skeptic"] is True
    assert commit_res["signal_class"] == "selective_or_reuse_signal"
    assert commit_res["evidence_tier"] == "tier_1a"
    assert commit_res["conclusion_impact"] == "invariant"

    mid_run = db.get_run(run_id, db_path=db_path)
    assert mid_run["signal_class"] == "selective_or_reuse_signal"
    assert mid_run["evidence_tier"] == "tier_1a"
    assert mid_run["conclusion_impact"] == "invariant"

    # Now Skeptic reclassifies as systematic_assembly_error -> forces tier_2 + medium
    skeptic_payload = {
        "verdict": "reclassified_assembly_error",
        "signal_class": "systematic_assembly_error",
        "conclusion_impact": "invariant",
        "summary": "Whole-column top-to-bottom reversal with invariant peak",
    }
    (audit_dir / "skeptic.json").write_text(json.dumps(skeptic_payload), encoding="utf-8")

    sk_res = batch.swarm_commit_skeptic(batch_dir, run_id=run_id, model="swarm-test", db_path=db_path)
    assert sk_res["committed"] is True
    assert sk_res["verdict"] == "reclassified_assembly_error"
    assert sk_res["overall_risk"] == "medium"
    assert sk_res["signal_class"] == "systematic_assembly_error"
    assert sk_res["evidence_tier"] == "tier_2"

    final_run = db.get_run(run_id, db_path=db_path)
    assert final_run["status"] == "done"
    assert final_run["overall_risk"] == "medium"
    assert final_run["signal_class"] == "systematic_assembly_error"
    assert final_run["evidence_tier"] == "tier_2"
    assert final_run["conclusion_impact"] == "invariant"
    assert final_run["skeptic_verdict"] == "reclassified_assembly_error"

    updated_audit = json.loads((audit_dir / "audit.json").read_text(encoding="utf-8"))
    assert updated_audit["overall_risk"] == "medium"
    assert updated_audit["signal_class"] == "systematic_assembly_error"
    assert updated_audit["evidence_tier"] == "tier_2"
    assert updated_audit["skeptic_review"]["verdict"] == "reclassified_assembly_error"


def _make_pubmed_xml(articles: list[tuple[str, str, str, list[str]]]) -> str:
    items = []
    for pmid, doi, title, affs in articles:
        authors_xml = "\n".join(
            f"          <Author><AffiliationInfo><Affiliation>{aff}</Affiliation></AffiliationInfo></Author>"
            for aff in affs
        )
        items.append(
            f"""  <PubmedArticle>
    <MedlineCitation>
      <PMID>{pmid}</PMID>
      <Article>
        <Journal><JournalIssue><PubDate><Year>2026</Year><Month>Nov</Month><Day>15</Day></PubDate></JournalIssue></Journal>
        <ArticleTitle>{title}</ArticleTitle>
        <AuthorList>
{authors_xml}
        </AuthorList>
      </Article>
    </MedlineCitation>
    <PubmedData>
      <ArticleIdList>
        <ArticleId IdType="doi">{doi}</ArticleId>
      </ArticleIdList>
    </PubmedData>
  </PubmedArticle>"""
        )
    return '<?xml version="1.0" ?>\n<PubmedArticleSet>\n' + "\n".join(items) + "\n</PubmedArticleSet>"


def test_discover_journal_candidates_global_default_and_optional_filters() -> None:
    class FakeResp:
        def __init__(self, *, json_data: Any = None, text: str = "") -> None:
            self._json = json_data
            self.text = text

        def raise_for_status(self) -> None:
            return None

        def json(self) -> Any:
            return self._json

    class FakeClient:
        def __init__(self, xml_by_journal: dict[str, str]) -> None:
            self.terms: list[str] = []
            self.xml_by_journal = xml_by_journal
            self._last_journal = ""

        def get(self, _url: str, params: dict[str, Any] | None = None) -> FakeResp:
            term = (params or {}).get("term", "")
            self.terms.append(term)
            for j in self.xml_by_journal:
                if f'"{j}"[Journal]' in term:
                    self._last_journal = j
                    break
            return FakeResp(json_data={"esearchresult": {"idlist": ["42000001", "42000002"]}})

        def post(self, _url: str, data: dict[str, Any] | None = None) -> FakeResp:
            return FakeResp(text=self.xml_by_journal[self._last_journal])

    xml_map = {
        "Science": _make_pubmed_xml(
            [
                ("42000001", "10.1126/science.adx1234", "Perovskite interface", ["ETH Zurich, Switzerland."]),
                ("42000002", "10.1126/science.adx5678", "Author Correction: Oops", ["MIT, USA."]),
            ]
        ),
        "Cell": _make_pubmed_xml(
            [
                (
                    "42000011",
                    "10.1016/j.cell.2026.05.001",
                    "Immune circuit",
                    ["MIT, Cambridge, USA.", "University of Tokyo, Japan."],
                ),
                (
                    "42000012",
                    "10.1016/j.cell.2026.05.002",
                    "Metabolic switch",
                    ["University of Oxford, UK.", "ETH Zurich, Switzerland."],
                ),
            ]
        ),
        "Nature": _make_pubmed_xml(
            [
                ("42000021", "10.1038/s41586-026-88888-1", "Main Nature article", ["Stanford University, USA."]),
                ("42000022", "10.1038/s41467-026-88888-2", "Subjournal DOI leaked", ["Stanford University, USA."]),
            ]
        ),
    }
    client = FakeClient(xml_map)

    # Global default: no [Affiliation] filter applied
    sci = batch.discover_journal_candidates(journal="Science", exclude_eval=False, client=client)  # type: ignore[arg-type]
    assert len(sci) == 1
    assert sci[0]["doi"] == "10.1126/science.adx1234"
    assert sci[0]["journal"] == "Science"
    assert '"Science"[Journal]' in client.terms[-1]
    assert "[Affiliation]" not in client.terms[-1]

    # Multi-journal Cell global discovery returns both articles
    cell_all = batch.discover_journal_candidates(journal="Cell", exclude_eval=False, client=client)  # type: ignore[arg-type]
    assert len(cell_all) == 2
    assert "[Affiliation]" not in client.terms[-1]

    # Optional standard PubMed bibliometric filter (country + author_role="last")
    cell_filtered = batch.discover_journal_candidates(
        journal="Cell",
        country="Switzerland",
        author_role="last",
        exclude_eval=False,
        client=client,  # type: ignore[arg-type]
    )
    assert len(cell_filtered) == 1
    assert cell_filtered[0]["doi"] == "10.1016/j.cell.2026.05.002"
    assert '"Switzerland"[Affiliation]' in client.terms[-1]

    # Nature main journal keeps only 10.1038/s41586-*
    nat = batch.discover_journal_candidates(journal="Nature", exclude_eval=False, client=client)  # type: ignore[arg-type]
    assert len(nat) == 1
    assert nat[0]["doi"] == "10.1038/s41586-026-88888-1"
    assert '"Nature"[Journal]' in client.terms[-1]


def test_fetch_batch_papers_uses_unified_fetcher_and_max_candidates(tmp_path: Path, monkeypatch: Any) -> None:
    db_path = tmp_path / "multi_journal.db"
    db.init_db(db_path)
    monkeypatch.setattr(db, "PROJECT_ROOT", tmp_path)

    candidates = [
        {"doi": "10.1016/j.cell.2026.01.001", "pub_date": "2026-10-01", "title": "Cell Mendeley Paper", "journal": "Cell"},
        {"doi": "10.1126/science.ady0001", "pub_date": "2026-09-20", "title": "Science Retracted Paper", "journal": "Science"},
        {"doi": "10.1126/science.ady0002", "pub_date": "2026-09-10", "title": "Science No Data Paper", "journal": "Science"},
        {"doi": "10.1126/science.ady0003", "pub_date": "2026-09-01", "title": "Should Not Be Probed", "journal": "Science"},
    ]

    called: list[str] = []

    def fake_fetch_paper(doi: str, out_dir: Path | str, **_kwargs: Any) -> dict[str, Any]:
        called.append(doi)
        out = Path(out_dir)
        (out / "source_data").mkdir(parents=True, exist_ok=True)
        if doi == "10.1016/j.cell.2026.01.001":
            meta = {"doi": doi, "title": "Cell Mendeley Paper", "journal": "Cell", "authors": [], "raw": {"crossref": {}}}
            (out / "metadata.json").write_text(json.dumps(meta), encoding="utf-8")
            manifest = {
                "doi": doi,
                "title": "Cell Mendeley Paper",
                "journal": "Cell",
                "published_date": "2026-10-01",
                "source_data_status": "downloaded",
                "file_count": 2,
                "files": [
                    {"filename": "DataS1.xlsx", "source_route": "mendeley_data"},
                    {"filename": "DataS2.csv", "source_route": "mendeley_data"},
                ],
                "routes_tried": [
                    {"route": "europe_pmc_suppl", "status": "no_tabular_files", "files_added": 0},
                    {"route": "mendeley_data", "status": "ok", "files_added": 2},
                ],
            }
        elif doi == "10.1126/science.ady0001":
            meta = {
                "doi": doi,
                "title": "Science Retracted Paper",
                "journal": "Science",
                "authors": [],
                "raw": {"crossref": {"updated-by": [{"type": "retraction"}]}},
            }
            (out / "metadata.json").write_text(json.dumps(meta), encoding="utf-8")
            manifest = {
                "doi": doi,
                "title": "Science Retracted Paper",
                "journal": "Science",
                "source_data_status": "downloaded",
                "file_count": 1,
                "files": [{"filename": "S1.xlsx", "source_route": "dryad"}],
                "routes_tried": [{"route": "dryad", "status": "ok", "files_added": 1}],
            }
        else:
            meta = {"doi": doi, "title": "Science No Data Paper", "journal": "Science", "authors": [], "raw": {"crossref": {}}}
            (out / "metadata.json").write_text(json.dumps(meta), encoding="utf-8")
            manifest = {
                "doi": doi,
                "title": "Science No Data Paper",
                "journal": "Science",
                "source_data_status": "no_source_data_found",
                "file_count": 0,
                "files": [],
                "routes_tried": [{"route": "europe_pmc", "status": "no_pmcid", "files_added": 0}],
            }
        (out / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        return manifest

    monkeypatch.setattr(batch, "fetch_paper_source_data", fake_fetch_paper)

    batch_dir = tmp_path / "batches" / "science_probe"
    res = batch.fetch_batch_papers(
        candidates,
        batch_dir=batch_dir,
        target_count=10,
        max_candidates=3,
        journal="Science",
        delay_seconds=0.0,
        db_path=db_path,
    )

    # Strictly respected max_candidates=3 (4th candidate untouched)
    assert called == [
        "10.1016/j.cell.2026.01.001",
        "10.1126/science.ady0001",
        "10.1126/science.ady0002",
    ]
    assert res["probed_count"] == 3
    assert res["selected_count"] == 1
    assert res["skipped_count"] == 2
    assert res["provider_counts"] == {"mendeley_data": 1}
    assert res["hit_rate"] == round(1 / 3, 4)
    assert res["selected"][0]["source_providers"] == ["mendeley_data"]
    assert res["selected"][0]["source_data_status"] == "downloaded"
    assert res["skipped"][0]["reason"].startswith("crossref_updated_by:retraction")
    assert res["skipped"][1]["reason"] == "no_source_data"
    assert res["skipped"][1]["source_data_status"] == "no_source_data_found"

    # CLI flags parse cleanly and default to global unbiased discovery
    parser = cli.build_parser()
    parsed = parser.parse_args(
        [
            "batch",
            "--name",
            "science_probe",
            "--journal",
            "Science",
            "--days",
            "365",
            "--max-candidates",
            "30",
            "--count",
            "30",
            "--fetch-only",
            "--max-budget-usd",
            "1000",
            "--budget-since",
            "2026-12-07T10:00:00Z",
            "--input-price-per-m",
            "4.0",
            "--output-price-per-m",
            "15.0",
        ]
    )
    assert parsed.journal == "Science"
    assert parsed.country is None
    assert parsed.affiliation is None
    assert parsed.author_role == "any"
    assert parsed.fetch_only is True
    assert parsed.max_candidates == 30
    assert parsed.count == 30
    assert parsed.max_budget_usd == 1000.0
    assert parsed.budget_since == "2026-12-07T10:00:00Z"
    assert parsed.input_price_per_m == 4.0
    assert parsed.output_price_per_m == 15.0


def test_estimate_tokens_cost_usd_and_sum_tokens_since(tmp_path: Path) -> None:
    # 1.25M prompt * $4/M = $5.00, 30k completion * $15/M = $0.45 => $5.45
    assert batch.estimate_tokens_cost_usd(1_250_000, 30_000) == pytest.approx(5.45)
    assert batch.estimate_tokens_cost_usd(0, 0) == 0.0
    assert batch.estimate_tokens_cost_usd(
        1_000_000, 1_000_000, input_price_per_m=2.0, output_price_per_m=10.0
    ) == pytest.approx(12.0)

    db_path = tmp_path / "budget_sum.db"
    db.init_db(db_path)

    # Older run before cutoff
    r_old = db.create_run(
        id="r_old",
        doi="10.1126/science.old0001",
        model="gpt-4.1",
        status="done",
        started_at="2026-12-07T08:00:00+00:00",
        db_path=db_path,
    )
    db.update_run(r_old["id"], prompt_tokens=500_000, completion_tokens=10_000, total_tokens=510_000, db_path=db_path)

    # Newer run at exact cutoff (stored with +00:00 while query uses Z!)
    r_new = db.create_run(
        id="r_new",
        doi="10.1126/science.new0001",
        model="gpt-4.1",
        status="done",
        started_at="2026-12-07T10:00:00+00:00",
        db_path=db_path,
    )
    db.update_run(r_new["id"], prompt_tokens=1_000_000, completion_tokens=20_000, total_tokens=1_020_000, db_path=db_path)

    pt, ct = batch.sum_tokens_since("2026-12-07T10:00:00Z", model="gpt-4.1", db_path=db_path)
    assert (pt, ct) == (1_000_000, 20_000)


def test_budget_circuit_breaker_in_run_batch_audits(tmp_path: Path, monkeypatch: Any) -> None:
    db_path = tmp_path / "budget_audits.db"
    db.init_db(db_path)
    batch_dir = tmp_path / "batch_budget"
    batch_dir.mkdir()

    selected = [
        {"doi": f"10.1126/science.bud000{i}", "pub_date": "2026-11-01", "title": f"Paper {i}", "file_count": 2}
        for i in range(1, 6)
    ]
    (batch_dir / "batch_manifest.json").write_text(json.dumps({"selected": selected}), encoding="utf-8")

    # Prior batch spend since shared budget_since = $4.00 (1M prompt tokens)
    r_prev = db.create_run(
        id="prior_batch_run",
        doi="10.1016/j.cell.2026.00.001",
        model="gpt-4.1",
        status="done",
        started_at="2026-12-07T10:05:00+00:00",
        db_path=db_path,
    )
    db.update_run(r_prev["id"], prompt_tokens=1_000_000, completion_tokens=0, total_tokens=1_000_000, db_path=db_path)

    audited_dois: list[str] = []

    def fake_run_audit(doi: str, **kwargs: Any) -> dict[str, Any]:
        audited_dois.append(doi)
        # Each paper costs $4.00 (1M prompt tokens) -> after 2 papers total = $4 + $8 = $12 >= $10 cap
        rid = f"run_{len(audited_dois)}"
        db.create_run(
            id=rid,
            doi=doi,
            model=kwargs["model"],
            status="done",
            started_at="2026-12-07T10:10:00+00:00",
            db_path=kwargs["db_path"],
        )
        db.update_run(
            rid,
            overall_risk="low",
            verify_exit_code=0,
            prompt_tokens=1_000_000,
            completion_tokens=0,
            total_tokens=1_000_000,
            duration_ms=1000,
            db_path=kwargs["db_path"],
        )
        return {
            "doi": doi,
            "status": "done",
            "overall_risk": "low",
            "verify_exit_code": 0,
            "prompt_tokens": 1_000_000,
            "completion_tokens": 0,
            "total_tokens": 1_000_000,
            "duration_ms": 1000,
        }

    monkeypatch.setattr(batch, "run_audit", fake_run_audit)

    summary = batch.run_batch_audits(
        batch_dir,
        model="gpt-4.1",
        concurrency=1,
        sync_pubpeer=False,
        max_budget_usd=10.0,
        budget_since="2026-12-07T10:00:00Z",
        db_path=db_path,
    )

    assert summary["budget_stop_triggered"] is True
    assert summary["max_budget_usd"] == 10.0
    assert summary["estimated_cost_usd"] >= 10.0
    # Started at $4.00; paper 1 -> $8.00; paper 2 -> $12.00 (>= $10 cap); papers 3, 4, 5 skipped!
    assert len(audited_dois) == 2
    assert summary["budget_skipped"] == 3


def test_budget_circuit_breaker_in_run_batch_streaming(tmp_path: Path, monkeypatch: Any) -> None:
    db_path = tmp_path / "budget_stream.db"
    db.init_db(db_path)
    monkeypatch.setattr(db, "PROJECT_ROOT", tmp_path)

    candidates = [
        {"doi": f"10.1016/j.cell.2026.02.00{i}", "pub_date": "2026-11-01", "title": f"Cell {i}", "journal": "Cell"}
        for i in range(1, 6)
    ]

    fetched_dois: list[str] = []
    audited_dois: list[str] = []

    def fake_fetch(doi: str, out_dir: Path | str, **_kwargs: Any) -> dict[str, Any]:
        fetched_dois.append(doi)
        out = Path(out_dir)
        (out / "source_data").mkdir(parents=True, exist_ok=True)
        (out / "metadata.json").write_text(
            json.dumps({"doi": doi, "title": doi, "journal": "Cell", "authors": []}),
            encoding="utf-8",
        )
        m = {
            "doi": doi,
            "title": doi,
            "journal": "Cell",
            "source_data_status": "downloaded",
            "file_count": 1,
            "files": [{"filename": "S1.xlsx", "source_route": "mendeley_data"}],
            "routes_tried": [{"route": "mendeley_data", "status": "ok", "files_added": 1}],
        }
        (out / "manifest.json").write_text(json.dumps(m), encoding="utf-8")
        return m

    def fake_run_audit(doi: str, **kwargs: Any) -> dict[str, Any]:
        audited_dois.append(doi)
        # Each paper costs $6.00 (1.5M prompt tokens) -> cap $5.00 tripped right after paper 1!
        rid = f"srun_{len(audited_dois)}"
        db.create_run(
            id=rid,
            doi=doi,
            model=kwargs["model"],
            status="done",
            db_path=kwargs["db_path"],
        )
        db.update_run(
            rid,
            overall_risk="low",
            verify_exit_code=0,
            prompt_tokens=1_500_000,
            completion_tokens=0,
            total_tokens=1_500_000,
            duration_ms=500,
            db_path=kwargs["db_path"],
        )
        return {
            "doi": doi,
            "status": "done",
            "overall_risk": "low",
            "verify_exit_code": 0,
            "prompt_tokens": 1_500_000,
            "completion_tokens": 0,
            "total_tokens": 1_500_000,
            "duration_ms": 500,
        }

    monkeypatch.setattr(batch, "fetch_paper_source_data", fake_fetch)
    monkeypatch.setattr(batch, "run_audit", fake_run_audit)

    batch_dir = tmp_path / "batches" / "cell_stream_cap"
    summary = batch.run_batch_streaming(
        candidates,
        batch_dir=batch_dir,
        target_count=5,
        delay_seconds=0.0,
        model="gpt-4.1",
        concurrency=1,
        sync_pubpeer=False,
        max_budget_usd=5.0,
        db_path=db_path,
    )

    assert summary["budget_stop_triggered"] is True
    assert summary["max_budget_usd"] == 5.0
    assert summary["estimated_cost_usd"] >= 5.0
    assert len(audited_dois) == 1
    assert len(audited_dois) < len(candidates)
