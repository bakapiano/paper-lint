"""Comprehensive unit tests for db.py, runner.py (sandbox, blind mode, gate, skeptic), and cli.py."""

from __future__ import annotations

import json
import threading
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import openpyxl
import pytest

from paper_lint import db, runner


def _make_sample_paper(tmp_path: Path, doi: str = "10.1038/s41586-026-99999-z") -> Path:
    """Create a synthetic paper directory with metadata, manifest, and two real .xlsx files."""
    paper_dir = tmp_path / "10.1038_s41586-026-99999-z"
    src_dir = paper_dir / "source_data"
    src_dir.mkdir(parents=True, exist_ok=True)

    # Create two real Excel workbooks
    for idx, fname in enumerate(
        ("41586_2026_99999_MOESM5_ESM.xlsx", "41586_2026_99999_MOESM6_ESM.xlsx"), start=1
    ):
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = f"Fig{idx}"
        ws.append(["Dose", "Rep1", "Rep2", "Rep3"])
        for row_i in range(1, 6):
            ws.append(
                [
                    row_i * 10,
                    round(0.1 * row_i + idx * 0.01, 6),
                    round(0.1 * row_i + 0.02, 6),
                    round(0.1 * row_i + 0.03, 6),
                ]
            )
        wb.save(src_dir / fname)

    (paper_dir / "metadata.json").write_text(
        json.dumps(
            {
                "doi": doi,
                "title": "Synthetic Sensitive Paper Title About Channel Kinetics",
                "journal": "Nature",
                "authors": [{"given": "Jane", "family": "Doe", "affiliations": ["Test Institute"]}],
                "pubpeer_url": "https://pubpeer.com/publications/SECRET123",
            }
        ),
        encoding="utf-8",
    )
    (paper_dir / "manifest.json").write_text(
        json.dumps({"doi": doi, "title": "Synthetic Sensitive Paper Title", "file_count": 2}),
        encoding="utf-8",
    )
    return paper_dir


def _mock_response(
    *,
    content: str = "",
    tool_calls: list[dict[str, Any]] | None = None,
    prompt_tokens: int = 100,
    completion_tokens: int = 50,
) -> Any:
    tc_objs = []
    for idx, tc in enumerate(tool_calls or [], start=1):
        tc_objs.append(
            SimpleNamespace(
                id=tc.get("id", f"call_{idx}"),
                type="function",
                function=SimpleNamespace(
                    name=tc["name"],
                    arguments=json.dumps(tc.get("arguments", {})),
                ),
            )
        )
    msg = SimpleNamespace(content=content, tool_calls=tc_objs)
    usage = SimpleNamespace(
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        total_tokens=prompt_tokens + completion_tokens,
    )
    return SimpleNamespace(choices=[SimpleNamespace(message=msg)], usage=usage)


class FakeOpenAIClient:
    """Deterministic scripted OpenAI client returning queued responses."""

    def __init__(self, scripted_responses: list[Any]) -> None:
        self._responses = list(scripted_responses)
        self.calls: list[dict[str, Any]] = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        if not self._responses:
            return _mock_response(content="Done.", prompt_tokens=10, completion_tokens=5)
        return self._responses.pop(0)


# ---------------------------------------------------------------------------
# 1. Sandbox Timeout & Output Truncation
# ---------------------------------------------------------------------------


def test_sandbox_timeout(tmp_path: Path) -> None:
    ws = tmp_path / "ws"
    (ws / "source_data").mkdir(parents=True)
    audit_dir = tmp_path / "audit"
    tools = runner.SandboxTools(ws, audit_dir, blind_mode=True)

    res = tools.run_python("import time; time.sleep(5)", timeout=1)
    assert res["ok"] is False
    assert res["timed_out"] is True
    assert res["exit_code"] == -1
    assert "TIMEOUT" in res["stderr"]


def test_sandbox_stdout_truncation(tmp_path: Path) -> None:
    ws = tmp_path / "ws"
    (ws / "source_data").mkdir(parents=True)
    audit_dir = tmp_path / "audit"
    tools = runner.SandboxTools(ws, audit_dir, blind_mode=True)

    res = tools.run_python("print('HEAD_START_' + 'A'*10000 + '_TAIL_END')")
    assert res["ok"] is True
    assert res["exit_code"] == 0
    assert "TRUNCATED" in res["stdout"]
    assert res["stdout"].startswith("HEAD_START_")
    assert "_TAIL_END" in res["stdout"]
    assert len(res["stdout"]) < 6300


# ---------------------------------------------------------------------------
# 2. Path-Jail Security (write_artifact & read_file)
# ---------------------------------------------------------------------------


def test_write_artifact_path_jail_blocks_source_data_and_escapes(tmp_path: Path) -> None:
    paper_dir = _make_sample_paper(tmp_path)
    audit_dir = tmp_path / "audit"
    tools = runner.SandboxTools(paper_dir, audit_dir, blind_mode=True)

    orig_file = paper_dir / "source_data" / "41586_2026_99999_MOESM5_ESM.xlsx"
    orig_bytes = orig_file.read_bytes()

    # Traversal escape attempts
    r1 = tools.write_artifact("../source_data/hacked.py", "print('pwn')")
    assert r1["ok"] is False
    assert "Security violation" in r1["error"]

    # Direct source_data targeting
    r2 = tools.write_artifact("source_data/hacked.py", "print('pwn')")
    assert r2["ok"] is False
    assert "Security violation" in r2["error"]

    # Absolute path targeting source_data
    r3 = tools.write_artifact(str(orig_file), "corrupted")
    assert r3["ok"] is False
    assert "Security violation" in r3["error"]

    # Cannot overwrite blind_map.json
    r4 = tools.write_artifact("blind_map.json", "{}")
    assert r4["ok"] is False
    assert "Security violation" in r4["error"]

    # Disallowed extension
    r5 = tools.write_artifact("payload.xlsx", "bad")
    assert r5["ok"] is False

    # Valid artifacts inside audit_dir succeed
    r_ok = tools.write_artifact("verify.py", "print('ok')\n")
    assert r_ok["ok"] is True
    assert (audit_dir / "verify.py").read_text(encoding="utf-8") == "print('ok')\n"

    # Confirm source_data remained completely untouched
    assert orig_file.read_bytes() == orig_bytes


def test_read_file_path_jail_and_blind_restrictions(tmp_path: Path) -> None:
    paper_dir = _make_sample_paper(tmp_path)
    audit_dir = tmp_path / "audit"
    tools = runner.SandboxTools(paper_dir, audit_dir, blind_mode=True)

    # Cannot escape upward
    outside = tmp_path / "secret_outside.txt"
    outside.write_text("top secret", encoding="utf-8")
    assert tools.read_file("../secret_outside.txt")["ok"] is False
    assert tools.read_file(str(outside))["ok"] is False

    # In blind mode, manifest.json, metadata.json, blind_map.json are blocked
    (audit_dir / "blind_map.json").write_text('{"secret": true}', encoding="utf-8")
    assert tools.read_file("manifest.json")["ok"] is False
    assert tools.read_file("metadata.json")["ok"] is False
    assert tools.read_file("blind_map.json")["ok"] is False

    # Reading an artifact inside audit_dir works with line slicing
    tools.write_artifact("notes.txt", "\n".join(f"line {i}" for i in range(1, 21)))
    res = tools.read_file("notes.txt", start_line=5, end_line=8)
    assert res["ok"] is True
    assert res["total_lines"] == 20
    assert "5: line 5" in res["content"]
    assert "8: line 8" in res["content"]
    assert "9: line 9" not in res["content"]


# ---------------------------------------------------------------------------
# 3. Blind Workspace Anonymization
# ---------------------------------------------------------------------------


def test_prepare_blind_workspace_anonymizes_all_identifiers(tmp_path: Path) -> None:
    paper_dir = _make_sample_paper(tmp_path)
    audit_dir = tmp_path / "audit"

    blind_ws = runner.prepare_blind_workspace(paper_dir, audit_dir)
    try:
        # No DOI or paper slug in the blind workspace path itself
        assert "10.1038" not in str(blind_ws)
        assert "99999" not in str(blind_ws)

        all_entries = sorted(p.relative_to(blind_ws).as_posix() for p in blind_ws.rglob("*") if p.is_file())
        assert all_entries == ["source_data/file_01.xlsx", "source_data/file_02.xlsx"]

        # No manifest, metadata, or blind_map inside the blind workspace
        assert not (blind_ws / "manifest.json").exists()
        assert not (blind_ws / "metadata.json").exists()
        assert not (blind_ws / "blind_map.json").exists()

        # Mapping exists ONLY in audit_dir outside the blind workspace
        blind_map_path = audit_dir / "blind_map.json"
        assert blind_map_path.exists()
        bmap = json.loads(blind_map_path.read_text(encoding="utf-8"))
        assert bmap["file_count"] == 2
        assert bmap["files"]["file_01.xlsx"]["original_filename"] == "41586_2026_99999_MOESM5_ESM.xlsx"
        assert bmap["files"]["file_02.xlsx"]["original_filename"] == "41586_2026_99999_MOESM6_ESM.xlsx"
    finally:
        import shutil

        shutil.rmtree(blind_ws, ignore_errors=True)


# ---------------------------------------------------------------------------
# 4. AuditSchema Validation & Deterministic Gate Retry + Telemetry + Re-verify
# ---------------------------------------------------------------------------


def test_audit_schema_validation() -> None:
    valid = runner.AuditSchema.model_validate(
        {
            "overall_risk": "LOW",
            "stages_completed": [1, 2, 3, 4, 5, 6],
            "findings": [
                {
                    "id": "F001",
                    "severity": "low",
                    "category": "formatting",
                    "title": "Minor rounding",
                    "files": ["file_01.xlsx"],
                    "sheets": ["Fig1"],
                    "coordinates": ["B2"],
                    "evidence": "Max diff 1e-6",
                    "benign_check": "Export rounding confirmed",
                }
            ],
        }
    )
    assert valid.overall_risk == "low"
    assert valid.stages_completed == [1, 2, 3, 4, 5, 6]

    # Missing Stage 6 must fail
    with pytest.raises(Exception):
        runner.AuditSchema.model_validate(
            {
                "overall_risk": "low",
                "stages_completed": [1, 2, 3, 4, 5],
                "findings": [],
            }
        )


def test_audit_schema_signal_class_and_backward_compatibility() -> None:
    # Backward compatibility: legacy audit.json omitting signal_class & conclusion_impact
    legacy = runner.AuditSchema.model_validate(
        {
            "overall_risk": "high",
            "stages_completed": [1, 2, 3, 4, 5, 6],
            "findings": [
                {
                    "id": "F001",
                    "severity": "high",
                    "category": "surgical_digit_edit",
                    "title": "Legacy finding without taxonomy fields",
                    "files": ["file_01.xlsx"],
                    "sheets": ["Fig1"],
                    "coordinates": ["B2"],
                    "evidence": "Shared 6-digit tail",
                    "benign_check": "Rounding refuted",
                }
            ],
        }
    )
    assert legacy.signal_class is None
    assert legacy.evidence_tier is None
    assert legacy.conclusion_impact is None
    assert legacy.findings[0].signal_class is None
    assert legacy.findings[0].evidence_tier is None
    assert legacy.findings[0].conclusion_impact is None

    # Taxonomy fields + case-insensitive & alias normalization (including evidence_tier)
    upgraded = runner.AuditSchema.model_validate(
        {
            "overall_risk": "medium",
            "signal_class": "Assembly-Error",
            "evidence_tier": "2",
            "conclusion_impact": "SELF-HARMING",
            "stages_completed": [1, 2, 3, 4, 5, 6],
            "findings": [
                {
                    "id": "F001",
                    "severity": "medium",
                    "signal_class": "SYSTEMATIC_ASSEMBLY_ERROR",
                    "evidence_tier": "Tier-2",
                    "conclusion_impact": "self_harm",
                    "category": "assembly_error",
                    "title": "Contiguous column paste shift",
                    "files": ["file_01.xlsx"],
                    "sheets": ["Fig1"],
                    "coordinates": ["B7:D8"],
                    "evidence": "Exact copy from adjacent column breaking monotonicity",
                    "benign_check": "Degrades monotonicity; no statistical gain",
                }
            ],
        }
    )
    assert upgraded.signal_class == "systematic_assembly_error"
    assert upgraded.evidence_tier == "tier_2"
    assert upgraded.conclusion_impact == "self_harming"
    assert upgraded.findings[0].signal_class == "systematic_assembly_error"
    assert upgraded.findings[0].evidence_tier == "tier_2"
    assert upgraded.findings[0].conclusion_impact == "self_harming"

    selective = runner.AuditSchema.model_validate(
        {
            "overall_risk": "high",
            "signal_class": "SELECTIVE_OR_REUSE_SIGNAL",
            "evidence_tier": "1A",
            "conclusion_impact": "Material",
            "stages_completed": [1, 2, 3, 4, 5, 6],
            "findings": [
                {
                    "id": "F002",
                    "severity": "high",
                    "signal_class": "selective",
                    "evidence_tier": "t1b",
                    "conclusion_impact": "material",
                    "category": "scaled_series",
                    "title": "Small-N constant scaling",
                    "files": ["file_01.xlsx"],
                    "sheets": ["Fig1"],
                    "coordinates": ["B2:B7"],
                    "evidence": "2.0x scaled series",
                    "benign_check": "Unit conversion refuted",
                }
            ],
        }
    )
    assert selective.signal_class == "selective_or_reuse_signal"
    assert selective.evidence_tier == "tier_1a"
    assert selective.conclusion_impact == "material"
    assert selective.findings[0].evidence_tier == "tier_1b"

    clean = runner.AuditSchema.model_validate(
        {
            "overall_risk": "low",
            "signal_class": "clean",
            "evidence_tier": "N/A",
            "stages_completed": [1, 2, 3, 4, 5, 6],
            "findings": [],
        }
    )
    assert clean.signal_class == "none"
    assert clean.evidence_tier == "none"

    # Invalid values must fail validation
    with pytest.raises(Exception):
        runner.AuditSchema.model_validate(
            {
                "overall_risk": "medium",
                "signal_class": "totally_invalid_class",
                "stages_completed": [1, 2, 3, 4, 5, 6],
                "findings": [],
            }
        )
    with pytest.raises(Exception):
        runner.AuditSchema.model_validate(
            {
                "overall_risk": "high",
                "evidence_tier": "tier_99",
                "stages_completed": [1, 2, 3, 4, 5, 6],
                "findings": [],
            }
        )
    with pytest.raises(Exception):
        runner.AuditSchema.model_validate(
            {
                "overall_risk": "medium",
                "conclusion_impact": "totally_invalid_impact",
                "stages_completed": [1, 2, 3, 4, 5, 6],
                "findings": [],
            }
        )


def test_run_audit_verify_gate_retry_telemetry_and_rerun_verify(tmp_path: Path) -> None:
    db_file = tmp_path / "test.db"
    paper_dir = _make_sample_paper(tmp_path)
    audit_dir = tmp_path / "run_audit_out"

    db.upsert_paper(
        {
            "doi": "10.1038/s41586-026-99999-z",
            "slug": "10.1038_s41586-026-99999-z",
            "title": "Test Paper",
            "source_data_dir": str(paper_dir / "source_data"),
            "file_count": 2,
        },
        db_path=db_file,
    )

    good_audit_json = json.dumps(
        {
            "overall_risk": "low",
            "stages_completed": [1, 2, 3, 4, 5, 6],
            "summary": "No high-severity anomalies detected.",
            "findings": [
                {
                    "id": "F001",
                    "severity": "low",
                    "category": "hygiene",
                    "title": "Clean dataset check",
                    "files": ["file_01.xlsx"],
                    "sheets": ["Fig1"],
                    "coordinates": ["A1:D6"],
                    "evidence": "All replicates verified.",
                    "benign_check": "No anomaly present.",
                }
            ],
        }
    )
    good_verify_py = (
        "import os, pathlib\n"
        "src = pathlib.Path(os.environ.get('SOURCE_DATA_DIR', 'source_data'))\n"
        "files = sorted(p.name for p in src.glob('*.xlsx'))\n"
        "assert 'file_01.xlsx' in files, f'Missing file_01.xlsx in {files}'\n"
        "print('VERIFIED_OK', len(files))\n"
    )

    fake_client = FakeOpenAIClient(
        [
            # Turn 1: run Stage 1 python + write broken verify.py + valid audit.json + report.md
            _mock_response(
                content="Starting Stage 1 inspection and writing initial artifacts.",
                tool_calls=[
                    {
                        "name": "run_python",
                        "arguments": {"code": "# Stage 1\nimport os; print(sorted(os.listdir(os.environ['SOURCE_DATA_DIR'])))"},
                    },
                    {
                        "name": "write_artifact",
                        "arguments": {"filename": "verify.py", "content": "raise RuntimeError('intentional_gate_failure')\n"},
                    },
                    {
                        "name": "write_artifact",
                        "arguments": {"filename": "audit.json", "content": good_audit_json},
                    },
                    {
                        "name": "write_artifact",
                        "arguments": {"filename": "report.md", "content": "# Lint Report\nClean dataset.\n"},
                    },
                ],
                prompt_tokens=200,
                completion_tokens=80,
            ),
            # Turn 2: model thinks it's done -> triggers Deterministic Gate failure & repair retry!
            _mock_response(content="Stage 6 complete. Ready for verification.", prompt_tokens=150, completion_tokens=30),
            # Turn 3: model repairs verify.py after receiving exact stderr
            _mock_response(
                content="Fixing verify.py now.",
                tool_calls=[
                    {
                        "name": "write_artifact",
                        "arguments": {"filename": "verify.py", "content": good_verify_py},
                    }
                ],
                prompt_tokens=250,
                completion_tokens=60,
            ),
            # Turn 4: model finishes -> Deterministic Gate passes!
            _mock_response(content="Repaired and verified.", prompt_tokens=120, completion_tokens=20),
        ]
    )

    captured_events: list[dict[str, Any]] = []
    res = runner.run_audit(
        "10.1038/s41586-026-99999-z",
        model="gpt-4.1",
        blind_mode=True,
        max_turns=10,
        run_id="run_gate_retry",
        event_callback=captured_events.append,
        db_path=db_file,
        client=fake_client,
        audit_dir=audit_dir,
    )

    assert res["status"] == "done"
    assert res["overall_risk"] == "low"
    assert res["verify_exit_code"] == 0
    assert "VERIFIED_OK 2" in (res["verify_stdout"] or "")
    assert res["skeptic_ran"] is False
    assert res["prompt_tokens"] == 200 + 150 + 250 + 120
    assert res["completion_tokens"] == 80 + 30 + 60 + 20
    assert res["total_tokens"] == 720 + 190
    assert res["turns"] == 4

    # Verify SQLite events persisted and gate_retry occurred
    events = db.list_events("run_gate_retry", db_path=db_file)
    ev_types = [e["event_type"] for e in events]
    assert "run_started" in ev_types
    assert "gate_retry" in ev_types
    assert "run_completed" in ev_types
    assert len(captured_events) == len(events)

    # Confirm the repair prompt actually passed the error back to the model
    repair_turn_msgs = fake_client.calls[2]["messages"]
    assert any("intentional_gate_failure" in str(m.get("content", "")) for m in repair_turn_msgs)

    # Confirm rerun_verify works even after the original blind temp workspace was cleaned up!
    reverify = runner.rerun_verify("run_gate_retry", db_path=db_file)
    assert reverify["exit_code"] == 0
    assert reverify["passed"] is True
    assert "VERIFIED_OK 2" in reverify["stdout"]


# ---------------------------------------------------------------------------
# 5. Conditional Skeptic Pass & Cancellation
# ---------------------------------------------------------------------------


def test_skeptic_pass_downgrades_only_when_all_high_disproved(tmp_path: Path) -> None:
    db_file = tmp_path / "skeptic.db"
    paper_dir = _make_sample_paper(tmp_path)

    high_audit_json = json.dumps(
        {
            "overall_risk": "high",
            "stages_completed": [1, 2, 3, 4, 5, 6],
            "findings": [
                {
                    "id": "F001",
                    "severity": "high",
                    "category": "duplicate_series",
                    "title": "Apparent shared series",
                    "files": ["file_01.xlsx"],
                    "sheets": ["Fig1"],
                    "coordinates": ["B2:C6"],
                    "evidence": "Exact match found.",
                    "benign_check": "Needs skeptic review.",
                }
            ],
        }
    )
    verify_py = "print('HIGH_VERIFY_OK')\n"

    # Case A: Skeptic disproves all high findings -> downgrade to low
    skeptic_disprove = json.dumps(
        {
            "verdict": "disproved",
            "all_high_disproved": True,
            "revised_overall_risk": "low",
            "summary": "Shared control column intentionally reused across panels.",
            "challenges": [
                {
                    "finding_id": "F001",
                    "benign_hypothesis": "Shared baseline control",
                    "test_result": "Confirmed identical control header",
                    "disproved": True,
                }
            ],
        }
    )
    client_downgrade = FakeOpenAIClient(
        [
            _mock_response(
                content="Stage 1-6 complete.",
                tool_calls=[
                    {"name": "write_artifact", "arguments": {"filename": "verify.py", "content": verify_py}},
                    {"name": "write_artifact", "arguments": {"filename": "audit.json", "content": high_audit_json}},
                    {"name": "write_artifact", "arguments": {"filename": "report.md", "content": "# Report\n"}},
                ],
            ),
            _mock_response(content="Concluding main audit."),
            # Skeptic turn 1 writes skeptic.json
            _mock_response(
                content="Disproved as benign shared control.",
                tool_calls=[
                    {"name": "write_artifact", "arguments": {"filename": "skeptic.json", "content": skeptic_disprove}},
                ],
            ),
            _mock_response(content="Skeptic review finished."),
        ]
    )

    res_down = runner.run_audit(
        paper_dir,
        run_id="run_skeptic_down",
        db_path=db_file,
        client=client_downgrade,
        audit_dir=tmp_path / "audit_down",
    )
    assert res_down["status"] == "done"
    assert res_down["skeptic_ran"] is True
    assert res_down["skeptic_verdict"] == "downgraded"
    assert res_down["overall_risk"] == "low"

    # Case B: Skeptic upholds finding -> overall_risk stays high
    skeptic_uphold = json.dumps(
        {
            "verdict": "upheld",
            "all_high_disproved": False,
            "revised_overall_risk": "high",
            "summary": "Signal withstands all benign checks.",
            "challenges": [
                {
                    "finding_id": "F001",
                    "benign_hypothesis": "Rounding",
                    "test_result": "Refuted by shared decimal tail",
                    "disproved": False,
                }
            ],
        }
    )
    client_uphold = FakeOpenAIClient(
        [
            _mock_response(
                content="Stage 1-6 complete.",
                tool_calls=[
                    {"name": "write_artifact", "arguments": {"filename": "verify.py", "content": verify_py}},
                    {"name": "write_artifact", "arguments": {"filename": "audit.json", "content": high_audit_json}},
                    {"name": "write_artifact", "arguments": {"filename": "report.md", "content": "# Report\n"}},
                ],
            ),
            _mock_response(content="Done."),
            _mock_response(
                content="Upheld.",
                tool_calls=[
                    {"name": "write_artifact", "arguments": {"filename": "skeptic.json", "content": skeptic_uphold}},
                ],
            ),
            _mock_response(content="Skeptic done."),
        ]
    )

    res_up = runner.run_audit(
        paper_dir,
        run_id="run_skeptic_up",
        db_path=db_file,
        client=client_uphold,
        audit_dir=tmp_path / "audit_up",
    )
    assert res_up["status"] == "done"
    assert res_up["skeptic_ran"] is True
    assert res_up["skeptic_verdict"] == "upheld"
    assert res_up["overall_risk"] == "high"


def test_skeptic_pass_reclassifies_assembly_error_to_medium(tmp_path: Path) -> None:
    db_file = tmp_path / "skeptic_assembly.db"
    paper_dir = _make_sample_paper(tmp_path)
    audit_dir = tmp_path / "audit_assembly"

    high_audit_json = json.dumps(
        {
            "overall_risk": "high",
            "signal_class": "selective_or_reuse_signal",
            "conclusion_impact": "unknown",
            "stages_completed": [1, 2, 3, 4, 5, 6],
            "findings": [
                {
                    "id": "F001",
                    "severity": "high",
                    "signal_class": "selective_or_reuse_signal",
                    "conclusion_impact": "unknown",
                    "category": "column_reversal",
                    "title": "Whole-column order reversal",
                    "files": ["file_01.xlsx"],
                    "sheets": ["Fig1"],
                    "coordinates": ["B2:D6"],
                    "evidence": "All data columns reversed top-to-bottom relative to X-axis.",
                    "benign_check": "Needs skeptic verification.",
                }
            ],
        }
    )
    skeptic_reclassify = json.dumps(
        {
            "verdict": "reclassified_assembly_error",
            "all_high_disproved": False,
            "revised_overall_risk": "medium",
            "signal_class": "systematic_assembly_error",
            "conclusion_impact": "invariant",
            "summary": "Uniform y[::-1] column reversal with mathematically invariant peaks and conclusions.",
            "challenges": [
                {
                    "finding_id": "F001",
                    "benign_hypothesis": "Intentional descending sort",
                    "assembly_error_hypothesis": "Uniform whole-column export reversal with invariant extrema",
                    "test_result": "Confirmed exact y[::-1] across all columns; peak values identical.",
                    "disproved": False,
                    "is_assembly_error": True,
                }
            ],
        }
    )

    fake_client = FakeOpenAIClient(
        [
            _mock_response(
                content="Stage 1-6 complete.",
                tool_calls=[
                    {"name": "write_artifact", "arguments": {"filename": "verify.py", "content": "print('OK')\n"}},
                    {"name": "write_artifact", "arguments": {"filename": "audit.json", "content": high_audit_json}},
                    {"name": "write_artifact", "arguments": {"filename": "report.md", "content": "# Report\n"}},
                ],
            ),
            _mock_response(content="Concluding main audit."),
            _mock_response(
                content="Reclassifying as systematic_assembly_error.",
                tool_calls=[
                    {"name": "write_artifact", "arguments": {"filename": "skeptic.json", "content": skeptic_reclassify}},
                ],
            ),
            _mock_response(content="Skeptic review complete."),
        ]
    )

    res = runner.run_audit(
        paper_dir,
        run_id="run_skeptic_assembly",
        db_path=db_file,
        client=fake_client,
        audit_dir=audit_dir,
    )

    assert res["status"] == "done"
    assert res["skeptic_ran"] is True
    assert res["skeptic_verdict"] == "reclassified_assembly_error"
    assert res["overall_risk"] == "medium"
    assert res["signal_class"] == "systematic_assembly_error"
    assert res["evidence_tier"] == "tier_2"
    assert res["conclusion_impact"] == "invariant"

    # Verify audit.json on disk was updated with downgraded risk, signal_class, evidence_tier, and skeptic_review
    persisted = json.loads((audit_dir / "audit.json").read_text(encoding="utf-8"))
    assert persisted["overall_risk"] == "medium"
    assert persisted["signal_class"] == "systematic_assembly_error"
    assert persisted["evidence_tier"] == "tier_2"
    assert persisted["conclusion_impact"] == "invariant"
    assert persisted["skeptic_review"]["verdict"] == "reclassified_assembly_error"

    # Confirm Skeptic system prompt includes mechanical assembly error & evidence_tier instructions
    skeptic_sys_prompt = fake_client.calls[2]["messages"][0]["content"]
    assert "systematic_assembly_error" in skeptic_sys_prompt
    assert "reclassified_assembly_error" in skeptic_sys_prompt
    assert "evidence_tier" in skeptic_sys_prompt

    # Also confirm direct medium systematic_assembly_error skips Skeptic and returns taxonomy fields
    direct_audit_json = json.dumps(
        {
            "overall_risk": "medium",
            "signal_class": "systematic_assembly_error",
            "evidence_tier": "tier_2",
            "conclusion_impact": "self_harming",
            "stages_completed": [1, 2, 3, 4, 5, 6],
            "findings": [
                {
                    "id": "F001",
                    "severity": "medium",
                    "signal_class": "systematic_assembly_error",
                    "evidence_tier": "tier_2",
                    "conclusion_impact": "self_harming",
                    "category": "assembly_error",
                    "title": "Self-harming paste misalignment",
                    "files": ["file_01.xlsx"],
                    "sheets": ["Fig1"],
                    "coordinates": ["B2:B6"],
                    "evidence": "Adjacent column pasted over series.",
                    "benign_check": "Breaks monotonicity; mechanical paste error.",
                }
            ],
        }
    )
    direct_client = FakeOpenAIClient(
        [
            _mock_response(
                content="Stage 1-6 complete.",
                tool_calls=[
                    {"name": "write_artifact", "arguments": {"filename": "verify.py", "content": "print('OK')\n"}},
                    {"name": "write_artifact", "arguments": {"filename": "audit.json", "content": direct_audit_json}},
                    {"name": "write_artifact", "arguments": {"filename": "report.md", "content": "# Report\n"}},
                ],
            ),
            _mock_response(content="Done."),
        ]
    )
    res_direct = runner.run_audit(
        paper_dir,
        run_id="run_direct_assembly",
        db_path=db_file,
        client=direct_client,
        audit_dir=tmp_path / "audit_direct_assembly",
    )
    assert res_direct["status"] == "done"
    assert res_direct["skeptic_ran"] is False
    assert res_direct["overall_risk"] == "medium"
    assert res_direct["signal_class"] == "systematic_assembly_error"
    assert res_direct["evidence_tier"] == "tier_2"
    assert res_direct["conclusion_impact"] == "self_harming"


def test_skeptic_pass_upheld_calibrates_evidence_tier_and_downgrade_sets_none(tmp_path: Path) -> None:
    db_file = tmp_path / "skeptic_tier_cal.db"
    paper_dir = _make_sample_paper(tmp_path)

    tier1a_audit_json = json.dumps(
        {
            "overall_risk": "high",
            "signal_class": "selective_or_reuse_signal",
            "evidence_tier": "tier_1a",
            "conclusion_impact": "material",
            "stages_completed": [1, 2, 3, 4, 5, 6],
            "findings": [
                {
                    "id": "F001",
                    "severity": "high",
                    "signal_class": "selective_or_reuse_signal",
                    "evidence_tier": "tier_1a",
                    "conclusion_impact": "material",
                    "category": "scaled_series",
                    "title": "Single-panel 6-point 2.0x scaled replicate",
                    "files": ["file_01.xlsx"],
                    "sheets": ["Fig1"],
                    "coordinates": ["B2:C7"],
                    "evidence": "6-point exact 2.0x scaling in single panel.",
                    "benign_check": "No unit label difference.",
                }
            ],
        }
    )

    # Case 1: Skeptic upholds high risk but calibrates evidence_tier from tier_1a -> tier_1b
    skeptic_calibrate_1b = json.dumps(
        {
            "verdict": "upheld",
            "all_high_disproved": False,
            "revised_overall_risk": "high",
            "signal_class": "selective_or_reuse_signal",
            "evidence_tier": "1B",
            "conclusion_impact": "material",
            "summary": "Real 2.0x scaling signal, but single-panel small-N fits tier_1b rather than tier_1a.",
            "challenges": [
                {
                    "finding_id": "F001",
                    "benign_hypothesis": "Unit conversion",
                    "assembly_error_hypothesis": "Verbatim copy",
                    "test_result": "Exact 2.0x factor confirmed; single panel small-N -> tier_1b",
                    "disproved": False,
                    "is_assembly_error": False,
                }
            ],
        }
    )
    audit_dir_1b = tmp_path / "audit_upheld_1b"
    client_1b = FakeOpenAIClient(
        [
            _mock_response(
                content="Stage 1-6 complete.",
                tool_calls=[
                    {"name": "write_artifact", "arguments": {"filename": "verify.py", "content": "print('OK')\n"}},
                    {"name": "write_artifact", "arguments": {"filename": "audit.json", "content": tier1a_audit_json}},
                    {"name": "write_artifact", "arguments": {"filename": "report.md", "content": "# Report\n"}},
                ],
            ),
            _mock_response(content="Concluding main audit."),
            _mock_response(
                content="Upholding high risk, calibrating to tier_1b.",
                tool_calls=[
                    {"name": "write_artifact", "arguments": {"filename": "skeptic.json", "content": skeptic_calibrate_1b}},
                ],
            ),
            _mock_response(content="Done."),
        ]
    )
    res_1b = runner.run_audit(
        paper_dir,
        run_id="run_skeptic_1b",
        db_path=db_file,
        client=client_1b,
        audit_dir=audit_dir_1b,
    )
    assert res_1b["status"] == "done"
    assert res_1b["skeptic_ran"] is True
    assert res_1b["skeptic_verdict"] == "upheld"
    assert res_1b["overall_risk"] == "high"
    assert res_1b["signal_class"] == "selective_or_reuse_signal"
    assert res_1b["evidence_tier"] == "tier_1b"
    assert res_1b["conclusion_impact"] == "material"

    persisted_1b = json.loads((audit_dir_1b / "audit.json").read_text(encoding="utf-8"))
    assert persisted_1b["overall_risk"] == "high"
    assert persisted_1b["evidence_tier"] == "tier_1b"
    assert persisted_1b["skeptic_review"]["verdict"] == "upheld"

    # Case 2: Skeptic downgrades high -> low -> forces evidence_tier == "none"
    skeptic_low = json.dumps(
        {
            "verdict": "downgraded",
            "all_high_disproved": True,
            "revised_overall_risk": "low",
            "summary": "Confirmed benign shared control.",
            "challenges": [{"finding_id": "F001", "disproved": True}],
        }
    )
    audit_dir_low = tmp_path / "audit_downgraded_low"
    client_low = FakeOpenAIClient(
        [
            _mock_response(
                content="Stage 1-6 complete.",
                tool_calls=[
                    {"name": "write_artifact", "arguments": {"filename": "verify.py", "content": "print('OK')\n"}},
                    {"name": "write_artifact", "arguments": {"filename": "audit.json", "content": tier1a_audit_json}},
                    {"name": "write_artifact", "arguments": {"filename": "report.md", "content": "# Report\n"}},
                ],
            ),
            _mock_response(content="Concluding main audit."),
            _mock_response(
                content="Disproved as benign.",
                tool_calls=[
                    {"name": "write_artifact", "arguments": {"filename": "skeptic.json", "content": skeptic_low}},
                ],
            ),
            _mock_response(content="Done."),
        ]
    )
    res_low = runner.run_audit(
        paper_dir,
        run_id="run_skeptic_low_tier",
        db_path=db_file,
        client=client_low,
        audit_dir=audit_dir_low,
    )
    assert res_low["status"] == "done"
    assert res_low["skeptic_verdict"] == "downgraded"
    assert res_low["overall_risk"] == "low"
    assert res_low["signal_class"] == "none"
    assert res_low["evidence_tier"] == "none"
    persisted_low = json.loads((audit_dir_low / "audit.json").read_text(encoding="utf-8"))
    assert persisted_low["evidence_tier"] == "none"


def test_skeptic_pass_finalizer_writes_skeptic_json_after_budget_exhausted(tmp_path: Path) -> None:
    db_file = tmp_path / "skeptic_finalizer.db"
    paper_dir = _make_sample_paper(tmp_path)
    audit_dir = tmp_path / "audit_finalizer"

    high_audit_json = json.dumps(
        {
            "overall_risk": "high",
            "stages_completed": [1, 2, 3, 4, 5, 6],
            "findings": [
                {
                    "id": "F001",
                    "severity": "high",
                    "category": "duplicate_series",
                    "title": "Apparent shared series",
                    "files": ["file_01.xlsx"],
                    "sheets": ["Fig1"],
                    "coordinates": ["B2:C6"],
                    "evidence": "Exact match found.",
                    "benign_check": "Needs skeptic review.",
                }
            ],
        }
    )
    skeptic_disprove = json.dumps(
        {
            "verdict": "disproved",
            "all_high_disproved": True,
            "revised_overall_risk": "low",
            "summary": "Disproved after 4 Python verification turns.",
            "challenges": [
                {
                    "finding_id": "F001",
                    "benign_hypothesis": "Shared baseline control",
                    "test_result": "Confirmed benign",
                    "disproved": True,
                }
            ],
        }
    )

    scripted = [
        _mock_response(
            content="Stage 1-6 complete.",
            tool_calls=[
                {"name": "write_artifact", "arguments": {"filename": "verify.py", "content": "print('OK')\n"}},
                {"name": "write_artifact", "arguments": {"filename": "audit.json", "content": high_audit_json}},
                {"name": "write_artifact", "arguments": {"filename": "report.md", "content": "# Report\n"}},
            ],
        ),
        _mock_response(content="Concluding main audit."),
    ]
    # Burn all MAX_SKEPTIC_TURNS on run_python without writing skeptic.json
    for idx in range(runner.MAX_SKEPTIC_TURNS):
        scripted.append(
            _mock_response(
                content=f"Skeptic check {idx + 1}",
                tool_calls=[{"name": "run_python", "arguments": {"code": f"print('check {idx + 1}')"}}],
            )
        )
    # Finalizer turn writes skeptic.json
    scripted.append(
        _mock_response(
            content="Writing final skeptic verdict now.",
            tool_calls=[
                {"name": "write_artifact", "arguments": {"filename": "skeptic.json", "content": skeptic_disprove}},
            ],
        )
    )

    fake_client = FakeOpenAIClient(scripted)
    res = runner.run_audit(
        paper_dir,
        run_id="run_skeptic_fin",
        db_path=db_file,
        client=fake_client,
        audit_dir=audit_dir,
    )

    assert res["status"] == "done"
    assert res["skeptic_ran"] is True
    assert res["skeptic_verdict"] == "downgraded"
    assert res["overall_risk"] == "low"
    assert (audit_dir / "skeptic.json").exists()

    # Confirm the finalizer call restricted tools strictly to write_artifact
    finalizer_call = fake_client.calls[-1]
    assert [t["function"]["name"] for t in finalizer_call["tools"]] == ["write_artifact"]
    assert "skeptic.json" in finalizer_call["messages"][-1]["content"]
    # Confirm system prompt includes explicit turn budget guidance
    skeptic_sys_prompt = fake_client.calls[2]["messages"][0]["content"]
    assert "TURN BUDGET" in skeptic_sys_prompt


def test_cancel_event_stops_run_cleanly(tmp_path: Path) -> None:
    db_file = tmp_path / "cancel.db"
    paper_dir = _make_sample_paper(tmp_path)
    cancel_evt = threading.Event()
    cancel_evt.set()

    fake_client = FakeOpenAIClient([])
    res = runner.run_audit(
        paper_dir,
        run_id="run_cancel",
        cancel_event=cancel_evt,
        db_path=db_file,
        client=fake_client,
        audit_dir=tmp_path / "audit_cancel",
    )
    assert res["status"] == "cancelled"
    assert len(fake_client.calls) == 0


# ---------------------------------------------------------------------------
# 6. Model Listing (Mocked) & DB Eval Matrix / Dashboard Stats
# ---------------------------------------------------------------------------


def test_list_available_models_mocked_and_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    default_model = runner.DEFAULT_MODEL

    class FakeResp:
        def __init__(self, code: int, body: Any) -> None:
            self.status_code = code
            self._body = body

        def json(self) -> Any:
            return self._body

    class FakeClient:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            pass

        def __enter__(self) -> "FakeClient":
            return self

        def __exit__(self, *args: Any) -> None:
            pass

        def get(self, url: str, headers: Any = None) -> FakeResp:
            return FakeResp(
                200,
                {
                    "data": [
                        {"id": "gpt-4.1-mini", "type": "chat"},
                        {"id": "text-embedding-3-small", "type": "embeddings"},
                        {"id": default_model, "type": "chat"},
                    ]
                },
            )

    monkeypatch.setattr(runner.httpx, "Client", FakeClient)
    models = runner.list_available_models("https://mock-api.example.org/v1")
    assert models == [default_model, "gpt-4.1-mini"]

    # Fallback when unreachable
    class BrokenClient(FakeClient):
        def get(self, url: str, headers: Any = None) -> FakeResp:
            raise ConnectionError("refused")

    monkeypatch.setattr(runner.httpx, "Client", BrokenClient)
    fallback = runner.list_available_models("http://127.0.0.1:59999/v1")
    assert fallback == [default_model]


def test_db_dashboard_stats_and_eval_matrix(tmp_path: Path) -> None:
    db_file = tmp_path / "eval_stats.db"
    db.upsert_paper(
        {"doi": "10.1038/p1", "eval_case_id": "P1", "eval_label": "positive", "title": "Pos 1"},
        db_path=db_file,
    )
    db.upsert_paper(
        {"doi": "10.1038/n1", "eval_case_id": "N1", "eval_label": "negative", "title": "Neg 1"},
        db_path=db_file,
    )

    db.create_run(
        id="r1",
        doi="10.1038/p1",
        model="gpt-4.1",
        status="done",
        db_path=db_file,
    )
    db.update_run(
        "r1",
        overall_risk="high",
        verify_exit_code=0,
        prompt_tokens=1000,
        completion_tokens=400,
        total_tokens=1400,
        duration_ms=5000,
        db_path=db_file,
    )

    db.create_run(
        id="r2",
        doi="10.1038/n1",
        model="gpt-4.1",
        status="done",
        db_path=db_file,
    )
    db.update_run(
        "r2",
        overall_risk="low",
        verify_exit_code=0,
        prompt_tokens=800,
        completion_tokens=200,
        total_tokens=1000,
        duration_ms=3000,
        db_path=db_file,
    )

    stats = db.get_dashboard_stats(db_path=db_file)
    assert stats["total_papers"] == 2
    assert stats["eval_positive_recall"] == 1.0
    assert stats["eval_negative_fpr"] == 0.0
    assert stats["verify_pass_rate"] == 1.0
    assert stats["total_tokens"] == 2400

    matrix = db.get_eval_matrix(db_path=db_file)
    assert matrix["models"] == ["gpt-4.1"]
    assert matrix["cells"]["P1"]["gpt-4.1"]["grade"] == "HIT"
    assert matrix["cells"]["N1"]["gpt-4.1"]["grade"] == "CLEAN"
    assert matrix["model_summaries"]["gpt-4.1"]["recall"] == 1.0
    assert matrix["model_summaries"]["gpt-4.1"]["fpr"] == 0.0
