"""Unified CLI entrypoint for paper-lint (`paper-lint`)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from paper_lint import db
from paper_lint.ingest import doi_to_slug, fetch_paper_source_data, normalize_doi
from paper_lint.runner import DEFAULT_BASE_URL, DEFAULT_MODEL, list_available_models, run_audit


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


def cmd_fetch(args: argparse.Namespace) -> int:
    norm_doi = normalize_doi(args.doi)
    out_dir = args.out_dir or (db.PROJECT_ROOT / "data" / "papers" / doi_to_slug(norm_doi))
    manifest = fetch_paper_source_data(
        norm_doi,
        out_dir,
        delay_seconds=args.delay,
        known_pubpeer_url=args.pubpeer_url,
        skip_existing=args.skip_existing,
    )
    meta_path = Path(out_dir) / "metadata.json"
    metadata = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
    authors = metadata.get("authors") or []
    db.upsert_paper(
        {
            "doi": norm_doi,
            "slug": doi_to_slug(norm_doi),
            "title": manifest.get("title") or metadata.get("title"),
            "journal": manifest.get("journal") or metadata.get("journal"),
            "pub_date": manifest.get("published_date") or metadata.get("published_date"),
            "authors": authors,
            "institutions": _extract_institutions(authors),
            "pubpeer_url": manifest.get("pubpeer_url") or manifest.get("pubpeer_search_url"),
            "source_data_dir": str((Path(out_dir) / "source_data").resolve()),
            "file_count": manifest.get("file_count", 0),
        }
    )
    print(
        f"Fetched {manifest['file_count']} source data file(s) for {norm_doi} -> {out_dir} "
        f"(status={manifest['source_data_status']})"
    )
    return 0


def cmd_audit(args: argparse.Namespace) -> int:
    result = run_audit(
        args.target,
        model=args.model,
        base_url=args.base_url,
        blind_mode=bool(args.blind),
        max_turns=args.max_turns,
        check_pubpeer=bool(args.pubpeer),
    )
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result.get("status") == "done" else 1


def cmd_eval_sync(args: argparse.Namespace) -> int:
    from paper_lint import eval_set

    res = eval_set.sync_eval_set_to_db()
    print(json.dumps(res, indent=2, ensure_ascii=False) if res is not None else "Eval set synced to SQLite.")
    return 0


def cmd_eval_run(args: argparse.Namespace) -> int:
    from paper_lint import eval_set

    manifest = eval_set.load_eval_manifest()
    eval_set.sync_eval_set_to_db()

    selected_ids = (
        {c.strip().upper() for c in args.cases.split(",") if c.strip()} if args.cases else None
    )
    targets = [
        item for item in manifest if selected_ids is None or str(item.get("case_id", "")).upper() in selected_ids
    ]
    if not targets:
        print("No matching eval cases found.", file=sys.stderr)
        return 1

    runs: list[dict[str, Any]] = []
    for item in targets:
        cid = item["case_id"]
        doi = item["doi"]
        print(f"=== Running {cid} ({doi}) with model={args.model} blind={bool(args.blind)} ===", flush=True)
        res = run_audit(
            doi,
            model=args.model,
            base_url=args.base_url,
            blind_mode=bool(args.blind),
            max_turns=args.max_turns,
        )
        runs.append(res)
        print(
            f"  -> status={res.get('status')} risk={res.get('overall_risk')} "
            f"verify={res.get('verify_exit_code')} tokens={res.get('total_tokens')} "
            f"duration_ms={res.get('duration_ms')}",
            flush=True,
        )

    matrix = db.get_eval_matrix()
    print("\n=== Eval Matrix Summary ===")
    print(json.dumps(matrix.get("model_summaries", {}), indent=2, ensure_ascii=False))
    return 0


def cmd_serve(args: argparse.Namespace) -> int:
    import uvicorn

    db.init_db()
    uvicorn.run(
        "paper_lint.web.app:app",
        host=args.host,
        port=args.port,
        reload=args.reload,
    )
    return 0


def cmd_models(args: argparse.Namespace) -> int:
    models = list_available_models(base_url=args.base_url)
    for m in models:
        print(m)
    return 0


def cmd_batch(args: argparse.Namespace) -> int:
    from paper_lint import batch as batch_mod

    batch_dir = (db.PROJECT_ROOT / "data" / "batches" / args.name).resolve()
    batch_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = batch_dir / "batch_manifest.json"

    if not args.audit_only:
        candidates_path = batch_dir / "candidates.json"
        if args.reuse_candidates and candidates_path.exists():
            candidates = json.loads(candidates_path.read_text(encoding="utf-8"))
        else:
            filter_parts: list[str] = []
            if args.country:
                filter_parts.append(f"country={args.country}")
            if args.affiliation:
                filter_parts.append(f"affiliation={args.affiliation}")
            if args.country or args.affiliation:
                filter_parts.append(f"author_role={args.author_role}")
            filter_desc = f", {', '.join(filter_parts)}" if filter_parts else ", scope=global"
            print(
                f"Discovering {args.journal} papers (days={args.days}{filter_desc})...",
                flush=True,
            )
            candidates = batch_mod.discover_journal_candidates(
                journal=args.journal,
                days=args.days,
                country=args.country,
                affiliation=args.affiliation,
                author_role=args.author_role,
                exclude_eval=not args.include_eval,
            )
            candidates_path.write_text(json.dumps(candidates, indent=2, ensure_ascii=False), encoding="utf-8")
            print(f"Discovered {len(candidates)} candidate DOI(s) -> {candidates_path}", flush=True)

        if args.fetch_only:
            batch_manifest = batch_mod.fetch_batch_papers(
                candidates,
                batch_dir=batch_dir,
                target_count=args.count,
                max_candidates=args.max_candidates,
                journal=args.journal,
                delay_seconds=args.delay,
            )
            print(
                f"Fetched/selected {batch_manifest['selected_count']}/{batch_manifest.get('probed_count', 0)} probed "
                f"(hit_rate={batch_manifest.get('hit_rate', 0.0):.1%}, skipped={batch_manifest['skipped_count']}, "
                f"providers={json.dumps(batch_manifest.get('provider_counts', {}), ensure_ascii=False)}) -> {manifest_path}",
                flush=True,
            )
            return 0

        if not args.no_stream:
            summary = batch_mod.run_batch_streaming(
                candidates,
                batch_dir=batch_dir,
                target_count=args.count,
                max_candidates=args.max_candidates,
                journal=args.journal,
                delay_seconds=args.delay,
                model=args.model,
                base_url=args.base_url,
                concurrency=args.concurrency,
                blind_mode=bool(args.blind),
                max_turns=args.max_turns,
                resume=not args.no_resume,
                max_retries=args.max_retries,
                sync_pubpeer=bool(args.pubpeer),
                max_budget_usd=args.max_budget_usd,
                budget_since=args.budget_since,
                input_price_per_m=args.input_price_per_m,
                output_price_per_m=args.output_price_per_m,
            )
            print(json.dumps(summary, indent=2, ensure_ascii=False))
            return 0

        batch_manifest = batch_mod.fetch_batch_papers(
            candidates,
            batch_dir=batch_dir,
            target_count=args.count,
            max_candidates=args.max_candidates,
            journal=args.journal,
            delay_seconds=args.delay,
        )
        print(
            f"Fetched/selected {batch_manifest['selected_count']} paper(s) with Source Data "
            f"(skipped {batch_manifest['skipped_count']}) -> {manifest_path}",
            flush=True,
        )

    summary = batch_mod.run_batch_audits(
        batch_dir,
        model=args.model,
        base_url=args.base_url,
        concurrency=args.concurrency,
        blind_mode=bool(args.blind),
        max_turns=args.max_turns,
        resume=not args.no_resume,
        max_retries=args.max_retries,
        sync_pubpeer=bool(args.pubpeer),
        max_budget_usd=args.max_budget_usd,
        budget_since=args.budget_since,
        input_price_per_m=args.input_price_per_m,
        output_price_per_m=args.output_price_per_m,
    )
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


def cmd_swarm_claim(args: argparse.Namespace) -> int:
    from paper_lint import batch as batch_mod

    batch_dir = (db.PROJECT_ROOT / "data" / "batches" / args.batch).resolve()
    res = batch_mod.swarm_claim_next_paper(
        batch_dir,
        worker_name=args.worker,
        model=args.model,
    )
    print(json.dumps(res, indent=2, ensure_ascii=False))
    return 0


def cmd_swarm_commit(args: argparse.Namespace) -> int:
    from paper_lint import batch as batch_mod

    batch_dir = (db.PROJECT_ROOT / "data" / "batches" / args.batch).resolve()
    res = batch_mod.swarm_commit_audit(
        batch_dir,
        run_id=args.run_id,
        model=args.model,
    )
    print(json.dumps(res, indent=2, ensure_ascii=False))
    return 0 if res.get("passed") else 1


def cmd_swarm_skeptic_commit(args: argparse.Namespace) -> int:
    from paper_lint import batch as batch_mod

    batch_dir = (db.PROJECT_ROOT / "data" / "batches" / args.batch).resolve()
    res = batch_mod.swarm_commit_skeptic(
        batch_dir,
        run_id=args.run_id,
        model=args.model,
    )
    print(json.dumps(res, indent=2, ensure_ascii=False))
    return 0


def cmd_pubpeer_check(args: argparse.Namespace) -> int:
    from paper_lint import pubpeer as pubpeer_mod

    dois_list = [d.strip() for d in args.dois.split(",") if d.strip()] if args.dois else None
    try:
        res = pubpeer_mod.sync_pubpeer_status(
            dois=dois_list,
            batch_name=args.batch,
            only_flagged=not args.all_papers,
            max_age_hours=args.max_age_hours,
            force=args.force,
            dry_run=args.dry_run,
            delay_seconds=args.delay,
            chunk_size=args.chunk_size,
            devkey=args.devkey,
        )
    except (pubpeer_mod.PubPeerConfigError, pubpeer_mod.PubPeerAPIError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(res, indent=2, ensure_ascii=False))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="paper-lint",
        description="Automated numerical and structural linter for public research spreadsheets (Signal, Not Verdict).",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_fetch = sub.add_parser(
        "fetch",
        help="Fetch public Source Data (Nature, Europe PMC, Zenodo, Figshare, Dryad, Mendeley Data) and register in SQLite.",
    )
    p_fetch.add_argument(
        "doi",
        help="Paper DOI (e.g. 10.1038/..., 10.1016/j.cell...., 10.1126/science....)",
    )
    p_fetch.add_argument("--out-dir", type=Path, default=None)
    p_fetch.add_argument("--delay", type=float, default=1.0)
    p_fetch.add_argument("--pubpeer-url", type=str, default=None)
    p_fetch.add_argument("--skip-existing", action="store_true")
    p_fetch.set_defaults(func=cmd_fetch)

    p_audit = sub.add_parser("audit", help="Run a 6-stage numerical and structural audit on a DOI or local directory.")
    p_audit.add_argument("target", help="DOI or local paper directory path")
    p_audit.add_argument("--model", default=DEFAULT_MODEL)
    p_audit.add_argument("--base-url", default=DEFAULT_BASE_URL)
    p_audit.add_argument(
        "--blind",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Enable/disable blind filename and metadata anonymization (default: enabled)",
    )
    p_audit.add_argument("--max-turns", type=int, default=25)
    p_audit.add_argument(
        "--pubpeer",
        action=argparse.BooleanOptionalAction,
        default=False,
        help="Optional post-audit read-only PubPeer status lookup (default: disabled)",
    )
    p_audit.set_defaults(func=cmd_audit)

    p_esync = sub.add_parser("eval-sync", help="Sync a local benchmark manifest (data/eval/eval_manifest.json) into SQLite.")
    p_esync.set_defaults(func=cmd_eval_sync)

    p_erun = sub.add_parser("eval-run", help="Run benchmark audits across registered eval cases.")
    p_erun.add_argument("--model", default=DEFAULT_MODEL)
    p_erun.add_argument("--base-url", default=DEFAULT_BASE_URL)
    p_erun.add_argument(
        "--blind",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Enable/disable blind filename and metadata anonymization (default: enabled)",
    )
    p_erun.add_argument("--cases", type=str, default=None, help="Comma-separated case IDs (e.g. P1,N1)")
    p_erun.add_argument("--max-turns", type=int, default=25)
    p_erun.set_defaults(func=cmd_eval_run)

    p_serve = sub.add_parser("serve", help="Launch the local FastAPI SSE Web Portal.")
    p_serve.add_argument("--host", default="127.0.0.1")
    p_serve.add_argument("--port", type=int, default=8080)
    p_serve.add_argument("--reload", action="store_true")
    p_serve.set_defaults(func=cmd_serve)

    p_models = sub.add_parser("models", help="List available models from the configured OpenAI-compatible endpoint.")
    p_models.add_argument("--base-url", default=DEFAULT_BASE_URL)
    p_models.set_defaults(func=cmd_models)

    p_batch = sub.add_parser(
        "batch",
        help="Discover, fetch (multi-journal key-free), and concurrently audit a batch of recent papers.",
    )
    p_batch.add_argument("--name", default="recent_batch", help="Batch directory name under data/batches/")
    p_batch.add_argument("--journal", default="Nature", help="PubMed journal name (e.g. Nature, Science, Cell)")
    p_batch.add_argument("--count", type=int, default=50, help="Target number of tabular Source Data papers")
    p_batch.add_argument(
        "--max-candidates",
        type=int,
        default=None,
        help="Optional cap on how many discovered candidates to probe during fetch",
    )
    p_batch.add_argument("--days", type=int, default=365, help="Lookback window in days")
    p_batch.add_argument(
        "--country",
        type=str,
        default=None,
        help="Optional standard PubMed country affiliation filter (default: None / global)",
    )
    p_batch.add_argument(
        "--affiliation",
        type=str,
        default=None,
        help="Optional standard PubMed institutional affiliation filter (default: None / global)",
    )
    p_batch.add_argument(
        "--author-role",
        choices=("any", "first_or_last", "last"),
        default="any",
        help="Author position for optional --country/--affiliation filter (default: any)",
    )
    p_batch.add_argument("--delay", type=float, default=1.5, help="Polite delay between HTTP requests (s)")
    p_batch.add_argument("--concurrency", type=int, default=6, help="Concurrent audit workers")
    p_batch.add_argument("--model", default=DEFAULT_MODEL)
    p_batch.add_argument("--base-url", default=DEFAULT_BASE_URL)
    p_batch.add_argument("--max-turns", type=int, default=25)
    p_batch.add_argument("--max-retries", type=int, default=2)
    p_batch.add_argument(
        "--blind",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Enable/disable blind filename and metadata anonymization (default: enabled)",
    )
    p_batch.add_argument("--no-resume", action="store_true")
    p_batch.add_argument("--include-eval", action="store_true")
    p_batch.add_argument("--reuse-candidates", action="store_true")
    p_batch.add_argument("--fetch-only", action="store_true")
    p_batch.add_argument("--audit-only", action="store_true")
    p_batch.add_argument("--no-stream", action="store_true", help="Wait for all fetches before starting audits")
    p_batch.add_argument(
        "--pubpeer",
        action=argparse.BooleanOptionalAction,
        default=False,
        help="Optional post-audit read-only PubPeer status lookup (default: disabled)",
    )
    p_batch.add_argument(
        "--max-budget-usd",
        type=float,
        default=None,
        help="Hard conservative USD budget cap circuit breaker (halts new dispatches once reached)",
    )
    p_batch.add_argument(
        "--budget-since",
        type=str,
        default=None,
        help="UTC ISO-8601 timestamp to sum cumulative DB token spend from (enables shared cap across batches)",
    )
    p_batch.add_argument(
        "--input-price-per-m",
        type=float,
        default=4.0,
        help="Conservative input token price per 1M tokens in USD (default: 4.0)",
    )
    p_batch.add_argument(
        "--output-price-per-m",
        type=float,
        default=15.0,
        help="Conservative output token price per 1M tokens in USD (default: 15.0)",
    )
    p_batch.set_defaults(func=cmd_batch)

    p_sclaim = sub.add_parser("swarm-claim", help="Atomically claim next blind paper for a distributed worker.")
    p_sclaim.add_argument("--batch", default="recent_batch")
    p_sclaim.add_argument("--worker", required=True)
    p_sclaim.add_argument("--model", default=DEFAULT_MODEL)
    p_sclaim.set_defaults(func=cmd_swarm_claim)

    p_scommit = sub.add_parser("swarm-commit", help="Run 0-token gate and commit a distributed audit run.")
    p_scommit.add_argument("--batch", default="recent_batch")
    p_scommit.add_argument("--run-id", required=True)
    p_scommit.add_argument("--model", default=DEFAULT_MODEL)
    p_scommit.set_defaults(func=cmd_swarm_commit)

    p_sskeptic = sub.add_parser("swarm-skeptic-commit", help="Commit skeptic.json verdict for a distributed audit run.")
    p_sskeptic.add_argument("--batch", default="recent_batch")
    p_sskeptic.add_argument("--run-id", required=True)
    p_sskeptic.add_argument("--model", default=DEFAULT_MODEL)
    p_sskeptic.set_defaults(func=cmd_swarm_skeptic_commit)

    p_pubpeer = sub.add_parser(
        "pubpeer-check",
        help="Optional read-only PubPeer status lookup (Zotero plugin v3 API protocol, polite rate limit, never posts).",
    )
    p_pubpeer.add_argument("--batch", type=str, default=None, help="Batch name under data/batches/ (e.g. recent_batch)")
    p_pubpeer.add_argument("--dois", type=str, default=None, help="Comma-separated DOIs to check directly")
    p_pubpeer.add_argument("--all-papers", action="store_true", help="Check all papers, not only high/Tier-1 flagged ones")
    p_pubpeer.add_argument("--devkey", type=str, default=None, help="Override PubPeer devkey (default: PUBPEER_DEVKEY/PUBPEER_API_KEY or PubPeerZotero)")
    p_pubpeer.add_argument("--delay", type=float, default=None, help="Polite interval between API chunks in seconds (default/min 3.5s)")
    p_pubpeer.add_argument("--chunk-size", type=int, default=10, help="DOIs per chunk (default 10, max 50)")
    p_pubpeer.add_argument("--max-age-hours", type=float, default=None, help="Override cache TTL in hours for all papers (default: 24h commented / 168h uncommented)")
    p_pubpeer.add_argument("--force", action="store_true", help="Re-query even if recently checked")
    p_pubpeer.add_argument("--dry-run", action="store_true", help="List DOIs that would be queried without calling API")
    p_pubpeer.set_defaults(func=cmd_pubpeer_check)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
