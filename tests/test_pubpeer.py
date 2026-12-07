"""Unit tests for the PubPeer Zotero-plugin-protocol status checker (`src/paper_lint/pubpeer.py`)."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import httpx
import pytest

from paper_lint import db, pubpeer


def test_default_config_uses_zotero_plugin_defaults_without_env_key(tmp_path: Path, monkeypatch: Any) -> None:
    monkeypatch.delenv("PUBPEER_DEVKEY", raising=False)
    monkeypatch.delenv("PUBPEER_API_KEY", raising=False)
    monkeypatch.delenv("PUBPEER_API_URL", raising=False)
    monkeypatch.delenv("PUBPEER_DELAY_SECONDS", raising=False)
    monkeypatch.delenv("PUBPEER_HEADERS", raising=False)

    empty_env = tmp_path / ".env"
    empty_env.write_text("", encoding="utf-8")

    cfg = pubpeer.load_pubpeer_config(env_path=empty_env)
    assert cfg["devkey"] == "PubPeerZotero"
    assert cfg["api_key"] == "PubPeerZotero"
    assert cfg["api_url"] == "https://pubpeer.com/v3/publications"
    assert cfg["delay_seconds"] == 3.5
    assert cfg["headers"] == {}


def test_config_resolves_base_url_headers_and_rejects_invalid_headers(tmp_path: Path, monkeypatch: Any) -> None:
    monkeypatch.delenv("PUBPEER_DEVKEY", raising=False)
    monkeypatch.delenv("PUBPEER_API_KEY", raising=False)
    monkeypatch.delenv("PUBPEER_API_URL", raising=False)
    monkeypatch.delenv("PUBPEER_DELAY_SECONDS", raising=False)
    monkeypatch.delenv("PUBPEER_HEADERS", raising=False)

    env_file = tmp_path / ".env"
    env_file.write_text(
        'PUBPEER_API_KEY=CustomKey\n'
        'PUBPEER_API_URL=https://staging.pubpeer.com/\n'
        'PUBPEER_DELAY_SECONDS=1.0\n'
        'PUBPEER_HEADERS={"X-Test": "1"}\n',
        encoding="utf-8",
    )

    cfg = pubpeer.load_pubpeer_config(env_path=env_file)
    assert cfg["devkey"] == "CustomKey"
    assert cfg["api_url"] == "https://staging.pubpeer.com/v3/publications"
    assert cfg["delay_seconds"] == 3.5  # enforced Zotero plugin minimum
    assert cfg["headers"] == {"X-Test": "1"}

    monkeypatch.setenv("PUBPEER_HEADERS", "{not-json")
    with pytest.raises(pubpeer.PubPeerConfigError):
        pubpeer.load_pubpeer_config(env_path=env_file)


def test_check_pubpeer_dois_matches_zotero_wire_format_and_parses_feedbacks(
    tmp_path: Path, monkeypatch: Any
) -> None:
    monkeypatch.delenv("PUBPEER_DEVKEY", raising=False)
    monkeypatch.delenv("PUBPEER_API_KEY", raising=False)
    monkeypatch.delenv("PUBPEER_API_URL", raising=False)
    monkeypatch.delenv("PUBPEER_HEADERS", raising=False)

    env_file = tmp_path / ".env"
    env_file.write_text('PUBPEER_HEADERS={"X-Stage": "yes"}\n', encoding="utf-8")

    captured: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(
            {
                "method": request.method,
                "url": str(request.url),
                "content_type": request.headers.get("content-type"),
                "x_stage": request.headers.get("x-stage"),
                "body": json.loads(request.content.decode("utf-8")),
            }
        )
        return httpx.Response(
            200,
            json={
                "status": "good",
                "feedbacks": [
                    {
                        "id": "10.1038/s41586-026-11365-y",
                        "title": "Pre-adapted translation-inert cytoplasm underlies tardigrade anhydrobiosis",
                        "total_comments": 3,
                        "url": "https://pubpeer.com/publications/8BAFB912BC586B5AFC991EDB96D7CF",
                        "users": "Chusquea lorentziana, Peer 2",
                        "last_commented_at": "2026-12-03 00:00:00",
                        "updates": [{"type": "CORRECTED"}],
                    },
                    {
                        "id": "10.1080/15548627.2015.1100356",
                        "title": "Autophagy Guidelines",
                        "total_comments": 35,
                        "url": "https://pubpeer.com/publications/26A3D862136AEA20E1AD85095438D3",
                        "users": "Reviewer A",
                        "last_commented_at": {"date": "2026-08-13 12:30:00.000000"},
                        "updates": [],
                    },
                ],
            },
        )

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        res = pubpeer.check_pubpeer_dois(
            [
                "10.1038/S41586-026-11365-Y",
                "10.1080/15548627.2015.1100356",
                "10.1038/s41586-026-11123-0",
            ],
            env_path=env_file,
            client=client,
        )

    assert len(captured) == 1
    assert captured[0]["method"] == "POST"
    assert "devkey=PubPeerZotero" in captured[0]["url"]
    assert "dev_key=" not in captured[0]["url"]
    assert captured[0]["content_type"] == "application/json;charset=UTF-8"
    assert captured[0]["x_stage"] == "yes"
    assert captured[0]["body"] == {
        "dois": [
            "10.1038/s41586-026-11365-y",
            "10.1080/15548627.2015.1100356",
            "10.1038/s41586-026-11123-0",
        ]
    }

    hit = res["10.1038/s41586-026-11365-y"]
    assert hit["has_comments"] is True
    assert hit["comment_count"] == 3
    assert hit["pubpeer_url"] == "https://pubpeer.com/publications/8BAFB912BC586B5AFC991EDB96D7CF"
    assert hit["title"] == "Pre-adapted translation-inert cytoplasm underlies tardigrade anhydrobiosis"
    assert hit["users"] == ["Chusquea lorentziana", "Peer 2"]
    assert hit["last_commented_at"] == "2026-12-03T00:00:00Z"
    assert hit["updates"] == [{"type": "CORRECTED"}]

    hit2 = res["10.1080/15548627.2015.1100356"]
    assert hit2["comment_count"] == 35
    assert hit2["last_commented_at"] == "2026-08-13T12:30:00Z"

    miss = res["10.1038/s41586-026-11123-0"]
    assert miss["has_comments"] is False
    assert miss["comment_count"] == 0
    assert miss["pubpeer_url"] is None
    assert miss["users"] == []
    assert miss["last_commented_at"] is None


def test_chunk_size_10_and_slot_pacing_3_5s(monkeypatch: Any) -> None:
    clock = {"now": 100.0}
    sleeps: list[float] = []

    def fake_monotonic() -> float:
        return clock["now"]

    def fake_sleep(sec: float) -> None:
        sleeps.append(sec)
        clock["now"] += sec

    monkeypatch.setattr(pubpeer.time, "monotonic", fake_monotonic)
    monkeypatch.setattr(pubpeer.time, "sleep", fake_sleep)

    chunk_sizes: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        chunk_sizes.append(len(body["dois"]))
        return httpx.Response(200, json={"status": "good", "feedbacks": []})

    dois = [f"10.1038/test-{i}" for i in range(12)]
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        res = pubpeer.check_pubpeer_dois(dois, client=client)

    assert len(res) == 12
    assert chunk_sizes == [10, 2]
    assert sleeps == [pytest.approx(3.5)]


def test_http_429_retries_with_retry_after_and_succeeds(monkeypatch: Any) -> None:
    clock = {"now": 10.0}
    sleeps: list[float] = []

    monkeypatch.setattr(pubpeer.time, "monotonic", lambda: clock["now"])

    def fake_sleep(sec: float) -> None:
        sleeps.append(sec)
        clock["now"] += sec

    monkeypatch.setattr(pubpeer.time, "sleep", fake_sleep)

    attempts = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        attempts["n"] += 1
        if attempts["n"] == 1:
            return httpx.Response(429, headers={"Retry-After": "12"})
        return httpx.Response(
            200,
            json={
                "status": "good",
                "feedbacks": [
                    {
                        "id": "10.1038/s41586-026-11365-y",
                        "total_comments": 3,
                        "url": "https://pubpeer.com/publications/8BAFB912BC586B5AFC991EDB96D7CF",
                    }
                ],
            },
        )

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        res = pubpeer.check_pubpeer_dois(["10.1038/s41586-026-11365-y"], client=client)

    assert attempts["n"] == 2
    assert sleeps == [pytest.approx(12.0)]
    assert res["10.1038/s41586-026-11365-y"]["comment_count"] == 3


def test_http_429_exhausted_uses_60s_fallback_and_raises_api_error(monkeypatch: Any) -> None:
    clock = {"now": 0.0}
    sleeps: list[float] = []

    monkeypatch.setattr(pubpeer.time, "monotonic", lambda: clock["now"])

    def fake_sleep(sec: float) -> None:
        sleeps.append(sec)
        clock["now"] += sec

    monkeypatch.setattr(pubpeer.time, "sleep", fake_sleep)

    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        return httpx.Response(429)

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(pubpeer.PubPeerAPIError) as exc_info:
            pubpeer.check_pubpeer_dois(["10.1038/s41586-026-11123-0"], client=client)

    assert calls["n"] == 3
    assert sleeps == [pytest.approx(60.0), pytest.approx(60.0)]
    assert "429" in str(exc_info.value)


def test_http_401_and_403_raise_immediately_without_retry() -> None:
    for code in (401, 403):
        calls = {"n": 0}

        def handler(request: httpx.Request, c: int = code) -> httpx.Response:
            calls["n"] += 1
            return httpx.Response(c)

        with httpx.Client(transport=httpx.MockTransport(handler)) as client:
            with pytest.raises(pubpeer.PubPeerAPIError):
                pubpeer.check_pubpeer_dois(["10.1038/s41586-026-11123-0"], devkey="bad-key", client=client)

        assert calls["n"] == 1


def test_sync_pubpeer_status_persists_db_classifies_and_uses_split_ttl(tmp_path: Path) -> None:
    db_path = tmp_path / "test.db"
    db.init_db(db_path)

    for doi, title in (
        ("10.1038/s41586-026-11365-y", "Already On PubPeer"),
        ("10.1038/s41586-026-11123-0", "Brand New Lead"),
    ):
        db.upsert_paper({"doi": doi, "title": title}, db_path=db_path)
        db.create_run(id=f"r_{doi[-4:]}", doi=doi, model="gpt-4.1", status="done", db_path=db_path)
        db.update_run(
            f"r_{doi[-4:]}",
            overall_risk="high",
            signal_class="selective_or_reuse_signal",
            evidence_tier="tier_1a",
            skeptic_verdict="upheld",
            db_path=db_path,
        )

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "status": "good",
                "feedbacks": [
                    {
                        "id": "10.1038/s41586-026-11365-y",
                        "total_comments": 3,
                        "url": "https://pubpeer.com/publications/8BAFB912BC586B5AFC991EDB96D7CF",
                    }
                ],
            },
        )

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        summary = pubpeer.sync_pubpeer_status(
            dois=["10.1038/s41586-026-11365-y", "10.1038/s41586-026-11123-0"],
            only_flagged=True,
            db_path=db_path,
            client=client,
        )

    assert summary["checked_count"] == 2
    assert summary["p0_new_leads_count"] == 1
    assert summary["p1_already_on_pubpeer_count"] == 1
    assert summary["p0_new_leads"][0]["doi"] == "10.1038/s41586-026-11123-0"
    assert summary["p1_already_on_pubpeer"][0]["doi"] == "10.1038/s41586-026-11365-y"

    p_hit = db.get_paper("10.1038/s41586-026-11365-y", db_path=db_path)
    assert p_hit["pubpeer_comment_count"] == 3
    assert p_hit["pubpeer_last_checked_at"] is not None

    # Age both papers by 30 hours: commented paper (>24h TTL) should re-query,
    # while uncommented paper (<168h / 7d TTL) should stay cached under default split TTL.
    thirty_hours_ago = (datetime.now(timezone.utc) - timedelta(hours=30)).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    for doi in ("10.1038/s41586-026-11365-y", "10.1038/s41586-026-11123-0"):
        db.upsert_paper({"doi": doi, "pubpeer_last_checked_at": thirty_hours_ago}, db_path=db_path)

    queried_batches: list[list[str]] = []

    def second_handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        queried_batches.append(body["dois"])
        return httpx.Response(
            200,
            json={
                "status": "good",
                "feedbacks": [
                    {
                        "id": "10.1038/s41586-026-11365-y",
                        "total_comments": 4,
                        "url": "https://pubpeer.com/publications/8BAFB912BC586B5AFC991EDB96D7CF",
                    }
                ],
            },
        )

    with httpx.Client(transport=httpx.MockTransport(second_handler)) as client:
        split_res = pubpeer.sync_pubpeer_status(
            dois=["10.1038/s41586-026-11365-y", "10.1038/s41586-026-11123-0"],
            only_flagged=True,
            db_path=db_path,
            client=client,
        )

    assert queried_batches == [["10.1038/s41586-026-11365-y"]]
    assert split_res["checked_count"] == 1
    assert split_res["cached_skipped"] == 1
    assert db.get_paper("10.1038/s41586-026-11365-y", db_path=db_path)["pubpeer_comment_count"] == 4


def test_attach_pubpeer_status_to_audit_p1_and_p0_idempotent(tmp_path: Path) -> None:
    db_path = tmp_path / "attach.db"
    db.init_db(db_path)

    doi_p1 = "10.1038/s41586-026-11151-w"
    db.upsert_paper(
        {
            "doi": doi_p1,
            "pubpeer_url": "https://pubpeer.com/publications/B55B29B126C05FD4A568DCCED18361",
            "pubpeer_comment_count": 6,
            "pubpeer_last_checked_at": "2026-12-07T09:00:00Z",
        },
        db_path=db_path,
    )
    audit_dir = tmp_path / "audit_p1"
    audit_dir.mkdir()
    (audit_dir / "audit.json").write_text(json.dumps({"overall_risk": "high"}), encoding="utf-8")
    (audit_dir / "report.md").write_text("# Lint Report\n\nBody.\n", encoding="utf-8")

    st1 = pubpeer.attach_pubpeer_status_to_audit(audit_dir, doi_p1, db_path=db_path)
    st2 = pubpeer.attach_pubpeer_status_to_audit(audit_dir, doi_p1, db_path=db_path)

    assert st1["triage_quadrant"] == "P1"
    assert st1["comment_count"] == 6
    assert st2 == st1
    rep = (audit_dir / "report.md").read_text(encoding="utf-8")
    assert rep.count(pubpeer.PUBPEER_REPORT_MARKER) == 1
    assert "P1 — Existing PubPeer Discussion" in rep
    assert "https://pubpeer.com/publications/B55B29B126C05FD4A568DCCED18361" in rep
    adata = json.loads((audit_dir / "audit.json").read_text(encoding="utf-8"))
    assert adata["pubpeer_status"]["comment_count"] == 6

    doi_p0 = "10.1038/s41586-026-11123-0"
    db.upsert_paper(
        {
            "doi": doi_p0,
            "pubpeer_comment_count": 0,
            "pubpeer_last_checked_at": "2026-12-07T09:00:00Z",
        },
        db_path=db_path,
    )
    audit_dir0 = tmp_path / "audit_p0"
    audit_dir0.mkdir()
    (audit_dir0 / "audit.json").write_text(json.dumps({"overall_risk": "high"}), encoding="utf-8")
    (audit_dir0 / "report.md").write_text("# Lint Report\n", encoding="utf-8")
    st0 = pubpeer.attach_pubpeer_status_to_audit(audit_dir0, doi_p0, db_path=db_path)
    assert st0["triage_quadrant"] == "P0"
    assert "P0 — No Existing PubPeer Discussion" in (audit_dir0 / "report.md").read_text(encoding="utf-8")
