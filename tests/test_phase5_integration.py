"""Phase 5 end-to-end integration tests: live vision runner, WS /vision, bundle gate, dedup, camera loss & release."""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from src.app.main import create_app
from src.ml.bundle import load_model_bundle, save_model_bundle
from src.ml.train import expand_training_set, train_random_forest
from src.sarvam.config import Settings
from src.vision.features import RawFrameLandmarks, extract_window_features, make_synthetic_frame_sequence
from src.vision.live import LiveVisionConfig, LiveVisionRunner, inspect_model_bundle_status


def _build_test_bundle(bundle_dir: Path, *, synthetic: bool = False) -> Path:
    classes = ("HELP", "NEED", "BACKGROUND")
    windows, ys = [], []
    seed = 1
    for lbl in classes:
        for _ in range(4):
            seed += 1
            frames = make_synthetic_frame_sequence(lbl, num_frames=30, seed=seed)
            windows.append(extract_window_features(frames).features)
            ys.append(lbl)
    x_tr, y_tr = expand_training_set(windows, ys, augmentations_per_clip=1, seed=11)
    clf, ordered = train_random_forest(x_tr, y_tr, n_estimators=30, random_state=11)
    save_model_bundle(
        bundle_dir,
        classifier=clf,
        labels=ordered,
        min_confidence=0.60,
        min_margin=0.10,
        evaluation_report={"note": "unit test bundle"},
        bundle_version="0.1.0-test",
        is_synthetic_smoke_bundle=synthetic,
    )
    return bundle_dir


class _FakeCapture:
    def __init__(self, frames: list[np.ndarray], *, fail_after: int | None = None) -> None:
        self._frames = frames
        self._idx = 0
        self._fail_after = fail_after
        self.released = False

    def read(self):
        if self._fail_after is not None and self._idx >= self._fail_after:
            return False, None
        frame = self._frames[self._idx % len(self._frames)]
        self._idx += 1
        time.sleep(0.005)
        return True, frame

    def release(self) -> None:
        self.released = True


class _FakeExtractor:
    def __init__(self, seq: list[RawFrameLandmarks], *, fixed_fps: float | None = None) -> None:
        self._seq = seq
        self._idx = 0
        self._fixed_fps = fixed_fps
        self.closed = False

    def process_bgr(self, _frame, timestamp_s: float, *, mirrored: bool = False) -> RawFrameLandmarks:
        base = self._seq[self._idx % len(self._seq)]
        ts = (self._idx / self._fixed_fps) if self._fixed_fps else timestamp_s
        self._idx += 1
        def oriented(points):
            if points is None or not mirrored:
                return points
            flipped = points.copy()
            flipped[:, 0] = 1.0 - flipped[:, 0]
            return flipped
        return RawFrameLandmarks(
            timestamp_s=ts,
            frame_width=base.frame_width,
            frame_height=base.frame_height,
            left_hand=oriented(base.left_hand),
            right_hand=oriented(base.right_hand),
            pose=oriented(base.pose),
            mirrored=mirrored,
        )

    def close(self) -> None:
        self.closed = True


def _settings(tmp_path: Path, model_dir: Path) -> Settings:
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({"manifest_version": "p5", "clips": {}}), encoding="utf-8")
    return Settings(
        sarvam_api_key="",
        mock_sarvam=True,
        offline_demo_mode=False,
        persist_audio=False,
        model_dir=model_dir,
        manifest_path=manifest,
    )


def test_capabilities_rejects_synthetic_and_corrupt_bundles(tmp_path: Path) -> None:
    syn_dir = _build_test_bundle(tmp_path / "syn", synthetic=True)
    info = inspect_model_bundle_status(syn_dir, allow_synthetic=False)
    assert info["available"] is False
    assert info["recognizable_labels"] == []
    assert "synthetic" in str(info["reason"]).lower()

    corrupt_dir = tmp_path / "corrupt"
    corrupt_dir.mkdir()
    (corrupt_dir / "model.joblib").write_bytes(b"not-a-valid-bundle")
    info_corrupt = inspect_model_bundle_status(corrupt_dir, allow_synthetic=False)
    assert info_corrupt["available"] is False
    assert info_corrupt["recognizable_labels"] == []

    real_dir = _build_test_bundle(tmp_path / "real", synthetic=False)
    client = TestClient(create_app(settings=_settings(tmp_path, real_dir)))
    caps = client.get("/capabilities").json()
    assert caps["camera_recognition_available"] is True
    assert caps["recognizable_labels"] == ["HELP", "NEED"]  # Excludes BACKGROUND!
    assert caps["model_bundle"]["bundle_version"] == "0.1.0-test"


def test_live_runner_hold_release_repeat_and_missing_hand_abstention(tmp_path: Path) -> None:
    bundle = load_model_bundle(_build_test_bundle(tmp_path / "b", synthetic=False))
    runner = LiveVisionRunner(
        session_id="p5-logic",
        bundle=bundle,
        config=LiveVisionConfig(send_preview=False, min_stable_ms=250.0, neutral_release_ms=300.0),
    )

    help_seq = make_synthetic_frame_sequence("HELP", num_frames=30, seed=55)
    bg_seq = make_synthetic_frame_sequence("BACKGROUND", num_frames=30, seed=77)

    # First feed 1.2s of HELP -> should accept EXACTLY 1 event even while held!
    accepted = []
    t = 0.0
    for i in range(36):
        base = help_seq[i % len(help_seq)]
        f = RawFrameLandmarks(
            timestamp_s=t,
            left_hand=base.left_hand,
            right_hand=base.right_hand,
            pose=base.pose,
        )
        payload, ev = runner.process_landmarks(f)
        if ev.event_type == "accepted":
            accepted.append(payload)
        t += 0.05

    assert len(accepted) == 1
    assert accepted[0]["label"] == "HELP"
    assert accepted[0]["source"] == "camera"
    assert accepted[0]["event_id"]

    # Transition to BACKGROUND long enough for neutral release (>= 300ms + flush old window)
    released = False
    for i in range(32):
        base = bg_seq[i % len(bg_seq)]
        f = RawFrameLandmarks(
            timestamp_s=t,
            left_hand=base.left_hand,
            right_hand=base.right_hand,
            pose=base.pose,
        )
        _, ev = runner.process_landmarks(f)
        if ev.event_type == "released":
            released = True
        t += 0.05
    assert released is True

    # Hold HELP again -> 2nd accepted token with DISTINCT event_id
    for i in range(36):
        base = help_seq[i % len(help_seq)]
        f = RawFrameLandmarks(
            timestamp_s=t,
            left_hand=base.left_hand,
            right_hand=base.right_hand,
            pose=base.pose,
        )
        payload, ev = runner.process_landmarks(f)
        if ev.event_type == "accepted":
            accepted.append(payload)
        t += 0.05
    assert len(accepted) == 2
    assert accepted[0]["event_id"] != accepted[1]["event_id"]

    # Missing-evidence frames (no hands, no pose) -> stays finite and abstains cleanly
    for _ in range(35):
        payload, ev = runner.process_landmarks(RawFrameLandmarks(timestamp_s=t))
        assert ev.event_type != "accepted"
        assert "reason" in payload
        t += 0.05


def test_camera_loss_emits_manual_fallback_and_releases_device(tmp_path: Path) -> None:
    bundle = load_model_bundle(_build_test_bundle(tmp_path / "b", synthetic=False))
    dummy_frame = np.zeros((120, 160, 3), dtype=np.uint8)
    cap_holder: list[_FakeCapture] = []
    ext_holder: list[_FakeExtractor] = []
    events: list[dict] = []

    def _make_cap(_cfg):
        c = _FakeCapture([dummy_frame], fail_after=3)
        cap_holder.append(c)
        return c

    def _make_ext():
        e = _FakeExtractor(make_synthetic_frame_sequence("HELP", num_frames=10, seed=9))
        ext_holder.append(e)
        return e

    runner = LiveVisionRunner(
        session_id="cam-loss",
        bundle=bundle,
        config=LiveVisionConfig(send_preview=False, max_consecutive_failures=2),
        capture_factory=_make_cap,
        extractor_factory=_make_ext,
        on_event=events.append,
    )
    runner.start()
    time.sleep(0.25)
    stopped = runner.stop()

    assert stopped["devices_released"] is True
    assert cap_holder[0].released is True
    assert ext_holder[0].closed is True
    assert any(e["event"] == "camera_lost" and e["fallback"] == "manual_selection" for e in events)


def test_ws_vision_end_to_end_dedup_correction_and_session_release(tmp_path: Path) -> None:
    bundle_dir = _build_test_bundle(tmp_path / "real", synthetic=False)
    caps_created: list[_FakeCapture] = []
    exts_created: list[_FakeExtractor] = []
    dummy_frame = np.zeros((120, 160, 3), dtype=np.uint8)

    def _runner_factory(**kwargs):
        def _cap(_cfg):
            c = _FakeCapture([dummy_frame])
            caps_created.append(c)
            return c

        def _ext():
            e = _FakeExtractor(make_synthetic_frame_sequence("HELP", num_frames=30, seed=55), fixed_fps=30.0)
            exts_created.append(e)
            return e

        return LiveVisionRunner(
            session_id=kwargs["session_id"],
            bundle=kwargs["bundle"],
            config=LiveVisionConfig(
                send_preview=False,
                target_inference_hz=30.0,
                min_stable_ms=150.0,
                neutral_release_ms=200.0,
            ),
            capture_factory=_cap,
            extractor_factory=_ext,
            on_event=kwargs["on_event"],
        )

    app = create_app(
        settings=_settings(tmp_path, bundle_dir),
        vision_runner_factory=_runner_factory,
    )
    client = TestClient(app)

    # Disallowed origin rejected immediately.
    with pytest.raises(Exception):
        with client.websocket_connect("/vision", headers={"origin": "https://evil.example"}):
            pass

    sid = "ws-p5-sess"
    with client.websocket_connect("/vision", headers={"origin": "http://localhost:5173"}) as ws:
        init_msg = ws.receive_json()
        assert init_msg["event"] == "status"
        assert init_msg["camera_recognition_available"] is True

        ws.send_json({"action": "start", "session_id": sid, "send_preview": False})
        seen_events = []
        deadline = time.monotonic() + 12.0
        while time.monotonic() < deadline:
            msg = ws.receive_json()
            seen_events.append(msg["event"])
            if msg["event"] == "accepted":
                assert msg["label"] == "HELP"
                assert msg["source"] == "camera"
                # Verify duplicate event_id is ignored in unified pipeline buffer!
                dup = app.state.pipeline.record_camera_event(
                    session_id=sid, event_id=msg["event_id"], label=msg["label"]
                )
                assert dup["appended"] is False
                break

        assert "accepted" in seen_events

        # Draft from unified buffer, then correct manually (camera -> manual correction)
        draft = client.post(
            "/draft",
            json={"session_id": sid, "glosses": ["I", "NEED", "HELP"], "target_lang": "od-IN"},
        )
        assert draft.status_code == 200
        d = draft.json()
        speak = client.post(
            "/speak",
            json={"session_id": sid, "draft_id": d["draft_id"], "revision": d["revision"], "confirmed": True},
        )
        assert speak.status_code == 200

        # Closing the session via DELETE /session MUST stop & release the active camera!
        closed = client.delete("/session", params={"session_id": sid}).json()
        assert closed["camera_stopped"] is True
        assert closed["devices_released"] is True
        assert caps_created[0].released is True
        assert exts_created[0].closed is True

        ws.send_json({"action": "stop"})
        stop_msg = ws.receive_json()
        while stop_msg.get("event") != "stopped":
            stop_msg = ws.receive_json()
        assert stop_msg["devices_released"] is True
