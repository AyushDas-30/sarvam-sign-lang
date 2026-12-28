"""Phase 1 acceptance tests mapped to release.md (T01, T02-API, T06-T13, T15-API)."""

from __future__ import annotations

import base64
import json
import socket
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from src.app.main import create_app
from src.pipeline.conversation import ConversationPipeline
from src.sarvam.client import SarvamService
from src.sarvam.config import Settings
from src.sarvam.errors import NetworkBlockedError
from src.sarvam.mocks import MockFaultConfig, generate_test_wav
from src.sarvam.validators import validate_draft_output


def _make_settings(tmp_path: Path, **overrides) -> Settings:
    manifest = tmp_path / "manifest.json"
    if not manifest.exists():
        manifest.write_text(json.dumps({"manifest_version": "test-v1", "clips": {}}), encoding="utf-8")
    defaults = {
        "sarvam_api_key": "",
        "mock_sarvam": True,
        "offline_demo_mode": False,
        "persist_audio": False,
        "model_dir": tmp_path / "no_model_here",
        "manifest_path": manifest,
    }
    defaults.update(overrides)
    return Settings(**defaults)


# ---------------------------------------------------------------------------
# T01: No API key in mock mode runs without any outbound network requests
# ---------------------------------------------------------------------------
def test_t01_mock_mode_zero_outbound_network(tmp_path: Path, monkeypatch) -> None:
    real_connect = socket.socket.connect
    real_getaddrinfo = socket.getaddrinfo

    def _block_outbound(sock, address):
        # Allow Windows asyncio ProactorEventLoop's internal loopback self-pipe only.
        if isinstance(address, tuple) and address and address[0] in ("127.0.0.1", "::1"):
            return real_connect(sock, address)
        raise AssertionError(f"Outbound network call attempted in mock mode: {address!r}")

    def _block_dns(host, *args, **kwargs):
        if host in ("127.0.0.1", "::1", "localhost", None):
            return real_getaddrinfo(host, *args, **kwargs)
        raise AssertionError(f"Outbound DNS lookup attempted in mock mode: {host!r}")

    monkeypatch.setattr(socket.socket, "connect", _block_outbound)
    monkeypatch.setattr(socket, "getaddrinfo", _block_dns)
    settings = _make_settings(tmp_path)
    app = create_app(settings=settings)
    client = TestClient(app)

    caps = client.get("/capabilities").json()
    assert caps["active_mode"] == "mock"
    assert caps["has_api_key"] is False

    draft = client.post(
        "/draft",
        json={"session_id": "t01", "glosses": ["I", "NEED", "HELP"], "target_lang": "od-IN"},
    )
    assert draft.status_code == 200
    d = draft.json()
    assert d["requires_confirmation"] is True
    assert d["translated_text"]

    speak = client.post(
        "/speak",
        json={
            "session_id": "t01",
            "draft_id": d["draft_id"],
            "revision": d["revision"],
            "confirmed": True,
        },
    )
    assert speak.status_code == 200
    wav_bytes = base64.b64decode(speak.json()["audio_base64"])
    assert wav_bytes[:4] == b"RIFF"

    cap = client.post(
        "/caption",
        files={"audio": ("reply.wav", generate_test_wav(), "audio/wav")},
        data={"session_id": "t01", "source_hint": "od-IN", "mode": "transcribe"},
    )
    assert cap.status_code == 200
    assert cap.json()["transcript"]

    concepts = client.post("/concepts", json={"caption": cap.json()["transcript"]})
    assert concepts.status_code == 200

    # Guard itself also blocks accidental live calls while mock_sarvam=True
    svc = SarvamService(settings)
    with pytest.raises(NetworkBlockedError):
        svc._ensure_live_allowed()


# ---------------------------------------------------------------------------
# T02 (API-level): Missing model reports manual fallback clearly
# ---------------------------------------------------------------------------
def test_t02_missing_model_allows_manual_and_ws_reports_reason(tmp_path: Path) -> None:
    app = create_app(settings=_make_settings(tmp_path))
    client = TestClient(app)

    caps = client.get("/capabilities").json()
    assert caps["camera_recognition_available"] is False
    assert caps["recognizable_labels"] == []  # Never count manual-only as recognized!
    assert "Manual" in caps["camera_status_reason"]
    assert "HELP" in caps["manual_labels"]

    # Manual drafting works even with no model.
    resp = client.post(
        "/draft",
        json={"session_id": "t02", "glosses": ["YES"], "target_lang": "en-IN"},
    )
    assert resp.status_code == 200

    # WebSocket /vision reports unavailable reason and manual fallback.
    with client.websocket_connect("/vision", headers={"origin": "http://localhost:5173"}) as ws:
        msg = ws.receive_json()
        assert msg["event"] == "status"
        assert msg["camera_recognition_available"] is False
        assert msg["fallback"] == "manual_selection"
        ws.send_json({"action": "stop"})
        stopped = ws.receive_json()
        assert stopped["event"] == "stopped"
        assert stopped["devices_released"] is True

    # Disallowed origin is rejected.
    with pytest.raises(Exception):
        with client.websocket_connect("/vision", headers={"origin": "https://evil.example"}):
            pass


# ---------------------------------------------------------------------------
# T06: Slow draft cannot overwrite newer edit or authorize speech
# ---------------------------------------------------------------------------
def test_t06_late_draft_rejected_after_edit(tmp_path: Path) -> None:
    faults = MockFaultConfig(draft_delay_seconds=0.25)
    settings = _make_settings(tmp_path)
    sarvam = SarvamService(settings, faults=faults)
    pipe = ConversationPipeline(settings, sarvam=sarvam)

    errors: list[Exception] = []

    def _slow_draft():
        try:
            pipe.create_draft(session_id="t06", glosses=["I", "NEED", "HELP"], target_lang="od-IN")
        except Exception as exc:
            errors.append(exc)

    thread = threading.Thread(target=_slow_draft)
    thread.start()
    time.sleep(0.05)  # Ensure slow draft call has started and released lock.

    # User edits token mid-flight -> bumps revision & invalidates prior draft.
    edited = pipe.edit_session_tokens(session_id="t06", glosses=["I", "NO", "NEED", "HELP"])
    thread.join(timeout=3.0)

    assert len(errors) == 1
    assert errors[0].code == "stale_revision"  # type: ignore[attr-defined]
    state = pipe.sessions.get("t06")
    assert state is not None
    assert state.latest_draft_id is None
    assert state.buffer.gloss_list() == ["I", "NO", "NEED", "HELP"]
    assert state.buffer.revision == edited["revision"]

    # Language switch also invalidates an existing draft and blocks speaking it.
    fresh = pipe.create_draft(session_id="t06", glosses=["I", "NO", "NEED", "HELP"], target_lang="od-IN")
    pipe.edit_session_tokens(session_id="t06", target_lang="hi-IN")
    with pytest.raises(Exception) as exc_info:
        pipe.speak_confirmed_draft(
            session_id="t06",
            draft_id=fresh["draft_id"],
            revision=fresh["revision"],
            confirmed=True,
        )
    assert exc_info.value.code == "stale_revision"  # type: ignore[attr-defined]


# ---------------------------------------------------------------------------
# T07: Polarity, names, numbers, contradiction, confirmation gate
# ---------------------------------------------------------------------------
def test_t07_preserves_meaning_flags_issues_requires_confirmation(tmp_path: Path) -> None:
    app = create_app(settings=_make_settings(tmp_path))
    client = TestClient(app)

    aff = client.post(
        "/draft",
        json={"session_id": "t07a", "glosses": ["I", "NEED", "HELP"], "target_lang": "en-IN"},
    ).json()
    neg = client.post(
        "/draft",
        json={"session_id": "t07b", "glosses": ["I", "NO", "NEED", "HELP"], "target_lang": "en-IN"},
    ).json()
    assert "not" not in aff["source_sentence"].lower()
    assert "not" in neg["source_sentence"].lower()

    # Contradiction YES + NO flagged.
    contra = client.post(
        "/draft",
        json={"session_id": "t07c", "glosses": ["YES", "NO"], "target_lang": "en-IN"},
    ).json()
    assert any("YES" in w or "Conflict" in w or "Contradict" in w for w in contra["warnings"])

    # Room number and proper name preserved.
    rn = client.post(
        "/draft",
        json={"session_id": "t07d", "glosses": ["NAME", "Aarav", "ROOM", "204"], "target_lang": "en-IN"},
    ).json()
    assert "Aarav" in rn["source_sentence"]
    assert "204" in rn["source_sentence"]

    # Validator catches missing number, missing name, and flipped polarity.
    bad_raw = json.dumps(
        {
            "sentence": "I need room help.",
            "glosses": ["I", "NO", "NEED", "Aarav", "ROOM", "204"],
            "unsupported_concepts": [],
            "requires_confirmation": True,
        }
    )
    _, warnings = validate_draft_output(bad_raw, ["I", "NO", "NEED", "Aarav", "ROOM", "204"])
    assert any("204" in w for w in warnings)
    assert any("Aarav" in w for w in warnings)
    assert any("negation" in w.lower() for w in warnings)

    # Echoed gloss mismatch rejected outright.
    mismatch_raw = json.dumps(
        {
            "sentence": "I need help.",
            "glosses": ["I", "WANT", "HELP"],
            "unsupported_concepts": [],
            "requires_confirmation": True,
        }
    )
    with pytest.raises(Exception) as exc_info:
        validate_draft_output(mismatch_raw, ["I", "NEED", "HELP"])
    assert exc_info.value.code == "gloss_mismatch"  # type: ignore[attr-defined]

    # Speak MUST fail without explicit confirmation.
    blocked = client.post(
        "/speak",
        json={
            "session_id": "t07a",
            "draft_id": aff["draft_id"],
            "revision": aff["revision"],
            "confirmed": False,
        },
    )
    assert blocked.status_code == 400
    assert blocked.json()["error"] == "confirmation_required"


# ---------------------------------------------------------------------------
# T08: Hindi, Odia, English switching + unsupported voice keeps text readable
# ---------------------------------------------------------------------------
def test_t08_languages_and_unsupported_voice(tmp_path: Path) -> None:
    app = create_app(settings=_make_settings(tmp_path))
    client = TestClient(app)

    for lang, expected_voice in (
        ("en-IN", "shubh_en_narration"),
        ("hi-IN", "shubh_hi_customer"),
        ("od-IN", "subhashree_or_customer"),
    ):
        d = client.post(
            "/draft",
            json={"session_id": f"t08-{lang}", "glosses": ["I", "NEED", "HELP"], "target_lang": lang},
        ).json()
        assert d["target_lang"] == lang
        assert d["translated_text"]
        s = client.post(
            "/speak",
            json={
                "session_id": f"t08-{lang}",
                "draft_id": d["draft_id"],
                "revision": d["revision"],
                "confirmed": True,
                "voice": expected_voice,
            },
        )
        assert s.status_code == 200

    # en-IN bypasses translation explicitly.
    svc = SarvamService(_make_settings(tmp_path))
    tr = svc.translate("I need help.", "en-IN", source_lang="en-IN")
    assert tr.bypassed is True
    assert tr.model == "bypass"

    # Unsupported voice rejected cleanly; draft text remains readable.
    d_od = client.post(
        "/draft",
        json={"session_id": "t08-bad", "glosses": ["I", "NEED", "HELP"], "target_lang": "od-IN"},
    ).json()
    bad_voice = client.post(
        "/speak",
        json={
            "session_id": "t08-bad",
            "draft_id": d_od["draft_id"],
            "revision": d_od["revision"],
            "confirmed": True,
            "voice": "nonexistent_voice_xyz",
        },
    )
    assert bad_voice.status_code == 400
    assert bad_voice.json()["error"] == "unsupported_voice"
    assert d_od["translated_text"] == "ମୋତେ ସାହାଯ୍ୟ ଦରକାର।"

    # Unsupported language rejected cleanly.
    bad_lang = client.post(
        "/draft",
        json={"session_id": "t08-lang", "glosses": ["I", "NEED", "HELP"], "target_lang": "xx-XX"},
    )
    assert bad_lang.status_code == 400


# ---------------------------------------------------------------------------
# T09: Full caption preserved, missing concepts visible, no invented signs
# ---------------------------------------------------------------------------
def test_t09_rescheduled_appointment_no_invented_signs(tmp_path: Path) -> None:
    manifest = tmp_path / "manifest.json"
    manifest.write_text(
        json.dumps(
            {
                "manifest_version": "v1",
                "clips": {
                    "clip_help": {
                        "gloss": "HELP",
                        "asset_path": "clips/help.mp4",
                        "rights_cleared": True,
                    }
                },
            }
        ),
        encoding="utf-8",
    )
    app = create_app(settings=_make_settings(tmp_path, manifest_path=manifest))
    client = TestClient(app)

    caption = "Your appointment has been rescheduled to Thursday afternoon."
    resp = client.post("/concepts", json={"caption": caption})
    assert resp.status_code == 200
    body = resp.json()
    assert body["caption"] == caption
    assert body["clips"] == []
    assert body["show_caption_only"] is True
    assert "appointment" in body["unsupported_spans"]
    assert "rescheduled" in body["unsupported_spans"]
    assert "thursday" in body["unsupported_spans"]

    # Even if live LLM hallucinates an unverified clip ID, server-side filter drops it.
    class _HallucinatingLLM:
        class chat:
            @staticmethod
            def completions(**_kwargs):
                return SimpleNamespace(
                    choices=[
                        SimpleNamespace(
                            message=SimpleNamespace(
                                content=json.dumps(
                                    {
                                        "clip_ids": ["clip_help", "hallucinated_clip_999"],
                                        "unsupported_spans": ["appointment"],
                                        "negation_or_qualifier_risk": True,
                                        "reason": "Qualifier present.",
                                    }
                                )
                            )
                        )
                    ]
                )

    live_svc = SarvamService(
        _make_settings(tmp_path, mock_sarvam=False, sarvam_api_key="test-key", manifest_path=manifest),
        sdk_client=_HallucinatingLLM(),
    )
    result = live_svc.map_concepts_to_clips(caption)
    assert [c.clip_id for c in result.clips] == ["clip_help"]
    assert any("hallucinated_clip_999" in s for s in result.unsupported_spans)
    assert result.show_caption_only is True


# ---------------------------------------------------------------------------
# T10: Silence and malformed audio rejected with clear recovery action
# ---------------------------------------------------------------------------
def test_t10_silence_and_malformed_audio_rejected(tmp_path: Path) -> None:
    app = create_app(settings=_make_settings(tmp_path))
    client = TestClient(app)

    # Silent WAV (amplitude 0)
    silent = generate_test_wav(duration_seconds=0.5, amplitude=0.0)
    r_silent = client.post(
        "/caption",
        files={"audio": ("silent.wav", silent, "audio/wav")},
        data={"session_id": "t10"},
    )
    assert r_silent.status_code == 400
    assert r_silent.json()["error"] == "silent_audio"
    assert "transcript" not in r_silent.json()
    assert r_silent.json()["recovery_action"]

    # Renamed WebM bytes masquerading as WAV
    fake_webm = b"\x1a\x45\xdf\xa3" + b"\x00" * 100
    r_fake = client.post(
        "/caption",
        files={"audio": ("fake.wav", fake_webm, "audio/wav")},
        data={"session_id": "t10"},
    )
    assert r_fake.status_code == 400
    assert r_fake.json()["error"] == "malformed_wav"

    # Unsupported MIME type
    r_mime = client.post(
        "/caption",
        files={"audio": ("clip.webm", b"notwav", "audio/webm")},
        data={"session_id": "t10"},
    )
    assert r_mime.status_code == 400
    assert r_mime.json()["error"] == "unsupported_mime"

    # Empty audio
    r_empty = client.post(
        "/caption",
        files={"audio": ("empty.wav", b"", "audio/wav")},
        data={"session_id": "t10"},
    )
    assert r_empty.status_code == 400
    assert r_empty.json()["error"] == "empty_audio"


# ---------------------------------------------------------------------------
# T11: Auth, credits, rate limit, malformed JSON, timeout, TTS failure
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("fault", "expected_status", "expected_code"),
    [
        ("auth", 401, "auth_error"),
        ("credits", 402, "credits_depleted"),
        ("rate_limit", 429, "rate_limited"),
        ("malformed_json", 502, "malformed_response"),
        ("timeout", 504, "timeout"),
    ],
)
def test_t11_fault_handling_no_retry_loop(
    tmp_path: Path, fault: str, expected_status: int, expected_code: str
) -> None:
    faults = MockFaultConfig(draft_error=fault)
    settings = _make_settings(tmp_path)
    app = create_app(settings=settings, sarvam=SarvamService(settings, faults=faults))
    client = TestClient(app)

    resp = client.post(
        "/draft",
        json={"session_id": "t11", "glosses": ["I", "NEED", "HELP"], "target_lang": "od-IN"},
    )
    assert resp.status_code == expected_status
    assert resp.json()["error"] == expected_code
    assert resp.json()["recovery_action"]
    assert faults.call_counts["draft"] == 1


def test_t11_tts_and_concept_failure_preserve_text_and_caption(tmp_path: Path) -> None:
    faults = MockFaultConfig(tts_error="tts_failed", concept_error="timeout")
    settings = _make_settings(tmp_path)
    app = create_app(settings=settings, sarvam=SarvamService(settings, faults=faults))
    client = TestClient(app)

    draft = client.post(
        "/draft",
        json={"session_id": "t11-tts", "glosses": ["I", "NEED", "HELP"], "target_lang": "od-IN"},
    ).json()
    speak = client.post(
        "/speak",
        json={
            "session_id": "t11-tts",
            "draft_id": draft["draft_id"],
            "revision": draft["revision"],
            "confirmed": True,
        },
    )
    assert speak.status_code == 502
    assert speak.json()["error"] == "tts_failed"
    assert "audio_base64" not in speak.json()

    # Concept mapping failure preserves full caption!
    caption = "Please bring form 2 to room 204."
    concepts = client.post("/concepts", json={"caption": caption}).json()
    assert concepts["caption"] == caption
    assert concepts["show_caption_only"] is True
    assert "timeout" in concepts["reason"]


# ---------------------------------------------------------------------------
# T12: Two sessions, voice change, text edit -> zero cross-session reuse
# ---------------------------------------------------------------------------
def test_t12_session_isolation_and_audio_cache_keys(tmp_path: Path) -> None:
    faults = MockFaultConfig()
    settings = _make_settings(tmp_path)
    app = create_app(settings=settings, sarvam=SarvamService(settings, faults=faults))
    client = TestClient(app)

    d1 = client.post(
        "/draft",
        json={"session_id": "s1", "glosses": ["I", "NEED", "HELP"], "target_lang": "od-IN"},
    ).json()
    d2 = client.post(
        "/draft",
        json={"session_id": "s2", "glosses": ["I", "NEED", "HELP"], "target_lang": "od-IN"},
    ).json()

    # Cross-session playback blocked.
    cross = client.post(
        "/speak",
        json={
            "session_id": "s2",
            "draft_id": d1["draft_id"],
            "revision": d1["revision"],
            "confirmed": True,
        },
    )
    assert cross.status_code == 404

    # First speak in s1 misses cache; identical repeat hits cache.
    sp1 = client.post(
        "/speak",
        json={"session_id": "s1", "draft_id": d1["draft_id"], "revision": d1["revision"], "confirmed": True, "voice": "subhashree_or_customer"},
    ).json()
    assert sp1["cache_hit"] is False
    sp1_repeat = client.post(
        "/speak",
        json={"session_id": "s1", "draft_id": d1["draft_id"], "revision": d1["revision"], "confirmed": True, "voice": "subhashree_or_customer"},
    ).json()
    assert sp1_repeat["cache_hit"] is True

    # Voice change misses cache.
    sp1_alt = client.post(
        "/speak",
        json={"session_id": "s1", "draft_id": d1["draft_id"], "revision": d1["revision"], "confirmed": True, "voice": "debasish_or_narration"},
    ).json()
    assert sp1_alt["cache_hit"] is False

    # Edited text must be reviewed, and a new approved text misses the cache.
    edited_text = "\u0b2e\u0b4b\u0b24\u0b47 \u0b1c\u0b30\u0b41\u0b30\u0b40 \u0b38\u0b3e\u0b39\u0b3e\u0b2f\u0b4d\u0b5f \u0b26\u0b30\u0b15\u0b3e\u0b30\u0964"
    base = {"session_id": "s1", "draft_id": d1["draft_id"], "revision": d1["revision"]}
    blocked = client.post("/speak", json={**base, "confirmed": True, "override_text": edited_text})
    assert blocked.status_code == 400
    assert blocked.json()["error"] == "meaning_review_required"
    reviewed = client.post("/draft/review", json={**base, "meaning_confirmed": True,
        "source_sentence": d1["source_sentence"], "translated_text": edited_text})
    assert reviewed.status_code == 200
    new = reviewed.json()
    sp1_edit = client.post("/speak", json={"session_id": "s1", "draft_id": new["draft_id"],
        "revision": new["revision"], "confirmed": True, "voice": "subhashree_or_customer"}).json()
    assert sp1_edit["cache_hit"] is False

    # Session s2 must NOT reuse s1's audio cache!
    sp2 = client.post(
        "/speak",
        json={"session_id": "s2", "draft_id": d2["draft_id"], "revision": d2["revision"], "confirmed": True, "voice": "subhashree_or_customer"},
    ).json()
    assert sp2["cache_hit"] is False


# ---------------------------------------------------------------------------
# T13: Offline demo mode is explicitly labeled and never claims live execution
# ---------------------------------------------------------------------------
def test_t13_offline_demo_mode_labels_and_blocks_live(tmp_path: Path) -> None:
    app = create_app(settings=_make_settings(tmp_path, offline_demo_mode=True))
    client = TestClient(app)

    caps = client.get("/capabilities").json()
    assert caps["active_mode"] == "offline_demo"

    ex = client.get("/offline-examples").json()
    assert ex["mode"] == "offline_demo"
    assert ex["live_recognition"] is False
    assert ex["live_synthesis"] is False
    assert len(ex["examples"]) >= 1
    assert all(item["mode"] == "offline_demo" and item["disclaimer"] for item in ex["examples"])

    draft_resp = client.post(
        "/draft",
        json={"session_id": "t13", "glosses": ["I", "NEED", "HELP"], "target_lang": "od-IN"},
    )
    assert draft_resp.status_code == 503
    assert draft_resp.json()["error"] == "offline_demo_mode"


# ---------------------------------------------------------------------------
# T15 (API-level): Session close cleans temp files and leaks no content in logs
# ---------------------------------------------------------------------------
def test_t15_session_teardown_and_safe_telemetry(tmp_path: Path) -> None:
    settings = _make_settings(tmp_path)
    sarvam = SarvamService(settings)
    app = create_app(settings=settings, sarvam=sarvam)
    client = TestClient(app)

    secret_name = "PrivateStudentName99"
    draft = client.post(
        "/draft",
        json={"session_id": "t15", "glosses": ["NAME", secret_name], "target_lang": "en-IN"},
    ).json()

    # Simulate a temp dir attached to the session.
    state = app.state.pipeline.sessions.get("t15")
    tdir = state.ensure_temp_dir()
    (tdir / "temp_clip.wav").write_bytes(b"temp")
    assert tdir.exists()

    closed = client.delete("/session", params={"session_id": "t15"}).json()
    assert closed["found"] is True
    assert closed["temp_dir_removed"] is True
    assert closed["devices_released"] is True
    assert not tdir.exists()

    # After close, old draft cannot speak.
    after = client.post(
        "/speak",
        json={
            "session_id": "t15",
            "draft_id": draft["draft_id"],
            "revision": draft["revision"],
            "confirmed": True,
        },
    )
    assert after.status_code == 404

    # Usage telemetry must never contain message content or credentials.
    serialized_logs = json.dumps([e.model_dump() for e in sarvam.usage_log])
    assert secret_name not in serialized_logs


# ---------------------------------------------------------------------------
# Live SDK adapter signature & retry policy verification (stubbed SDK client)
# ---------------------------------------------------------------------------
def test_live_sdk_adapter_signatures_and_bounded_retries(tmp_path: Path) -> None:
    calls: list[tuple[str, dict]] = []

    class _FakeErr(Exception):
        def __init__(self, msg: str, status_code: int):
            super().__init__(msg)
            self.status_code = status_code

    class _StubSDK:
        class chat:
            @staticmethod
            def completions(**kwargs):
                calls.append(("chat", kwargs))
                return SimpleNamespace(
                    choices=[
                        SimpleNamespace(
                            message=SimpleNamespace(
                                content=json.dumps(
                                    {
                                        "sentence": "I need help.",
                                        "glosses": ["I", "NEED", "HELP"],
                                        "unsupported_concepts": [],
                                        "requires_confirmation": True,
                                    }
                                )
                            )
                        )
                    ]
                )

        class text:
            @staticmethod
            def translate(**kwargs):
                calls.append(("translate", kwargs))
                return SimpleNamespace(translated_text="ମୋତେ ସାହାଯ୍ୟ ଦରକାର।")

        class text_to_speech:
            @staticmethod
            def convert(**kwargs):
                calls.append(("tts", kwargs))
                wav_b64 = base64.b64encode(generate_test_wav(0.2)).decode("ascii")
                return SimpleNamespace(audios=[wav_b64])

        class speech_to_text:
            @staticmethod
            def transcribe(**kwargs):
                calls.append(("stt", kwargs))
                return SimpleNamespace(transcript="hello", language_code="en-IN")

    svc = SarvamService(
        _make_settings(tmp_path, mock_sarvam=False, sarvam_api_key="fake-unit-key"),
        sdk_client=_StubSDK(),
    )
    svc.draft_sentence(["I", "NEED", "HELP"])
    svc.translate("I need help.", "od-IN")
    svc.synthesize_speech("ମୋତେ ସାହାଯ୍ୟ ଦରକାର।", language_code="od-IN", voice="subhashree_or_customer", pace=1.0)
    svc.transcribe_audio(generate_test_wav(0.3), content_type="audio/wav", source_hint="en-IN")

    assert calls[0][1]["model"] == "sarvam-105b-conversations"
    assert calls[0][1]["response_format"] == {"type": "json_object"}
    assert calls[1][1]["model"] == "mayura:v1"
    assert calls[2][1]["language_code"] == "od-IN"
    assert calls[2][1]["output_audio_codec"] == "wav"
    assert calls[2][1]["model"] == "bulbul:v4-flash"
    assert calls[2][1]["speaker"] == "subhashree_or_customer"
    assert calls[3][1]["model"] == "saaras:v4"
    assert calls[3][1]["mode"] == "transcribe"

    # Retry policy: transient 429 retries at most once; auth 401 never retries.
    attempts = {"429": 0, "401": 0}

    def _always_429():
        attempts["429"] += 1
        raise _FakeErr("too many requests", 429)

    def _always_401():
        attempts["401"] += 1
        raise _FakeErr("unauthorized", 401)

    with pytest.raises(Exception):
        svc._run_with_bounded_retry("draft", _always_429, allow_retry=True)
    assert attempts["429"] == 2  # 1 initial + 1 retry max

    with pytest.raises(Exception):
        svc._run_with_bounded_retry("draft", _always_401, allow_retry=True)
    assert attempts["401"] == 1  # Zero retries on auth error!


@pytest.mark.parametrize("override_text", [None, "I need help."])
def test_unknown_token_blocks_confirmed_speech(tmp_path, monkeypatch, override_text):
    pipe = ConversationPipeline(_make_settings(tmp_path))
    draft = pipe.create_draft(session_id="unknown", glosses=["I", "UNKNOWN", "HELP"], target_lang="en-IN")
    def unexpected_tts(*args, **kwargs):
        pytest.fail("Unknown sign must not reach the TTS provider")
    monkeypatch.setattr(pipe.sarvam, "synthesize_speech", unexpected_tts)
    from src.sarvam.errors import UnsupportedOptionError
    with pytest.raises(UnsupportedOptionError) as err:
        pipe.speak_confirmed_draft(session_id="unknown", draft_id=draft["draft_id"],
            revision=draft["revision"], confirmed=True, override_text=override_text)
    assert err.value.code == "unknown_token"


@pytest.mark.parametrize("finish_reason,choice_missing,expected_code", [
    ("length", False, "draft_truncated"),
    ("stop", True, "malformed_response"),
])
def test_live_draft_rejects_incomplete_provider_response(tmp_path, finish_reason, choice_missing, expected_code):
    calls = []
    def completions(**kwargs):
        calls.append(kwargs)
        return SimpleNamespace(choices=[] if choice_missing else [
            SimpleNamespace(finish_reason=finish_reason, message=SimpleNamespace(content='{"sentence":"unfinished'))
        ])
    sdk = SimpleNamespace(chat=SimpleNamespace(completions=completions))
    svc = SarvamService(_make_settings(tmp_path, mock_sarvam=False, sarvam_api_key="fake-unit-key"), sdk_client=sdk)
    from src.sarvam.errors import MalformedResponseError
    with pytest.raises(MalformedResponseError) as err:
        svc.draft_sentence(["WHERE", "LIBRARY"])
    assert err.value.code == expected_code
    assert len(calls) == 1
    assert calls[0]["max_tokens"] == 384
    assert svc.usage_log[-1].status == expected_code


def test_unknown_marker_is_unsupported_even_when_provider_omits_it():
    raw = json.dumps({"sentence": "Unknown.", "glosses": ["UNKNOWN"], "unsupported_concepts": [],
                      "requires_confirmation": True, "ambiguity_warnings": []})
    parsed, warnings = validate_draft_output(raw, ["UNKNOWN"])
    assert "UNKNOWN" in parsed.unsupported_concepts
    assert any("Unknown sign token" in warning for warning in warnings)
