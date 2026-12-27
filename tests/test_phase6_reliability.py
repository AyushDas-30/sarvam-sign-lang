"""Phase 6 reliability, 20-golden-case, language/script, security, and failure tests."""

from __future__ import annotations

import json
import re
import tracemalloc
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from src.app.main import create_app
from src.pipeline.conversation import ConversationPipeline
from src.sarvam.client import SarvamService
from src.sarvam.config import PROJECT_ROOT, Settings
from src.sarvam.mocks import generate_test_wav


def _settings(tmp_path: Path, **overrides) -> Settings:
    manifest = tmp_path / "manifest.json"
    if not manifest.exists():
        manifest.write_text(json.dumps({"manifest_version": "p6", "clips": {}}), encoding="utf-8")
    defaults = {
        "sarvam_api_key": "",
        "mock_sarvam": True,
        "offline_demo_mode": False,
        "persist_audio": False,
        "model_dir": tmp_path / "no_model",
        "manifest_path": manifest,
    }
    defaults.update(overrides)
    return Settings(**defaults)


def test_phase6_all_20_golden_cases_preserve_contract_in_mock_mode(tmp_path: Path) -> None:
    golden_path = PROJECT_ROOT / "data" / "metadata" / "golden_cases.json"
    cases = json.loads(golden_path.read_text(encoding="utf-8"))["cases"]
    assert len(cases) == 20

    pipe = ConversationPipeline(_settings(tmp_path))
    failures: list[dict[str, object]] = []
    results: list[dict[str, object]] = []

    for idx, case in enumerate(cases):
        draft = pipe.create_draft(
            session_id=f"golden-{idx}",
            glosses=case["glosses"],
            target_lang=case["target_lang"],
        )
        sentence = draft["source_sentence"]
        lower = sentence.lower()
        missing = [tok for tok in case["must_preserve"] if tok.lower() not in lower]

        if case["category"] == "contradiction":
            ok = bool(draft["warnings"])
        elif case["category"] == "unknown_token":
            ok = "UNKNOWN" in draft["unsupported_concepts"] and bool(draft["warnings"])
        elif case["category"] == "ambiguous_short":
            ok = bool(draft["warnings"])
        else:
            ok = len(missing) == 0

        entry = {
            "id": case["id"],
            "category": case["category"],
            "target_lang": case["target_lang"],
            "automated_pass": ok,
            "missing_must_preserve": missing,
            "warning_count": len(draft["warnings"]),
            "requires_confirmation": draft["requires_confirmation"],
            "human_reviewed": bool(case.get("human_reviewed", False)),
        }
        results.append(entry)
        if not ok:
            failures.append(entry)

    report_path = PROJECT_ROOT / "models" / "reports" / "phase6_golden_cases_report.json"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(
        json.dumps(
            {
                "report_type": "phase6_golden_cases_mock_contract_check",
                "disclaimer": (
                    "Automated contract checks run in MOCK_SARVAM=true mode only. "
                    "human_reviewed is false for all 20 cases until fluent English/Hindi/Odia reviewers inspect live Sarvam outputs."
                ),
                "total_cases": len(results),
                "automated_passed": sum(1 for r in results if r["automated_pass"]),
                "human_reviewed_count": sum(1 for r in results if r["human_reviewed"]),
                "cases": results,
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    assert not failures, f"Golden cases failed automated contract checks: {failures}"


def test_phase6_language_scripts_long_names_and_pace_bounds(tmp_path: Path) -> None:
    client = TestClient(create_app(settings=_settings(tmp_path)))

    # Odia script check (U+0B00..U+0B7F)
    d_od = client.post(
        "/draft",
        json={"session_id": "lang-od", "glosses": ["I", "NEED", "HELP"], "target_lang": "od-IN"},
    ).json()
    assert re.search(r"[\u0B00-\u0B7F]", d_od["translated_text"])

    # Hindi Devanagari script check (U+0900..U+097F)
    d_hi = client.post(
        "/draft",
        json={"session_id": "lang-hi", "glosses": ["I", "NEED", "HELP"], "target_lang": "hi-IN"},
    ).json()
    assert re.search(r"[\u0900-\u097F]", d_hi["translated_text"])

    # Long name + mixed numbers survive intact
    long_name = "Subhashree-Priyadarshini"
    d_long = client.post(
        "/draft",
        json={
            "session_id": "lang-long",
            "glosses": ["NAME", long_name, "ROOM", "1048"],
            "target_lang": "en-IN",
        },
    ).json()
    assert long_name in d_long["source_sentence"]
    assert "1048" in d_long["source_sentence"]

    # Out-of-bounds pace rejected cleanly (0.4 and 2.5)
    for bad_pace in (0.4, 2.5):
        r = client.post(
            "/speak",
            json={
                "session_id": "lang-od",
                "draft_id": d_od["draft_id"],
                "revision": d_od["revision"],
                "confirmed": True,
                "pace": bad_pace,
            },
        )
        assert r.status_code == 400
        assert r.json()["error"] == "unsupported_pace"


def test_phase6_oversized_audio_bad_json_cors_and_idempotent_delete(tmp_path: Path) -> None:
    cfg = _settings(tmp_path, max_audio_bytes=10_000, max_audio_seconds=2.0)
    client = TestClient(create_app(settings=cfg))

    # Oversized WAV bytes rejected cleanly
    big_wav = generate_test_wav(duration_seconds=0.8)  # ~25 KB at 16 kHz mono 16-bit
    r_big = client.post(
        "/caption",
        files={"audio": ("big.wav", big_wav, "audio/wav")},
        data={"session_id": "p6-big"},
    )
    assert r_big.status_code == 400
    assert r_big.json()["error"] == "audio_too_large"

    # Too-long duration rejected when byte cap allows it
    cfg_dur = _settings(tmp_path, max_audio_bytes=5_000_000, max_audio_seconds=0.5)
    client_dur = TestClient(create_app(settings=cfg_dur))
    long_wav = generate_test_wav(duration_seconds=1.2)
    r_dur = client_dur.post(
        "/caption",
        files={"audio": ("long.wav", long_wav, "audio/wav")},
        data={"session_id": "p6-long"},
    )
    assert r_dur.status_code == 400
    assert r_dur.json()["error"] == "audio_too_long"

    # Malformed request JSON returns 422 cleanly without 500
    r_422 = client.post("/draft", json={"session_id": "x"})
    assert r_422.status_code == 422

    # Disallowed CORS origin is NOT echoed in Access-Control-Allow-Origin
    r_cors = client.options(
        "/capabilities",
        headers={
            "Origin": "https://untrusted.example",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert r_cors.headers.get("access-control-allow-origin") != "https://untrusted.example"

    # Allowed local origin IS permitted
    r_ok_cors = client.options(
        "/capabilities",
        headers={
            "Origin": "http://127.0.0.1:5173",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert r_ok_cors.headers.get("access-control-allow-origin") == "http://127.0.0.1:5173"

    # DELETE /session is idempotent & safe on unknown session
    d1 = client.delete("/session", params={"session_id": "never-existed"}).json()
    assert d1["found"] is False
    assert d1["devices_released"] is True


def test_phase6_ws_vision_survives_malformed_messages_and_never_leaks_key(tmp_path: Path) -> None:
    fake_secret = "LIVE_SECRET_DO_NOT_LEAK_998877"
    cfg = _settings(tmp_path, sarvam_api_key=fake_secret, mock_sarvam=True)
    sarvam = SarvamService(cfg)
    app = create_app(settings=cfg, sarvam=sarvam)
    client = TestClient(app)

    # Capabilities & health never leak the key string
    assert fake_secret not in json.dumps(client.get("/capabilities").json())
    assert fake_secret not in json.dumps(client.get("/health").json())

    # Unknown WS action and non-dict payload do NOT crash WS /vision
    with client.websocket_connect("/vision", headers={"origin": "http://127.0.0.1:5173"}) as ws:
        _ = ws.receive_json()
        ws.send_json({"action": "unknown_noop"})
        resp1 = ws.receive_json()
        assert resp1["fallback"] == "manual_selection"
        ws.send_json(["not", "a", "dict"])
        resp2 = ws.receive_json()
        assert resp2["fallback"] == "manual_selection"
        ws.send_json({"action": "stop"})
        stopped = ws.receive_json()
        assert stopped["devices_released"] is True


def test_phase6_memory_bounded_across_repeated_sessions(tmp_path: Path) -> None:
    pipe = ConversationPipeline(_settings(tmp_path))
    tracemalloc.start()
    snap_start = tracemalloc.take_snapshot()

    for i in range(40):
        sid = f"mem-{i}"
        d = pipe.create_draft(session_id=sid, glosses=["I", "NEED", "HELP"], target_lang="od-IN")
        pipe.speak_confirmed_draft(
            session_id=sid,
            draft_id=d["draft_id"],
            revision=d["revision"],
            confirmed=True,
        )
        pipe.close_session(sid)

    snap_end = tracemalloc.take_snapshot()
    tracemalloc.stop()
    diff_bytes = sum(stat.size_diff for stat in snap_end.compare_to(snap_start, "lineno"))
    # Closed sessions must not retain megabytes of drafts/audio in memory.
    assert diff_bytes < 5 * 1024 * 1024, f"Unexpected memory growth across 40 closed sessions: {diff_bytes} bytes"
