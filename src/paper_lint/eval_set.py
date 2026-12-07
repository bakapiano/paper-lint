"""Eval Set manifest loader, SQLite sync helper, and 3-tier scoring utilities."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from paper_lint import db
from paper_lint.ingest import doi_to_slug, normalize_doi, pubpeer_search_url

DEFAULT_MANIFEST_PATH = db.PROJECT_ROOT / "data" / "eval" / "eval_manifest.json"
DEFAULT_PAPERS_DIR = db.PROJECT_ROOT / "data" / "papers"

SUBTYPE_SELECTIVE_REUSE = "selective_or_reuse_signal"
SUBTYPE_HARD_NEGATIVE = "assembly_error_hard_negative"
SUBTYPE_CLEAN_NEGATIVE = "clean_negative"


def _case_sort_key(case_id: str | None) -> tuple[int, str, int]:
    if not case_id:
        return (3, "", 0)
    prefix = "".join(ch for ch in str(case_id) if ch.isalpha()).upper()
    digits = "".join(ch for ch in str(case_id) if ch.isdigit())
    order = 0 if prefix == "P" else (1 if prefix == "H" else (2 if prefix == "N" else 3))
    return (order, prefix, int(digits) if digits else 0)


def _resolve_eval_subtype(entry: dict[str, Any]) -> str:
    raw = str(entry.get("eval_subtype") or "").strip().lower()
    if raw:
        return raw
    label = str(entry.get("label") or entry.get("eval_label") or "").strip().lower()
    if label == "positive":
        return SUBTYPE_SELECTIVE_REUSE
    if label == "negative":
        return SUBTYPE_CLEAN_NEGATIVE
    return ""


def _resolve_expected_signal_class(entry: dict[str, Any], subtype: str) -> str:
    raw = str(entry.get("expected_signal_class") or "").strip().lower()
    if raw:
        return raw
    if subtype == SUBTYPE_SELECTIVE_REUSE:
        return "selective_or_reuse_signal"
    if subtype == SUBTYPE_HARD_NEGATIVE:
        return "systematic_assembly_error"
    if subtype == SUBTYPE_CLEAN_NEGATIVE:
        return "none"
    return ""


def _resolve_expected_evidence_tier(entry: dict[str, Any], subtype: str) -> str:
    raw = str(entry.get("expected_evidence_tier") or "").strip().lower()
    if raw:
        return raw
    if subtype == SUBTYPE_SELECTIVE_REUSE:
        return "tier_1a"
    if subtype == SUBTYPE_HARD_NEGATIVE:
        return "tier_2"
    if subtype == SUBTYPE_CLEAN_NEGATIVE:
        return "none"
    return ""


def _extract_institutions(authors: list[dict[str, Any]]) -> list[str]:
    seen: set[str] = set()
    institutions: list[str] = []
    for author in authors or []:
        for aff in author.get("affiliations") or []:
            text = str(aff).strip()
            if text and text not in seen:
                seen.add(text)
                institutions.append(text)
    return institutions


def _safe_read_json(path: Path) -> Any:
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def load_eval_manifest(manifest_path: Path | str | None = None) -> list[dict[str, Any]]:
    """Load the Eval Set manifest (`data/eval/eval_manifest.json`) as a sorted list of case dicts."""
    path = Path(manifest_path) if manifest_path is not None else DEFAULT_MANIFEST_PATH
    if not path.exists():
        raise FileNotFoundError(f"Eval manifest not found at {path}")

    raw = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(raw, dict) and isinstance(raw.get("cases"), list):
        cases = list(raw["cases"])
    elif isinstance(raw, list):
        cases = list(raw)
    else:
        raise ValueError(f"Unexpected eval manifest format in {path}")

    normalized: list[dict[str, Any]] = []
    for item in cases:
        entry = dict(item)
        doi = normalize_doi(str(entry["doi"]))
        entry["doi"] = doi
        entry["slug"] = entry.get("slug") or doi_to_slug(doi)
        entry["label"] = str(entry.get("label", "")).strip().lower()
        subtype = _resolve_eval_subtype(entry)
        entry["eval_subtype"] = subtype
        entry["expected_signal_class"] = _resolve_expected_signal_class(entry, subtype)
        entry["expected_evidence_tier"] = _resolve_expected_evidence_tier(entry, subtype)
        normalized.append(entry)

    normalized.sort(key=lambda c: _case_sort_key(c.get("case_id")))
    return normalized


def sync_eval_set_to_db(
    manifest_path: Path | str | None = None,
    *,
    db_path: Path | str | None = None,
    papers_dir: Path | str | None = None,
) -> list[dict[str, Any]]:
    """Register all Eval Set papers from `eval_manifest.json` into SQLite via `db.upsert_paper`."""
    db.init_db(db_path)
    cases = load_eval_manifest(manifest_path)
    papers_root = Path(papers_dir) if papers_dir is not None else DEFAULT_PAPERS_DIR

    synced: list[dict[str, Any]] = []
    for entry in cases:
        doi = entry["doi"]
        slug = entry["slug"]
        paper_dir = papers_root / slug
        source_data_dir = paper_dir / "source_data"

        meta = _safe_read_json(paper_dir / "metadata.json") or {}
        paper_manifest = _safe_read_json(paper_dir / "manifest.json") or {}

        authors = meta.get("authors") or []
        institutions = _extract_institutions(authors)

        local_files: list[Path] = []
        if source_data_dir.exists():
            local_files = sorted(
                p for p in source_data_dir.iterdir()
                if p.is_file() and p.suffix.lower() in (".xlsx", ".xls", ".csv", ".tsv")
            )

        file_count = (
            len(local_files)
            if local_files
            else int(paper_manifest.get("file_count") or entry.get("source_data_count") or 0)
        )

        pubpeer_url = (
            entry.get("pubpeer_url")
            or paper_manifest.get("pubpeer_url")
            or meta.get("pubpeer_url")
            or pubpeer_search_url(doi)
        )

        record = db.upsert_paper(
            {
                "doi": doi,
                "slug": slug,
                "title": entry.get("title") or paper_manifest.get("title") or meta.get("title") or "",
                "journal": entry.get("journal") or paper_manifest.get("journal") or meta.get("journal") or "Nature",
                "pub_date": entry.get("published_date")
                or paper_manifest.get("published_date")
                or meta.get("published_date"),
                "authors": authors,
                "institutions": institutions,
                "pubpeer_url": pubpeer_url,
                "source_data_dir": str(source_data_dir.resolve()),
                "file_count": file_count,
                "eval_case_id": entry["case_id"],
                "eval_label": entry["label"],
                "eval_subtype": entry.get("eval_subtype"),
                "expected_patterns": entry.get("expected_patterns"),
            },
            db_path=db_path,
        )
        synced.append(
            {
                "case_id": record.get("eval_case_id"),
                "doi": record.get("doi"),
                "slug": record.get("slug"),
                "label": record.get("eval_label"),
                "eval_subtype": record.get("eval_subtype") or entry.get("eval_subtype"),
                "expected_signal_class": entry.get("expected_signal_class"),
                "expected_evidence_tier": entry.get("expected_evidence_tier"),
                "file_count": record.get("file_count"),
                "source_data_dir": record.get("source_data_dir"),
            }
        )

    return synced


def _grade_run(label: str, run: dict[str, Any] | None) -> str:
    if not run:
        return "PENDING"
    status = str(run.get("status") or "").lower()
    if status in ("queued", "fetching", "auditing", "verifying", "skeptic", "running"):
        return "RUNNING"
    if status == "cancelled":
        return "CANCELLED"
    if status != "done":
        return "FAILED"

    risk = str(run.get("overall_risk") or "").lower()
    norm_label = label.strip().lower()
    if norm_label == "positive":
        return "HIT" if risk == "high" else "MISS"
    if norm_label == "negative":
        return "FP" if risk == "high" else "CLEAN"
    return risk.upper() or "DONE"


def _run_recency_key(run: dict[str, Any]) -> tuple[str, str]:
    return (
        str(run.get("finished_at") or ""),
        str(run.get("started_at") or ""),
    )


def _rate(numerator: int, denominator: int) -> float | None:
    return round(numerator / denominator, 4) if denominator > 0 else None


def _new_subtype_buckets() -> dict[str, dict[str, Any]]:
    return {
        SUBTYPE_SELECTIVE_REUSE: {
            "total": 0,
            "evaluated": 0,
            "hits": 0,
            "recall": None,
            "signal_class_matched": 0,
            "evidence_tier_matched": 0,
        },
        SUBTYPE_HARD_NEGATIVE: {
            "total": 0,
            "evaluated": 0,
            "fps": 0,
            "fpr": None,
            "classified_assembly_error": 0,
            "signal_class_matched": 0,
            "evidence_tier_matched": 0,
        },
        SUBTYPE_CLEAN_NEGATIVE: {
            "total": 0,
            "evaluated": 0,
            "fps": 0,
            "fpr": None,
            "signal_class_matched": 0,
            "evidence_tier_matched": 0,
        },
    }


def _finalize_subtype_buckets(buckets: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
    fab = buckets[SUBTYPE_SELECTIVE_REUSE]
    fab["recall"] = _rate(fab["hits"], fab["evaluated"])
    hn = buckets[SUBTYPE_HARD_NEGATIVE]
    hn["fpr"] = _rate(hn["fps"], hn["evaluated"])
    cn = buckets[SUBTYPE_CLEAN_NEGATIVE]
    cn["fpr"] = _rate(cn["fps"], cn["evaluated"])
    return buckets


def score_eval_runs(
    runs: list[dict[str, Any]],
    manifest: list[dict[str, Any]],
) -> dict[str, Any]:
    """Score Eval Set runs with 3-tier subtype breakdowns, verify pass rate, and per-model matrix.

    Metrics:
    - Positive Recall = % of evaluated positive cases flagged ``overall_risk == 'high'``.
    - Negative FPR    = % of evaluated negative cases (hard + clean) falsely flagged ``overall_risk == 'high'``.
    - Separate breakdowns by ``eval_subtype``:
      * ``selective_or_reuse_signal`` (positive recall)
      * ``assembly_error_hard_negative`` (hard-negative false-high rate + assembly-error classification rate)
      * ``clean_negative`` (clean-negative false-high rate)
    """
    ordered_cases: list[dict[str, Any]] = []
    for item in manifest:
        copied_case = dict(item)
        if copied_case.get("doi"):
            copied_case["doi"] = normalize_doi(str(copied_case["doi"]))
        copied_case["label"] = str(copied_case.get("label") or "").strip().lower()
        subtype = _resolve_eval_subtype(copied_case)
        copied_case["eval_subtype"] = subtype
        copied_case["expected_signal_class"] = _resolve_expected_signal_class(copied_case, subtype)
        copied_case["expected_evidence_tier"] = _resolve_expected_evidence_tier(copied_case, subtype)
        ordered_cases.append(copied_case)

    ordered_cases.sort(key=lambda c: _case_sort_key(c.get("case_id")))

    case_by_doi: dict[str, dict[str, Any]] = {
        item["doi"]: item for item in ordered_cases if item.get("doi")
    }

    # Filter runs belonging to the manifest and sort newest-first so newest completed run wins per (case, model).
    eval_runs: list[dict[str, Any]] = []
    for run in runs:
        raw_doi = run.get("doi")
        if not raw_doi:
            continue
        norm_doi = normalize_doi(str(raw_doi))
        if norm_doi in case_by_doi:
            copied = dict(run)
            copied["doi"] = norm_doi
            eval_runs.append(copied)

    eval_runs.sort(key=_run_recency_key, reverse=True)

    models_seen = sorted({str(r.get("model") or "unknown") for r in eval_runs})

    # Select best representative run per (case_id, model): newest 'done', else newest overall.
    selected: dict[str, dict[str, dict[str, Any]]] = {c["case_id"]: {} for c in ordered_cases}
    for run in eval_runs:
        cid = case_by_doi[run["doi"]]["case_id"]
        model = str(run.get("model") or "unknown")
        existing = selected[cid].get(model)
        if existing is None:
            selected[cid][model] = run
        elif str(existing.get("status") or "").lower() != "done" and str(run.get("status") or "").lower() == "done":
            selected[cid][model] = run

    cells: dict[str, dict[str, dict[str, Any]]] = {}
    per_model: dict[str, dict[str, Any]] = {}

    for model in models_seen:
        per_model[model] = {
            "model": model,
            "positives_total": 0,
            "positives_evaluated": 0,
            "positives_hit": 0,
            "recall": None,
            "negatives_total": 0,
            "negatives_evaluated": 0,
            "negatives_fp": 0,
            "fpr": None,
            "selective_reuse_total": 0,
            "selective_reuse_evaluated": 0,
            "selective_reuse_hit": 0,
            "selective_reuse_recall": None,
            "hard_negatives_total": 0,
            "hard_negatives_evaluated": 0,
            "hard_negatives_fp": 0,
            "hard_negatives_fpr": None,
            "hard_negatives_classified_assembly": 0,
            "clean_negatives_total": 0,
            "clean_negatives_evaluated": 0,
            "clean_negatives_fp": 0,
            "clean_negatives_fpr": None,
            "by_subtype": _new_subtype_buckets(),
            "evidence_tier_counts": {"tier_1a": 0, "tier_1b": 0, "tier_2": 0, "none": 0, "unknown": 0},
            "completed_runs": 0,
            "verify_total": 0,
            "verify_passed": 0,
            "verify_pass_rate": None,
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "total_tokens": 0,
            "avg_tokens": 0.0,
            "avg_duration_ms": 0.0,
            "_durations": [],
            "_tokens": [],
        }

    for case in ordered_cases:
        cid = case["case_id"]
        label = case["label"]
        subtype = case["eval_subtype"]
        expected_signal = case["expected_signal_class"]
        expected_tier = case["expected_evidence_tier"]
        cells[cid] = {}
        for model in models_seen:
            ms = per_model[model]
            buckets = ms["by_subtype"]

            if label == "positive":
                ms["positives_total"] += 1
            elif label == "negative":
                ms["negatives_total"] += 1

            if subtype == SUBTYPE_SELECTIVE_REUSE:
                ms["selective_reuse_total"] += 1
                buckets[SUBTYPE_SELECTIVE_REUSE]["total"] += 1
            elif subtype == SUBTYPE_HARD_NEGATIVE:
                ms["hard_negatives_total"] += 1
                buckets[SUBTYPE_HARD_NEGATIVE]["total"] += 1
            elif subtype == SUBTYPE_CLEAN_NEGATIVE:
                ms["clean_negatives_total"] += 1
                buckets[SUBTYPE_CLEAN_NEGATIVE]["total"] += 1

            run = selected[cid].get(model)
            grade = _grade_run(label, run)
            if run is None:
                cells[cid][model] = {
                    "grade": "PENDING",
                    "outcome": "PENDING",
                    "status": "pending",
                    "eval_subtype": subtype,
                    "expected_signal_class": expected_signal,
                    "expected_evidence_tier": expected_tier,
                }
                continue

            pt = int(run.get("prompt_tokens") or 0)
            ct = int(run.get("completion_tokens") or 0)
            tt = int(run.get("total_tokens") or (pt + ct))
            dur = int(run.get("duration_ms") or 0)
            sig_class = str(run.get("signal_class") or "").strip().lower() or None
            ev_tier = str(run.get("evidence_tier") or "").strip().lower() or None
            conclusion_impact = str(run.get("conclusion_impact") or "").strip().lower() or None

            cells[cid][model] = {
                "run_id": run.get("id") or run.get("run_id"),
                "status": run.get("status"),
                "overall_risk": run.get("overall_risk"),
                "signal_class": sig_class,
                "evidence_tier": ev_tier,
                "conclusion_impact": conclusion_impact,
                "eval_subtype": subtype,
                "expected_signal_class": expected_signal,
                "expected_evidence_tier": expected_tier,
                "grade": grade,
                "outcome": grade,
                "verify_exit_code": run.get("verify_exit_code"),
                "skeptic_ran": bool(run.get("skeptic_ran", False)),
                "skeptic_verdict": run.get("skeptic_verdict"),
                "turns": int(run.get("turns") or 0),
                "prompt_tokens": pt,
                "completion_tokens": ct,
                "total_tokens": tt,
                "duration_ms": dur,
            }

            if str(run.get("status") or "").lower() == "done":
                ms["completed_runs"] += 1
                tier_key = ev_tier if ev_tier in ("tier_1a", "tier_1b", "tier_2", "none") else "unknown"
                ms["evidence_tier_counts"][tier_key] += 1
                if label == "positive":
                    ms["positives_evaluated"] += 1
                    if grade == "HIT":
                        ms["positives_hit"] += 1
                elif label == "negative":
                    ms["negatives_evaluated"] += 1
                    if grade == "FP":
                        ms["negatives_fp"] += 1

                if subtype == SUBTYPE_SELECTIVE_REUSE:
                    ms["selective_reuse_evaluated"] += 1
                    buckets[SUBTYPE_SELECTIVE_REUSE]["evaluated"] += 1
                    if grade == "HIT":
                        ms["selective_reuse_hit"] += 1
                        buckets[SUBTYPE_SELECTIVE_REUSE]["hits"] += 1
                    if expected_signal and sig_class == expected_signal:
                        buckets[SUBTYPE_SELECTIVE_REUSE]["signal_class_matched"] += 1
                    if expected_tier and ev_tier == expected_tier:
                        buckets[SUBTYPE_SELECTIVE_REUSE]["evidence_tier_matched"] += 1
                elif subtype == SUBTYPE_HARD_NEGATIVE:
                    ms["hard_negatives_evaluated"] += 1
                    buckets[SUBTYPE_HARD_NEGATIVE]["evaluated"] += 1
                    if grade == "FP":
                        ms["hard_negatives_fp"] += 1
                        buckets[SUBTYPE_HARD_NEGATIVE]["fps"] += 1
                    if sig_class == "systematic_assembly_error":
                        ms["hard_negatives_classified_assembly"] += 1
                        buckets[SUBTYPE_HARD_NEGATIVE]["classified_assembly_error"] += 1
                    if expected_signal and sig_class == expected_signal:
                        buckets[SUBTYPE_HARD_NEGATIVE]["signal_class_matched"] += 1
                    if expected_tier and ev_tier == expected_tier:
                        buckets[SUBTYPE_HARD_NEGATIVE]["evidence_tier_matched"] += 1
                elif subtype == SUBTYPE_CLEAN_NEGATIVE:
                    ms["clean_negatives_evaluated"] += 1
                    buckets[SUBTYPE_CLEAN_NEGATIVE]["evaluated"] += 1
                    if grade == "FP":
                        ms["clean_negatives_fp"] += 1
                        buckets[SUBTYPE_CLEAN_NEGATIVE]["fps"] += 1
                    if expected_signal and sig_class == expected_signal:
                        buckets[SUBTYPE_CLEAN_NEGATIVE]["signal_class_matched"] += 1
                    if expected_tier and ev_tier == expected_tier:
                        buckets[SUBTYPE_CLEAN_NEGATIVE]["evidence_tier_matched"] += 1

                vcode = run.get("verify_exit_code")
                if vcode is not None:
                    ms["verify_total"] += 1
                    if int(vcode) == 0:
                        ms["verify_passed"] += 1

                ms["prompt_tokens"] += pt
                ms["completion_tokens"] += ct
                ms["total_tokens"] += tt
                ms["_tokens"].append(tt)
                if dur > 0:
                    ms["_durations"].append(dur)

    for model, ms in per_model.items():
        durs = ms.pop("_durations")
        toks = ms.pop("_tokens")
        ms["avg_duration_ms"] = round(sum(durs) / len(durs), 1) if durs else 0.0
        ms["avg_tokens"] = round(sum(toks) / len(toks), 1) if toks else 0.0
        ms["recall"] = _rate(ms["positives_hit"], ms["positives_evaluated"])
        ms["fpr"] = _rate(ms["negatives_fp"], ms["negatives_evaluated"])
        ms["selective_reuse_recall"] = _rate(ms["selective_reuse_hit"], ms["selective_reuse_evaluated"])
        ms["hard_negatives_fpr"] = _rate(ms["hard_negatives_fp"], ms["hard_negatives_evaluated"])
        ms["clean_negatives_fpr"] = _rate(ms["clean_negatives_fp"], ms["clean_negatives_evaluated"])
        ms["verify_pass_rate"] = _rate(ms["verify_passed"], ms["verify_total"])
        _finalize_subtype_buckets(ms["by_subtype"])

    # Aggregate metrics across latest completed run per case across models.
    done_eval_runs = [r for r in eval_runs if str(r.get("status") or "").lower() == "done"]
    latest_done_by_case: dict[str, dict[str, Any]] = {}
    for run in done_eval_runs:
        cid = case_by_doi[run["doi"]]["case_id"]
        if cid not in latest_done_by_case:
            latest_done_by_case[cid] = run

    pos_total = sum(1 for c in ordered_cases if c["label"] == "positive")
    neg_total = sum(1 for c in ordered_cases if c["label"] == "negative")
    pos_eval = 0
    pos_hit = 0
    neg_eval = 0
    neg_fp = 0

    agg_buckets = _new_subtype_buckets()
    agg_tier_counts = {"tier_1a": 0, "tier_1b": 0, "tier_2": 0, "none": 0, "unknown": 0}

    for case in ordered_cases:
        cid = case["case_id"]
        label = case["label"]
        subtype = case["eval_subtype"]
        expected_signal = case["expected_signal_class"]
        expected_tier = case["expected_evidence_tier"]

        if subtype in agg_buckets:
            agg_buckets[subtype]["total"] += 1

        run = latest_done_by_case.get(cid)
        if not run:
            continue

        risk = str(run.get("overall_risk") or "").lower()
        sig_class = str(run.get("signal_class") or "").strip().lower() or None
        ev_tier = str(run.get("evidence_tier") or "").strip().lower() or None
        agg_tier_counts[ev_tier if ev_tier in ("tier_1a", "tier_1b", "tier_2", "none") else "unknown"] += 1

        if label == "positive":
            pos_eval += 1
            if risk == "high":
                pos_hit += 1
        elif label == "negative":
            neg_eval += 1
            if risk == "high":
                neg_fp += 1

        if subtype == SUBTYPE_SELECTIVE_REUSE:
            agg_buckets[SUBTYPE_SELECTIVE_REUSE]["evaluated"] += 1
            if risk == "high":
                agg_buckets[SUBTYPE_SELECTIVE_REUSE]["hits"] += 1
            if expected_signal and sig_class == expected_signal:
                agg_buckets[SUBTYPE_SELECTIVE_REUSE]["signal_class_matched"] += 1
            if expected_tier and ev_tier == expected_tier:
                agg_buckets[SUBTYPE_SELECTIVE_REUSE]["evidence_tier_matched"] += 1
        elif subtype == SUBTYPE_HARD_NEGATIVE:
            agg_buckets[SUBTYPE_HARD_NEGATIVE]["evaluated"] += 1
            if risk == "high":
                agg_buckets[SUBTYPE_HARD_NEGATIVE]["fps"] += 1
            if sig_class == "systematic_assembly_error":
                agg_buckets[SUBTYPE_HARD_NEGATIVE]["classified_assembly_error"] += 1
            if expected_signal and sig_class == expected_signal:
                agg_buckets[SUBTYPE_HARD_NEGATIVE]["signal_class_matched"] += 1
            if expected_tier and ev_tier == expected_tier:
                agg_buckets[SUBTYPE_HARD_NEGATIVE]["evidence_tier_matched"] += 1
        elif subtype == SUBTYPE_CLEAN_NEGATIVE:
            agg_buckets[SUBTYPE_CLEAN_NEGATIVE]["evaluated"] += 1
            if risk == "high":
                agg_buckets[SUBTYPE_CLEAN_NEGATIVE]["fps"] += 1
            if expected_signal and sig_class == expected_signal:
                agg_buckets[SUBTYPE_CLEAN_NEGATIVE]["signal_class_matched"] += 1
            if expected_tier and ev_tier == expected_tier:
                agg_buckets[SUBTYPE_CLEAN_NEGATIVE]["evidence_tier_matched"] += 1

    _finalize_subtype_buckets(agg_buckets)

    fab_b = agg_buckets[SUBTYPE_SELECTIVE_REUSE]
    hn_b = agg_buckets[SUBTYPE_HARD_NEGATIVE]
    cn_b = agg_buckets[SUBTYPE_CLEAN_NEGATIVE]

    verify_runs = [r for r in done_eval_runs if r.get("verify_exit_code") is not None]
    verify_passed = sum(1 for r in verify_runs if int(r["verify_exit_code"]) == 0)

    total_prompt = sum(int(r.get("prompt_tokens") or 0) for r in done_eval_runs)
    total_completion = sum(int(r.get("completion_tokens") or 0) for r in done_eval_runs)
    total_tokens = sum(
        int(r.get("total_tokens") or (int(r.get("prompt_tokens") or 0) + int(r.get("completion_tokens") or 0)))
        for r in done_eval_runs
    )
    durations = [int(r["duration_ms"]) for r in done_eval_runs if int(r.get("duration_ms") or 0) > 0]

    return {
        "total_cases": len(ordered_cases),
        "positive_total": pos_total,
        "positive_evaluated": pos_eval,
        "positive_hits": pos_hit,
        "recall": _rate(pos_hit, pos_eval),
        "negative_total": neg_total,
        "negative_evaluated": neg_eval,
        "negative_fps": neg_fp,
        "fpr": _rate(neg_fp, neg_eval),
        "selective_reuse_total": fab_b["total"],
        "selective_reuse_evaluated": fab_b["evaluated"],
        "selective_reuse_hits": fab_b["hits"],
        "selective_reuse_recall": fab_b["recall"],
        "hard_negative_total": hn_b["total"],
        "hard_negative_evaluated": hn_b["evaluated"],
        "hard_negative_fps": hn_b["fps"],
        "hard_negative_fpr": hn_b["fpr"],
        "hard_negative_classified_assembly": hn_b["classified_assembly_error"],
        "clean_negative_total": cn_b["total"],
        "clean_negative_evaluated": cn_b["evaluated"],
        "clean_negative_fps": cn_b["fps"],
        "clean_negative_fpr": cn_b["fpr"],
        "by_subtype": agg_buckets,
        "evidence_tier_counts": agg_tier_counts,
        "completed_runs": len(done_eval_runs),
        "verify_total": len(verify_runs),
        "verify_passed": verify_passed,
        "verify_pass_rate": _rate(verify_passed, len(verify_runs)),
        "total_prompt_tokens": total_prompt,
        "total_completion_tokens": total_completion,
        "total_tokens": total_tokens,
        "avg_prompt_tokens": round(total_prompt / len(done_eval_runs), 1) if done_eval_runs else 0.0,
        "avg_completion_tokens": round(total_completion / len(done_eval_runs), 1) if done_eval_runs else 0.0,
        "avg_tokens": round(total_tokens / len(done_eval_runs), 1) if done_eval_runs else 0.0,
        "avg_duration_ms": round(sum(durations) / len(durations), 1) if durations else 0.0,
        "models": models_seen,
        "cases": ordered_cases,
        "cells": cells,
        "per_model": per_model,
        "model_summaries": per_model,
    }


# Backward-compatible alias
compute_eval_summary = score_eval_runs
