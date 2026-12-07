"""Native 3-Tool OpenAI-compatible Spreadsheet Linting Runner with Blind Sandbox, Deterministic Gate, and Skeptic Pass."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import uuid
from pathlib import Path
from typing import Any, Callable, Literal

import httpx
from openai import OpenAI
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from dotenv import load_dotenv

from paper_lint import db
from paper_lint.ingest import TABULAR_EXTENSIONS, doi_to_slug, normalize_doi

PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(dotenv_path=PROJECT_ROOT / ".env", override=False)

SKILL_PATH = Path(os.getenv("PAPER_LINT_SKILL_PATH") or (PROJECT_ROOT / "docs" / "AUDIT_SKILL.md"))
DEFAULT_BASE_URL = (
    os.getenv("PAPER_LINT_BASE_URL")
    or os.getenv("OPENAI_BASE_URL")
    or "https://api.openai.com/v1"
)
DEFAULT_MODEL = os.getenv("PAPER_LINT_MODEL") or "gpt-4.1"
DEFAULT_API_KEY = "sk-local"

HEAD_TRUNCATE_CHARS = 4000
TAIL_TRUNCATE_CHARS = 2000
MAX_PYTHON_TIMEOUT_SEC = 60
MAX_GATE_REPAIRS = 2
MAX_SKEPTIC_TURNS = 4

BLIND_BLOCKED_NAMES = {"manifest.json", "metadata.json", "blind_map.json"}
ALLOWED_ARTIFACT_EXTENSIONS = {".py", ".json", ".md", ".txt", ".csv", ".tsv"}


def get_python_executable() -> str:
    """Return the workspace .venv Python executable if available, else current sys.executable."""
    venv_py = PROJECT_ROOT / ".venv" / "Scripts" / "python.exe"
    if venv_py.exists():
        return str(venv_py)
    venv_unix = PROJECT_ROOT / ".venv" / "bin" / "python"
    if venv_unix.exists():
        return str(venv_unix)
    return sys.executable


def truncate_output(
    text: str | None,
    head: int = HEAD_TRUNCATE_CHARS,
    tail: int = TAIL_TRUNCATE_CHARS,
) -> str:
    """Truncate long stdout/stderr keeping head + tail with an explicit truncation notice."""
    if not text:
        return ""
    if len(text) <= head + tail:
        return text
    omitted = len(text) - head - tail
    return (
        f"{text[:head]}\n\n"
        f"... [TRUNCATED {omitted} characters; total length {len(text)} chars] ...\n\n"
        f"{text[-tail:]}"
    )


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def list_available_models(
    base_url: str = DEFAULT_BASE_URL,
    api_key: str | None = None,
    timeout: float = 5.0,
) -> list[str]:
    """Query local/OpenAI-compatible proxy for available chat models with graceful fallback."""
    resolved_key = api_key or os.getenv("PAPER_LINT_API_KEY") or os.getenv("OPENAI_API_KEY") or DEFAULT_API_KEY
    cleaned = base_url.rstrip("/")
    candidates: list[str] = []
    if cleaned.endswith("/v1"):
        root = cleaned[:-3]
        candidates.append(f"{root}/models")
        candidates.append(f"{cleaned}/models")
    else:
        candidates.append(f"{cleaned}/models")
        candidates.append(f"{cleaned}/v1/models")

    headers = {"Authorization": f"Bearer {resolved_key}", "Accept": "application/json"}

    for url in candidates:
        try:
            with httpx.Client(timeout=timeout) as client:
                resp = client.get(url, headers=headers)
                if resp.status_code != 200:
                    continue
                payload = resp.json()
        except Exception:
            continue

        items: list[Any]
        if isinstance(payload, dict) and isinstance(payload.get("data"), list):
            items = payload["data"]
        elif isinstance(payload, list):
            items = payload
        else:
            continue

        models: list[str] = []
        seen: set[str] = set()
        for item in items:
            if isinstance(item, str):
                mid = item.strip()
            elif isinstance(item, dict):
                # Skip pure embedding or image-generation models if declared
                mtype = str(item.get("type") or "").lower()
                cap_type = str((item.get("capabilities") or {}).get("type") or "").lower()
                if mtype in ("embeddings", "embedding", "image") or cap_type in ("embeddings", "embedding"):
                    continue
                mid = str(item.get("id") or "").strip()
            else:
                continue
            if mid and mid not in seen:
                seen.add(mid)
                models.append(mid)

        if models:
            if DEFAULT_MODEL in models:
                models.remove(DEFAULT_MODEL)
                models.insert(0, DEFAULT_MODEL)
            return models

    return [DEFAULT_MODEL]


def prepare_blind_workspace(paper_dir: Path | str, audit_dir: Path | str) -> Path:
    """Create a sanitized temporary workspace containing ONLY generic-named source data files.

    Saves the blind-to-original mapping ONLY outside the sandbox in `audit_dir/blind_map.json`.
    """
    paper_path = Path(paper_dir).resolve()
    audit_path = Path(audit_dir).resolve()
    audit_path.mkdir(parents=True, exist_ok=True)

    src_dir = paper_path / "source_data" if (paper_path / "source_data").is_dir() else paper_path
    if not src_dir.is_dir():
        raise FileNotFoundError(f"Source data directory not found: {src_dir}")

    tabular_files = sorted(
        [
            p
            for p in src_dir.iterdir()
            if p.is_file() and p.suffix.lower() in TABULAR_EXTENSIONS
        ],
        key=lambda p: p.name.lower(),
    )
    if not tabular_files:
        raise FileNotFoundError(f"No tabular source data files found in {src_dir}")

    temp_root = Path(tempfile.mkdtemp(prefix="paper_lint_blind_")).resolve()
    blind_src = temp_root / "source_data"
    blind_src.mkdir(parents=True, exist_ok=True)

    mapping: dict[str, dict[str, Any]] = {}
    for idx, orig in enumerate(tabular_files, start=1):
        ext = orig.suffix.lower()
        blind_name = f"file_{idx:02d}{ext}"
        dest = blind_src / blind_name
        shutil.copy2(orig, dest)
        mapping[blind_name] = {
            "original_filename": orig.name,
            "original_path": str(orig),
            "sha256": _sha256_file(dest),
            "size_bytes": dest.stat().st_size,
        }

    blind_map_payload = {
        "blind_mode": True,
        "file_count": len(mapping),
        "files": mapping,
    }
    (audit_path / "blind_map.json").write_text(
        json.dumps(blind_map_payload, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    return temp_root


def _materialize_blind_workspace_from_map(blind_map_path: Path) -> Path:
    """Rebuild a temporary blind workspace from an existing `blind_map.json` for `rerun_verify`."""
    data = json.loads(blind_map_path.read_text(encoding="utf-8"))
    files = data.get("files", {})
    if not files:
        raise FileNotFoundError(f"No file mappings in {blind_map_path}")

    temp_root = Path(tempfile.mkdtemp(prefix="paper_lint_reverify_")).resolve()
    blind_src = temp_root / "source_data"
    blind_src.mkdir(parents=True, exist_ok=True)

    for blind_name, meta in files.items():
        orig = Path(meta["original_path"])
        if not orig.exists():
            raise FileNotFoundError(f"Original source data file missing for re-verify: {orig}")
        shutil.copy2(orig, blind_src / blind_name)
    return temp_root


SignalClass = Literal[
    "selective_or_reuse_signal",
    "systematic_assembly_error",
    "ambiguous",
    "none",
]
ConclusionImpact = Literal[
    "material",
    "invariant",
    "self_harming",
    "unknown",
]
EvidenceTier = Literal[
    "tier_1a",
    "tier_1b",
    "tier_2",
    "none",
]

_EVIDENCE_TIER_ALIASES: dict[str, str] = {
    "tier_1a": "tier_1a",
    "tier1a": "tier_1a",
    "1a": "tier_1a",
    "t1a": "tier_1a",
    "tier_1b": "tier_1b",
    "tier1b": "tier_1b",
    "1b": "tier_1b",
    "t1b": "tier_1b",
    "tier_2": "tier_2",
    "tier2": "tier_2",
    "2": "tier_2",
    "t2": "tier_2",
    "assembly_error": "tier_2",
    "none": "none",
    "clean": "none",
    "n/a": "none",
    "na": "none",
}
_VALID_EVIDENCE_TIERS = frozenset({"tier_1a", "tier_1b", "tier_2", "none"})

_SIGNAL_CLASS_ALIASES: dict[str, str] = {
    "selective_or_reuse_signal": "selective_or_reuse_signal",
    "selective_or_reuse": "selective_or_reuse_signal",
    "selective_signal": "selective_or_reuse_signal",
    "reuse_signal": "selective_or_reuse_signal",
    "selective": "selective_or_reuse_signal",
    "reuse": "selective_or_reuse_signal",
    "numerical_signal": "selective_or_reuse_signal",
    "discrepancy_signal": "selective_or_reuse_signal",
    "integrity_signal": "selective_or_reuse_signal",
    "systematic_assembly_error": "systematic_assembly_error",
    "systematic_assembly": "systematic_assembly_error",
    "assembly_error": "systematic_assembly_error",
    "assembly": "systematic_assembly_error",
    "systematic_error": "systematic_assembly_error",
    "mechanical_error": "systematic_assembly_error",
    "export_error": "systematic_assembly_error",
    "inadvertent_error": "systematic_assembly_error",
    "ambiguous": "ambiguous",
    "uncertain": "ambiguous",
    "unclear": "ambiguous",
    "indeterminate": "ambiguous",
    "mixed": "ambiguous",
    "none": "none",
    "clean": "none",
    "benign": "none",
    "no_signal": "none",
}

_CONCLUSION_IMPACT_ALIASES: dict[str, str] = {
    "material": "material",
    "significant": "material",
    "major": "material",
    "substantive": "material",
    "changes_conclusion": "material",
    "invariant": "invariant",
    "unchanged": "invariant",
    "neutral": "invariant",
    "no_impact": "invariant",
    "none": "invariant",
    "negligible": "invariant",
    "cosmetic": "invariant",
    "self_harming": "self_harming",
    "self_harm": "self_harming",
    "selfharming": "self_harming",
    "selfharm": "self_harming",
    "degrading": "self_harming",
    "harmful": "self_harming",
    "adverse": "self_harming",
    "unknown": "unknown",
    "unclear": "unknown",
    "undetermined": "unknown",
    "indeterminate": "unknown",
    "na": "unknown",
    "n/a": "unknown",
}

_VALID_SIGNAL_CLASSES = frozenset({"selective_or_reuse_signal", "systematic_assembly_error", "ambiguous", "none"})
_VALID_CONCLUSION_IMPACTS = frozenset({"material", "invariant", "self_harming", "unknown"})


def _normalize_signal_class(v: Any) -> Any:
    if v is None:
        return None
    if isinstance(v, str):
        cleaned = re.sub(r"[\s\-]+", "_", v.strip().lower()).strip("_")
        if not cleaned:
            return None
        return _SIGNAL_CLASS_ALIASES.get(cleaned, cleaned)
    return v


def _normalize_conclusion_impact(v: Any) -> Any:
    if v is None:
        return None
    if isinstance(v, str):
        raw = v.strip().lower()
        if not raw:
            return None
        if raw in _CONCLUSION_IMPACT_ALIASES:
            return _CONCLUSION_IMPACT_ALIASES[raw]
        cleaned = re.sub(r"[\s\-]+", "_", raw).strip("_")
        return _CONCLUSION_IMPACT_ALIASES.get(cleaned, cleaned)
    return v


def _safe_signal_class(v: Any) -> str | None:
    norm = _normalize_signal_class(v)
    return norm if isinstance(norm, str) and norm in _VALID_SIGNAL_CLASSES else None


def _safe_conclusion_impact(v: Any) -> str | None:
    norm = _normalize_conclusion_impact(v)
    return norm if isinstance(norm, str) and norm in _VALID_CONCLUSION_IMPACTS else None


def _normalize_evidence_tier(v: Any) -> Any:
    if v is None:
        return None
    if isinstance(v, str):
        raw = v.strip().lower()
        if not raw:
            return None
        if raw in _EVIDENCE_TIER_ALIASES:
            return _EVIDENCE_TIER_ALIASES[raw]
        cleaned = re.sub(r"[\s\-]+", "_", raw).strip("_")
        return _EVIDENCE_TIER_ALIASES.get(cleaned, cleaned)
    return v


def _safe_evidence_tier(v: Any) -> str | None:
    norm = _normalize_evidence_tier(v)
    return norm if isinstance(norm, str) and norm in _VALID_EVIDENCE_TIERS else None


def _infer_audit_classification(audit_data: dict[str, Any] | None, field: str) -> str | None:
    """Read top-level `signal_class`/`conclusion_impact`/`evidence_tier`, falling back to highest-severity finding."""
    if not audit_data:
        return None
    top_val = audit_data.get(field)
    if top_val:
        return str(top_val)
    findings = audit_data.get("findings") or []
    for sev in ("high", "medium", "low"):
        for finding in findings:
            if isinstance(finding, dict) and str(finding.get("severity", "")).lower() == sev and finding.get(field):
                return str(finding[field])
    return None


class AuditFinding(BaseModel):
    """Schema for an individual numerical finding inside `audit.json`."""

    model_config = ConfigDict(extra="allow")

    id: str = Field(..., min_length=1)
    severity: Literal["high", "medium", "low"]
    signal_class: SignalClass | None = None
    evidence_tier: EvidenceTier | None = None
    conclusion_impact: ConclusionImpact | None = None
    category: str = Field(..., min_length=1)
    title: str = Field(..., min_length=1)
    files: list[str] = Field(..., min_length=1)
    sheets: list[str] = Field(default_factory=list)
    coordinates: list[str] = Field(default_factory=list)
    evidence: Any
    benign_check: Any

    @field_validator("severity", mode="before")
    @classmethod
    def _normalize_severity(cls, v: Any) -> str:
        if isinstance(v, str):
            return v.strip().lower()
        return v

    @field_validator("signal_class", mode="before")
    @classmethod
    def _validate_signal_class(cls, v: Any) -> Any:
        return _normalize_signal_class(v)

    @field_validator("evidence_tier", mode="before")
    @classmethod
    def _validate_evidence_tier(cls, v: Any) -> Any:
        return _normalize_evidence_tier(v)

    @field_validator("conclusion_impact", mode="before")
    @classmethod
    def _validate_conclusion_impact(cls, v: Any) -> Any:
        return _normalize_conclusion_impact(v)

    @field_validator("files", "sheets", "coordinates", mode="before")
    @classmethod
    def _coerce_str_list(cls, v: Any) -> list[str]:
        if v is None:
            return []
        if isinstance(v, str):
            return [v]
        if isinstance(v, list):
            return [str(x) for x in v]
        return [str(v)]

    @field_validator("evidence", "benign_check")
    @classmethod
    def _require_non_empty(cls, v: Any) -> Any:
        if v is None:
            raise ValueError("Field must not be null")
        if isinstance(v, str) and not v.strip():
            raise ValueError("Field must not be empty")
        if isinstance(v, (list, dict)) and len(v) == 0:
            raise ValueError("Field must not be empty")
        return v


class AuditSchema(BaseModel):
    """Strict validation schema for `audit.json`."""

    model_config = ConfigDict(extra="allow")

    overall_risk: Literal["high", "medium", "low"]
    signal_class: SignalClass | None = None
    evidence_tier: EvidenceTier | None = None
    conclusion_impact: ConclusionImpact | None = None
    stages_completed: list[int]
    findings: list[AuditFinding] = Field(default_factory=list)
    summary: str | None = None

    @field_validator("overall_risk", mode="before")
    @classmethod
    def _normalize_risk(cls, v: Any) -> str:
        if isinstance(v, str):
            return v.strip().lower()
        return v

    @field_validator("signal_class", mode="before")
    @classmethod
    def _validate_signal_class(cls, v: Any) -> Any:
        return _normalize_signal_class(v)

    @field_validator("evidence_tier", mode="before")
    @classmethod
    def _validate_evidence_tier(cls, v: Any) -> Any:
        return _normalize_evidence_tier(v)

    @field_validator("conclusion_impact", mode="before")
    @classmethod
    def _validate_conclusion_impact(cls, v: Any) -> Any:
        return _normalize_conclusion_impact(v)

    @field_validator("stages_completed", mode="before")
    @classmethod
    def _parse_stages(cls, v: Any) -> list[int]:
        if not isinstance(v, list):
            raise ValueError("stages_completed must be a list of integers 1..6")
        parsed: list[int] = []
        for item in v:
            if isinstance(item, int):
                parsed.append(item)
            elif isinstance(item, str):
                m = re.search(r"(\d+)", item)
                if m:
                    parsed.append(int(m.group(1)))
        missing = [s for s in (1, 2, 3, 4, 5, 6) if s not in parsed]
        if missing:
            raise ValueError(f"stages_completed must cover all stages 1-6; missing: {missing}")
        return sorted(set(parsed))


class SandboxTools:
    """Strictly path-jailed 3-tool execution environment for deterministic spreadsheet auditing."""

    def __init__(
        self,
        workspace_dir: Path | str,
        audit_dir: Path | str,
        *,
        blind_mode: bool = True,
        python_executable: str | Path | None = None,
    ) -> None:
        self.workspace_dir = Path(workspace_dir).resolve()
        self.audit_dir = Path(audit_dir).resolve()
        self.audit_dir.mkdir(parents=True, exist_ok=True)
        self.source_data_dir = (
            (self.workspace_dir / "source_data").resolve()
            if (self.workspace_dir / "source_data").is_dir()
            else self.workspace_dir
        )
        self.blind_mode = blind_mode
        self.python_executable = str(python_executable or get_python_executable())

    def _safe_child_env(self) -> dict[str, str]:
        env = dict(os.environ)
        for secret_key in ("PAPER_LINT_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GEMINI_API_KEY", "OPENROUTER_API_KEY", "DEEPSEEK_API_KEY"):
            env.pop(secret_key, None)
        env["AUDIT_DIR"] = str(self.audit_dir)
        env["SOURCE_DATA_DIR"] = str(self.source_data_dir)
        env["WORKSPACE_DIR"] = str(self.workspace_dir)
        env["PYTHONIOENCODING"] = "utf-8"
        env["PYTHONUTF8"] = "1"
        return env

    def run_python(self, code: str, timeout: int = MAX_PYTHON_TIMEOUT_SEC) -> dict[str, Any]:
        """Execute Python code in the workspace .venv with hard timeout and output truncation."""
        clamped_timeout = max(1, min(int(timeout or MAX_PYTHON_TIMEOUT_SEC), MAX_PYTHON_TIMEOUT_SEC))
        start = time.perf_counter()
        tmp_path: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                suffix=".py",
                prefix="paper_lint_exec_",
                encoding="utf-8",
                delete=False,
            ) as tf:
                tf.write(code)
                tmp_path = Path(tf.name)

            proc = subprocess.run(
                [self.python_executable, str(tmp_path)],
                cwd=str(self.workspace_dir),
                env=self._safe_child_env(),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=clamped_timeout,
            )
            dur_ms = int((time.perf_counter() - start) * 1000)
            return {
                "ok": proc.returncode == 0,
                "exit_code": proc.returncode,
                "timed_out": False,
                "stdout": truncate_output(proc.stdout),
                "stderr": truncate_output(proc.stderr),
                "duration_ms": dur_ms,
            }
        except subprocess.TimeoutExpired as exc:
            dur_ms = int((time.perf_counter() - start) * 1000)
            out_s = exc.stdout.decode("utf-8", errors="replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
            err_s = exc.stderr.decode("utf-8", errors="replace") if isinstance(exc.stderr, bytes) else (exc.stderr or "")
            return {
                "ok": False,
                "exit_code": -1,
                "timed_out": True,
                "stdout": truncate_output(out_s),
                "stderr": truncate_output(
                    f"TIMEOUT: Execution exceeded {clamped_timeout}s limit.\n{err_s}".strip()
                ),
                "duration_ms": dur_ms,
            }
        except Exception as exc:
            dur_ms = int((time.perf_counter() - start) * 1000)
            return {
                "ok": False,
                "exit_code": -1,
                "timed_out": False,
                "stdout": "",
                "stderr": f"Runner execution error: {exc}",
                "duration_ms": dur_ms,
            }
        finally:
            if tmp_path is not None:
                try:
                    tmp_path.unlink(missing_ok=True)
                except OSError:
                    pass

    def _is_within(self, candidate: Path, root: Path) -> bool:
        try:
            candidate.resolve().relative_to(root.resolve())
            return True
        except ValueError:
            return False

    def read_file(self, path: str, start_line: int = 1, end_line: int = 200) -> dict[str, Any]:
        """Read lines of a text file strictly jailed inside workspace_dir or audit_dir."""
        if not path or "\x00" in path:
            return {"ok": False, "error": "Invalid file path."}

        raw = Path(path)
        if ".." in raw.parts:
            return {"ok": False, "error": "Security violation: '..' path traversal is forbidden."}

        candidates: list[Path] = []
        if raw.is_absolute():
            candidates.append(raw.resolve())
        else:
            candidates.append((self.workspace_dir / raw).resolve())
            candidates.append((self.audit_dir / raw).resolve())

        resolved: Path | None = None
        for cand in candidates:
            in_ws = self._is_within(cand, self.workspace_dir)
            in_audit = self._is_within(cand, self.audit_dir)
            if not (in_ws or in_audit):
                continue
            if cand.exists():
                resolved = cand
                break

        if resolved is None:
            # Check if an explicit absolute path tried to escape jail
            if raw.is_absolute() and not (
                self._is_within(raw.resolve(), self.workspace_dir)
                or self._is_within(raw.resolve(), self.audit_dir)
            ):
                return {"ok": False, "error": f"Security violation: path outside workspace/audit jail: {path}"}
            return {"ok": False, "error": f"File not found inside workspace or audit_dir: {path}"}

        if self.blind_mode and resolved.name.lower() in BLIND_BLOCKED_NAMES:
            return {
                "ok": False,
                "error": f"Security violation: reading '{resolved.name}' is forbidden in blind mode.",
            }

        if resolved.is_dir():
            entries = sorted(p.name for p in resolved.iterdir())
            return {
                "ok": True,
                "path": str(resolved.name),
                "is_directory": True,
                "entries": entries,
            }

        if resolved.suffix.lower() in (".xlsx", ".xls", ".zip", ".pdf"):
            return {
                "ok": False,
                "error": f"'{resolved.name}' is a binary file; inspect it with run_python (openpyxl/zipfile/lxml).",
            }

        try:
            text = resolved.read_text(encoding="utf-8", errors="replace")
        except Exception as exc:
            return {"ok": False, "error": f"Failed to read file: {exc}"}

        lines = text.splitlines()
        total = len(lines)
        s = max(1, int(start_line or 1))
        e = max(s, min(int(end_line or (s + 199)), s + 499))
        selected = lines[s - 1 : e]
        numbered = "\n".join(f"{idx}: {line}" for idx, line in enumerate(selected, start=s))
        return {
            "ok": True,
            "path": resolved.name,
            "total_lines": total,
            "start_line": s,
            "end_line": min(e, total),
            "content": truncate_output(numbered),
        }

    def write_artifact(self, filename: str, content: str) -> dict[str, Any]:
        """Write an audit deliverable strictly inside `audit_dir` (never `source_data/`)."""
        if not filename or "\x00" in filename:
            return {"ok": False, "error": "Invalid artifact filename."}

        cleaned = filename.strip().replace("\\", "/")
        raw = Path(cleaned)

        if raw.is_absolute() or re.match(r"^[A-Za-z]:", cleaned) or cleaned.startswith("/"):
            return {
                "ok": False,
                "error": f"Security violation: absolute paths are forbidden in write_artifact ({filename}).",
            }
        if ".." in raw.parts:
            return {
                "ok": False,
                "error": f"Security violation: '..' path traversal is forbidden in write_artifact ({filename}).",
            }
        if any(part.lower() == "source_data" for part in raw.parts):
            return {
                "ok": False,
                "error": "Security violation: cannot write inside source_data/.",
            }
        if raw.name.lower() == "blind_map.json":
            return {
                "ok": False,
                "error": "Security violation: cannot overwrite blind_map.json.",
            }

        target = (self.audit_dir / raw).resolve()
        if not self._is_within(target, self.audit_dir) or target == self.audit_dir:
            return {
                "ok": False,
                "error": f"Security violation: target path escapes audit_dir ({filename}).",
            }
        if self._is_within(target, self.source_data_dir):
            return {
                "ok": False,
                "error": "Security violation: target overlaps source_data_dir.",
            }

        if target.suffix.lower() not in ALLOWED_ARTIFACT_EXTENSIONS:
            return {
                "ok": False,
                "error": (
                    f"Unsupported artifact extension '{target.suffix}'. "
                    f"Allowed: {sorted(ALLOWED_ARTIFACT_EXTENSIONS)}"
                ),
            }

        target.parent.mkdir(parents=True, exist_ok=True)
        data = content if isinstance(content, str) else str(content)
        target.write_text(data, encoding="utf-8")
        return {
            "ok": True,
            "filename": cleaned,
            "path": str(target),
            "bytes": len(data.encode("utf-8")),
        }


TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "run_python",
            "description": (
                "Execute Python 3 code in the paper-lint virtual environment (openpyxl, lxml, pandas, "
                "numpy, scipy available). Working directory is the sandbox workspace; environment "
                "variables SOURCE_DATA_DIR and AUDIT_DIR point to the read-only source data and "
                "writable audit output directories respectively. Hard timeout 60s."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "code": {
                        "type": "string",
                        "description": "Python script source code to execute.",
                    },
                    "timeout": {
                        "type": "integer",
                        "description": "Timeout in seconds (1-60, default 60).",
                        "default": 60,
                    },
                },
                "required": ["code"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": (
                "Read lines from a text file inside the sandbox workspace or audit_dir "
                "(e.g. previously written verify.py, audit.json, report.md, or CSV/TSV files)."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "Relative path inside workspace or audit_dir.",
                    },
                    "start_line": {
                        "type": "integer",
                        "description": "1-based start line (default 1).",
                        "default": 1,
                    },
                    "end_line": {
                        "type": "integer",
                        "description": "1-based inclusive end line (default 200).",
                        "default": 200,
                    },
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "write_artifact",
            "description": (
                "Write a deliverable file strictly inside AUDIT_DIR (e.g. verify.py, audit.json, "
                "report.md, skeptic.json, or helper scripts). Cannot modify source_data/."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "filename": {
                        "type": "string",
                        "description": "Filename inside AUDIT_DIR (e.g. 'verify.py', 'audit.json', 'report.md').",
                    },
                    "content": {
                        "type": "string",
                        "description": "Full UTF-8 text content of the file.",
                    },
                },
                "required": ["filename", "content"],
            },
        },
    },
]


def run_deterministic_gate(
    audit_dir: Path | str,
    workspace_dir: Path | str,
    *,
    python_executable: str | Path | None = None,
    timeout: int = 120,
) -> dict[str, Any]:
    """Run the 0-token deterministic verification gate: execute verify.py and validate audit.json."""
    audit_path = Path(audit_dir).resolve()
    ws_path = Path(workspace_dir).resolve()
    src_dir = (ws_path / "source_data").resolve() if (ws_path / "source_data").is_dir() else ws_path
    py_exe = str(python_executable or get_python_executable())

    errors: list[str] = []
    verify_py = audit_path / "verify.py"
    audit_json_path = audit_path / "audit.json"
    report_md_path = audit_path / "report.md"

    for req_name, req_path in (
        ("verify.py", verify_py),
        ("audit.json", audit_json_path),
        ("report.md", report_md_path),
    ):
        if not req_path.exists() or req_path.stat().st_size == 0:
            errors.append(f"Missing or empty required artifact: {req_name}")

    verify_exit_code = -1
    verify_stdout = ""
    verify_stderr = ""
    duration_ms = 0

    if verify_py.exists() and verify_py.stat().st_size > 0:
        env = dict(os.environ)
        for secret_key in ("PAPER_LINT_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GEMINI_API_KEY", "OPENROUTER_API_KEY", "DEEPSEEK_API_KEY"):
            env.pop(secret_key, None)
        env["AUDIT_DIR"] = str(audit_path)
        env["SOURCE_DATA_DIR"] = str(src_dir)
        env["WORKSPACE_DIR"] = str(ws_path)
        env["PYTHONIOENCODING"] = "utf-8"
        env["PYTHONUTF8"] = "1"

        t0 = time.perf_counter()
        try:
            proc = subprocess.run(
                [py_exe, str(verify_py)],
                cwd=str(ws_path),
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
            )
            duration_ms = int((time.perf_counter() - t0) * 1000)
            verify_exit_code = proc.returncode
            verify_stdout = truncate_output(proc.stdout)
            verify_stderr = truncate_output(proc.stderr)
            if proc.returncode != 0:
                errors.append(
                    f"verify.py exited with code {proc.returncode}.\n"
                    f"STDERR:\n{verify_stderr}\nSTDOUT:\n{verify_stdout}"
                )
        except subprocess.TimeoutExpired:
            duration_ms = int((time.perf_counter() - t0) * 1000)
            verify_exit_code = -1
            verify_stderr = f"verify.py timed out after {timeout}s"
            errors.append(verify_stderr)
        except Exception as exc:
            duration_ms = int((time.perf_counter() - t0) * 1000)
            verify_exit_code = -1
            verify_stderr = f"verify.py execution failed: {exc}"
            errors.append(verify_stderr)

    schema_valid = False
    audit_data: dict[str, Any] | None = None
    if audit_json_path.exists() and audit_json_path.stat().st_size > 0:
        try:
            raw_json = json.loads(audit_json_path.read_text(encoding="utf-8"))
            parsed = AuditSchema.model_validate(raw_json)
            schema_valid = True
            audit_data = parsed.model_dump()

            # Verify every referenced file in findings exists in source_data_dir
            existing_names = {p.name for p in src_dir.rglob("*") if p.is_file()}
            existing_rel = {
                str(p.relative_to(ws_path)).replace("\\", "/")
                for p in src_dir.rglob("*")
                if p.is_file()
            }
            for finding in parsed.findings:
                for fref in finding.files:
                    norm_ref = fref.replace("\\", "/").lstrip("./")
                    base_ref = Path(norm_ref).name
                    if norm_ref not in existing_rel and base_ref not in existing_names:
                        schema_valid = False
                        errors.append(
                            f"Finding '{finding.id}' references non-existent file '{fref}'. "
                            f"Available files: {sorted(existing_names)}"
                        )
        except json.JSONDecodeError as exc:
            errors.append(f"audit.json is not valid JSON: {exc}")
        except ValidationError as exc:
            errors.append(f"audit.json failed AuditSchema validation:\n{exc}")

    passed = (len(errors) == 0) and (verify_exit_code == 0) and schema_valid
    return {
        "passed": passed,
        "verify_exit_code": verify_exit_code,
        "verify_stdout": verify_stdout,
        "verify_stderr": verify_stderr,
        "duration_ms": duration_ms,
        "schema_valid": schema_valid,
        "audit_data": audit_data,
        "errors": errors,
    }


def _load_skill_text() -> str:
    env_skill = os.getenv("PAPER_LINT_SKILL_PATH")
    candidate = Path(env_skill) if env_skill else SKILL_PATH
    if candidate.exists():
        return candidate.read_text(encoding="utf-8")
    return "Follow a 6-stage deterministic spreadsheet audit and output verify.py, audit.json, and report.md."


def _build_system_prompt(skill_text: str, blind_mode: bool) -> str:
    blind_note = (
        "BLIND MODE IS ACTIVE: Filenames are anonymized (file_01.xlsx, ...). "
        "Do not guess paper identities or external metadata; rely 100% on the numeric/XML evidence in SOURCE_DATA_DIR."
        if blind_mode
        else "Inspect all tabular files in SOURCE_DATA_DIR using Python."
    )
    return (
        f"{skill_text}\n\n"
        "---\n"
        "## Native Runner Execution Contract\n"
        f"{blind_note}\n\n"
        "You have 3 tools: `run_python`, `read_file`, and `write_artifact`.\n"
        "- In Python scripts (including `verify.py`), locate source files via `os.environ.get('SOURCE_DATA_DIR', 'source_data')` "
        "so `verify.py` works deterministically in any clean subprocess!\n"
        "- Progress visibly through Stage 1, Stage 2, Stage 3, Stage 4, Stage 5, and Stage 6.\n"
        "- Before concluding, you MUST write all three synchronized files using `write_artifact`:\n"
        "  1. `verify.py` — standalone script reading directly from `SOURCE_DATA_DIR` (or `Path('source_data')`) and exiting 0.\n"
        "  2. `audit.json` — valid JSON strictly matching this schema:\n"
        "     {\n"
        '       "overall_risk": "high" | "medium" | "low",\n'
        '       "signal_class": "selective_or_reuse_signal" | "systematic_assembly_error" | "ambiguous" | "none",\n'
        '       "evidence_tier": "tier_1a" | "tier_1b" | "tier_2" | "none",\n'
        '       "conclusion_impact": "material" | "invariant" | "self_harming" | "unknown",\n'
        '       "stages_completed": [1, 2, 3, 4, 5, 6],\n'
        '       "summary": "Concise factual executive summary",\n'
        '       "findings": [\n'
        "         {\n"
        '           "id": "F001",\n'
        '           "severity": "high" | "medium" | "low",\n'
        '           "signal_class": "selective_or_reuse_signal" | "systematic_assembly_error" | "ambiguous" | "none",\n'
        '           "evidence_tier": "tier_1a" | "tier_1b" | "tier_2" | "none",\n'
        '           "conclusion_impact": "material" | "invariant" | "self_harming" | "unknown",\n'
        '           "category": "e.g. surgical_digit_edit | selective_mnar | duplicate_series | constant_offset | formula_override | assembly_error | summary_mismatch",\n'
        '           "title": "Concise signal title",\n'
        '           "files": ["file_01.xlsx"],\n'
        '           "sheets": ["Sheet1"],\n'
        '           "coordinates": ["B2:D10"],\n'
        '           "evidence": {"summary": "...", "metrics": {}},\n'
        '           "benign_check": {"hypotheses_tested": ["..."], "ruled_out": true, "notes": "..."}\n'
        "         }\n"
        "       ]\n"
        "     }\n"
        "     RISK & EVIDENCE TIER CALIBRATION RULES (STRICT):\n"
        '     - ONLY `selective_or_reuse_signal` (or severe unexplained `ambiguous` with `material` impact) may receive `overall_risk: "high"`.\n'
        '     - `evidence_tier: "tier_1a"` requires `selective_or_reuse_signal` + `overall_risk: "high"` AND at least ONE of: '
        "(1) a multi-step compound transform impossible via a single accidental copy-paste or global unit error, "
        '(2) direct source-target localized digit-preserving edits with `conclusion_impact: "material"` directional gain or `>= 10` cells, or '
        "(3) `>= 2` independent `high`-severity source-target findings across distinct panels or workbooks.\n"
        '     - `evidence_tier: "tier_1b"` is for single-panel small-N constant-factor scaling, isolated very-small-N shifts without multi-panel corroboration, '
        "or pure statistical digit anomalies without direct source-target cell pairs.\n"
        '     - Pure `systematic_assembly_error` (uniform whole-column/whole-block reversal with invariant metrics, self-harming paste misalignment, '
        'or isolated verbatim raw-export copy with distinct adjacent conditions) MUST be `evidence_tier: "tier_2"` and capped at `overall_risk: "medium"` (never `"high"`).\n'
        '     - Clean or benign-only datasets MUST set `overall_risk: "low"`, `signal_class: "none"`, `evidence_tier: "none"`, and `findings: []` (or low-severity observations).\n'
        "  3. `report.md` — concise, objective Markdown report (`Signal, Not Verdict`).\n"
        "- When all three files are written and verified, finish with a short final summary without calling further tools."
    )


def _detect_stage(text: str | None) -> str | None:
    if not text:
        return None
    matches = re.findall(r"Stage\s*([1-6])", text, flags=re.IGNORECASE)
    if matches:
        return f"Stage {matches[-1]}"
    return None


def _resolve_target_paper(doi_or_dir: str | Path, db_path: Path | str | None = None) -> tuple[str, Path]:
    """Resolve a DOI or local directory path to `(doi, paper_dir)`."""
    as_path = Path(doi_or_dir)
    if as_path.exists() and as_path.is_dir():
        resolved = as_path.resolve()
        meta_path = resolved / "metadata.json"
        if meta_path.exists():
            try:
                meta = json.loads(meta_path.read_text(encoding="utf-8"))
                if meta.get("doi"):
                    return str(meta["doi"]), resolved
            except Exception:
                pass
        return resolved.name, resolved

    norm_doi = normalize_doi(str(doi_or_dir))
    paper_row = db.get_paper(norm_doi, db_path=db_path)
    if paper_row and paper_row.get("source_data_dir"):
        sd = Path(paper_row["source_data_dir"])
        if sd.exists():
            return paper_row["doi"], (sd.parent if sd.name == "source_data" else sd)

    slug_dir = PROJECT_ROOT / "data" / "papers" / doi_to_slug(norm_doi)
    if slug_dir.exists():
        return norm_doi, slug_dir

    raise FileNotFoundError(
        f"Could not find paper directory for '{doi_or_dir}'. "
        f"Expected directory at {slug_dir} or an existing local path."
    )


def _extract_usage(response: Any) -> tuple[int, int, int]:
    usage = getattr(response, "usage", None)
    if usage is None:
        return 0, 0, 0
    if isinstance(usage, dict):
        pt = int(usage.get("prompt_tokens") or 0)
        ct = int(usage.get("completion_tokens") or 0)
        tt = int(usage.get("total_tokens") or (pt + ct))
        return pt, ct, tt
    pt = int(getattr(usage, "prompt_tokens", 0) or 0)
    ct = int(getattr(usage, "completion_tokens", 0) or 0)
    tt = int(getattr(usage, "total_tokens", 0) or (pt + ct))
    return pt, ct, tt


def _execute_tool_call(
    tools: SandboxTools,
    name: str,
    arguments_json: str,
    *,
    allow_write_artifact: bool = True,
) -> dict[str, Any]:
    try:
        args = json.loads(arguments_json) if arguments_json else {}
        if not isinstance(args, dict):
            args = {}
    except Exception as exc:
        return {"ok": False, "error": f"Invalid JSON tool arguments: {exc}"}

    if name == "run_python":
        return tools.run_python(
            code=str(args.get("code", "")),
            timeout=int(args.get("timeout", MAX_PYTHON_TIMEOUT_SEC) or MAX_PYTHON_TIMEOUT_SEC),
        )
    if name == "read_file":
        return tools.read_file(
            path=str(args.get("path", "")),
            start_line=int(args.get("start_line", 1) or 1),
            end_line=int(args.get("end_line", 200) or 200),
        )
    if name == "write_artifact":
        if not allow_write_artifact:
            return {"ok": False, "error": "write_artifact is disabled in this phase."}
        return tools.write_artifact(
            filename=str(args.get("filename", "")),
            content=str(args.get("content", "")),
        )
    return {"ok": False, "error": f"Unknown tool: {name}"}


def run_audit(
    doi_or_dir: str | Path,
    model: str = DEFAULT_MODEL,
    base_url: str = DEFAULT_BASE_URL,
    api_key: str | None = None,
    blind_mode: bool = True,
    max_turns: int = 25,
    run_id: str | None = None,
    cancel_event: threading.Event | None = None,
    event_callback: Callable[[dict[str, Any]], None] | None = None,
    *,
    db_path: Path | str | None = None,
    client: Any | None = None,
    audit_dir: Path | str | None = None,
    python_executable: str | Path | None = None,
    check_pubpeer: bool = False,
) -> dict[str, Any]:
    """Run an end-to-end 3-tool numerical audit with Deterministic Gate and conditional Skeptic Pass."""
    db.init_db(db_path)
    t_start = time.perf_counter()

    doi, paper_dir = _resolve_target_paper(doi_or_dir, db_path=db_path)
    resolved_run_id = run_id or uuid.uuid4().hex[:12]
    resolved_audit_dir = (
        Path(audit_dir).resolve()
        if audit_dir is not None
        else (PROJECT_ROOT / "data" / "runs" / resolved_run_id).resolve()
    )
    resolved_audit_dir.mkdir(parents=True, exist_ok=True)

    # Ensure run row exists in SQLite
    existing_run = db.get_run(resolved_run_id, db_path=db_path)
    if existing_run is None:
        db.create_run(
            id=resolved_run_id,
            doi=doi,
            model=model,
            base_url=base_url,
            blind_mode=blind_mode,
            status="auditing",
            current_stage="Stage 1",
            audit_dir=str(resolved_audit_dir),
            db_path=db_path,
        )
    else:
        db.update_run(
            resolved_run_id,
            doi=doi,
            model=model,
            base_url=base_url,
            blind_mode=blind_mode,
            status="auditing",
            current_stage="Stage 1",
            audit_dir=str(resolved_audit_dir),
            error_message=None,
            db_path=db_path,
        )

    def emit(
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
            resolved_run_id,
            event_type,
            turn=turn,
            stage=stage,
            tool_name=tool_name,
            payload=payload,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            db_path=db_path,
        )
        if event_callback is not None:
            try:
                event_callback(ev)
            except Exception:
                pass
        return ev

    temp_blind_ws: Path | None = None
    total_prompt_tokens = 0
    total_completion_tokens = 0
    total_tokens = 0
    turns_used = 0
    current_stage = "Stage 1"

    try:
        if blind_mode:
            temp_blind_ws = prepare_blind_workspace(paper_dir, resolved_audit_dir)
            active_workspace = temp_blind_ws
        else:
            active_workspace = paper_dir.resolve()

        tools = SandboxTools(
            active_workspace,
            resolved_audit_dir,
            blind_mode=blind_mode,
            python_executable=python_executable,
        )

        src_files = sorted(p.name for p in tools.source_data_dir.iterdir() if p.is_file())
        emit(
            "run_started",
            turn=0,
            stage=current_stage,
            payload={
                "doi": doi,
                "model": model,
                "blind_mode": blind_mode,
                "file_count": len(src_files),
                "files": src_files,
            },
        )

        resolved_key = api_key or os.getenv("PAPER_LINT_API_KEY") or os.getenv("OPENAI_API_KEY") or DEFAULT_API_KEY
        openai_client = client or OpenAI(base_url=base_url, api_key=resolved_key, timeout=180.0)

        skill_text = _load_skill_text()
        system_prompt = _build_system_prompt(skill_text, blind_mode=blind_mode)
        user_prompt = (
            f"Begin a full 6-stage numerical audit of the dataset in `SOURCE_DATA_DIR` "
            f"({len(src_files)} file(s): {', '.join(src_files)}).\n"
            "Execute Stage 1 through Stage 6 methodically using `run_python`, then write synchronized "
            "`verify.py`, `audit.json`, and `report.md` via `write_artifact`."
        )

        messages: list[dict[str, Any]] = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]

        gate_result: dict[str, Any] | None = None
        repair_attempts = 0
        cancelled = False

        # Allow up to max_turns + repair budget turns
        hard_turn_cap = max(1, int(max_turns)) + MAX_GATE_REPAIRS * 3

        while turns_used < hard_turn_cap:
            if cancel_event is not None and cancel_event.is_set():
                cancelled = True
                break

            turns_used += 1
            emit("turn_start", turn=turns_used, stage=current_stage, payload={"turn": turns_used})

            response = openai_client.chat.completions.create(
                model=model,
                messages=messages,
                tools=TOOL_DEFINITIONS,
                tool_choice="auto",
            )

            pt, ct, tt = _extract_usage(response)
            total_prompt_tokens += pt
            total_completion_tokens += ct
            total_tokens += tt

            choice = response.choices[0]
            msg = choice.message
            assistant_text = msg.content or ""
            tool_calls = getattr(msg, "tool_calls", None) or []

            detected_stage = _detect_stage(assistant_text)
            if detected_stage and detected_stage != current_stage:
                current_stage = detected_stage
                emit("stage_change", turn=turns_used, stage=current_stage, payload={"stage": current_stage})

            db.update_run(
                resolved_run_id,
                turns=turns_used,
                current_stage=current_stage,
                prompt_tokens=total_prompt_tokens,
                completion_tokens=total_completion_tokens,
                total_tokens=total_tokens,
                duration_ms=int((time.perf_counter() - t_start) * 1000),
                db_path=db_path,
            )

            emit(
                "assistant_message",
                turn=turns_used,
                stage=current_stage,
                payload={
                    "content": truncate_output(assistant_text, head=2000, tail=1000),
                    "tool_call_count": len(tool_calls),
                },
                prompt_tokens=pt,
                completion_tokens=ct,
            )

            # Append assistant message to conversation history
            assistant_msg_dict: dict[str, Any] = {"role": "assistant", "content": assistant_text}
            if tool_calls:
                assistant_msg_dict["tool_calls"] = [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {
                            "name": tc.function.name,
                            "arguments": tc.function.arguments,
                        },
                    }
                    for tc in tool_calls
                ]
            messages.append(assistant_msg_dict)

            if tool_calls:
                for tc in tool_calls:
                    if cancel_event is not None and cancel_event.is_set():
                        cancelled = True
                        break
                    tname = tc.function.name
                    targs_raw = tc.function.arguments or "{}"

                    # Detect stage mentioned inside python code comments
                    if tname == "run_python":
                        stage_from_code = _detect_stage(targs_raw)
                        if stage_from_code and stage_from_code != current_stage:
                            current_stage = stage_from_code
                            db.update_run(resolved_run_id, current_stage=current_stage, db_path=db_path)
                            emit(
                                "stage_change",
                                turn=turns_used,
                                stage=current_stage,
                                payload={"stage": current_stage},
                            )

                    emit(
                        "tool_call",
                        turn=turns_used,
                        stage=current_stage,
                        tool_name=tname,
                        payload={"arguments": truncate_output(targs_raw, head=3000, tail=1000)},
                    )

                    result = _execute_tool_call(tools, tname, targs_raw)

                    emit(
                        "tool_result",
                        turn=turns_used,
                        stage=current_stage,
                        tool_name=tname,
                        payload=result,
                    )

                    messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": tc.id,
                            "content": json.dumps(result, ensure_ascii=False),
                        }
                    )
                if cancelled:
                    break
                # If we hit max_turns right after tool calls, fall through to Deterministic Gate
                if turns_used >= int(max_turns) and repair_attempts == 0:
                    pass
                else:
                    continue

            # Model signaled completion (no tool calls) -> run Deterministic Gate (0 tokens)
            if cancel_event is not None and cancel_event.is_set():
                cancelled = True
                break

            db.update_run(
                resolved_run_id,
                status="verifying",
                current_stage="Deterministic Gate",
                db_path=db_path,
            )
            emit("gate_start", turn=turns_used, stage="Deterministic Gate", payload={"attempt": repair_attempts + 1})

            gate_result = run_deterministic_gate(
                resolved_audit_dir,
                active_workspace,
                python_executable=python_executable,
            )

            db.update_run(
                resolved_run_id,
                verify_exit_code=gate_result["verify_exit_code"],
                verify_stdout=gate_result["verify_stdout"],
                db_path=db_path,
            )
            emit(
                "gate_result",
                turn=turns_used,
                stage="Deterministic Gate",
                payload={
                    "passed": gate_result["passed"],
                    "verify_exit_code": gate_result["verify_exit_code"],
                    "schema_valid": gate_result["schema_valid"],
                    "errors": gate_result["errors"],
                    "stdout_preview": truncate_output(gate_result["verify_stdout"], head=1500, tail=800),
                },
            )

            if gate_result["passed"]:
                break

            if repair_attempts < MAX_GATE_REPAIRS:
                repair_attempts += 1
                db.update_run(
                    resolved_run_id,
                    status="auditing",
                    current_stage=f"Gate Repair {repair_attempts}",
                    db_path=db_path,
                )
                err_summary = "\n\n".join(gate_result["errors"])
                emit(
                    "gate_retry",
                    turn=turns_used,
                    stage=f"Gate Repair {repair_attempts}",
                    payload={"attempt": repair_attempts, "errors": gate_result["errors"]},
                )
                messages.append(
                    {
                        "role": "user",
                        "content": (
                            f"Deterministic Verification Gate FAILED (attempt {repair_attempts}/{MAX_GATE_REPAIRS}).\n"
                            "Fix the errors below using `write_artifact` / `run_python`, then conclude cleanly:\n\n"
                            f"{truncate_output(err_summary, head=3000, tail=1500)}"
                        ),
                    }
                )
                continue
            else:
                break

        if cancelled:
            dur_ms = int((time.perf_counter() - t_start) * 1000)
            updated = db.update_run(
                resolved_run_id,
                status="cancelled",
                turns=turns_used,
                prompt_tokens=total_prompt_tokens,
                completion_tokens=total_completion_tokens,
                total_tokens=total_tokens,
                duration_ms=dur_ms,
                finished_at=db.utc_now_iso(),
                db_path=db_path,
            )
            emit("run_cancelled", turn=turns_used, stage=current_stage, payload={"duration_ms": dur_ms})
            return updated or db.get_run(resolved_run_id, db_path=db_path) or {}

        # If loop exited due to turn limit without running gate yet, run gate once
        if gate_result is None:
            db.update_run(resolved_run_id, status="verifying", current_stage="Deterministic Gate", db_path=db_path)
            gate_result = run_deterministic_gate(
                resolved_audit_dir,
                active_workspace,
                python_executable=python_executable,
            )
            db.update_run(
                resolved_run_id,
                verify_exit_code=gate_result["verify_exit_code"],
                verify_stdout=gate_result["verify_stdout"],
                db_path=db_path,
            )

        audit_data = gate_result.get("audit_data")
        overall_risk = (audit_data or {}).get("overall_risk")
        signal_class = _infer_audit_classification(audit_data, "signal_class")
        evidence_tier = _infer_audit_classification(audit_data, "evidence_tier")
        conclusion_impact = _infer_audit_classification(audit_data, "conclusion_impact")
        skeptic_ran = False
        skeptic_verdict: str | None = None

        # Conditional Skeptic Pass: ONLY if Gate passed AND overall_risk == "high"
        if gate_result["passed"] and overall_risk == "high" and not (
            cancel_event is not None and cancel_event.is_set()
        ):
            skeptic_ran = True
            db.update_run(
                resolved_run_id,
                status="skeptic",
                current_stage="Skeptic Review",
                skeptic_ran=True,
                db_path=db_path,
            )
            emit(
                "skeptic_start",
                turn=turns_used,
                stage="Skeptic Review",
                payload={
                    "overall_risk": overall_risk,
                    "signal_class": signal_class,
                    "evidence_tier": evidence_tier,
                    "conclusion_impact": conclusion_impact,
                },
            )

            high_findings = [
                f for f in (audit_data or {}).get("findings", []) if str(f.get("severity", "")).lower() == "high"
            ]
            skeptic_messages: list[dict[str, Any]] = [
                {
                    "role": "system",
                    "content": (
                        "You are an independent Skeptic Reviewer auditing HIGH-severity numerical spreadsheet signals.\n"
                        "Your job is to adversarially test TWO alternative hypotheses for EVERY high-severity finding:\n"
                        "  (A) Benign / no-error explanations: shared controls across figures, export rounding, "
                        "unit/normalization conversion, consistent statistical outlier exclusion, declared sample attrition.\n"
                        "  (B) Mechanical / inadvertent spreadsheet assembly errors (`systematic_assembly_error`): "
                        "(1) uniform whole-column or whole-block transform without statistical gain (e.g., whole-column "
                        "`y[::-1]` reversal where summary metrics/peaks/conclusions are `invariant`), "
                        "(2) accidental contiguous column/block paste misalignment from an adjacent column that visibly "
                        "degrades monotonicity, stoichiometry, or fit (`self_harming`), or "
                        "(3) isolated bit-for-bit verbatim copy of a single raw export curve across two panels while "
                        "all adjacent conditions/curves are distinct and unedited with zero localized digit edits and "
                        "`invariant` conclusion.\n"
                        "  (C) Evidence-tier calibration (`tier_1a` vs `tier_1b` vs `tier_2` vs `none`): if a high-severity "
                        "signal survives (A) and (B), verify whether it truly meets `tier_1a` (multi-step compound transform, "
                        "direct source-target digit-preserving edits with `material` gain or `>= 10` cells, or `>= 2` "
                        "independent high source-target findings) or belongs in `tier_1b` (single-panel small-N scaling, "
                        "isolated small-N shift without multi-panel corroboration, or pure statistical digit anomaly).\n"
                        f"TURN BUDGET: You have at most {MAX_SKEPTIC_TURNS} turns total. Combine your checks into "
                        "1–2 concise `run_python` scripts (at most 2–3 exploratory turns), and you MUST call "
                        "`write_artifact(filename='skeptic.json', content=...)` BEFORE your turn budget runs out.\n"
                        "Use `run_python` and `read_file` to verify directly against `SOURCE_DATA_DIR`, then "
                        "write `skeptic.json` via `write_artifact` with schema:\n"
                        "{\n"
                        '  "verdict": "upheld" | "reclassified_assembly_error" | "downgraded",\n'
                        '  "all_high_disproved": true | false,\n'
                        '  "revised_overall_risk": "high" | "medium" | "low",\n'
                        '  "signal_class": "selective_or_reuse_signal" | "systematic_assembly_error" | "ambiguous" | "none",\n'
                        '  "evidence_tier": "tier_1a" | "tier_1b" | "tier_2" | "none",\n'
                        '  "conclusion_impact": "material" | "invariant" | "self_harming" | "unknown",\n'
                        '  "summary": "Concise skeptical assessment",\n'
                        '  "challenges": [{"finding_id": "F001", "benign_hypothesis": "...", '
                        '"assembly_error_hypothesis": "...", "test_result": "...", '
                        '"disproved": false, "is_assembly_error": false}]\n'
                        "}\n"
                        "DECISION RULES:\n"
                        '- Set `verdict` to `"downgraded"`, `all_high_disproved` to `true`, and `evidence_tier` to `"none"` '
                        '(when `revised_overall_risk == "low"`) ONLY if EVERY high-severity finding is conclusively disproved '
                        "as benign/no-error with quantitative proof.\n"
                        '- Set `verdict` to `"reclassified_assembly_error"`, `revised_overall_risk` to `"medium"`, '
                        '`signal_class` to `"systematic_assembly_error"`, and `evidence_tier` to `"tier_2"` if EVERY '
                        "high-severity finding is explained as a mechanical assembly/export error (uniform reversal with "
                        "invariant metrics, self-harming paste misalignment, or isolated verbatim export copy) with NO "
                        "localized digit edits, scaled/offset/mosaic reuse, or material statistical gain.\n"
                        '- Set `verdict` to `"upheld"`, `revised_overall_risk` to `"high"`, `signal_class` '
                        'to `"selective_or_reuse_signal"` (or `"ambiguous"` if severe & material), and calibrate '
                        '`evidence_tier` to `"tier_1a"` or `"tier_1b"` if ANY high-severity selective/reuse numerical '
                        "signal withstands both (A) and (B)."
                    ),
                },
                {
                    "role": "user",
                    "content": (
                        "Challenge these high-severity findings from `audit.json` (testing both benign AND "
                        "mechanical `systematic_assembly_error` hypotheses, and calibrating `evidence_tier`) and write `skeptic.json`:\n\n"
                        f"Top-level classification: signal_class={signal_class!r}, evidence_tier={evidence_tier!r}, "
                        f"conclusion_impact={conclusion_impact!r}\n\n"
                        f"{json.dumps(high_findings, indent=2, ensure_ascii=False)}"
                    ),
                },
            ]

            skeptic_path = resolved_audit_dir / "skeptic.json"
            skeptic_turns = 0
            while skeptic_turns < MAX_SKEPTIC_TURNS:
                if cancel_event is not None and cancel_event.is_set():
                    cancelled = True
                    break
                skeptic_turns += 1
                turns_used += 1
                resp = openai_client.chat.completions.create(
                    model=model,
                    messages=skeptic_messages,
                    tools=TOOL_DEFINITIONS,
                    tool_choice="auto",
                )
                pt, ct, tt = _extract_usage(resp)
                total_prompt_tokens += pt
                total_completion_tokens += ct
                total_tokens += tt

                smsg = resp.choices[0].message
                stext = smsg.content or ""
                stcalls = getattr(smsg, "tool_calls", None) or []

                emit(
                    "skeptic_message",
                    turn=turns_used,
                    stage="Skeptic Review",
                    payload={"content": truncate_output(stext, head=1500, tail=800), "tool_call_count": len(stcalls)},
                    prompt_tokens=pt,
                    completion_tokens=ct,
                )

                smsg_dict: dict[str, Any] = {"role": "assistant", "content": stext}
                if stcalls:
                    smsg_dict["tool_calls"] = [
                        {
                            "id": tc.id,
                            "type": "function",
                            "function": {"name": tc.function.name, "arguments": tc.function.arguments},
                        }
                        for tc in stcalls
                    ]
                skeptic_messages.append(smsg_dict)

                if not stcalls:
                    break

                for tc in stcalls:
                    tname = tc.function.name
                    targs_raw = tc.function.arguments or "{}"
                    emit(
                        "tool_call",
                        turn=turns_used,
                        stage="Skeptic Review",
                        tool_name=tname,
                        payload={"arguments": truncate_output(targs_raw, head=2000, tail=800)},
                    )
                    res = _execute_tool_call(tools, tname, targs_raw)
                    emit(
                        "tool_result",
                        turn=turns_used,
                        stage="Skeptic Review",
                        tool_name=tname,
                        payload=res,
                    )
                    skeptic_messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": tc.id,
                            "content": json.dumps(res, ensure_ascii=False),
                        }
                    )

            # Finalizer turn: if Skeptic exhausted turns (or exited early) without writing skeptic.json,
            # force a dedicated write-only turn so its verdict is always persisted.
            if not cancelled and not skeptic_path.exists():
                if cancel_event is not None and cancel_event.is_set():
                    cancelled = True
                else:
                    turns_used += 1
                    write_only_tools = [
                        t for t in TOOL_DEFINITIONS if t["function"]["name"] == "write_artifact"
                    ]
                    skeptic_messages.append(
                        {
                            "role": "user",
                            "content": (
                                "Your Skeptic turn budget is exhausted and `skeptic.json` has NOT been written yet. "
                                "Do NOT run any more code. Immediately call `write_artifact` with "
                                "`filename='skeptic.json'` and your complete JSON verdict based on the evidence "
                                "you have already gathered."
                            ),
                        }
                    )
                    resp = openai_client.chat.completions.create(
                        model=model,
                        messages=skeptic_messages,
                        tools=write_only_tools,
                        tool_choice="auto",
                    )
                    pt, ct, tt = _extract_usage(resp)
                    total_prompt_tokens += pt
                    total_completion_tokens += ct
                    total_tokens += tt

                    fmsg = resp.choices[0].message
                    ftext = fmsg.content or ""
                    ftcalls = getattr(fmsg, "tool_calls", None) or []

                    emit(
                        "skeptic_message",
                        turn=turns_used,
                        stage="Skeptic Review",
                        payload={
                            "finalizer": True,
                            "content": truncate_output(ftext, head=1500, tail=800),
                            "tool_call_count": len(ftcalls),
                        },
                        prompt_tokens=pt,
                        completion_tokens=ct,
                    )

                    for tc in ftcalls:
                        tname = tc.function.name
                        targs_raw = tc.function.arguments or "{}"
                        emit(
                            "tool_call",
                            turn=turns_used,
                            stage="Skeptic Review",
                            tool_name=tname,
                            payload={"arguments": truncate_output(targs_raw, head=2000, tail=800)},
                        )
                        res = _execute_tool_call(tools, tname, targs_raw)
                        emit(
                            "tool_result",
                            turn=turns_used,
                            stage="Skeptic Review",
                            tool_name=tname,
                            payload=res,
                        )

                    # Last-resort fallback if model emitted valid JSON inline instead of calling write_artifact
                    if not skeptic_path.exists() and ftext.strip():
                        json_match = re.search(r"\{[\s\S]*\}", ftext)
                        if json_match:
                            try:
                                parsed_inline = json.loads(json_match.group(0))
                                if isinstance(parsed_inline, dict) and "verdict" in parsed_inline:
                                    tools.write_artifact(
                                        "skeptic.json",
                                        json.dumps(parsed_inline, indent=2, ensure_ascii=False),
                                    )
                            except Exception:
                                pass

            if skeptic_path.exists():
                try:
                    sdata = json.loads(skeptic_path.read_text(encoding="utf-8"))
                    raw_verdict = str(sdata.get("verdict") or "upheld").strip().lower()
                    skeptic_verdict = raw_verdict
                    all_disproved = bool(sdata.get("all_high_disproved", False))
                    revised_risk = str(sdata.get("revised_overall_risk") or "").strip().lower()
                    skeptic_sig_class = _safe_signal_class(sdata.get("signal_class"))
                    skeptic_tier = _safe_evidence_tier(sdata.get("evidence_tier"))
                    skeptic_impact = _safe_conclusion_impact(sdata.get("conclusion_impact"))
                    challenges = sdata.get("challenges") or []
                    # Require explicit proof that every high finding is disproved before benign downgrading
                    if challenges and all(isinstance(c, dict) for c in challenges):
                        every_challenge_disproved = all(bool(c.get("disproved")) for c in challenges)
                    else:
                        every_challenge_disproved = all_disproved

                    audit_json_file = resolved_audit_dir / "audit.json"

                    if raw_verdict == "reclassified_assembly_error" or (
                        skeptic_sig_class == "systematic_assembly_error"
                        and revised_risk == "medium"
                        and not (all_disproved and every_challenge_disproved)
                    ):
                        overall_risk = "medium"
                        signal_class = "systematic_assembly_error"
                        evidence_tier = "tier_2"
                        if skeptic_impact is not None:
                            conclusion_impact = skeptic_impact
                        skeptic_verdict = "reclassified_assembly_error"
                        if audit_json_file.exists():
                            cur_audit = json.loads(audit_json_file.read_text(encoding="utf-8"))
                            cur_audit["overall_risk"] = overall_risk
                            cur_audit["signal_class"] = signal_class
                            cur_audit["evidence_tier"] = evidence_tier
                            if conclusion_impact is not None:
                                cur_audit["conclusion_impact"] = conclusion_impact
                            cur_audit["skeptic_review"] = sdata
                            audit_json_file.write_text(
                                json.dumps(cur_audit, indent=2, ensure_ascii=False),
                                encoding="utf-8",
                            )
                    elif all_disproved and every_challenge_disproved and revised_risk in ("medium", "low"):
                        overall_risk = revised_risk
                        skeptic_verdict = "downgraded"
                        if skeptic_sig_class is not None:
                            signal_class = skeptic_sig_class
                        elif overall_risk == "low" and signal_class is not None:
                            signal_class = "none"
                        if overall_risk == "low":
                            evidence_tier = "none"
                        elif skeptic_tier is not None:
                            evidence_tier = skeptic_tier
                        if skeptic_impact is not None:
                            conclusion_impact = skeptic_impact
                        if audit_json_file.exists():
                            cur_audit = json.loads(audit_json_file.read_text(encoding="utf-8"))
                            cur_audit["overall_risk"] = overall_risk
                            if signal_class is not None:
                                cur_audit["signal_class"] = signal_class
                            if evidence_tier is not None:
                                cur_audit["evidence_tier"] = evidence_tier
                            if conclusion_impact is not None:
                                cur_audit["conclusion_impact"] = conclusion_impact
                            cur_audit["skeptic_review"] = sdata
                            audit_json_file.write_text(
                                json.dumps(cur_audit, indent=2, ensure_ascii=False),
                                encoding="utf-8",
                            )
                    else:
                        calibrated = False
                        if skeptic_sig_class in ("selective_or_reuse_signal", "ambiguous"):
                            signal_class = skeptic_sig_class
                            calibrated = True
                        if skeptic_tier in ("tier_1a", "tier_1b"):
                            evidence_tier = skeptic_tier
                            calibrated = True
                        if skeptic_impact is not None:
                            conclusion_impact = skeptic_impact
                            calibrated = True
                        if calibrated and audit_json_file.exists():
                            cur_audit = json.loads(audit_json_file.read_text(encoding="utf-8"))
                            if signal_class is not None:
                                cur_audit["signal_class"] = signal_class
                            if evidence_tier is not None:
                                cur_audit["evidence_tier"] = evidence_tier
                            if conclusion_impact is not None:
                                cur_audit["conclusion_impact"] = conclusion_impact
                            cur_audit["skeptic_review"] = sdata
                            audit_json_file.write_text(
                                json.dumps(cur_audit, indent=2, ensure_ascii=False),
                                encoding="utf-8",
                            )
                except Exception as exc:
                    skeptic_verdict = f"parse_error: {exc}"
            else:
                skeptic_verdict = "upheld"

            emit(
                "skeptic_complete",
                turn=turns_used,
                stage="Skeptic Review",
                payload={
                    "verdict": skeptic_verdict,
                    "overall_risk": overall_risk,
                    "signal_class": signal_class,
                    "evidence_tier": evidence_tier,
                    "conclusion_impact": conclusion_impact,
                },
            )

        dur_ms = int((time.perf_counter() - t_start) * 1000)
        final_status = "cancelled" if cancelled else ("done" if gate_result["passed"] else "failed")
        final_error = None if gate_result["passed"] or cancelled else "; ".join(gate_result["errors"])[:2000]

        extra_db_fields: dict[str, Any] = {}
        if "signal_class" in db.RUN_COLUMNS:
            extra_db_fields["signal_class"] = signal_class
        if "evidence_tier" in db.RUN_COLUMNS:
            extra_db_fields["evidence_tier"] = evidence_tier
        if "conclusion_impact" in db.RUN_COLUMNS:
            extra_db_fields["conclusion_impact"] = conclusion_impact

        updated = db.update_run(
            resolved_run_id,
            status=final_status,
            current_stage="Complete" if final_status == "done" else current_stage,
            turns=turns_used,
            prompt_tokens=total_prompt_tokens,
            completion_tokens=total_completion_tokens,
            total_tokens=total_tokens,
            duration_ms=dur_ms,
            overall_risk=overall_risk,
            verify_exit_code=gate_result["verify_exit_code"],
            verify_stdout=gate_result["verify_stdout"],
            skeptic_ran=skeptic_ran,
            skeptic_verdict=skeptic_verdict,
            error_message=final_error,
            finished_at=db.utc_now_iso(),
            db_path=db_path,
            **extra_db_fields,
        )

        # Strictly post-audit & post-Skeptic PubPeer check (zero blind-mode leakage)
        pubpeer_status: dict[str, Any] | None = None
        if (
            check_pubpeer
            and final_status == "done"
            and (
                overall_risk == "high"
                or evidence_tier in ("tier_1a", "tier_1b")
            )
        ):
            try:
                from paper_lint import pubpeer as pubpeer_mod

                pubpeer_status = pubpeer_mod.enrich_run_with_pubpeer(
                    doi,
                    resolved_audit_dir,
                    db_path=db_path,
                )
            except Exception:
                pubpeer_status = None

        emit(
            "run_completed",
            turn=turns_used,
            stage="Complete" if final_status == "done" else current_stage,
            payload={
                "status": final_status,
                "overall_risk": overall_risk,
                "signal_class": signal_class,
                "evidence_tier": evidence_tier,
                "conclusion_impact": conclusion_impact,
                "verify_exit_code": gate_result["verify_exit_code"],
                "skeptic_ran": skeptic_ran,
                "skeptic_verdict": skeptic_verdict,
                "pubpeer_status": pubpeer_status,
                "total_tokens": total_tokens,
                "duration_ms": dur_ms,
            },
        )
        result_dict = dict(updated or db.get_run(resolved_run_id, db_path=db_path) or {})
        result_dict["signal_class"] = (
            result_dict.get("signal_class") if result_dict.get("signal_class") is not None else signal_class
        )
        result_dict["evidence_tier"] = (
            result_dict.get("evidence_tier") if result_dict.get("evidence_tier") is not None else evidence_tier
        )
        result_dict["conclusion_impact"] = (
            result_dict.get("conclusion_impact")
            if result_dict.get("conclusion_impact") is not None
            else conclusion_impact
        )
        if pubpeer_status is not None:
            result_dict["pubpeer_status"] = pubpeer_status
        return result_dict

    except Exception as exc:
        dur_ms = int((time.perf_counter() - t_start) * 1000)
        err_text = f"{exc}\n{traceback.format_exc(limit=5)}"
        updated = db.update_run(
            resolved_run_id,
            status="failed",
            turns=turns_used,
            prompt_tokens=total_prompt_tokens,
            completion_tokens=total_completion_tokens,
            total_tokens=total_tokens,
            duration_ms=dur_ms,
            error_message=truncate_output(err_text, head=1500, tail=500),
            finished_at=db.utc_now_iso(),
            db_path=db_path,
        )
        emit(
            "run_failed",
            turn=turns_used,
            stage=current_stage,
            payload={"error": str(exc)},
        )
        return updated or db.get_run(resolved_run_id, db_path=db_path) or {}
    finally:
        if temp_blind_ws is not None and temp_blind_ws.exists():
            shutil.rmtree(temp_blind_ws, ignore_errors=True)


def rerun_verify(
    run_id: str,
    *,
    db_path: Path | str | None = None,
    python_executable: str | Path | None = None,
    timeout: int = 120,
) -> dict[str, Any]:
    """Re-execute `verify.py` for an existing run and persist updated exit code & stdout."""
    run = db.get_run(run_id, db_path=db_path)
    if run is None:
        raise KeyError(f"Run not found: {run_id}")

    audit_dir_str = run.get("audit_dir")
    if not audit_dir_str:
        raise FileNotFoundError(f"Run {run_id} has no audit_dir configured.")

    audit_path = Path(audit_dir_str).resolve()
    verify_py = audit_path / "verify.py"
    if not verify_py.exists():
        raise FileNotFoundError(f"verify.py not found in {audit_path}")

    blind_map_path = audit_path / "blind_map.json"
    temp_ws: Path | None = None
    try:
        if blind_map_path.exists():
            temp_ws = _materialize_blind_workspace_from_map(blind_map_path)
            ws_dir = temp_ws
        else:
            _, paper_dir = _resolve_target_paper(run["doi"], db_path=db_path)
            ws_dir = paper_dir

        gate = run_deterministic_gate(
            audit_path,
            ws_dir,
            python_executable=python_executable,
            timeout=timeout,
        )

        db.update_run(
            run_id,
            verify_exit_code=gate["verify_exit_code"],
            verify_stdout=gate["verify_stdout"],
            db_path=db_path,
        )
        return {
            "run_id": run_id,
            "exit_code": gate["verify_exit_code"],
            "stdout": gate["verify_stdout"],
            "stderr": gate["verify_stderr"],
            "duration_ms": gate["duration_ms"],
            "schema_valid": gate["schema_valid"],
            "passed": gate["passed"],
            "errors": gate["errors"],
        }
    finally:
        if temp_ws is not None and temp_ws.exists():
            shutil.rmtree(temp_ws, ignore_errors=True)
