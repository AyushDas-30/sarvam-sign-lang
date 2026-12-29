"""Hosted camera protocol, private artifact provisioning and public credit budget."""
import base64
import gzip
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from src.app.main import create_app
from src.ml.bundle import load_model_bundle
from src.sarvam.config import Settings
from src.vision.browser import BrowserVisionRunner, decode_browser_landmarks
from src.ml.bundle import ModelBundle
from src.vision.live import LiveVisionConfig
from tests.test_phase5_integration import _build_test_bundle, _settings


def _frame():
    return {"action": "landmarks", "width": 640, "height": 480,
            "left": [[0.3 + i / 100, 0.4, 0.0] for i in range(21)],
            "right": None, "torso": [[0.1 + i / 10, 0.5, 0.0] for i in range(6)]}


def test_landmarks_are_bounded_mirrored_and_face_free():
    raw = decode_browser_landmarks(_frame(), 0.2)
    assert raw.mirrored is True and raw.left_hand.shape == (21, 3)
    assert raw.pose.shape == (17, 3) and not raw.pose[:11].any()
    for changes in ({"image_base64": "never accepted"}, {"width": 10000}, {"left": [[0, 0, 0]]},
                    {"torso": [[float("nan"), 0, 0]] * 6}, {"height": True}):
        with pytest.raises(ValueError):
            decode_browser_landmarks({**_frame(), **changes}, 0.2)


def test_browser_websocket_never_opens_server_camera(tmp_path, monkeypatch):
    bundle_path = _build_test_bundle(tmp_path / "model")
    cfg = replace(_settings(tmp_path, bundle_path), camera_mode="browser")
    def forbidden(*args):
        pytest.fail("Hosted browser camera must not open a server camera")
    monkeypatch.setattr("src.vision.live._open_cv_capture", forbidden)
    with TestClient(create_app(cfg)) as client:
        caps = client.get("/capabilities").json()
        assert caps["camera_source"] == "browser"
        assert caps["camera_recognition_available"]
        assert caps["privacy"]["camera_landmarks_sent_to_server"]
        assert not caps["privacy"]["camera_frames_sent_to_cloud"]
        with client.websocket_connect("/vision") as ws:
            assert ws.receive_json()["event"] == "status"
            ws.send_json({"action": "start", "session_id": "browser"})
            assert ws.receive_json()["event"] == "error"
            ws.send_json({"action": "start", "session_id": "browser", "source": "browser"})
            assert ws.receive_json()["camera_active"]
            ws.send_json(_frame())
            ws.send_json({"action": "stop"})
            while True:
                msg = ws.receive_json()
                if msg["event"] == "stopped":
                    assert msg["devices_released"]
                    break
        with client.websocket_connect("/vision") as ws:
            ws.receive_json()
            ws.send_json({"action": "start", "session_id": "bad", "source": "browser"})
            ws.receive_json()
            ws.send_json({**_frame(), "image_base64": "forbidden"})
            with pytest.raises(WebSocketDisconnect):
                ws.receive_json()


def test_private_text_secret_model(tmp_path):
    path = _build_test_bundle(tmp_path / "model")
    original = path / "model.joblib"
    secret = path / "model.joblib.gz.b64"
    secret.write_bytes(base64.b64encode(gzip.compress(original.read_bytes())))
    original.unlink()
    assert load_model_bundle(path).metadata["bundle_version"] == "0.1.0-test"


def test_browser_landmarks_use_existing_decision_gate_without_camera():
    import numpy as np
    class FixedClassifier:
        def predict_proba(self, _features):
            return np.array([[0.01, 0.99]])
    bundle = ModelBundle(FixedClassifier(), {"labels": ["BACKGROUND", "YES"], "thresholds": {
        "background_label": "BACKGROUND", "min_confidence": .45, "min_margin": .25}})
    runner = BrowserVisionRunner(session_id="direct", bundle=bundle, config=LiveVisionConfig())
    runner.start()
    accepted = []
    for i in range(20):
        payload, event = runner.process_landmarks(decode_browser_landmarks(_frame(), i * .1))
        if event.event_type == "accepted":
            accepted.append(payload)
    assert len(accepted) == 1 and accepted[0]["label"] == "YES" and accepted[0]["uncertain"]
    assert runner.stop()["devices_released"]


def test_public_live_requests_bounded_without_provider_call(tmp_path):
    cfg = Settings(mock_sarvam=False, app_host="0.0.0.0", public_request_budget=1,
                   model_dir=tmp_path / "missing")
    with TestClient(create_app(cfg)) as client:
        assert client.post("/draft", json={}).status_code == 422
        limited = client.post("/draft", json={})
        assert limited.status_code == 429 and limited.json()["error"] == "demo_budget"
        assert client.get("/health").status_code == 200
