"""Regressions for the post-pilot reliability changes."""
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from src.app.main import create_app
from src.ml.splits import split_by_signer, verify_split_disjointness
from src.pipeline.conversation import ConversationPipeline
from src.pipeline.session import SessionManager
from src.sarvam.client import SarvamService
from src.sarvam.config import Settings
from src.sarvam.errors import RateLimitError, StaleRevisionError
from src.vision.metadata import RecordingMetadata
from src.sarvam.mocks import generate_test_wav


def _draft(p, sid="s"):
    return p.create_draft(session_id=sid, glosses=["I", "NEED", "HELP"], target_lang="en-IN")


@pytest.mark.parametrize("change", ["close", "edit", "same_tokens_new_draft"])
def test_speech_result_rechecked_after_synthesis(change):
    p = ConversationPipeline(Settings(mock_sarvam=True))
    d = _draft(p)
    original = p.sarvam.synthesize_speech
    def slow(*a, **kw):
        if change == "close":
            p.close_session("s")
        elif change == "edit":
            p.edit_session_tokens(session_id="s", glosses=["NO"])
        else:
            _draft(p)
        return original(*a, **kw)
    with patch.object(p.sarvam, "synthesize_speech", side_effect=slow):
        with pytest.raises(StaleRevisionError):
            p.speak_confirmed_draft(session_id="s", draft_id=d["draft_id"],
                                    revision=d["revision"], confirmed=True)


def test_closed_session_does_not_return_late_caption():
    p = ConversationPipeline(Settings(mock_sarvam=True))
    original = p.sarvam.transcribe_audio
    def slow(*a, **kw):
        p.close_session("s")
        return original(*a, **kw)
    with patch.object(p.sarvam, "transcribe_audio", side_effect=slow):
        with pytest.raises(StaleRevisionError):
            p.caption_audio(session_id="s", audio_bytes=generate_test_wav(0.3))


def test_session_registry_evicts_and_clears():
    evicted = []
    mgr = SessionManager(max_sessions=1, on_evict=evicted.append)
    old = mgr.get_or_create("old")
    old.last_caption = "previous reply"
    mgr.get_or_create("new")
    assert mgr.get("old") is None
    assert old.closed and old.last_caption is None
    assert evicted == ["old"]


def test_long_retry_after_does_not_trigger_immediate_retry():
    svc = SarvamService(Settings(mock_sarvam=True, timeout_seconds=2))
    with patch("src.sarvam.client.time.sleep") as sleep:
        with patch.object(svc, "_request_options", wraps=svc._request_options):
            attempts = []
            def fail():
                attempts.append(1)
                raise RateLimitError("rate limited", retry_after_seconds=10)
            with pytest.raises(RateLimitError):
                svc._run_with_bounded_retry("draft", fail)
            assert len(attempts) == 1
            sleep.assert_not_called()


def test_retry_respects_provider_delay_and_disables_sdk_retries():
    svc = SarvamService(Settings(mock_sarvam=True, timeout_seconds=15))
    requests = []
    def call():
        requests.append(svc._request_options())
        if len(requests) == 1:
            raise RateLimitError("rate limited", retry_after_seconds=2)
        return "done"
    with patch("src.sarvam.client.time.sleep") as sleep:
        assert svc._run_with_bounded_retry("draft", call) == "done"
        assert sleep.call_args.args[0] >= 2
        assert all(r["max_retries"] == 0 for r in requests)


def test_caption_rejects_oversized_upload():
    app = create_app(Settings(mock_sarvam=True, max_audio_bytes=32))
    with TestClient(app) as c:
        response = c.post("/caption", files={"audio": ("reply.wav", b"x" * 100, "audio/wav")})
    assert response.status_code == 400
    assert response.json()["error"] == "audio_too_large"


def test_two_session_split_keeps_final_session_and_validation_disjoint():
    records = [RecordingMetadata(clip_id=f"{sess}-{label}-{i}", recording_id=f"{sess}-{label}-{i}",
               signer_id="S01", session_id=sess, label=label)
               for sess in ("sess01", "sess02") for label in ("I", "HELP", "BACKGROUND")
               for i in range(5)]
    split = split_by_signer(records)
    assert {r.session_id for r in split.test} == {"sess02"}
    assert {r.session_id for r in split.val} == {"sess01"}
    assert {r.label for r in split.val} == {"I", "HELP", "BACKGROUND"}
    assert {r.label for r in split.train} == {"I", "HELP", "BACKGROUND"}
    assert verify_split_disjointness(split)["zero_recording_leakage"]


def test_idle_expiry_releases_session():
    evicted = []
    mgr = SessionManager(idle_seconds=1, on_evict=evicted.append)
    old = mgr.get_or_create("old")
    old.last_activity -= 2
    assert mgr.get("old") is None
    assert mgr.expire_idle() == 1
    assert old.closed and evicted == ["old"]


def test_preview_flood_preserves_accepted_tokens_and_stop_ping(tmp_path):
    from tests.test_phase5_integration import _build_test_bundle, _settings
    bundle_dir = _build_test_bundle(tmp_path / "real", synthetic=False)

    class BurstRunner:
        def __init__(self, *, session_id, on_event, **kwargs):
            self.sid = session_id
            self.emit = on_event

        def start(self):
            for i in range(120):
                self.emit({"event": "preview", "session_id": self.sid, "image_base64": "discardable"})
            for i in range(3):
                self.emit({"event": "accepted", "session_id": self.sid, "event_id": f"event-{i}", "label": "HELP"})
            for i in range(120):
                self.emit({"event": "preview", "session_id": self.sid, "image_base64": "discardable"})

        def stop(self):
            return {"event": "stopped", "camera_active": False, "devices_released": True}

    app = create_app(_settings(tmp_path, bundle_dir), vision_runner_factory=BurstRunner)
    with TestClient(app) as c:
        with c.websocket_connect("/vision", headers={"origin":"http://localhost:5173"}) as ws:
            assert ws.receive_json()["event"] == "status"
            ws.send_json({"action":"start","session_id":"burst"})
            accepted = []
            while len(accepted) < 3:
                event = ws.receive_json()
                if event["event"] == "accepted":
                    accepted.append(event["event_id"])
            assert accepted == ["event-0","event-1","event-2"]
            state = app.state.pipeline.sessions.get("burst")
            assert state.buffer.gloss_list() == ["HELP"] * 3
            ws.send_json({"action":"stop"})
            while ws.receive_json()["event"] != "stopped":
                pass
            ws.send_json({"action":"ping"})
            assert ws.receive_json()["event"] == "pong"
