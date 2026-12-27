"""Phase 5 tests for live vision service, honest capabilities loading, and WS /vision integration."""

from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from src.app.main import create_app
from src.ml.bundle import ModelBundle
from src.sarvam.config import Settings
from src.vision.features import RawFrameLandmarks, make_synthetic_frame_sequence
from src.vision.service import LiveVisionService, VisionStartConfig


class _StubClock:
    def __init__(self, start: float = 0.0, step: float = 0.1) -> None:
        self.t = start
        self.step = step

    def __call__(self) -> float:
        val = self.t
        self.t += self.step
        return val


class _StubCapture:
    def __init__(self, frames: list[tuple[bool, np.ndarray | None]]) -> None:
        self._frames = list(frames)
        self.released = False

    def read(self) -> tuple[bool, np.ndarray | None]:
        if self._frames:
            return self._frames.pop(0)
        return False, None

    def release(self) -> None:
        self.released = True


class _StubExtractor:
    def __init__(self, seq: list[RawFrameLandmarks]) -> None:
        self._seq = list(seq)
        self._i = 0
        self.closed = False

    def process_bgr(self, frame_bgr: np.ndarray, timestamp_s: float, *, mirrored: bool = False) -> RawFrameLandmarks:
        assert mirrored is False  # Must pass unflipped BGR to keep Hand/Pose consistent!
        ref = self._seq[min(self._i, len(self._seq) - 1)]
        self._i += 1
        return RawFrameLandmarks(
            timestamp_s=timestamp_s,
            frame_width=frame_bgr.shape[1],
            frame_height=frame_bgr.shape[0],
            left_hand=ref.left_hand,
            right_hand=ref.right_hand,
            pose=ref.pose,
            mirrored=False,
        )

    def close(self) -> None:
        self.closed = True


class _SequenceBundle:
    """Fake ModelBundle returning a scripted sequence of probability dicts."""

    def __init__(self, probs_seq: list[dict[str, float]], *, min_confidence: float = 0.7, min_margin: float = 0.15) -> None:
        self._probs_seq = list(probs_seq)
        self._i = 0
        self.metadata = {
            "labels": ["BACKGROUND", "HELP", "I", "NEED", "NO", "YES"],
            "thresholds": {"min_confidence": min_confidence, "min_margin": min_margin, "background_label": "BACKGROUND"},
            "bundle_version": "test-0.1.0",
            "model_type": "random_forest_baseline",
            "feature_version": "1.0.0",
            "is_synthetic_smoke_bundle": False,
        }

    @property
    def labels(self) -> list[str]:
        return list(self.metadata["labels"])

    @property
    def positive_labels(self) -> list[str]:
        return [x for x in self.labels if x != "BACKGROUND"]

    @property
    def background_label(self) -> str:
        return "BACKGROUND"

    @property
    def min_confidence(self) -> float:
        return float(self.metadata["thresholds"]["min_confidence"])

    @property
    def min_margin(self) -> float:
        return float(self.metadata["thresholds"]["min_margin"])

    def predict_window_proba(self, _window: np.ndarray) -> dict[str, float]:
        val = self._probs_seq[min(self._i, len(self._probs_seq) - 1)]
        self._i += 1
        return dict(val)


def _touch_mediapipe_dir(base: Path) -> Path:
    mp_dir = base / "mediapipe"
    mp_dir.mkdir(parents=True, exist_ok=True)
    (mp_dir / "hand_landmarker.task").write_bytes(b"task")
    (mp_dir / "pose_landmarker_lite.task").write_bytes(b"task")
    return mp_dir


def _make_settings(tmp_path: Path, model_dir: Path) -> Settings:
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({"manifest_version": "v1", "clips": {}}), encoding="utf-8")
    return Settings(
        sarvam_api_key="",
        mock_sarvam=True,
        offline_demo_mode=False,
        persist_audio=False,
        model_dir=model_dir,
        manifest_path=manifest,
    )


def test_capabilities_rejects_missing_tasks_and_synthetic_bundle(tmp_path: Path) -> None:
    from src.ml.bundle import save_model_bundle
    from sklearn.dummy import DummyClassifier

    model_dir = tmp_path / "current"
    model_dir.mkdir()
    clf = DummyClassifier(strategy="constant", constant="HELP")
    clf.fit(np.zeros((2, 710), dtype=np.float32), np.array(["BACKGROUND", "HELP"]))

    # Synthetic smoke bundle MUST be refused.
    save_model_bundle(
        model_dir,
        classifier=clf,
        labels=["BACKGROUND", "HELP"],
        min_confidence=0.6,
        min_margin=0.1,
        evaluation_report={},
        is_synthetic_smoke_bundle=True,
    )
    _touch_mediapipe_dir(tmp_path)
    app_syn = create_app(settings=_make_settings(tmp_path, model_dir))
    caps_syn = TestClient(app_syn).get("/capabilities").json()
    assert caps_syn["camera_recognition_available"] is False
    assert caps_syn["recognizable_labels"] == []
    assert "synthetic" in caps_syn["camera_status_reason"].lower()

    # Non-synthetic bundle without MediaPipe .task files MUST also stay unavailable.
    model_dir2 = tmp_path / "models_no_mp" / "current"
    model_dir2.mkdir(parents=True)
    save_model_bundle(
        model_dir2,
        classifier=clf,
        labels=["BACKGROUND", "HELP"],
        min_confidence=0.6,
        min_margin=0.1,
        evaluation_report={},
        is_synthetic_smoke_bundle=False,
    )
    app_no_mp = create_app(settings=_make_settings(tmp_path, model_dir2))
    caps_no_mp = TestClient(app_no_mp).get("/capabilities").json()
    assert caps_no_mp["camera_recognition_available"] is False
    assert "MediaPipe" in caps_no_mp["camera_status_reason"]

    # With .task files present -> honestly reports trainable positive labels only.
    _touch_mediapipe_dir(tmp_path / "models_no_mp")
    caps_ok = TestClient(app_no_mp).get("/capabilities").json()
    assert caps_ok["camera_recognition_available"] is True
    assert caps_ok["recognizable_labels"] == ["HELP"]


def test_live_vision_hold_release_repeat_and_review_suggestion(tmp_path: Path) -> None:
    mp_dir = _touch_mediapipe_dir(tmp_path)
    help_p = {"HELP": 0.9, "NEED": 0.05, "BACKGROUND": 0.05}
    bg_p = {"BACKGROUND": 0.9, "HELP": 0.05, "NEED": 0.05}
    # Sequence: 5 HELP (accept once + hold suppress), 5 BG (release), 4 HELP (repeat accepted), 25 BG (suggest_review)
    probs = [help_p] * 6 + [bg_p] * 6 + [help_p] * 6 + [bg_p] * 25
    bundle = _SequenceBundle(probs)
    synth_seq = make_synthetic_frame_sequence("HELP", num_frames=60, fps=30.0, seed=1)
    frame = np.zeros((480, 640, 3), dtype=np.uint8)
    cap = _StubCapture([(True, frame)] * 42)
    extractor = _StubExtractor(synth_seq)

    events: list[dict] = []
    svc = LiveVisionService(
        bundle_provider=lambda: (bundle, None),  # type: ignore[return-value]
        mediapipe_dir=mp_dir,
        camera_opener=lambda **_kw: (cap, "fake_dshow"),
        extractor_factory=lambda _h, _p: extractor,
        clock=_StubClock(0.0, 0.015),  # 5 clock reads/iter -> 0.075s/frame (~13.3 FPS)
        preview_encoder=lambda *_a, **_kw: "AAAA",
    )

    started, _ = svc.start(VisionStartConfig(session_id="s1", include_preview=True), events.append)
    assert started is True

    # Single-owner check: second session is rejected while s1 owns the camera.
    started_s2, msg_s2 = svc.start(VisionStartConfig(session_id="s2"), events.append)
    assert started_s2 is False
    assert "another session" in msg_s2.lower()

    deadline = time.time() + 5.0
    while svc.is_running and time.time() < deadline:
        time.sleep(0.02)

    svc.stop("s1")
    assert cap.released is True
    assert extractor.closed is True

    accepted = [e for e in events if e.get("event") == "accepted"]
    assert len(accepted) >= 2
    assert accepted[0]["label"] == "HELP"
    assert accepted[0]["event_id"] != accepted[1]["event_id"]
    assert any(e.get("event") == "released" for e in events)
    assert any(e.get("event") == "error" and e.get("reason") == "camera_lost" for e in events)


def test_ws_vision_start_stream_and_session_delete_releases_camera(tmp_path: Path) -> None:
    mp_dir = _touch_mediapipe_dir(tmp_path)
    model_dir = tmp_path / "current"
    model_dir.mkdir()
    bundle = _SequenceBundle([{"NEED": 0.92, "HELP": 0.04, "BACKGROUND": 0.04}] * 40)
    synth_seq = make_synthetic_frame_sequence("NEED", num_frames=40, fps=30.0, seed=2)
    frame = np.zeros((480, 640, 3), dtype=np.uint8)
    cap = _StubCapture([(True, frame)] * 40)
    extractor = _StubExtractor(synth_seq)

    vision_svc = LiveVisionService(
        bundle_provider=lambda: (bundle, None),  # type: ignore[return-value]
        mediapipe_dir=mp_dir,
        camera_opener=lambda **_kw: (cap, "fake_dshow"),
        extractor_factory=lambda _h, _p: extractor,
        clock=_StubClock(0.0, 0.015),
        preview_encoder=lambda *_a, **_kw: None,
    )
    app = create_app(settings=_make_settings(tmp_path, model_dir), vision_service=vision_svc)
    client = TestClient(app)

    with client.websocket_connect("/vision", headers={"origin": "http://localhost:5173"}) as ws:
        init = ws.receive_json()
        assert init["event"] == "status"
        ws.send_json({"action": "start", "session_id": "ws-s1", "include_preview": False})

        seen_accepted = False
        for _ in range(30):
            ev = ws.receive_json()
            if ev.get("event") == "accepted":
                assert ev["label"] == "NEED"
                assert ev.get("event_id")
                seen_accepted = True
                break
        assert seen_accepted is True

        ws.send_json({"action": "set_thresholds", "min_confidence": 0.55})
        updated = None
        for _ in range(15):
            ev = ws.receive_json()
            if ev.get("event") == "status" and ev.get("thresholds", {}).get("min_confidence") == 0.55:
                updated = ev
                break
        assert updated is not None

        ws.send_json({"action": "stop"})
        stopped = None
        for _ in range(15):
            ev = ws.receive_json()
            if ev.get("event") == "stopped":
                stopped = ev
                break
        assert stopped is not None
        assert stopped["devices_released"] is True

    assert cap.released is True
    assert extractor.closed is True
    assert vision_svc.is_running is False
