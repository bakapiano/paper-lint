"""Comprehensive API & SSE tests for the FastAPI Web Portal (`src/paper_lint/web/app.py`)."""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from paper_lint import db, ingest, runner
from paper_lint.web.app import create_app


@pytest.fixture()
def temp_env(tmp_path: Path):
    db_path = tmp_path / "test_paper_lint.db"
    papers_dir = tmp_path / "papers"
    papers_dir.mkdir(parents=True, exist_ok=True)
    db.init_db(db_path)
    app = create_app(db_path=db_path, papers_dir=papers_dir, concurrency=2)
    with TestClient(app) as client:
        yield {
            "client": client,
            "app": app,
            "db_path": db_path,
            "papers_dir": papers_dir,
            "tmp_path": tmp_path,
        }


def _seed_eval_papers(db_path: Path, papers_dir: Path) -> None:
    specs = [
        ("P1", "10.1038/s41586-026-10661-x", "Synthetic Positive Control A", "positive"),
        ("P2", "10.1038/s41586-025-08835-0", "Synthetic Positive Control B", "positive"),
        ("N1", "10.1038/s41586-025-00001-1", "Clean Negative Control Biology", "negative"),
        ("N2", "10.1038/s41586-025-00002-2", "Clean Negative Control Physics", "negative"),
    ]
    for cid, doi, title, label in specs:
        slug = ingest.doi_to_slug(doi)
        sd = papers_dir / slug / "source_data"
        sd.mkdir(parents=True, exist_ok=True)
        (sd / "data_01.csv").write_text("x,y\n1,2\n2,4\n", encoding="utf-8")
        db.upsert_paper(
            {
                "doi": doi,
                "slug": slug,
                "title": title,
                "journal": "Nature",
                "pub_date": "2025-09-01",
                "pubpeer_url": f"https://pubpeer.com/search?q={doi}",
                "source_data_dir": str(sd),
                "file_count": 1,
                "eval_case_id": cid,
                "eval_label": label,
            },
            db_path=db_path,
        )


def test_index_serves_html_with_all_four_tabs(temp_env):
    client: TestClient = temp_env["client"]
    resp = client.get("/")
    assert resp.status_code == 200
    assert "text/html" in resp.headers["content-type"]
    html = resp.text
    for expected in ("Dashboard", "Live Runs", "Audit Inspector", "Eval Matrix", "Signal, Not Verdict"):
        assert expected in html


def test_api_models_proxies_runner(temp_env, monkeypatch):
    client: TestClient = temp_env["client"]
    default_model = runner.DEFAULT_MODEL
    monkeypatch.setattr(
        runner,
        "list_available_models",
        lambda base_url=None: [default_model, "gpt-4.1-mini", "claude-sonnet-4"],
    )
    resp = client.get("/api/models")
    assert resp.status_code == 200
    data = resp.json()
    assert data["models"] == [default_model, "gpt-4.1-mini", "claude-sonnet-4"]
    assert data["default"] == default_model
    assert "base_url" in data


def test_dashboard_and_papers_real_sqlite(temp_env):
    client: TestClient = temp_env["client"]
    db_path: Path = temp_env["db_path"]
    papers_dir: Path = temp_env["papers_dir"]
    _seed_eval_papers(db_path, papers_dir)

    # P1 -> high (HIT), P2 -> low (MISS), N1 -> low (CLEAN), N2 -> high (FP)
    r1 = db.create_run(doi="10.1038/s41586-026-10661-x", model="gpt-4.1", status="done", db_path=db_path)
    db.update_run(
        r1["id"],
        overall_risk="high",
        verify_exit_code=0,
        prompt_tokens=1000,
        completion_tokens=400,
        total_tokens=1400,
        duration_ms=12000,
        db_path=db_path,
    )
    r2 = db.create_run(doi="10.1038/s41586-025-08835-0", model="gpt-4.1", status="done", db_path=db_path)
    db.update_run(
        r2["id"],
        overall_risk="low",
        verify_exit_code=0,
        prompt_tokens=800,
        completion_tokens=200,
        total_tokens=1000,
        duration_ms=8000,
        db_path=db_path,
    )
    r3 = db.create_run(doi="10.1038/s41586-025-00001-1", model="gpt-4.1", status="done", db_path=db_path)
    db.update_run(
        r3["id"],
        overall_risk="low",
        verify_exit_code=0,
        prompt_tokens=600,
        completion_tokens=150,
        total_tokens=750,
        duration_ms=6000,
        db_path=db_path,
    )
    r4 = db.create_run(doi="10.1038/s41586-025-00002-2", model="gpt-4.1-mini", status="done", db_path=db_path)
    db.update_run(
        r4["id"],
        overall_risk="high",
        verify_exit_code=1,
        prompt_tokens=500,
        completion_tokens=250,
        total_tokens=750,
        duration_ms=10000,
        db_path=db_path,
    )

    dash = client.get("/api/dashboard")
    assert dash.status_code == 200
    d = dash.json()
    assert d["total_papers"] == 4
    assert d["total_runs"] == 4
    assert d["completed_runs"] == 4
    assert d["risk_counts"]["high"] == 2
    assert d["risk_counts"]["low"] == 2
    assert d["eval_positive_recall"] == pytest.approx(0.5)
    assert d["eval_negative_fpr"] == pytest.approx(0.5)
    assert d["verify_pass_rate"] == pytest.approx(0.75)
    assert d["total_prompt_tokens"] == 2900
    assert d["total_completion_tokens"] == 1000
    assert d["total_tokens"] == 3900
    assert d["tokens"] == {"prompt": 2900, "completion": 1000, "total": 3900}
    assert len(d["by_model"]) == 2

    papers_resp = client.get("/api/papers")
    assert papers_resp.status_code == 200
    plist = papers_resp.json()["papers"]
    assert len(plist) == 4
    p1 = next(p for p in plist if p["eval_case_id"] == "P1")
    assert p1["latest_run_id"] == r1["id"]
    assert p1["latest_risk"] == "high"
    assert p1["latest_verify_exit_code"] == 0
    assert p1["latest_total_tokens"] == 1400


def test_runs_list_filters_and_detail_artifacts(temp_env):
    client: TestClient = temp_env["client"]
    db_path: Path = temp_env["db_path"]
    papers_dir: Path = temp_env["papers_dir"]
    tmp_path: Path = temp_env["tmp_path"]
    _seed_eval_papers(db_path, papers_dir)

    audit_dir = tmp_path / "audit_run_01"
    audit_dir.mkdir(parents=True, exist_ok=True)
    audit_payload = {
        "overall_risk": "high",
        "stages_completed": [1, 2, 3, 4, 5, 6],
        "summary": "24 digit discrepancies detected",
        "findings": [
            {
                "id": "F001",
                "severity": "high",
                "category": "surgical_digit_edit",
                "title": "Digit shift toward 1.0",
                "files": ["file_01.xlsx"],
                "sheets": ["Fig1c"],
                "coordinates": ["Q27", "EC27"],
                "evidence": {"summary": "Binomial p=1.19e-7", "metrics": {"binom_p": 1.19e-7}},
                "benign_check": {"hypotheses_tested": ["rounding"], "ruled_out": True, "notes": "Delta too large"},
            }
        ],
    }
    skeptic_payload = {
        "verdict": "upheld",
        "all_high_disproved": False,
        "revised_overall_risk": "high",
        "summary": "All signals upheld",
        "challenges": [
            {
                "finding_id": "F001",
                "benign_hypothesis": "Export rounding",
                "test_result": "Ruled out quantitatively",
                "disproved": False,
            }
        ],
    }
    (audit_dir / "audit.json").write_text(json.dumps(audit_payload), encoding="utf-8")
    (audit_dir / "skeptic.json").write_text(json.dumps(skeptic_payload), encoding="utf-8")
    (audit_dir / "report.md").write_text("# Lint Report\n\n| Col | Val |\n|---|---|\n| p | 1e-7 |\n", encoding="utf-8")
    (audit_dir / "verify.py").write_text("print('verified ok')\n", encoding="utf-8")
    (audit_dir / "blind_map.json").write_text(json.dumps({"blind_mode": True, "files": {}}), encoding="utf-8")

    run = db.create_run(
        doi="10.1038/s41586-026-10661-x",
        model="gpt-4.1",
        status="done",
        audit_dir=str(audit_dir),
        db_path=db_path,
    )
    db.update_run(
        run["id"],
        overall_risk="high",
        verify_exit_code=0,
        verify_stdout="verified ok\n",
        skeptic_ran=True,
        skeptic_verdict="upheld",
        db_path=db_path,
    )
    db.append_event(run["id"], "stage_change", turn=1, stage="Stage 1", payload={"stage": "Stage 1"}, db_path=db_path)

    r_other = db.create_run(doi="10.1038/s41586-025-00001-1", model="gpt-4.1-mini", status="failed", db_path=db_path)

    # Filter tests
    assert len(client.get("/api/runs").json()["runs"]) == 2
    assert len(client.get("/api/runs?model=gpt-4.1").json()["runs"]) == 1
    assert len(client.get("/api/runs?status=failed").json()["runs"]) == 1
    assert len(client.get("/api/runs?doi=10661").json()["runs"]) == 1
    assert client.get("/api/runs?doi=10661").json()["runs"][0]["id"] == run["id"]
    assert client.get("/api/runs?status=failed").json()["runs"][0]["id"] == r_other["id"]

    # Detail test
    detail_resp = client.get(f"/api/runs/{run['id']}")
    assert detail_resp.status_code == 200
    detail = detail_resp.json()
    assert detail["run"]["id"] == run["id"]
    assert detail["audit_json"]["overall_risk"] == "high"
    assert detail["skeptic_json"]["verdict"] == "upheld"
    assert "<h1>Lint Report</h1>" in detail["report_html"]
    assert "<table>" in detail["report_html"]
    assert "verified ok" in detail["verify_py"]
    assert detail["paper"]["pubpeer_url"].startswith("https://pubpeer.com/")
    assert len(detail["events"]) == 1

    # 404 for unknown
    assert client.get("/api/runs/nonexistent_run").status_code == 404


def test_create_run_fetches_and_runs_in_background(temp_env, monkeypatch):
    client: TestClient = temp_env["client"]
    db_path: Path = temp_env["db_path"]

    fetched_calls: list[str] = []
    audit_done = threading.Event()

    def fake_fetch(doi: str, out_dir: Path | str, **_kwargs: Any) -> dict[str, Any]:
        fetched_calls.append(doi)
        out = Path(out_dir)
        sd = out / "source_data"
        sd.mkdir(parents=True, exist_ok=True)
        (sd / "sample.csv").write_text("a,b\n1,2\n", encoding="utf-8")
        meta = {"doi": doi, "title": "Fetched Paper", "journal": "Nature", "authors": []}
        (out / "metadata.json").write_text(json.dumps(meta), encoding="utf-8")
        return {
            "doi": doi,
            "doi_slug": ingest.doi_to_slug(doi),
            "title": "Fetched Paper",
            "journal": "Nature",
            "published_date": "2026-01-01",
            "pubpeer_search_url": ingest.pubpeer_search_url(doi),
            "file_count": 1,
        }

    def fake_run_audit(doi_or_dir, *, model, run_id, event_callback=None, db_path=None, **_kwargs):
        ev = db.append_event(run_id, "stage_change", turn=1, stage="Stage 2", payload={"stage": "Stage 2"}, db_path=db_path)
        if event_callback:
            event_callback(ev)
        updated = db.update_run(
            run_id,
            status="done",
            current_stage="Complete",
            overall_risk="low",
            verify_exit_code=0,
            turns=2,
            prompt_tokens=300,
            completion_tokens=100,
            total_tokens=400,
            duration_ms=250,
            finished_at=db.utc_now_iso(),
            db_path=db_path,
        )
        audit_done.set()
        return updated

    monkeypatch.setattr(ingest, "fetch_nature_source_data", fake_fetch)
    monkeypatch.setattr(runner, "run_audit", fake_run_audit)

    resp = client.post(
        "/api/runs",
        json={"doi": "10.1038/s41586-026-99999-z", "model": "gpt-4.1", "blind_mode": True},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "fetching"
    run_id = body["run_id"]

    assert audit_done.wait(timeout=5.0), "Background audit did not finish in time"
    time.sleep(0.05)

    assert fetched_calls == ["10.1038/s41586-026-99999-z"]
    run_row = db.get_run(run_id, db_path=db_path)
    assert run_row["status"] == "done"
    assert run_row["overall_risk"] == "low"
    assert run_row["total_tokens"] == 400
    paper_row = db.get_paper("10.1038/s41586-026-99999-z", db_path=db_path)
    assert paper_row is not None
    assert paper_row["title"] == "Fetched Paper"


def test_create_eval_batch_queues_selected_cases(temp_env, monkeypatch):
    client: TestClient = temp_env["client"]
    db_path: Path = temp_env["db_path"]
    papers_dir: Path = temp_env["papers_dir"]
    _seed_eval_papers(db_path, papers_dir)

    completed_ids: list[str] = []
    lock = threading.Lock()
    all_done = threading.Event()

    def fake_run_audit(doi_or_dir, *, run_id, db_path=None, **_kwargs):
        db.update_run(run_id, status="done", overall_risk="low", verify_exit_code=0, db_path=db_path)
        with lock:
            completed_ids.append(run_id)
            if len(completed_ids) == 2:
                all_done.set()
        return db.get_run(run_id, db_path=db_path)

    monkeypatch.setattr(runner, "run_audit", fake_run_audit)

    resp = client.post(
        "/api/eval/run",
        json={"model": "gpt-4.1", "blind_mode": True, "case_ids": ["P1", "N1"]},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert len(data["run_ids"]) == 2
    assert {r["case_id"] for r in data["runs"]} == {"P1", "N1"}
    assert all_done.wait(timeout=5.0)


def test_cancel_active_run(temp_env, monkeypatch):
    client: TestClient = temp_env["client"]
    db_path: Path = temp_env["db_path"]
    papers_dir: Path = temp_env["papers_dir"]
    _seed_eval_papers(db_path, papers_dir)

    started = threading.Event()
    finished = threading.Event()

    def blocking_run_audit(doi_or_dir, *, run_id, cancel_event=None, db_path=None, **_kwargs):
        started.set()
        assert cancel_event is not None
        got_cancel = cancel_event.wait(timeout=5.0)
        status = "cancelled" if got_cancel else "done"
        db.update_run(run_id, status=status, finished_at=db.utc_now_iso(), db_path=db_path)
        finished.set()
        return db.get_run(run_id, db_path=db_path)

    monkeypatch.setattr(runner, "run_audit", blocking_run_audit)

    create_resp = client.post(
        "/api/runs",
        json={"doi": "10.1038/s41586-026-10661-x", "model": "gpt-4.1", "blind_mode": True},
    )
    assert create_resp.status_code == 200
    run_id = create_resp.json()["run_id"]
    assert started.wait(timeout=5.0)

    cancel_resp = client.post(f"/api/runs/{run_id}/cancel")
    assert cancel_resp.status_code == 200
    assert cancel_resp.json()["cancelled"] is True

    assert finished.wait(timeout=5.0)
    time.sleep(0.05)
    assert db.get_run(run_id, db_path=db_path)["status"] == "cancelled"
    assert client.post("/api/runs/does_not_exist/cancel").status_code == 404


def test_rerun_verify_executes_real_script(temp_env):
    client: TestClient = temp_env["client"]
    db_path: Path = temp_env["db_path"]
    papers_dir: Path = temp_env["papers_dir"]
    tmp_path: Path = temp_env["tmp_path"]
    _seed_eval_papers(db_path, papers_dir)

    # Passing verify.py
    audit_ok = tmp_path / "audit_verify_ok"
    audit_ok.mkdir(parents=True, exist_ok=True)
    (audit_ok / "verify.py").write_text(
        "import os, pathlib\n"
        "sd = pathlib.Path(os.environ['SOURCE_DATA_DIR'])\n"
        "files = sorted(p.name for p in sd.iterdir())\n"
        "print('VERIFY_OK files=' + ','.join(files))\n",
        encoding="utf-8",
    )
    (audit_ok / "audit.json").write_text(
        json.dumps({"overall_risk": "low", "stages_completed": [1, 2, 3, 4, 5, 6], "findings": []}),
        encoding="utf-8",
    )
    run_ok = db.create_run(
        doi="10.1038/s41586-026-10661-x",
        model="gpt-4.1",
        status="done",
        audit_dir=str(audit_ok),
        db_path=db_path,
    )

    resp = client.post(f"/api/runs/{run_ok['id']}/rerun-verify")
    assert resp.status_code == 200
    data = resp.json()
    assert data["exit_code"] == 0
    assert "VERIFY_OK files=data_01.csv" in data["stdout"]
    assert data["duration_ms"] >= 0
    assert db.get_run(run_ok["id"], db_path=db_path)["verify_exit_code"] == 0

    # Failing verify.py
    audit_fail = tmp_path / "audit_verify_fail"
    audit_fail.mkdir(parents=True, exist_ok=True)
    (audit_fail / "verify.py").write_text("import sys\nprint('bad', file=sys.stderr)\nsys.exit(2)\n", encoding="utf-8")
    run_fail = db.create_run(
        doi="10.1038/s41586-026-10661-x",
        model="gpt-4.1",
        status="done",
        audit_dir=str(audit_fail),
        db_path=db_path,
    )
    resp_fail = client.post(f"/api/runs/{run_fail['id']}/rerun-verify")
    assert resp_fail.status_code == 200
    assert resp_fail.json()["exit_code"] == 2
    assert "bad" in resp_fail.json()["stderr"]

    # Missing verify.py -> 400
    run_missing = db.create_run(
        doi="10.1038/s41586-026-10661-x",
        model="gpt-4.1",
        status="done",
        audit_dir=str(tmp_path / "no_such_dir"),
        db_path=db_path,
    )
    assert client.post(f"/api/runs/{run_missing['id']}/rerun-verify").status_code == 400


def test_eval_matrix_endpoint(temp_env):
    client: TestClient = temp_env["client"]
    db_path: Path = temp_env["db_path"]
    papers_dir: Path = temp_env["papers_dir"]
    _seed_eval_papers(db_path, papers_dir)

    combos = [
        ("10.1038/s41586-026-10661-x", "gpt-4.1", "high", 0, 1200),
        ("10.1038/s41586-025-08835-0", "gpt-4.1", "low", 0, 1000),
        ("10.1038/s41586-025-00001-1", "gpt-4.1", "low", 0, 800),
        ("10.1038/s41586-025-00002-2", "gpt-4.1", "high", 0, 900),
        ("10.1038/s41586-026-10661-x", "gpt-4.1-mini", "high", 0, 2000),
        ("10.1038/s41586-025-00001-1", "gpt-4.1-mini", "low", 0, 1500),
    ]
    for doi, model, risk, vcode, tokens in combos:
        r = db.create_run(doi=doi, model=model, status="done", db_path=db_path)
        db.update_run(r["id"], overall_risk=risk, verify_exit_code=vcode, total_tokens=tokens, duration_ms=5000, db_path=db_path)

    resp = client.get("/api/eval/matrix")
    assert resp.status_code == 200
    m = resp.json()
    assert [c["case_id"] for c in m["cases"]] == ["P1", "P2", "N1", "N2"]
    assert set(m["models"]) == {"gpt-4.1", "gpt-4.1-mini"}
    assert m["cells"]["P1"]["gpt-4.1"]["outcome"] == "HIT"
    assert m["cells"]["P2"]["gpt-4.1"]["outcome"] == "MISS"
    assert m["cells"]["N1"]["gpt-4.1"]["outcome"] == "CLEAN"
    assert m["cells"]["N2"]["gpt-4.1"]["outcome"] == "FP"
    assert m["model_summaries"]["gpt-4.1"]["recall"] == pytest.approx(0.5)
    assert m["model_summaries"]["gpt-4.1"]["fpr"] == pytest.approx(0.5)
    assert m["model_summaries"]["gpt-4.1"]["avg_tokens"] == pytest.approx(975.0)
    assert m["model_summaries"]["gpt-4.1-mini"]["recall"] == pytest.approx(1.0)
    assert m["model_summaries"]["gpt-4.1-mini"]["fpr"] == pytest.approx(0.0)


def test_sse_stream_historical_and_live_events(temp_env, monkeypatch):
    client: TestClient = temp_env["client"]
    db_path: Path = temp_env["db_path"]
    papers_dir: Path = temp_env["papers_dir"]
    _seed_eval_papers(db_path, papers_dir)

    # 1. Historical completed run replay
    r_done = db.create_run(doi="10.1038/s41586-026-10661-x", model="gpt-4.1", status="done", db_path=db_path)
    db.update_run(r_done["id"], overall_risk="high", total_tokens=555, verify_exit_code=0, db_path=db_path)
    db.append_event(r_done["id"], "stage_change", turn=1, stage="Stage 1", payload={"stage": "Stage 1"}, db_path=db_path)
    db.append_event(
        r_done["id"],
        "tool_result",
        turn=1,
        stage="Stage 1",
        tool_name="run_python",
        payload={"stdout": "hello lint stream"},
        db_path=db_path,
    )

    with client.stream("GET", f"/api/runs/{r_done['id']}/stream") as stream_resp:
        assert stream_resp.status_code == 200
        body = "".join(stream_resp.iter_text())
    assert "event: run_event" in body
    assert "hello lint stream" in body
    assert "event: complete" in body
    assert '"total_tokens": 555' in body

    # 2. Live streaming run
    def live_run_audit(doi_or_dir, *, run_id, event_callback=None, db_path=None, **_kwargs):
        time.sleep(0.1)
        ev = db.append_event(
            run_id,
            "tool_call",
            turn=1,
            stage="Stage 3",
            tool_name="run_python",
            payload={"arguments": json.dumps({"code": "print(42)"})},
            db_path=db_path,
        )
        if event_callback:
            event_callback(ev)
        time.sleep(0.05)
        return db.update_run(
            run_id,
            status="done",
            current_stage="Complete",
            overall_risk="low",
            total_tokens=222,
            finished_at=db.utc_now_iso(),
            db_path=db_path,
        )

    monkeypatch.setattr(runner, "run_audit", live_run_audit)
    created = client.post(
        "/api/runs",
        json={"doi": "10.1038/s41586-026-10661-x", "model": "gpt-4.1", "blind_mode": True},
    )
    live_id = created.json()["run_id"]
    with client.stream("GET", f"/api/runs/{live_id}/stream") as live_resp:
        assert live_resp.status_code == 200
        live_body = "".join(live_resp.iter_text())
    assert "print(42)" in live_body
    assert "event: complete" in live_body
    assert '"total_tokens": 222' in live_body


def test_db_migration_preserves_existing_rows_and_adds_new_columns(tmp_path: Path):
    import sqlite3

    db_path = tmp_path / "legacy.db"
    conn = sqlite3.connect(str(db_path))
    conn.executescript(
        """
        CREATE TABLE papers (
            doi TEXT PRIMARY KEY,
            slug TEXT,
            title TEXT,
            journal TEXT,
            pub_date TEXT,
            authors_json TEXT,
            institutions_json TEXT,
            pubpeer_url TEXT,
            source_data_dir TEXT,
            file_count INTEGER DEFAULT 0,
            eval_case_id TEXT,
            eval_label TEXT,
            expected_patterns TEXT,
            created_at TEXT,
            updated_at TEXT
        );
        CREATE TABLE runs (
            id TEXT PRIMARY KEY,
            doi TEXT,
            model TEXT,
            base_url TEXT,
            blind_mode INTEGER DEFAULT 1,
            status TEXT DEFAULT 'queued',
            current_stage TEXT,
            turns INTEGER DEFAULT 0,
            prompt_tokens INTEGER DEFAULT 0,
            completion_tokens INTEGER DEFAULT 0,
            total_tokens INTEGER DEFAULT 0,
            duration_ms INTEGER DEFAULT 0,
            overall_risk TEXT,
            verify_exit_code INTEGER,
            verify_stdout TEXT,
            skeptic_ran INTEGER DEFAULT 0,
            skeptic_verdict TEXT,
            audit_dir TEXT,
            error_message TEXT,
            started_at TEXT,
            finished_at TEXT
        );
        INSERT INTO papers (doi, slug, title, eval_case_id, eval_label)
        VALUES ('10.1038/s41586-026-11111-1', '10.1038_s41586-026-11111-1', 'Legacy Paper', 'P1', 'positive');
        INSERT INTO runs (id, doi, model, status, overall_risk, verify_exit_code, total_tokens)
        VALUES ('legacy_run_1', '10.1038/s41586-026-11111-1', 'gpt-4.1', 'done', 'high', 0, 1234);
        """
    )
    conn.commit()
    conn.close()

    # Run init_db twice to verify safe, idempotent migration
    db.init_db(db_path)
    db.init_db(db_path)

    with db.connect(db_path) as migrated:
        paper_cols = {r["name"] for r in migrated.execute("PRAGMA table_info(papers)").fetchall()}
        run_cols = {r["name"] for r in migrated.execute("PRAGMA table_info(runs)").fetchall()}
    assert "eval_subtype" in paper_cols
    assert "signal_class" in run_cols
    assert "evidence_tier" in run_cols
    assert "conclusion_impact" in run_cols

    # Verify pre-existing rows survived intact
    p = db.get_paper("10.1038/s41586-026-11111-1", db_path=db_path)
    assert p is not None
    assert p["title"] == "Legacy Paper"
    assert p["eval_subtype"] is None

    r = db.get_run("legacy_run_1", db_path=db_path)
    assert r is not None
    assert r["total_tokens"] == 1234
    assert r["signal_class"] is None
    assert r["evidence_tier"] is None
    assert r["conclusion_impact"] is None

    # Verify new columns accept updates without clobbering existing fields
    p_up = db.upsert_paper(
        {"doi": "10.1038/s41586-026-11111-1", "eval_subtype": "selective_or_reuse_signal"},
        db_path=db_path,
    )
    assert p_up["title"] == "Legacy Paper"
    assert p_up["eval_subtype"] == "selective_or_reuse_signal"

    r_up = db.update_run(
        "legacy_run_1",
        signal_class="selective_or_reuse_signal",
        evidence_tier="tier_1a",
        conclusion_impact="material",
        db_path=db_path,
    )
    assert r_up["signal_class"] == "selective_or_reuse_signal"
    assert r_up["evidence_tier"] == "tier_1a"
    assert r_up["conclusion_impact"] == "material"


def test_signal_class_and_hard_negative_metrics_via_api(temp_env):
    client: TestClient = temp_env["client"]
    db_path: Path = temp_env["db_path"]

    specs = [
        ("P1", "10.1038/s41586-026-10001-1", "Selective Signal Case", "positive", "selective_or_reuse_signal"),
        ("H1", "10.1038/s41586-026-10002-2", "Reversed Column Case", "negative", "assembly_error_hard_negative"),
        ("H2", "10.1038/s41586-026-10003-3", "Paste Shift Case", "negative", "assembly_error_hard_negative"),
        ("N1", "10.1038/s41586-026-10004-4", "Clean Control Case", "negative", "clean_negative"),
    ]
    for cid, doi, title, label, subtype in specs:
        db.upsert_paper(
            {
                "doi": doi,
                "slug": ingest.doi_to_slug(doi),
                "title": title,
                "journal": "Nature",
                "eval_case_id": cid,
                "eval_label": label,
                "eval_subtype": subtype,
                "file_count": 3,
            },
            db_path=db_path,
        )

    # Model A (calibrated): P1 high+selective_or_reuse_signal+tier_1a, H1/H2 medium+systematic_assembly_error+tier_2, N1 low+none
    runs_spec = [
        ("10.1038/s41586-026-10001-1", "model-a", "high", "selective_or_reuse_signal", "tier_1a", "material", "upheld"),
        ("10.1038/s41586-026-10002-2", "model-a", "medium", "systematic_assembly_error", "tier_2", "invariant", "reclassified_assembly_error"),
        ("10.1038/s41586-026-10003-3", "model-a", "medium", "systematic_assembly_error", "tier_2", "self_harming", None),
        ("10.1038/s41586-026-10004-4", "model-a", "low", "none", "none", "invariant", None),
        # Model B (uncalibrated): flags H1 as high (hard negative FP!)
        ("10.1038/s41586-026-10001-1", "model-b", "high", "selective_or_reuse_signal", "tier_1b", "material", "upheld"),
        ("10.1038/s41586-026-10002-2", "model-b", "high", "ambiguous", "tier_1b", "unknown", "upheld"),
        ("10.1038/s41586-026-10004-4", "model-b", "low", "none", "none", "invariant", None),
    ]
    created_ids: dict[tuple[str, str], str] = {}
    for doi, model, risk, sc, tier, ci, sv in runs_spec:
        r = db.create_run(doi=doi, model=model, status="done", db_path=db_path)
        db.update_run(
            r["id"],
            overall_risk=risk,
            signal_class=sc,
            evidence_tier=tier,
            conclusion_impact=ci,
            skeptic_ran=bool(sv),
            skeptic_verdict=sv,
            verify_exit_code=0,
            total_tokens=1000,
            duration_ms=4000,
            db_path=db_path,
        )
        created_ids[(doi, model)] = r["id"]

    # 1. /api/runs & /api/runs/{id}
    runs_resp = client.get("/api/runs?model=model-a").json()["runs"]
    assert len(runs_resp) == 4
    by_doi = {r["doi"]: r for r in runs_resp}
    assert by_doi["10.1038/s41586-026-10001-1"]["evidence_tier"] == "tier_1a"
    assert by_doi["10.1038/s41586-026-10002-2"]["signal_class"] == "systematic_assembly_error"
    assert by_doi["10.1038/s41586-026-10002-2"]["evidence_tier"] == "tier_2"
    assert by_doi["10.1038/s41586-026-10002-2"]["conclusion_impact"] == "invariant"
    assert by_doi["10.1038/s41586-026-10002-2"]["eval_subtype"] == "assembly_error_hard_negative"

    detail = client.get(f"/api/runs/{created_ids[('10.1038/s41586-026-10002-2', 'model-a')]}").json()
    assert detail["run"]["signal_class"] == "systematic_assembly_error"
    assert detail["run"]["evidence_tier"] == "tier_2"
    assert detail["run"]["conclusion_impact"] == "invariant"
    assert detail["paper"]["eval_subtype"] == "assembly_error_hard_negative"

    # 2. /api/eval/matrix
    mat = client.get("/api/eval/matrix").json()
    assert [c["case_id"] for c in mat["cases"]] == ["P1", "H1", "H2", "N1"]
    case_by_id = {c["case_id"]: c for c in mat["cases"]}
    assert case_by_id["P1"]["eval_subtype"] == "selective_or_reuse_signal"
    assert case_by_id["H1"]["eval_subtype"] == "assembly_error_hard_negative"
    assert case_by_id["N1"]["eval_subtype"] == "clean_negative"

    assert mat["cells"]["P1"]["model-a"]["evidence_tier"] == "tier_1a"
    assert mat["cells"]["P1"]["model-b"]["evidence_tier"] == "tier_1b"
    assert mat["cells"]["H1"]["model-a"]["signal_class"] == "systematic_assembly_error"
    assert mat["cells"]["H1"]["model-a"]["evidence_tier"] == "tier_2"
    assert mat["cells"]["H1"]["model-a"]["conclusion_impact"] == "invariant"
    assert mat["cells"]["H1"]["model-a"]["grade"] == "CLEAN"
    assert mat["cells"]["H1"]["model-b"]["grade"] == "FP"

    ms_a = mat["model_summaries"]["model-a"]
    assert ms_a["hard_negatives_total"] == 2
    assert ms_a["hard_negatives_evaluated"] == 2
    assert ms_a["hard_negatives_fp"] == 0
    assert ms_a["hard_negatives_fpr"] == pytest.approx(0.0)
    assert ms_a["negatives_evaluated"] == 3
    assert ms_a["negatives_fp"] == 0

    ms_b = mat["model_summaries"]["model-b"]
    assert ms_b["hard_negatives_total"] == 2
    assert ms_b["hard_negatives_evaluated"] == 1
    assert ms_b["hard_negatives_fp"] == 1
    assert ms_b["hard_negatives_fpr"] == pytest.approx(1.0)
    assert ms_b["clean_negatives_evaluated"] == 1
    assert ms_b["clean_negatives_fp"] == 0

    # 3. /api/dashboard
    dash = client.get("/api/dashboard").json()
    assert dash["signal_class_counts"]["selective_or_reuse_signal"] == 2
    assert dash["signal_class_counts"]["systematic_assembly_error"] == 2
    assert dash["signal_class_counts"]["ambiguous"] == 1
    assert dash["signal_class_counts"]["none"] == 2
    assert dash["evidence_tier_counts"]["tier_1a"] == 1
    assert dash["evidence_tier_counts"]["tier_1b"] == 2
    assert dash["evidence_tier_counts"]["tier_2"] == 2
    assert dash["evidence_tier_counts"]["none"] == 2
    assert dash["eval_hard_negative_total"] == 2
    assert dash["eval_hard_negative_evaluated"] == 2

    # 4. index.html contains neutral badge labels
    html = client.get("/").text
    for marker in (
        "Selective/Reuse Signal",
        "Assembly Error",
        "Hard Neg: Assembly",
        "Clean Neg",
        "Tier 1A",
        "Tier 1B",
        "Tier 2",
    ):
        assert marker in html
