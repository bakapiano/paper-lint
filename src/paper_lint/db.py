"""Thread-safe SQLite persistence layer for papers, audit runs, and live telemetry events."""

from __future__ import annotations

import json
import os
import sqlite3
import threading
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "paper_lint.db"

_DB_WRITE_LOCK = threading.RLock()

PAPER_COLUMNS = (
    "doi",
    "slug",
    "title",
    "journal",
    "pub_date",
    "authors_json",
    "institutions_json",
    "pubpeer_url",
    "pubpeer_comment_count",
    "pubpeer_last_checked_at",
    "source_data_dir",
    "file_count",
    "eval_case_id",
    "eval_label",
    "eval_subtype",
    "expected_patterns",
    "created_at",
    "updated_at",
)

RUN_COLUMNS = (
    "id",
    "doi",
    "model",
    "base_url",
    "blind_mode",
    "status",
    "current_stage",
    "turns",
    "prompt_tokens",
    "completion_tokens",
    "total_tokens",
    "duration_ms",
    "overall_risk",
    "signal_class",
    "evidence_tier",
    "conclusion_impact",
    "verify_exit_code",
    "verify_stdout",
    "skeptic_ran",
    "skeptic_verdict",
    "audit_dir",
    "error_message",
    "started_at",
    "finished_at",
)

RUN_EVENT_COLUMNS = (
    "id",
    "run_id",
    "seq",
    "turn",
    "stage",
    "event_type",
    "tool_name",
    "payload_json",
    "prompt_tokens",
    "completion_tokens",
    "created_at",
)

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS papers (
    doi TEXT PRIMARY KEY,
    slug TEXT,
    title TEXT,
    journal TEXT,
    pub_date TEXT,
    authors_json TEXT,
    institutions_json TEXT,
    pubpeer_url TEXT,
    pubpeer_comment_count INTEGER,
    pubpeer_last_checked_at TEXT,
    source_data_dir TEXT,
    file_count INTEGER DEFAULT 0,
    eval_case_id TEXT,
    eval_label TEXT,
    eval_subtype TEXT,
    expected_patterns TEXT,
    created_at TEXT,
    updated_at TEXT
);

CREATE TABLE IF NOT EXISTS runs (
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
    signal_class TEXT,
    evidence_tier TEXT,
    conclusion_impact TEXT,
    verify_exit_code INTEGER,
    verify_stdout TEXT,
    skeptic_ran INTEGER DEFAULT 0,
    skeptic_verdict TEXT,
    audit_dir TEXT,
    error_message TEXT,
    started_at TEXT,
    finished_at TEXT
);

CREATE TABLE IF NOT EXISTS run_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,
    seq INTEGER NOT NULL,
    turn INTEGER DEFAULT 0,
    stage TEXT,
    event_type TEXT NOT NULL,
    tool_name TEXT,
    payload_json TEXT,
    prompt_tokens INTEGER DEFAULT 0,
    completion_tokens INTEGER DEFAULT 0,
    created_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_papers_eval_case ON papers(eval_case_id);
CREATE INDEX IF NOT EXISTS idx_runs_doi ON runs(doi);
CREATE INDEX IF NOT EXISTS idx_runs_model ON runs(model);
CREATE INDEX IF NOT EXISTS idx_runs_status ON runs(status);
CREATE INDEX IF NOT EXISTS idx_runs_started_at ON runs(started_at);
CREATE INDEX IF NOT EXISTS idx_run_events_run_seq ON run_events(run_id, seq);
"""


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def get_db_path(db_path: Path | str | None = None) -> Path:
    """Resolve the SQLite database path (honoring PAPER_LINT_DB_PATH env var)."""
    if db_path is not None:
        return Path(db_path)
    env_path = os.environ.get("PAPER_LINT_DB_PATH")
    if env_path:
        return Path(env_path)
    return DEFAULT_DB_PATH


@contextmanager
def connect(db_path: Path | str | None = None) -> Iterator[sqlite3.Connection]:
    """Open a configured SQLite connection with WAL mode and Row factory."""
    path = get_db_path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=30.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        conn.execute("PRAGMA busy_timeout=30000;")
        conn.execute("PRAGMA foreign_keys=ON;")
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _ensure_column(conn: sqlite3.Connection, table: str, column: str, col_type: str) -> None:
    """Idempotently add a column to an existing SQLite table if missing."""
    existing = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}
    if column not in existing:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {col_type}")


def init_db(db_path: Path | str | None = None) -> Path:
    """Initialize database schema and apply idempotent column migrations."""
    path = get_db_path(db_path)
    with _DB_WRITE_LOCK:
        with connect(path) as conn:
            conn.executescript(SCHEMA_SQL)
            _ensure_column(conn, "papers", "eval_subtype", "TEXT")
            _ensure_column(conn, "papers", "pubpeer_comment_count", "INTEGER")
            _ensure_column(conn, "papers", "pubpeer_last_checked_at", "TEXT")
            _ensure_column(conn, "runs", "signal_class", "TEXT")
            _ensure_column(conn, "runs", "evidence_tier", "TEXT")
            _ensure_column(conn, "runs", "conclusion_impact", "TEXT")
    return path


def _safe_json_loads(raw: str | None, default: Any = None) -> Any:
    if raw is None or raw == "":
        return default
    try:
        return json.loads(raw)
    except Exception:
        return default


def _to_json_str(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        return value
    return json.dumps(value, ensure_ascii=False)


def _deserialize_paper(row: sqlite3.Row) -> dict[str, Any]:
    d = dict(row)
    d["authors"] = _safe_json_loads(d.get("authors_json"), [])
    d["institutions"] = _safe_json_loads(d.get("institutions_json"), [])
    return d


def _deserialize_run(row: sqlite3.Row) -> dict[str, Any]:
    d = dict(row)
    d["blind_mode"] = bool(d.get("blind_mode", 0))
    d["skeptic_ran"] = bool(d.get("skeptic_ran", 0))
    return d


def _deserialize_event(row: sqlite3.Row) -> dict[str, Any]:
    d = dict(row)
    d["payload"] = _safe_json_loads(d.get("payload_json"), {})
    return d


def upsert_paper(paper: dict[str, Any], db_path: Path | str | None = None) -> dict[str, Any]:
    """Insert or update a paper record while preserving existing non-null fields when omitted."""
    if not paper.get("doi"):
        raise ValueError("Paper dict must include a non-empty 'doi'")

    init_db(db_path)
    now = utc_now_iso()
    doi = str(paper["doi"]).strip()

    authors_json = (
        _to_json_str(paper["authors_json"])
        if "authors_json" in paper and paper["authors_json"] is not None
        else (_to_json_str(paper["authors"]) if "authors" in paper and paper["authors"] is not None else None)
    )
    institutions_json = (
        _to_json_str(paper["institutions_json"])
        if "institutions_json" in paper and paper["institutions_json"] is not None
        else (
            _to_json_str(paper["institutions"])
            if "institutions" in paper and paper["institutions"] is not None
            else None
        )
    )

    pub_date = paper.get("pub_date") or paper.get("published_date")
    slug = paper.get("slug") or paper.get("doi_slug")
    source_data_dir = str(paper["source_data_dir"]) if paper.get("source_data_dir") is not None else None
    file_count = paper.get("file_count")
    if file_count is not None:
        file_count = int(file_count)

    expected_patterns = paper.get("expected_patterns")
    if isinstance(expected_patterns, (list, dict)):
        expected_patterns = json.dumps(expected_patterns, ensure_ascii=False)

    payload = {
        "doi": doi,
        "slug": slug,
        "title": paper.get("title"),
        "journal": paper.get("journal"),
        "pub_date": pub_date,
        "authors_json": authors_json,
        "institutions_json": institutions_json,
        "pubpeer_url": paper.get("pubpeer_url"),
        "pubpeer_comment_count": (
            int(paper["pubpeer_comment_count"]) if paper.get("pubpeer_comment_count") is not None else None
        ),
        "pubpeer_last_checked_at": paper.get("pubpeer_last_checked_at"),
        "source_data_dir": source_data_dir,
        "file_count": file_count,
        "eval_case_id": paper.get("eval_case_id"),
        "eval_label": paper.get("eval_label"),
        "eval_subtype": paper.get("eval_subtype"),
        "expected_patterns": expected_patterns,
        "created_at": paper.get("created_at") or now,
        "updated_at": now,
    }

    with _DB_WRITE_LOCK:
        with connect(db_path) as conn:
            conn.execute(
                """
                INSERT INTO papers (
                    doi, slug, title, journal, pub_date,
                    authors_json, institutions_json, pubpeer_url,
                    pubpeer_comment_count, pubpeer_last_checked_at,
                    source_data_dir, file_count, eval_case_id,
                    eval_label, eval_subtype, expected_patterns, created_at, updated_at
                ) VALUES (
                    :doi, :slug, :title, :journal, :pub_date,
                    :authors_json, :institutions_json, :pubpeer_url,
                    :pubpeer_comment_count, :pubpeer_last_checked_at,
                    :source_data_dir, COALESCE(:file_count, 0), :eval_case_id,
                    :eval_label, :eval_subtype, :expected_patterns, :created_at, :updated_at
                )
                ON CONFLICT(doi) DO UPDATE SET
                    slug = COALESCE(excluded.slug, papers.slug),
                    title = COALESCE(excluded.title, papers.title),
                    journal = COALESCE(excluded.journal, papers.journal),
                    pub_date = COALESCE(excluded.pub_date, papers.pub_date),
                    authors_json = COALESCE(excluded.authors_json, papers.authors_json),
                    institutions_json = COALESCE(excluded.institutions_json, papers.institutions_json),
                    pubpeer_url = COALESCE(excluded.pubpeer_url, papers.pubpeer_url),
                    pubpeer_comment_count = COALESCE(excluded.pubpeer_comment_count, papers.pubpeer_comment_count),
                    pubpeer_last_checked_at = COALESCE(excluded.pubpeer_last_checked_at, papers.pubpeer_last_checked_at),
                    source_data_dir = COALESCE(excluded.source_data_dir, papers.source_data_dir),
                    file_count = CASE
                        WHEN :file_count IS NOT NULL THEN excluded.file_count
                        ELSE papers.file_count
                    END,
                    eval_case_id = COALESCE(excluded.eval_case_id, papers.eval_case_id),
                    eval_label = COALESCE(excluded.eval_label, papers.eval_label),
                    eval_subtype = COALESCE(excluded.eval_subtype, papers.eval_subtype),
                    expected_patterns = COALESCE(excluded.expected_patterns, papers.expected_patterns),
                    updated_at = excluded.updated_at
                """,
                payload,
            )
            row = conn.execute("SELECT * FROM papers WHERE doi = ?", (doi,)).fetchone()
            return _deserialize_paper(row)


def get_paper(doi: str, db_path: Path | str | None = None) -> dict[str, Any] | None:
    """Fetch a single paper by DOI (or slug fallback)."""
    init_db(db_path)
    with connect(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM papers WHERE doi = ? OR slug = ? LIMIT 1",
            (doi.strip(), doi.strip()),
        ).fetchone()
        if row is None:
            return None
        paper = _deserialize_paper(row)
        latest = conn.execute(
            "SELECT * FROM runs WHERE doi = ? ORDER BY started_at DESC, rowid DESC LIMIT 1",
            (paper["doi"],),
        ).fetchone()
        paper["latest_run"] = _deserialize_run(latest) if latest else None
        return paper


def _eval_case_sort_key(case_id: str | None) -> tuple[int, str, int]:
    if not case_id:
        return (3, "", 0)
    prefix = "".join(ch for ch in case_id if ch.isalpha()).upper()
    digits = "".join(ch for ch in case_id if ch.isdigit())
    order = 0 if prefix == "P" else (1 if prefix == "H" else (2 if prefix == "N" else 3))
    return (order, prefix, int(digits) if digits else 0)


def list_papers(
    *,
    eval_only: bool = False,
    db_path: Path | str | None = None,
) -> list[dict[str, Any]]:
    """List all papers with their latest run summary attached."""
    init_db(db_path)
    with connect(db_path) as conn:
        if eval_only:
            rows = conn.execute(
                "SELECT * FROM papers WHERE eval_case_id IS NOT NULL ORDER BY updated_at DESC"
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM papers ORDER BY updated_at DESC").fetchall()

        papers = [_deserialize_paper(r) for r in rows]

        run_rows = conn.execute(
            "SELECT * FROM runs ORDER BY started_at DESC, rowid DESC"
        ).fetchall()
        latest_by_doi: dict[str, dict[str, Any]] = {}
        run_count_by_doi: dict[str, int] = {}
        for rr in run_rows:
            r = _deserialize_run(rr)
            doi = r.get("doi")
            if not doi:
                continue
            run_count_by_doi[doi] = run_count_by_doi.get(doi, 0) + 1
            if doi not in latest_by_doi:
                latest_by_doi[doi] = r

        for p in papers:
            p["latest_run"] = latest_by_doi.get(p["doi"])
            p["run_count"] = run_count_by_doi.get(p["doi"], 0)

        if eval_only:
            papers.sort(key=lambda p: _eval_case_sort_key(p.get("eval_case_id")))
        else:
            papers.sort(
                key=lambda p: (
                    0 if p.get("eval_case_id") else 1,
                    _eval_case_sort_key(p.get("eval_case_id")),
                    -(0 if not p.get("updated_at") else 0),
                    p.get("doi") or "",
                )
            )
        return papers


def create_run(
    run_data: dict[str, Any] | None = None,
    *,
    id: str | None = None,
    run_id: str | None = None,
    doi: str | None = None,
    model: str | None = None,
    base_url: str | None = None,
    blind_mode: bool = True,
    status: str = "queued",
    current_stage: str | None = None,
    signal_class: str | None = None,
    evidence_tier: str | None = None,
    conclusion_impact: str | None = None,
    audit_dir: str | Path | None = None,
    started_at: str | None = None,
    db_path: Path | str | None = None,
) -> dict[str, Any]:
    """Create a new audit run row in SQLite."""
    init_db(db_path)
    merged: dict[str, Any] = dict(run_data or {})
    final_id = merged.get("id") or merged.get("run_id") or id or run_id or uuid.uuid4().hex[:12]
    final_doi = merged.get("doi") if "doi" in merged else doi
    default_model = os.environ.get("PAPER_LINT_MODEL") or "gpt-4.1"
    default_base_url = (
        os.environ.get("PAPER_LINT_BASE_URL")
        or os.environ.get("OPENAI_BASE_URL")
        or "https://api.openai.com/v1"
    )
    final_model = merged.get("model") or model or default_model
    final_base_url = merged.get("base_url") or base_url or default_base_url
    final_blind = int(bool(merged["blind_mode"] if "blind_mode" in merged else blind_mode))
    final_status = merged.get("status") or status
    final_stage = merged.get("current_stage") if "current_stage" in merged else current_stage
    final_signal_class = merged.get("signal_class") if "signal_class" in merged else signal_class
    final_evidence_tier = merged.get("evidence_tier") if "evidence_tier" in merged else evidence_tier
    final_conclusion_impact = (
        merged.get("conclusion_impact") if "conclusion_impact" in merged else conclusion_impact
    )
    final_audit_dir = (
        str(merged["audit_dir"])
        if merged.get("audit_dir") is not None
        else (str(audit_dir) if audit_dir is not None else None)
    )
    final_started_at = merged.get("started_at") or started_at or utc_now_iso()

    row_params = {
        "id": final_id,
        "doi": final_doi,
        "model": final_model,
        "base_url": final_base_url,
        "blind_mode": final_blind,
        "status": final_status,
        "current_stage": final_stage,
        "turns": int(merged.get("turns", 0) or 0),
        "prompt_tokens": int(merged.get("prompt_tokens", 0) or 0),
        "completion_tokens": int(merged.get("completion_tokens", 0) or 0),
        "total_tokens": int(merged.get("total_tokens", 0) or 0),
        "duration_ms": int(merged.get("duration_ms", 0) or 0),
        "overall_risk": merged.get("overall_risk"),
        "signal_class": final_signal_class,
        "evidence_tier": final_evidence_tier,
        "conclusion_impact": final_conclusion_impact,
        "verify_exit_code": merged.get("verify_exit_code"),
        "verify_stdout": merged.get("verify_stdout"),
        "skeptic_ran": int(bool(merged.get("skeptic_ran", 0))),
        "skeptic_verdict": merged.get("skeptic_verdict"),
        "audit_dir": final_audit_dir,
        "error_message": merged.get("error_message"),
        "started_at": final_started_at,
        "finished_at": merged.get("finished_at"),
    }

    with _DB_WRITE_LOCK:
        with connect(db_path) as conn:
            conn.execute(
                """
                INSERT INTO runs (
                    id, doi, model, base_url, blind_mode, status, current_stage,
                    turns, prompt_tokens, completion_tokens, total_tokens,
                    duration_ms, overall_risk, signal_class, evidence_tier, conclusion_impact,
                    verify_exit_code, verify_stdout,
                    skeptic_ran, skeptic_verdict, audit_dir, error_message,
                    started_at, finished_at
                ) VALUES (
                    :id, :doi, :model, :base_url, :blind_mode, :status, :current_stage,
                    :turns, :prompt_tokens, :completion_tokens, :total_tokens,
                    :duration_ms, :overall_risk, :signal_class, :evidence_tier, :conclusion_impact,
                    :verify_exit_code, :verify_stdout,
                    :skeptic_ran, :skeptic_verdict, :audit_dir, :error_message,
                    :started_at, :finished_at
                )
                """,
                row_params,
            )
            row = conn.execute("SELECT * FROM runs WHERE id = ?", (final_id,)).fetchone()
            return _deserialize_run(row)


def update_run(
    run_id: str,
    fields: dict[str, Any] | None = None,
    *,
    db_path: Path | str | None = None,
    **kwargs: Any,
) -> dict[str, Any] | None:
    """Update allowed columns on an existing run row."""
    init_db(db_path)
    updates: dict[str, Any] = {}
    if fields:
        updates.update(fields)
    updates.update(kwargs)

    allowed = set(RUN_COLUMNS) - {"id"}
    filtered: dict[str, Any] = {}
    for k, v in updates.items():
        if k not in allowed:
            continue
        if k in ("blind_mode", "skeptic_ran") and v is not None:
            filtered[k] = int(bool(v))
        elif k == "audit_dir" and v is not None:
            filtered[k] = str(v)
        else:
            filtered[k] = v

    if not filtered:
        return get_run(run_id, db_path=db_path)

    set_clause = ", ".join(f"{col} = :{col}" for col in filtered)
    filtered["run_id"] = run_id

    with _DB_WRITE_LOCK:
        with connect(db_path) as conn:
            conn.execute(f"UPDATE runs SET {set_clause} WHERE id = :run_id", filtered)
            row = conn.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
            return _deserialize_run(row) if row else None


def get_run(run_id: str, db_path: Path | str | None = None) -> dict[str, Any] | None:
    """Fetch a single run by ID."""
    init_db(db_path)
    with connect(db_path) as conn:
        row = conn.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
        return _deserialize_run(row) if row else None


def list_runs(
    *,
    doi: str | None = None,
    model: str | None = None,
    status: str | None = None,
    limit: int = 200,
    db_path: Path | str | None = None,
) -> list[dict[str, Any]]:
    """List runs newest first with optional filters and joined paper metadata."""
    init_db(db_path)
    clauses: list[str] = []
    params: list[Any] = []
    if doi:
        clauses.append("r.doi = ?")
        params.append(doi)
    if model:
        clauses.append("r.model = ?")
        params.append(model)
    if status:
        clauses.append("r.status = ?")
        params.append(status)

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    params.append(int(limit))

    query = f"""
        SELECT
            r.*,
            p.title AS paper_title,
            p.journal AS paper_journal,
            p.pubpeer_url AS paper_pubpeer_url,
            p.pubpeer_comment_count AS paper_pubpeer_comment_count,
            p.pubpeer_last_checked_at AS paper_pubpeer_last_checked_at,
            p.eval_case_id AS eval_case_id,
            p.eval_label AS eval_label,
            p.eval_subtype AS eval_subtype
        FROM runs r
        LEFT JOIN papers p ON p.doi = r.doi
        {where_sql}
        ORDER BY r.started_at DESC, r.rowid DESC
        LIMIT ?
    """
    with connect(db_path) as conn:
        rows = conn.execute(query, params).fetchall()
        return [_deserialize_run(r) for r in rows]


def append_event(
    run_id: str,
    event_type: str,
    *,
    turn: int = 0,
    stage: str | None = None,
    tool_name: str | None = None,
    payload: Any = None,
    payload_json: str | None = None,
    prompt_tokens: int = 0,
    completion_tokens: int = 0,
    seq: int | None = None,
    db_path: Path | str | None = None,
) -> dict[str, Any]:
    """Append a telemetry event for a run, auto-assigning monotonic seq if omitted."""
    init_db(db_path)
    now = utc_now_iso()
    final_payload_json = (
        payload_json
        if payload_json is not None
        else (_to_json_str(payload) if payload is not None else "{}")
    )

    with _DB_WRITE_LOCK:
        with connect(db_path) as conn:
            if seq is None:
                cur = conn.execute(
                    "SELECT COALESCE(MAX(seq), 0) + 1 AS next_seq FROM run_events WHERE run_id = ?",
                    (run_id,),
                ).fetchone()
                next_seq = int(cur["next_seq"])
            else:
                next_seq = int(seq)

            cursor = conn.execute(
                """
                INSERT INTO run_events (
                    run_id, seq, turn, stage, event_type, tool_name,
                    payload_json, prompt_tokens, completion_tokens, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    next_seq,
                    int(turn or 0),
                    stage,
                    event_type,
                    tool_name,
                    final_payload_json,
                    int(prompt_tokens or 0),
                    int(completion_tokens or 0),
                    now,
                ),
            )
            row = conn.execute(
                "SELECT * FROM run_events WHERE id = ?", (cursor.lastrowid,)
            ).fetchone()
            return _deserialize_event(row)


def list_events(
    run_id: str,
    *,
    since_seq: int = 0,
    limit: int | None = None,
    db_path: Path | str | None = None,
) -> list[dict[str, Any]]:
    """Return telemetry events for a run ordered by sequence number."""
    init_db(db_path)
    with connect(db_path) as conn:
        if limit is not None:
            rows = conn.execute(
                """
                SELECT * FROM run_events
                WHERE run_id = ? AND seq > ?
                ORDER BY seq ASC, id ASC
                LIMIT ?
                """,
                (run_id, int(since_seq), int(limit)),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT * FROM run_events
                WHERE run_id = ? AND seq > ?
                ORDER BY seq ASC, id ASC
                """,
                (run_id, int(since_seq)),
            ).fetchall()
        return [_deserialize_event(r) for r in rows]


def _grade_eval_run(eval_label: str | None, run: dict[str, Any] | None) -> str:
    if not run:
        return "PENDING"
    status = (run.get("status") or "").lower()
    if status in ("queued", "fetching", "auditing", "verifying", "skeptic", "running"):
        return "RUNNING"
    if status == "cancelled":
        return "CANCELLED"
    if status != "done":
        return "FAILED"
    risk = (run.get("overall_risk") or "").lower()
    label = (eval_label or "").lower()
    if label == "positive":
        return "HIT" if risk == "high" else "MISS"
    if label == "negative":
        return "FP" if risk == "high" else "CLEAN"
    return risk.upper() or "DONE"


def get_eval_matrix(db_path: Path | str | None = None) -> dict[str, Any]:
    """Build the Case (P1..P4, N1..N4) x Model comparison matrix from SQLite."""
    init_db(db_path)
    eval_papers = list_papers(eval_only=True, db_path=db_path)
    paper_by_doi = {p["doi"]: p for p in eval_papers}

    all_runs = list_runs(limit=5000, db_path=db_path)
    eval_runs = [r for r in all_runs if r.get("doi") in paper_by_doi]

    models_seen: list[str] = []
    for r in eval_runs:
        m = r.get("model")
        if m and m not in models_seen:
            models_seen.append(m)
    models_seen.sort()

    # For each (case_id, model), prefer the newest 'done' run, else newest run of any status.
    cell_map: dict[str, dict[str, dict[str, Any]]] = {}
    for p in eval_papers:
        cid = p["eval_case_id"]
        cell_map[cid] = {}

    for r in eval_runs:
        p = paper_by_doi[r["doi"]]
        cid = p["eval_case_id"]
        m = r.get("model") or "unknown"
        existing = cell_map[cid].get(m)
        if existing is None:
            cell_map[cid][m] = r
        elif existing.get("status") != "done" and r.get("status") == "done":
            cell_map[cid][m] = r

    cells: dict[str, dict[str, dict[str, Any]]] = {}
    model_summaries: dict[str, dict[str, Any]] = {}

    for m in models_seen:
        model_summaries[m] = {
            "model": m,
            "positives_total": 0,
            "positives_evaluated": 0,
            "positives_hit": 0,
            "negatives_total": 0,
            "negatives_evaluated": 0,
            "negatives_fp": 0,
            "hard_negatives_total": 0,
            "hard_negatives_evaluated": 0,
            "hard_negatives_fp": 0,
            "clean_negatives_total": 0,
            "clean_negatives_evaluated": 0,
            "clean_negatives_fp": 0,
            "verify_total": 0,
            "verify_passed": 0,
            "total_tokens": 0,
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "avg_duration_ms": 0.0,
            "_durations": [],
        }

    for p in eval_papers:
        cid = p["eval_case_id"]
        label = (p.get("eval_label") or "").lower()
        subtype = (p.get("eval_subtype") or "").lower()
        cells[cid] = {}
        for m in models_seen:
            ms = model_summaries[m]
            if label == "positive":
                ms["positives_total"] += 1
            elif label == "negative":
                ms["negatives_total"] += 1
                if subtype == "assembly_error_hard_negative":
                    ms["hard_negatives_total"] += 1
                elif subtype == "clean_negative":
                    ms["clean_negatives_total"] += 1

            r = cell_map[cid].get(m)
            grade = _grade_eval_run(label, r)
            if r is None:
                cells[cid][m] = {"grade": "PENDING", "status": "pending"}
                continue

            cells[cid][m] = {
                "run_id": r["id"],
                "status": r["status"],
                "overall_risk": r.get("overall_risk"),
                "signal_class": r.get("signal_class"),
                "evidence_tier": r.get("evidence_tier"),
                "conclusion_impact": r.get("conclusion_impact"),
                "grade": grade,
                "verify_exit_code": r.get("verify_exit_code"),
                "skeptic_ran": r.get("skeptic_ran", False),
                "skeptic_verdict": r.get("skeptic_verdict"),
                "turns": r.get("turns", 0),
                "prompt_tokens": r.get("prompt_tokens", 0),
                "completion_tokens": r.get("completion_tokens", 0),
                "total_tokens": r.get("total_tokens", 0),
                "duration_ms": r.get("duration_ms", 0),
                "started_at": r.get("started_at"),
                "finished_at": r.get("finished_at"),
            }

            if r.get("status") == "done":
                if label == "positive":
                    ms["positives_evaluated"] += 1
                    if grade == "HIT":
                        ms["positives_hit"] += 1
                elif label == "negative":
                    ms["negatives_evaluated"] += 1
                    if grade == "FP":
                        ms["negatives_fp"] += 1
                    if subtype == "assembly_error_hard_negative":
                        ms["hard_negatives_evaluated"] += 1
                        if grade == "FP":
                            ms["hard_negatives_fp"] += 1
                    elif subtype == "clean_negative":
                        ms["clean_negatives_evaluated"] += 1
                        if grade == "FP":
                            ms["clean_negatives_fp"] += 1
                if r.get("verify_exit_code") is not None:
                    ms["verify_total"] += 1
                    if r["verify_exit_code"] == 0:
                        ms["verify_passed"] += 1
                ms["total_tokens"] += int(r.get("total_tokens") or 0)
                ms["prompt_tokens"] += int(r.get("prompt_tokens") or 0)
                ms["completion_tokens"] += int(r.get("completion_tokens") or 0)
                if r.get("duration_ms"):
                    ms["_durations"].append(int(r["duration_ms"]))

    for m, ms in model_summaries.items():
        durs = ms.pop("_durations")
        ms["avg_duration_ms"] = round(sum(durs) / len(durs), 1) if durs else 0.0
        ms["recall"] = (
            round(ms["positives_hit"] / ms["positives_evaluated"], 4)
            if ms["positives_evaluated"] > 0
            else None
        )
        ms["fpr"] = (
            round(ms["negatives_fp"] / ms["negatives_evaluated"], 4)
            if ms["negatives_evaluated"] > 0
            else None
        )
        ms["hard_negatives_fpr"] = (
            round(ms["hard_negatives_fp"] / ms["hard_negatives_evaluated"], 4)
            if ms["hard_negatives_evaluated"] > 0
            else None
        )
        ms["clean_negatives_fpr"] = (
            round(ms["clean_negatives_fp"] / ms["clean_negatives_evaluated"], 4)
            if ms["clean_negatives_evaluated"] > 0
            else None
        )
        ms["verify_pass_rate"] = (
            round(ms["verify_passed"] / ms["verify_total"], 4)
            if ms["verify_total"] > 0
            else None
        )

    cases = [
        {
            "case_id": p["eval_case_id"],
            "doi": p["doi"],
            "slug": p.get("slug"),
            "title": p.get("title"),
            "journal": p.get("journal"),
            "label": p.get("eval_label"),
            "eval_subtype": p.get("eval_subtype"),
            "expected_patterns": p.get("expected_patterns"),
            "pubpeer_url": p.get("pubpeer_url"),
            "file_count": p.get("file_count", 0),
        }
        for p in eval_papers
    ]

    return {
        "cases": cases,
        "models": models_seen,
        "cells": cells,
        "model_summaries": model_summaries,
    }


def get_dashboard_stats(db_path: Path | str | None = None) -> dict[str, Any]:
    """Compute aggregate KPIs, Eval recall/FPR, verify pass rate, and per-model breakdown."""
    init_db(db_path)
    papers = list_papers(db_path=db_path)
    runs = list_runs(limit=5000, db_path=db_path)
    matrix = get_eval_matrix(db_path=db_path)

    active_statuses = {"queued", "fetching", "auditing", "verifying", "skeptic", "running"}
    risk_counts = {"high": 0, "medium": 0, "low": 0, "unknown": 0}
    signal_class_counts = {
        "selective_or_reuse_signal": 0,
        "systematic_assembly_error": 0,
        "ambiguous": 0,
        "none": 0,
        "unknown": 0,
    }
    evidence_tier_counts = {
        "tier_1a": 0,
        "tier_1b": 0,
        "tier_2": 0,
        "none": 0,
        "unknown": 0,
    }

    total_prompt = 0
    total_completion = 0
    total_tokens = 0
    durations: list[int] = []
    verify_total = 0
    verify_passed = 0
    active_runs = 0
    completed_runs = 0
    failed_runs = 0

    by_model_acc: dict[str, dict[str, Any]] = {}

    for r in runs:
        status = (r.get("status") or "").lower()
        if status in active_statuses:
            active_runs += 1
        elif status == "done":
            completed_runs += 1
        elif status == "failed":
            failed_runs += 1

        pt = int(r.get("prompt_tokens") or 0)
        ct = int(r.get("completion_tokens") or 0)
        tt = int(r.get("total_tokens") or (pt + ct))
        total_prompt += pt
        total_completion += ct
        total_tokens += tt

        dur = int(r.get("duration_ms") or 0)
        if status == "done" and dur > 0:
            durations.append(dur)

        risk = (r.get("overall_risk") or "").lower()
        sig_cls = (r.get("signal_class") or "").lower()
        ev_tier = (r.get("evidence_tier") or "").lower()
        if status == "done":
            if risk in ("high", "medium", "low"):
                risk_counts[risk] += 1
            else:
                risk_counts["unknown"] += 1
            if sig_cls in (
                "selective_or_reuse_signal",
                "systematic_assembly_error",
                "ambiguous",
                "none",
            ):
                signal_class_counts[sig_cls] += 1
            else:
                signal_class_counts["unknown"] += 1
            if ev_tier in ("tier_1a", "tier_1b", "tier_2", "none"):
                evidence_tier_counts[ev_tier] += 1
            else:
                evidence_tier_counts["unknown"] += 1

        vcode = r.get("verify_exit_code")
        if vcode is not None:
            verify_total += 1
            if int(vcode) == 0:
                verify_passed += 1

        m = r.get("model") or "unknown"
        if m not in by_model_acc:
            by_model_acc[m] = {
                "model": m,
                "runs": 0,
                "completed_runs": 0,
                "prompt_tokens": 0,
                "completion_tokens": 0,
                "total_tokens": 0,
                "verify_total": 0,
                "verify_passed": 0,
                "high_count": 0,
                "medium_count": 0,
                "low_count": 0,
                "_durations": [],
            }
        bm = by_model_acc[m]
        bm["runs"] += 1
        bm["prompt_tokens"] += pt
        bm["completion_tokens"] += ct
        bm["total_tokens"] += tt
        if status == "done":
            bm["completed_runs"] += 1
            if dur > 0:
                bm["_durations"].append(dur)
            if risk == "high":
                bm["high_count"] += 1
            elif risk == "medium":
                bm["medium_count"] += 1
            elif risk == "low":
                bm["low_count"] += 1
        if vcode is not None:
            bm["verify_total"] += 1
            if int(vcode) == 0:
                bm["verify_passed"] += 1

    by_model: list[dict[str, Any]] = []
    for m in sorted(by_model_acc):
        bm = by_model_acc[m]
        durs = bm.pop("_durations")
        bm["avg_duration_ms"] = round(sum(durs) / len(durs), 1) if durs else 0.0
        bm["verify_pass_rate"] = (
            round(bm["verify_passed"] / bm["verify_total"], 4) if bm["verify_total"] > 0 else None
        )
        ms = matrix["model_summaries"].get(m)
        bm["eval_recall"] = ms["recall"] if ms else None
        bm["eval_fpr"] = ms["fpr"] if ms else None
        bm["eval_hard_negative_fpr"] = ms["hard_negatives_fpr"] if ms else None
        by_model.append(bm)

    # Overall Eval recall & FPR across latest completed run per eval case (across all models)
    eval_papers = [p for p in papers if p.get("eval_case_id")]
    pos_eval = 0
    pos_hit = 0
    neg_eval = 0
    neg_fp = 0
    hard_neg_eval = 0
    hard_neg_fp = 0
    clean_neg_eval = 0
    clean_neg_fp = 0
    for p in eval_papers:
        label = (p.get("eval_label") or "").lower()
        subtype = (p.get("eval_subtype") or "").lower()
        # Find newest completed run for this paper
        done_runs = [r for r in runs if r.get("doi") == p["doi"] and r.get("status") == "done"]
        if not done_runs:
            continue
        latest = done_runs[0]
        risk = (latest.get("overall_risk") or "").lower()
        if label == "positive":
            pos_eval += 1
            if risk == "high":
                pos_hit += 1
        elif label == "negative":
            neg_eval += 1
            if risk == "high":
                neg_fp += 1
            if subtype == "assembly_error_hard_negative":
                hard_neg_eval += 1
                if risk == "high":
                    hard_neg_fp += 1
            elif subtype == "clean_negative":
                clean_neg_eval += 1
                if risk == "high":
                    clean_neg_fp += 1

    return {
        "total_papers": len(papers),
        "eval_papers": len(eval_papers),
        "total_runs": len(runs),
        "active_runs": active_runs,
        "completed_runs": completed_runs,
        "failed_runs": failed_runs,
        "risk_counts": risk_counts,
        "signal_class_counts": signal_class_counts,
        "evidence_tier_counts": evidence_tier_counts,
        "eval_positive_total": sum(1 for p in eval_papers if (p.get("eval_label") or "").lower() == "positive"),
        "eval_positive_evaluated": pos_eval,
        "eval_positive_hits": pos_hit,
        "eval_positive_recall": round(pos_hit / pos_eval, 4) if pos_eval > 0 else None,
        "eval_negative_total": sum(1 for p in eval_papers if (p.get("eval_label") or "").lower() == "negative"),
        "eval_negative_evaluated": neg_eval,
        "eval_negative_fps": neg_fp,
        "eval_negative_fpr": round(neg_fp / neg_eval, 4) if neg_eval > 0 else None,
        "eval_hard_negative_total": sum(
            1 for p in eval_papers if (p.get("eval_subtype") or "").lower() == "assembly_error_hard_negative"
        ),
        "eval_hard_negative_evaluated": hard_neg_eval,
        "eval_hard_negative_fps": hard_neg_fp,
        "eval_hard_negative_fpr": round(hard_neg_fp / hard_neg_eval, 4) if hard_neg_eval > 0 else None,
        "eval_clean_negative_total": sum(
            1 for p in eval_papers if (p.get("eval_subtype") or "").lower() == "clean_negative"
        ),
        "eval_clean_negative_evaluated": clean_neg_eval,
        "eval_clean_negative_fps": clean_neg_fp,
        "eval_clean_negative_fpr": round(clean_neg_fp / clean_neg_eval, 4) if clean_neg_eval > 0 else None,
        "verify_total": verify_total,
        "verify_passed": verify_passed,
        "verify_pass_rate": round(verify_passed / verify_total, 4) if verify_total > 0 else None,
        "total_prompt_tokens": total_prompt,
        "total_completion_tokens": total_completion,
        "total_tokens": total_tokens,
        "avg_duration_ms": round(sum(durations) / len(durations), 1) if durations else 0.0,
        "by_model": by_model,
    }
