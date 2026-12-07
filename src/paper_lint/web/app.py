"""FastAPI Web Portal backend with background run manager, SQLite telemetry, and SSE streaming."""

from __future__ import annotations

import asyncio
import inspect
import json
import os
import subprocess
import sys
import threading
import time
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import markdown
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sse_starlette.sse import EventSourceResponse

from paper_lint import db, ingest

STATIC_DIR = Path(__file__).resolve().parent / "static"
INDEX_HTML = STATIC_DIR / "index.html"
from paper_lint.runner import DEFAULT_BASE_URL, DEFAULT_MODEL
TERMINAL_STATUSES = {"done", "completed", "failed", "error", "cancelled"}
ACTIVE_STATUSES = {"queued", "pending", "fetching", "auditing", "verifying", "skeptic", "running"}
TABULAR_EXTS = {".xlsx", ".xls", ".csv", ".tsv"}


class CreateRunRequest(BaseModel):
    doi: str = Field(..., min_length=1, description="Paper DOI or local slug")
    model: str = Field(default=DEFAULT_MODEL, min_length=1)
    blind_mode: bool = Field(default=True)
    max_turns: int = Field(default=25, ge=1, le=100)


class CreateEvalRunRequest(BaseModel):
    model: str = Field(default=DEFAULT_MODEL, min_length=1)
    blind_mode: bool = Field(default=True)
    case_ids: list[str] | None = Field(default=None)
    max_turns: int = Field(default=25, ge=1, le=100)


def _safe_read_text(path: Path) -> str | None:
    try:
        if path.is_file():
            return path.read_text(encoding="utf-8", errors="replace")
    except Exception:
        return None
    return None


def _safe_read_json(path: Path) -> Any:
    raw = _safe_read_text(path)
    if not raw:
        return None
    try:
        return json.loads(raw)
    except Exception:
        return None


def _count_tabular_files(directory: Path) -> int:
    if not directory.is_dir():
        return 0
    return sum(
        1
        for p in directory.iterdir()
        if p.is_file() and p.suffix.lower() in TABULAR_EXTS and not p.name.startswith("~$")
    )


def _extract_institutions(metadata: dict[str, Any]) -> list[str]:
    seen: list[str] = []
    for author in metadata.get("authors") or []:
        for aff in author.get("affiliations") or []:
            text = str(aff).strip()
            if text and text not in seen:
                seen.append(text)
    return seen


def _list_models_from_runner(base_url: str) -> list[str]:
    try:
        from paper_lint import runner

        if hasattr(runner, "list_available_models"):
            models = runner.list_available_models(base_url=base_url)
            if models:
                return list(models)
    except Exception:
        pass
    return [DEFAULT_MODEL]


def _load_eval_manifest_safe() -> list[dict[str, Any]]:
    try:
        from paper_lint import eval_set

        if hasattr(eval_set, "load_eval_manifest"):
            data = eval_set.load_eval_manifest()
            if isinstance(data, list):
                return data
    except Exception:
        pass
    manifest_path = db.PROJECT_ROOT / "data" / "eval" / "eval_manifest.json"
    parsed = _safe_read_json(manifest_path)
    if isinstance(parsed, list):
        return parsed
    if isinstance(parsed, dict) and isinstance(parsed.get("cases"), list):
        return parsed["cases"]
    return []


def _call_with_supported_kwargs(fn: Any, *args: Any, **kwargs: Any) -> Any:
    """Invoke a callable passing only keyword arguments accepted by its signature."""
    sig = inspect.signature(fn)
    accepts_var_kw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values())
    if accepts_var_kw:
        return fn(*args, **kwargs)
    filtered = {k: v for k, v in kwargs.items() if k in sig.parameters}
    return fn(*args, **filtered)


class RunManager:
    """Thread-pool background execution manager with cancellation and SSE pub/sub."""

    def __init__(
        self,
        *,
        db_path: Path | str | None = None,
        papers_dir: Path | str | None = None,
        base_url: str | None = None,
        concurrency: int = 2,
    ) -> None:
        self._explicit_db_path = Path(db_path) if db_path is not None else None
        self.papers_dir = Path(papers_dir) if papers_dir is not None else (db.PROJECT_ROOT / "data" / "papers")
        self.base_url = (
            base_url
            or os.environ.get("PAPER_LINT_BASE_URL")
            or os.environ.get("OPENAI_BASE_URL")
            or DEFAULT_BASE_URL
        )
        self.concurrency = max(1, int(concurrency))
        self.executor = ThreadPoolExecutor(max_workers=self.concurrency, thread_name_prefix="paper-lint-run")
        self._lock = threading.RLock()
        self._cancel_events: dict[str, threading.Event] = {}
        self._futures: dict[str, Future[Any]] = {}
        self._subscribers: dict[str, list[tuple[asyncio.AbstractEventLoop, asyncio.Queue[dict[str, Any]]]]] = {}

    @property
    def db_path(self) -> Path:
        return db.get_db_path(self._explicit_db_path)

    def shutdown(self) -> None:
        with self._lock:
            for ev in self._cancel_events.values():
                ev.set()
        self.executor.shutdown(wait=False, cancel_futures=True)

    def subscribe(self, run_id: str) -> tuple[asyncio.AbstractEventLoop, asyncio.Queue[dict[str, Any]]]:
        loop = asyncio.get_running_loop()
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        sub = (loop, queue)
        with self._lock:
            self._subscribers.setdefault(run_id, []).append(sub)
        return sub

    def unsubscribe(self, run_id: str, sub: tuple[asyncio.AbstractEventLoop, asyncio.Queue[dict[str, Any]]]) -> None:
        with self._lock:
            subs = self._subscribers.get(run_id)
            if not subs:
                return
            try:
                subs.remove(sub)
            except ValueError:
                pass
            if not subs:
                self._subscribers.pop(run_id, None)

    def publish(self, run_id: str, event: dict[str, Any]) -> None:
        with self._lock:
            subs = list(self._subscribers.get(run_id, []))
        for loop, queue in subs:
            try:
                if not loop.is_closed():
                    loop.call_soon_threadsafe(queue.put_nowait, event)
            except RuntimeError:
                pass

    def _resolve_paper_dir(self, doi: str) -> tuple[Path, Path]:
        paper = db.get_paper(doi, db_path=self.db_path)
        if paper and paper.get("source_data_dir"):
            sd = Path(paper["source_data_dir"])
            pdir = sd.parent if sd.name == "source_data" else sd
            return pdir, sd
        slug = ingest.doi_to_slug(doi)
        pdir = self.papers_dir / slug
        return pdir, pdir / "source_data"

    def submit_run(
        self,
        *,
        doi: str,
        model: str = DEFAULT_MODEL,
        blind_mode: bool = True,
        max_turns: int = 25,
    ) -> dict[str, Any]:
        norm_doi = ingest.normalize_doi(doi)
        if not norm_doi:
            raise ValueError("DOI must not be empty")

        paper_dir, source_data_dir = self._resolve_paper_dir(norm_doi)
        needs_fetch = _count_tabular_files(source_data_dir) == 0
        initial_status = "fetching" if needs_fetch else "queued"
        initial_stage = "Fetching Source Data" if needs_fetch else "Queued"

        run = db.create_run(
            doi=norm_doi,
            model=model,
            base_url=self.base_url,
            blind_mode=blind_mode,
            status=initial_status,
            current_stage=initial_stage,
            db_path=self.db_path,
        )
        run_id = run["id"]

        cancel_event = threading.Event()
        with self._lock:
            self._cancel_events[run_id] = cancel_event
            future = self.executor.submit(
                self._execute_run,
                run_id,
                norm_doi,
                paper_dir,
                source_data_dir,
                needs_fetch,
                model,
                blind_mode,
                max_turns,
                cancel_event,
            )
            self._futures[run_id] = future

        return {
            "run_id": run_id,
            "doi": norm_doi,
            "model": model,
            "blind_mode": blind_mode,
            "status": initial_status,
        }

    def _emit_and_record(
        self,
        run_id: str,
        event_type: str,
        *,
        turn: int = 0,
        stage: str | None = None,
        tool_name: str | None = None,
        payload: Any = None,
        prompt_tokens: int = 0,
        completion_tokens: int = 0,
    ) -> dict[str, Any]:
        ev = db.append_event(
            run_id,
            event_type,
            turn=turn,
            stage=stage,
            tool_name=tool_name,
            payload=payload,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            db_path=self.db_path,
        )
        self.publish(run_id, ev)
        return ev

    def _execute_run(
        self,
        run_id: str,
        norm_doi: str,
        paper_dir: Path,
        source_data_dir: Path,
        needs_fetch: bool,
        model: str,
        blind_mode: bool,
        max_turns: int,
        cancel_event: threading.Event,
    ) -> None:
        try:
            if cancel_event.is_set():
                db.update_run(
                    run_id,
                    status="cancelled",
                    current_stage="Cancelled",
                    finished_at=db.utc_now_iso(),
                    db_path=self.db_path,
                )
                self._emit_and_record(run_id, "cancelled", stage="Cancelled", payload={"message": "Cancelled before start"})
                return

            if needs_fetch:
                db.update_run(run_id, status="fetching", current_stage="Fetching Source Data", db_path=self.db_path)
                self._emit_and_record(
                    run_id,
                    "status",
                    stage="Fetching Source Data",
                    payload={"status": "fetching", "message": f"Fetching metadata & Source Data for {norm_doi}"},
                )
                manifest = ingest.fetch_nature_source_data(norm_doi, paper_dir, skip_existing=True)
                metadata = _safe_read_json(paper_dir / "metadata.json") or {}
                db.upsert_paper(
                    {
                        "doi": norm_doi,
                        "slug": manifest.get("doi_slug") or ingest.doi_to_slug(norm_doi),
                        "title": manifest.get("title") or metadata.get("title"),
                        "journal": manifest.get("journal") or metadata.get("journal"),
                        "pub_date": manifest.get("published_date") or metadata.get("published_date"),
                        "authors": metadata.get("authors") or [],
                        "institutions": _extract_institutions(metadata),
                        "pubpeer_url": manifest.get("pubpeer_url") or manifest.get("pubpeer_search_url"),
                        "source_data_dir": str(paper_dir / "source_data"),
                        "file_count": int(manifest.get("file_count", 0)),
                    },
                    db_path=self.db_path,
                )
                self._emit_and_record(
                    run_id,
                    "stage",
                    stage="Source Data Ready",
                    payload={
                        "message": f"Downloaded {manifest.get('file_count', 0)} source data file(s)",
                        "file_count": manifest.get("file_count", 0),
                    },
                )
                if int(manifest.get("file_count", 0)) == 0:
                    raise RuntimeError(f"No downloadable tabular Source Data found for {norm_doi}")

            if cancel_event.is_set():
                db.update_run(
                    run_id,
                    status="cancelled",
                    current_stage="Cancelled",
                    finished_at=db.utc_now_iso(),
                    db_path=self.db_path,
                )
                self._emit_and_record(run_id, "cancelled", stage="Cancelled", payload={"message": "Cancelled before audit"})
                return

            db.update_run(run_id, status="auditing", current_stage="Stage 1", db_path=self.db_path)

            if db.get_paper(norm_doi, db_path=self.db_path) is None and source_data_dir.is_dir():
                db.upsert_paper(
                    {
                        "doi": norm_doi,
                        "slug": ingest.doi_to_slug(norm_doi),
                        "source_data_dir": str(source_data_dir),
                        "file_count": _count_tabular_files(source_data_dir),
                    },
                    db_path=self.db_path,
                )

            def _on_runner_event(ev: dict[str, Any]) -> None:
                if isinstance(ev, dict):
                    self.publish(run_id, ev)

            from paper_lint import runner

            target_arg = norm_doi if db.get_paper(norm_doi, db_path=self.db_path) is not None else str(paper_dir)
            _call_with_supported_kwargs(
                runner.run_audit,
                target_arg,
                model=model,
                base_url=self.base_url,
                blind_mode=blind_mode,
                max_turns=max_turns,
                run_id=run_id,
                cancel_event=cancel_event,
                event_callback=_on_runner_event,
                db_path=self.db_path,
            )
        except Exception as exc:
            db.update_run(
                run_id,
                status="failed",
                error_message=str(exc),
                finished_at=db.utc_now_iso(),
                db_path=self.db_path,
            )
            self._emit_and_record(
                run_id,
                "error",
                stage="Error",
                payload={"error": str(exc)},
            )
        finally:
            final_run = db.get_run(run_id, db_path=self.db_path) or {}
            self.publish(
                run_id,
                {
                    "event_type": "complete",
                    "run_id": run_id,
                    "status": final_run.get("status", "done"),
                    "stage": final_run.get("current_stage") or final_run.get("status"),
                    "turn": final_run.get("turns", 0),
                    "total_tokens": final_run.get("total_tokens", 0),
                    "overall_risk": final_run.get("overall_risk"),
                    "signal_class": final_run.get("signal_class"),
                    "evidence_tier": final_run.get("evidence_tier"),
                    "conclusion_impact": final_run.get("conclusion_impact"),
                    "verify_exit_code": final_run.get("verify_exit_code"),
                    "error": final_run.get("error_message"),
                },
            )
            with self._lock:
                self._cancel_events.pop(run_id, None)
                self._futures.pop(run_id, None)

    def cancel_run(self, run_id: str) -> dict[str, Any]:
        run = db.get_run(run_id, db_path=self.db_path)
        if run is None:
            raise KeyError(f"Run {run_id!r} not found")

        with self._lock:
            ev = self._cancel_events.get(run_id)
            fut = self._futures.get(run_id)

        cancelled_before_start = False
        if ev is not None:
            ev.set()
        if fut is not None and fut.cancel():
            cancelled_before_start = True

        current_status = (run.get("status") or "").lower()
        if cancelled_before_start or (ev is None and current_status in ACTIVE_STATUSES):
            updated = db.update_run(
                run_id,
                status="cancelled",
                current_stage="Cancelled",
                finished_at=db.utc_now_iso(),
                db_path=self.db_path,
            )
            self._emit_and_record(run_id, "cancelled", stage="Cancelled", payload={"message": "Run cancelled"})
            self.publish(
                run_id,
                {
                    "event_type": "complete",
                    "run_id": run_id,
                    "status": "cancelled",
                    "stage": "Cancelled",
                },
            )
            with self._lock:
                self._cancel_events.pop(run_id, None)
                self._futures.pop(run_id, None)
            return {"run_id": run_id, "cancelled": True, "status": (updated or {}).get("status", "cancelled")}

        if ev is not None:
            self._emit_and_record(
                run_id,
                "cancel_requested",
                stage=run.get("current_stage"),
                payload={"message": "Cancellation requested; stopping cleanly at next checkpoint"},
            )
            return {"run_id": run_id, "cancelled": True, "status": current_status}

        return {"run_id": run_id, "cancelled": False, "status": current_status}


def _execute_rerun_verify(run_id: str, run: dict[str, Any], db_path: Path) -> dict[str, Any]:
    """Run verify.py via runner.rerun_verify when available, falling back to direct subprocess."""
    started = time.perf_counter()
    try:
        from paper_lint import runner

        if hasattr(runner, "rerun_verify"):
            res = _call_with_supported_kwargs(runner.rerun_verify, run_id, db_path=db_path)
            elapsed_ms = int(round((time.perf_counter() - started) * 1000))
            if isinstance(res, dict):
                out = {
                    "run_id": run_id,
                    "exit_code": int(res.get("exit_code", res.get("verify_exit_code", -1))),
                    "stdout": str(res.get("stdout", res.get("verify_stdout", "")) or ""),
                    "stderr": str(res.get("stderr", "") or ""),
                    "duration_ms": int(res.get("duration_ms", elapsed_ms)),
                }
                for extra in ("schema_valid", "passed", "errors"):
                    if extra in res:
                        out[extra] = res[extra]
                return out
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except HTTPException:
        raise
    except ImportError:
        pass

    audit_dir_raw = run.get("audit_dir")
    if not audit_dir_raw:
        raise HTTPException(status_code=400, detail=f"Run {run_id} has no audit_dir recorded")
    audit_dir = Path(audit_dir_raw)
    verify_script = audit_dir / "verify.py"
    if not verify_script.is_file():
        raise HTTPException(status_code=400, detail=f"verify.py not found at {verify_script}")

    venv_py = db.PROJECT_ROOT / ".venv" / "Scripts" / "python.exe"
    python_exe = str(venv_py) if venv_py.is_file() else sys.executable
    paper = db.get_paper(run["doi"], db_path=db_path) if run.get("doi") else None
    env = os.environ.copy()
    env["AUDIT_DIR"] = str(audit_dir)
    if paper and paper.get("source_data_dir"):
        env["SOURCE_DATA_DIR"] = str(paper["source_data_dir"])

    proc = subprocess.run(
        [python_exe, str(verify_script)],
        cwd=str(audit_dir.parent if audit_dir.parent.is_dir() else audit_dir),
        capture_output=True,
        text=True,
        timeout=120,
        env=env,
    )
    elapsed_ms = int(round((time.perf_counter() - started) * 1000))
    db.update_run(
        run_id,
        verify_exit_code=proc.returncode,
        verify_stdout=proc.stdout,
        db_path=db_path,
    )
    return {
        "run_id": run_id,
        "exit_code": proc.returncode,
        "stdout": proc.stdout or "",
        "stderr": proc.stderr or "",
        "duration_ms": elapsed_ms,
    }


def create_app(
    *,
    db_path: Path | str | None = None,
    papers_dir: Path | str | None = None,
    base_url: str | None = None,
    concurrency: int = 2,
) -> FastAPI:
    """Create and configure the paper-lint FastAPI application."""
    manager = RunManager(
        db_path=db_path,
        papers_dir=papers_dir,
        base_url=base_url,
        concurrency=concurrency,
    )

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        db.init_db(manager.db_path)
        yield
        manager.shutdown()

    fastapi_app = FastAPI(
        title="paper-lint — Automated Research Spreadsheet Linter",
        version="0.1.0",
        description="Automated Numerical & Structural Linter for Public Research Spreadsheets (Signal, Not Verdict)",
        lifespan=lifespan,
    )
    fastapi_app.state.run_manager = manager

    @fastapi_app.get("/", include_in_schema=False)
    def serve_index():
        if not INDEX_HTML.is_file():
            raise HTTPException(status_code=500, detail="index.html missing")
        return FileResponse(INDEX_HTML, media_type="text/html")

    @fastapi_app.get("/api/models")
    def api_models() -> dict[str, Any]:
        models = _list_models_from_runner(manager.base_url)
        default = DEFAULT_MODEL if DEFAULT_MODEL in models else (models[0] if models else DEFAULT_MODEL)
        return {
            "models": models,
            "default": default,
            "base_url": manager.base_url,
        }

    @fastapi_app.get("/api/dashboard")
    def api_dashboard() -> dict[str, Any]:
        stats = db.get_dashboard_stats(db_path=manager.db_path)
        stats["tokens"] = {
            "prompt": stats.get("total_prompt_tokens", 0),
            "completion": stats.get("total_completion_tokens", 0),
            "total": stats.get("total_tokens", 0),
        }
        stats["eval_positives_total"] = stats.get("eval_positive_evaluated", 0)
        stats["eval_positives_hit"] = stats.get("eval_positive_hits", 0)
        stats["eval_negatives_total"] = stats.get("eval_negative_evaluated", 0)
        stats["eval_negatives_fp"] = stats.get("eval_negative_fps", 0)
        stats["eval_hard_negatives_total"] = stats.get("eval_hard_negative_evaluated", 0)
        stats["eval_hard_negatives_fp"] = stats.get("eval_hard_negative_fps", 0)
        return stats

    @fastapi_app.get("/api/papers")
    def api_papers(eval_only: bool = Query(default=False)) -> dict[str, Any]:
        papers = db.list_papers(eval_only=eval_only, db_path=manager.db_path)
        enriched: list[dict[str, Any]] = []
        for p in papers:
            item = dict(p)
            item["pubpeer_search_url"] = ingest.pubpeer_search_url(p["doi"])
            lr = p.get("latest_run") or {}
            item["latest_run_id"] = lr.get("id")
            item["latest_status"] = lr.get("status")
            item["latest_risk"] = lr.get("overall_risk")
            item["latest_signal_class"] = lr.get("signal_class")
            item["latest_evidence_tier"] = lr.get("evidence_tier")
            item["latest_conclusion_impact"] = lr.get("conclusion_impact")
            item["latest_model"] = lr.get("model")
            item["latest_verify_exit_code"] = lr.get("verify_exit_code")
            item["latest_total_tokens"] = lr.get("total_tokens")
            enriched.append(item)
        return {"papers": enriched, "total": len(enriched)}

    @fastapi_app.post("/api/runs")
    def api_create_run(req: CreateRunRequest) -> dict[str, Any]:
        try:
            return manager.submit_run(
                doi=req.doi,
                model=req.model,
                blind_mode=req.blind_mode,
                max_turns=req.max_turns,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @fastapi_app.post("/api/eval/run")
    def api_create_eval_runs(req: CreateEvalRunRequest) -> dict[str, Any]:
        eval_papers = db.list_papers(eval_only=True, db_path=manager.db_path)
        if not eval_papers and manager._explicit_db_path is None:
            manifest = _load_eval_manifest_safe()
            for entry in manifest:
                if entry.get("doi"):
                    db.upsert_paper(
                        {
                            "doi": entry["doi"],
                            "slug": entry.get("slug") or ingest.doi_to_slug(entry["doi"]),
                            "title": entry.get("title"),
                            "journal": entry.get("journal", "Nature"),
                            "pubpeer_url": entry.get("pubpeer_url"),
                            "file_count": entry.get("source_data_count", 0),
                            "eval_case_id": entry.get("case_id"),
                            "eval_label": entry.get("label"),
                            "eval_subtype": entry.get("eval_subtype"),
                            "expected_patterns": entry.get("expected_patterns"),
                        },
                        db_path=manager.db_path,
                    )
            eval_papers = db.list_papers(eval_only=True, db_path=manager.db_path)

        if req.case_ids:
            wanted = {cid.strip().upper() for cid in req.case_ids if cid and cid.strip()}
            eval_papers = [p for p in eval_papers if (p.get("eval_case_id") or "").upper() in wanted]

        if not eval_papers:
            raise HTTPException(status_code=400, detail="No matching Eval Set papers found to queue")

        queued: list[dict[str, Any]] = []
        for p in eval_papers:
            res = manager.submit_run(
                doi=p["doi"],
                model=req.model,
                blind_mode=req.blind_mode,
                max_turns=req.max_turns,
            )
            res["case_id"] = p.get("eval_case_id")
            queued.append(res)

        return {
            "run_ids": [q["run_id"] for q in queued],
            "runs": queued,
            "model": req.model,
            "blind_mode": req.blind_mode,
        }

    @fastapi_app.get("/api/runs")
    def api_list_runs(
        model: str | None = Query(default=None),
        status: str | None = Query(default=None),
        doi: str | None = Query(default=None),
        limit: int = Query(default=200, ge=1, le=2000),
    ) -> dict[str, Any]:
        # Allow both exact and substring DOI filtering
        runs = db.list_runs(model=model, status=status, limit=limit, db_path=manager.db_path)
        if doi:
            needle = doi.strip().lower()
            runs = [r for r in runs if needle in (r.get("doi") or "").lower()]
        return {"runs": runs, "total": len(runs)}

    @fastapi_app.get("/api/runs/{run_id}")
    def api_get_run(run_id: str) -> dict[str, Any]:
        run = db.get_run(run_id, db_path=manager.db_path)
        if run is None:
            raise HTTPException(status_code=404, detail=f"Run {run_id!r} not found")

        doi = run.get("doi") or ""
        paper = db.get_paper(doi, db_path=manager.db_path) if doi else None
        if paper is None:
            paper = {"doi": doi}
        else:
            paper = dict(paper)

        paper["doi_url"] = f"https://doi.org/{doi}" if doi else None
        paper["pubpeer_search_url"] = ingest.pubpeer_search_url(doi) if doi else None
        if not paper.get("pubpeer_url"):
            paper["pubpeer_url"] = paper["pubpeer_search_url"]

        audit_json = None
        report_md = None
        report_html = None
        verify_py = None
        skeptic_json = None
        blind_map = None

        if run.get("audit_dir"):
            adir = Path(run["audit_dir"])
            audit_json = _safe_read_json(adir / "audit.json")
            report_md = _safe_read_text(adir / "report.md")
            if report_md:
                report_html = markdown.markdown(
                    report_md,
                    extensions=["tables", "fenced_code", "nl2br"],
                )
            verify_py = _safe_read_text(adir / "verify.py")
            skeptic_json = _safe_read_json(adir / "skeptic.json")
            blind_map = _safe_read_json(adir / "blind_map.json")

        events = db.list_events(run_id, db_path=manager.db_path)

        return {
            "run": run,
            "paper": paper,
            "audit_json": audit_json,
            "report_md": report_md,
            "report_html": report_html,
            "verify_py": verify_py,
            "skeptic_json": skeptic_json,
            "blind_map": blind_map,
            "events": events,
        }

    @fastapi_app.post("/api/runs/{run_id}/cancel")
    def api_cancel_run(run_id: str) -> dict[str, Any]:
        try:
            return manager.cancel_run(run_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @fastapi_app.post("/api/runs/{run_id}/rerun-verify")
    def api_rerun_verify(run_id: str) -> dict[str, Any]:
        run = db.get_run(run_id, db_path=manager.db_path)
        if run is None:
            raise HTTPException(status_code=404, detail=f"Run {run_id!r} not found")
        return _execute_rerun_verify(run_id, run, manager.db_path)

    @fastapi_app.get("/api/runs/{run_id}/stream")
    async def api_stream_run(run_id: str):
        run = db.get_run(run_id, db_path=manager.db_path)
        if run is None:
            raise HTTPException(status_code=404, detail=f"Run {run_id!r} not found")

        async def event_generator():
            sub = manager.subscribe(run_id)
            _, queue = sub
            last_seq = 0
            try:
                history = db.list_events(run_id, db_path=manager.db_path)
                for ev in history:
                    seq = int(ev.get("seq") or 0)
                    if seq > last_seq:
                        last_seq = seq
                    yield {
                        "event": "run_event",
                        "id": str(seq),
                        "data": json.dumps(ev, ensure_ascii=False),
                    }

                latest_run = db.get_run(run_id, db_path=manager.db_path) or {}
                if (latest_run.get("status") or "").lower() in TERMINAL_STATUSES:
                    yield {
                        "event": "complete",
                        "data": json.dumps(
                            {
                                "event_type": "complete",
                                "run_id": run_id,
                                "status": latest_run.get("status"),
                                "stage": latest_run.get("current_stage") or latest_run.get("status"),
                                "turn": latest_run.get("turns", 0),
                                "total_tokens": latest_run.get("total_tokens", 0),
                                "overall_risk": latest_run.get("overall_risk"),
                                "signal_class": latest_run.get("signal_class"),
                                "evidence_tier": latest_run.get("evidence_tier"),
                                "conclusion_impact": latest_run.get("conclusion_impact"),
                                "verify_exit_code": latest_run.get("verify_exit_code"),
                                "error": latest_run.get("error_message"),
                            },
                            ensure_ascii=False,
                        ),
                    }
                    return

                while True:
                    try:
                        ev = await asyncio.wait_for(queue.get(), timeout=15.0)
                    except asyncio.TimeoutError:
                        latest_run = db.get_run(run_id, db_path=manager.db_path) or {}
                        if (latest_run.get("status") or "").lower() in TERMINAL_STATUSES:
                            yield {
                                "event": "complete",
                                "data": json.dumps(
                                    {
                                        "event_type": "complete",
                                        "run_id": run_id,
                                        "status": latest_run.get("status"),
                                        "stage": latest_run.get("current_stage") or latest_run.get("status"),
                                        "turn": latest_run.get("turns", 0),
                                        "total_tokens": latest_run.get("total_tokens", 0),
                                        "overall_risk": latest_run.get("overall_risk"),
                                        "signal_class": latest_run.get("signal_class"),
                                        "evidence_tier": latest_run.get("evidence_tier"),
                                        "conclusion_impact": latest_run.get("conclusion_impact"),
                                        "verify_exit_code": latest_run.get("verify_exit_code"),
                                    },
                                    ensure_ascii=False,
                                ),
                            }
                            return
                        yield {"comment": "keepalive"}
                        continue

                    if ev.get("event_type") == "complete":
                        yield {
                            "event": "complete",
                            "data": json.dumps(ev, ensure_ascii=False),
                        }
                        return

                    seq = int(ev.get("seq") or 0)
                    if seq and seq <= last_seq:
                        continue
                    if seq > last_seq:
                        last_seq = seq
                    yield {
                        "event": "run_event",
                        "id": str(seq) if seq else None,
                        "data": json.dumps(ev, ensure_ascii=False),
                    }
            finally:
                manager.unsubscribe(run_id, sub)

        return EventSourceResponse(event_generator())

    @fastapi_app.get("/api/eval/matrix")
    def api_eval_matrix() -> dict[str, Any]:
        matrix = db.get_eval_matrix(db_path=manager.db_path)
        manifest = _load_eval_manifest_safe()
        manifest_by_case = {str(m.get("case_id")): m for m in manifest if m.get("case_id")}
        manifest_by_doi = {str(m.get("doi")): m for m in manifest if m.get("doi")}

        if not matrix["cases"] and manifest and manager._explicit_db_path is None:
            matrix["cases"] = [
                {
                    "case_id": m.get("case_id"),
                    "doi": m.get("doi"),
                    "slug": m.get("slug"),
                    "title": m.get("title"),
                    "journal": m.get("journal", "Nature"),
                    "domain": m.get("domain"),
                    "label": m.get("label"),
                    "eval_subtype": m.get("eval_subtype"),
                    "expected_signal_class": m.get("expected_signal_class"),
                    "expected_evidence_tier": m.get("expected_evidence_tier"),
                    "expected_patterns": m.get("expected_patterns"),
                    "pubpeer_url": m.get("pubpeer_url"),
                    "file_count": m.get("source_data_count", 0),
                }
                for m in manifest
            ]

        for case in matrix["cases"]:
            m = manifest_by_case.get(str(case.get("case_id"))) or manifest_by_doi.get(str(case.get("doi")))
            if m:
                case.setdefault("domain", m.get("domain"))
                case.setdefault("live_verification_note", m.get("live_verification_note"))
                case.setdefault("expected_signal_class", m.get("expected_signal_class"))
                case.setdefault("expected_evidence_tier", m.get("expected_evidence_tier"))
                if not case.get("eval_subtype"):
                    case["eval_subtype"] = m.get("eval_subtype")
                if not case.get("pubpeer_url"):
                    case["pubpeer_url"] = m.get("pubpeer_url")

        # Add `outcome` alias alongside `grade` for UI & API consumers, and `avg_tokens` per model
        for cid, model_cells in matrix["cells"].items():
            for model_name, cell in model_cells.items():
                if isinstance(cell, dict):
                    cell["outcome"] = cell.get("grade")

        for model_name, ms in matrix["model_summaries"].items():
            eval_count = int(ms.get("positives_evaluated", 0)) + int(ms.get("negatives_evaluated", 0))
            ms["avg_tokens"] = round(ms.get("total_tokens", 0) / eval_count, 1) if eval_count > 0 else 0.0

        return matrix

    return fastapi_app


app = create_app()
