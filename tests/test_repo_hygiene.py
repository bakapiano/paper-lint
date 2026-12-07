"""Repository hygiene, case completeness, and standalone verification script AST tests."""

from __future__ import annotations

import ast
import json
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
CASES_DIR = REPO_ROOT / "cases"

EXPECTED_CASE_COUNT = 11
REQUIRED_CASE_FILES = {
    "provenance.json",
    "verify.py",
    "verify_output.txt",
    "report.en.md",
    "report.zh.md",
}
FORBIDDEN_RAW_DATA_EXTS = {".xlsx", ".xls", ".csv", ".tsv", ".zip", ".pdf", ".db", ".sqlite", ".sqlite3"}
FORBIDDEN_INTERNAL_IMPORT_ROOTS = {"paper_lint", "forensics"}
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


def _list_case_dirs() -> list[Path]:
    assert CASES_DIR.is_dir(), f"Missing cases directory: {CASES_DIR}"
    return sorted(p for p in CASES_DIR.iterdir() if p.is_dir() and not p.name.startswith("."))


def test_all_cases_have_required_files_and_no_raw_spreadsheets() -> None:
    case_dirs = _list_case_dirs()
    assert len(case_dirs) == EXPECTED_CASE_COUNT, (
        f"Expected {EXPECTED_CASE_COUNT} case directories under cases/, found {len(case_dirs)}: "
        f"{[d.name for d in case_dirs]}"
    )

    for case_dir in case_dirs:
        files_in_case = [p for p in case_dir.rglob("*") if p.is_file()]
        top_level_names = {p.name for p in case_dir.iterdir() if p.is_file()}

        missing = REQUIRED_CASE_FILES - top_level_names
        assert not missing, f"{case_dir.name} is missing required files: {sorted(missing)}"

        # Ensure every required file is non-empty
        for req_name in REQUIRED_CASE_FILES:
            req_path = case_dir / req_name
            assert req_path.stat().st_size > 0, f"{case_dir.name}/{req_name} must not be empty"

        # Ensure ZERO raw publisher spreadsheets, archives, PDFs, or SQLite DBs exist
        raw_hits = [
            p.relative_to(REPO_ROOT).as_posix()
            for p in files_in_case
            if p.suffix.lower() in FORBIDDEN_RAW_DATA_EXTS
        ]
        assert not raw_hits, f"{case_dir.name} contains forbidden raw data files: {raw_hits}"


def test_all_case_provenance_manifests_are_valid() -> None:
    case_dirs = _list_case_dirs()
    assert len(case_dirs) == EXPECTED_CASE_COUNT

    for case_dir in case_dirs:
        prov_path = case_dir / "provenance.json"
        data = json.loads(prov_path.read_text(encoding="utf-8"))
        assert isinstance(data, dict), f"{case_dir.name}/provenance.json must be a JSON object"
        assert data.get("case_id") == case_dir.name, f"{case_dir.name}: case_id mismatch"
        assert isinstance(data.get("doi"), str) and data["doi"].startswith("10."), (
            f"{case_dir.name}: invalid DOI in provenance.json"
        )
        files = data.get("files")
        assert isinstance(files, list) and len(files) >= 1, (
            f"{case_dir.name}: provenance.json must list at least 1 SHA-256 source file"
        )
        for entry in files:
            assert isinstance(entry, dict)
            assert entry.get("filename"), f"{case_dir.name}: missing filename in provenance.json"
            digest = str(entry.get("sha256") or "").lower()
            assert SHA256_RE.match(digest), f"{case_dir.name}: invalid sha256 digest {digest!r}"


def test_all_case_verify_scripts_have_clean_standalone_ast_imports() -> None:
    case_dirs = _list_case_dirs()
    assert len(case_dirs) == EXPECTED_CASE_COUNT

    for case_dir in case_dirs:
        verify_path = case_dir / "verify.py"
        source = verify_path.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(verify_path))

        bad_imports: list[str] = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    root = alias.name.split(".")[0]
                    if root in FORBIDDEN_INTERNAL_IMPORT_ROOTS:
                        bad_imports.append(alias.name)
            elif isinstance(node, ast.ImportFrom):
                if node.level > 0:
                    bad_imports.append(f"{'.' * node.level}{node.module or ''}")
                elif node.module:
                    root = node.module.split(".")[0]
                    if root in FORBIDDEN_INTERNAL_IMPORT_ROOTS:
                        bad_imports.append(node.module)

        assert not bad_imports, (
            f"{case_dir.name}/verify.py must be standalone with no internal imports; found: {bad_imports}"
        )
