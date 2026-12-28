"""Regression tests for final reliability fixes (augmentation, semantics, and T05 live vision)."""

from __future__ import annotations

import json
import time
import threading
from types import SimpleNamespace
from pathlib import Path

import numpy as np
from fastapi.testclient import TestClient

from src.app.main import create_app
from src.ml.bundle import load_model_bundle, save_model_bundle
from src.ml.train import (
    augment_training_window,
    expand_training_set,
    train_random_forest,
    tune_rejection_thresholds,
)
from src.sarvam.config import PROMPT_VERSION, Settings
from src.sarvam.meaning import check_meaning, generated_advisories
from src.vision.features import (
    LEFT_HAND_SLICE,
    VELOCITY_SLICE,
    WINDOW_STEPS,
    RawFrameLandmarks,
    WristTrackingState,
    VALIDITY_SLICE,
    extract_frame_features,
    frame_validity,
    extract_window_features,
    make_synthetic_frame_sequence,
)
from src.ml.decision import DecisionEvent, GestureDecisionEngine
from src.vision.live import LiveVisionConfig, LiveVisionRunner, LiveVisionStats, decision_event_to_payload


class _FixedRateRng:
    """Deterministic stub RNG that enforces an exact time-warp rate and zero noise."""

    def __init__(self, rate: float) -> None:
        self._rate = rate

    def uniform(self, _low: float, _high: float) -> float:
        return self._rate

    def normal(self, _loc: float, _scale: float, *, size: tuple[int, ...]) -> np.ndarray:
        return np.zeros(size, dtype=np.float32)


def _make_tiny_bundle(bundle_dir: Path) -> Path:
    classes = ("HELP", "NEED", "BACKGROUND")
    windows, ys = [], []
    seed = 20
    for lbl in classes:
        for _ in range(4):
            seed += 1
            frames = make_synthetic_frame_sequence(lbl, num_frames=30, seed=seed)
            windows.append(extract_window_features(frames).features)
            ys.append(lbl)
    x_tr, y_tr = expand_training_set(windows, ys, augmentations_per_clip=1, seed=17)
    clf, ordered = train_random_forest(x_tr, y_tr, n_estimators=25, random_state=17)
    save_model_bundle(
        bundle_dir,
        classifier=clf,
        labels=ordered,
        min_confidence=0.45,
        min_margin=0.05,
        evaluation_report={"note": "final reliability unit test bundle"},
        bundle_version="0.5.0-test",
        is_synthetic_smoke_bundle=False,
    )
    return bundle_dir


def test_augment_training_window_valid_only_interp_and_velocity_scaling() -> None:
    arr = np.zeros((WINDOW_STEPS, 142), dtype=np.float32)
    # Mark all frames except middle dropout (14, 15) as valid with constant coordinates and velocity.
    arr[:, LEFT_HAND_SLICE] = 0.5
    arr[:, VELOCITY_SLICE] = 1.0
    arr[:, 139] = 1.0
    arr[:, 141] = 1.0
    arr[14:16, LEFT_HAND_SLICE] = 0.0
    arr[14:16, VELOCITY_SLICE] = 0.0
    arr[14:16, 139] = 0.0
    arr[14:16, 141] = 0.0

    rate = 1.2
    warped = augment_training_window(arr, _FixedRateRng(rate), noise_std=0.0, speed_jitter=0.2)

    # Valid frames adjacent to the dropped frames must stay at 0.5 (not pulled toward 0.0).
    valid_left = warped[:, 139] > 0.5
    assert np.any(valid_left)
    assert np.allclose(warped[valid_left, LEFT_HAND_SLICE], 0.5, atol=1e-5)

    # Invalid slots remain strictly zeroed after augmentation.
    invalid_left = ~valid_left
    assert np.allclose(warped[invalid_left, LEFT_HAND_SLICE], 0.0)

    # Chain rule: velocity magnitude scales by `rate` on valid torso frames.
    valid_torso = warped[:, 141] > 0.5
    assert np.any(valid_torso)
    unclipped = (np.linspace(0, 1, WINDOW_STEPS) - 0.5) * rate + 0.5
    moving = (unclipped >= 0) & (unclipped <= 1)
    assert np.allclose(warped[valid_torso & moving, VELOCITY_SLICE], rate, atol=1e-5)
    assert np.allclose(warped[~valid_torso | ~moving, VELOCITY_SLICE], 0.0)


def test_tune_rejection_thresholds_warns_on_small_bg_and_floor() -> None:
    # 2 background rows easily rejected at the most permissive grid floor (0.45 / 0.05).
    class _StubClassifier:
        def predict_proba(self, _x: np.ndarray) -> np.ndarray:
            return np.array(
                [
                    [0.90, 0.05, 0.05],  # HELP
                    [0.05, 0.90, 0.05],  # NEED
                    [0.10, 0.10, 0.80],  # BACKGROUND
                    [0.15, 0.10, 0.75],  # BACKGROUND
                ],
                dtype=np.float32,
            )

    x_val = np.zeros((4, 2), dtype=np.float32)
    y_val = np.array(["HELP", "NEED", "BACKGROUND", "BACKGROUND"])
    thresh, stats = tune_rejection_thresholds(_StubClassifier(), ["HELP", "NEED", "BACKGROUND"], x_val, y_val)

    assert thresh.min_confidence == 0.45
    assert thresh.min_margin == 0.05
    assert any("only 2 background" in w for w in stats["warnings"])
    assert any("grid floor" in w for w in stats["warnings"])


def test_semantic_checks_cover_g07_g08_g10_g12_g15_g20() -> None:
    assert PROMPT_VERSION == "draft-v1.2"

    # G07: addressee mistake flagged; "My name's Aarav." accepted.
    g07_bad = check_meaning(["NAME", "AARAV", "I", "NEED", "FORM"], "Aarav, I need a form.", "Aarav, I need a form.", "en-IN")
    assert any("speaker's name" in msg for msg in g07_bad)
    g07_ok = check_meaning(["NAME", "AARAV", "I", "NEED", "FORM"], "My name's Aarav. I need a form.", "My name's Aarav. I need a form.", "en-IN")
    assert not any("speaker's name" in msg for msg in g07_ok)

    # G08: single-clause negation over multiple items flagged; separate clauses pass.
    g08_bad = check_meaning(["NO", "FOOD", "WATER", "PLEASE"], "No food and water please.", "No food and water please.", "en-IN")
    assert any("Negation scope" in msg for msg in g08_bad)
    g08_ok = check_meaning(
        ["NO", "FOOD", "WATER", "PLEASE"],
        "No food. Water, please.",
        "\u0916\u093e\u0928\u093e \u0928\u0939\u0940\u0902\u0964 \u092a\u093e\u0928\u0940 \u091a\u093e\u0939\u093f\u090f\u0964",
        "hi-IN",
    )
    assert not any("Negation scope" in msg for msg in g08_ok)

    # G10: invented Odia/Hindi "number" noun flagged; genuine number tokens pass.
    g10_od = check_meaning(["NO"], "No.", "\u0b28\u0b2e\u0b4d\u0b2c\u0b30 \u0b28\u0b3e\u0b39\u0b3f\u0b01\u0964", "od-IN")
    assert any("'number'" in msg for msg in g10_od)
    g10_od_alt = check_meaning(["NO"], "No.", "\u0b38\u0b02\u0b16\u0b4d\u0b5f\u0b3e \u0b28\u0b3e\u0b39\u0b3f\u0b01\u0964", "od-IN")
    assert any("'number'" in msg for msg in g10_od_alt)
    g10_ok = check_meaning(["ROOM", "204"], "Room 204.", "\u0b28\u0b2e\u0b4d\u0b2c\u0b30 204\u0964", "od-IN")
    assert not any("'number'" in msg for msg in g10_ok)

    # G12: inferred location/action verb advisory only when glosses lack location/action verbs.
    g12_warn = generated_advisories(
        "I am in room 105.",
        "I am in room 105.",
        "en-IN",
        glosses=["HELLO", "NAME", "MEERA", "ROOM", "105"],
    )
    assert any("location or action verb" in msg for msg in g12_warn)
    g12_ok = generated_advisories(
        "Go to room 105.",
        "Go to room 105.",
        "en-IN",
        glosses=["GO", "ROOM", "105"],
    )
    assert g12_ok == []

    # G15: Hindi future-tense first-person gender marking without हूँ triggers advisory.
    g15_warn = generated_advisories("I will help you.", "\u092e\u0948\u0902 \u0906\u092a\u0915\u0940 \u092e\u0926\u0926 \u0915\u0930\u0942\u0901\u0917\u0940\u0964", "hi-IN")
    assert any("gender-marked" in msg for msg in g15_warn)

    # G20: additional age forms caught in Odia, Hindi, and English.
    assert any("age" in msg for msg in check_meaning(["PRIYA", "12"], "Priya 12.", "\u0b2a\u0b4d\u0b30\u0b3f\u0b5f\u0b3e 12 \u0b2c\u0b30\u0b4d\u0b37\u0964", "od-IN"))
    assert any("age" in msg for msg in check_meaning(["PRIYA", "12"], "Priya 12.", "\u092a\u094d\u0930\u093f\u092f\u093e 12 \u0935\u0930\u094d\u0937\u0940\u092f\u0964", "hi-IN"))
    assert any("age" in msg for msg in check_meaning(["PRIYA", "12"], "Priya 12 y/o.", "Priya 12 y/o.", "en-IN"))


def test_t05_window_trimming_missing_hand_streak_validity_and_recovery(tmp_path: Path) -> None:
    bundle = load_model_bundle(_make_tiny_bundle(tmp_path / "b"))
    runner = LiveVisionRunner(
        session_id="t05-sim",
        bundle=bundle,
        config=LiveVisionConfig(send_preview=False, window_duration_s=1.0),
    )
    help_seq = make_synthetic_frame_sequence("HELP", num_frames=30, seed=42)

    # Low FPS (dt=0.2s): 10 frames span 1.8s, so window must trim strictly to <= 1.0s (<= 6 frames).
    t = 0.0
    for i in range(10):
        base = help_seq[i % len(help_seq)]
        runner.process_landmarks(
            RawFrameLandmarks(timestamp_s=t, left_hand=base.left_hand, right_hand=base.right_hand, pose=None)
        )
        t += 0.2
    assert len(runner._landmark_window) <= 6
    assert (runner._landmark_window[-1].timestamp_s - runner._landmark_window[0].timestamp_s) <= 1.0 + 1e-6

    # Raw-frame validity reflects missing torso and partial hands immediately.
    last_good = help_seq[0]
    payload_partial, _ = runner.process_landmarks(
        RawFrameLandmarks(timestamp_s=t, left_hand=None, right_hand=last_good.right_hand, pose=None)
    )
    assert payload_partial["validity"] == {"left_hand": False, "right_hand": True, "torso": False}
    t += 0.05

    # 1-2 dropped frames do NOT trigger hands_not_visible abstention.
    for _ in range(2):
        p_drop, _ = runner.process_landmarks(RawFrameLandmarks(timestamp_s=t, pose=last_good.pose))
        assert not str(p_drop.get("reason", "")).startswith("hands_not_visible")
        assert p_drop["validity"] == {"left_hand": False, "right_hand": False, "torso": True}
        t += 0.05

    # 3rd consecutive missing-hand frame abstains promptly even though older window frames had hands.
    p_absent, ev_absent = runner.process_landmarks(RawFrameLandmarks(timestamp_s=t, pose=last_good.pose))
    assert ev_absent.event_type != "accepted"
    assert str(p_absent.get("reason", "")).startswith("hands_not_visible")
    assert runner._consecutive_missing_hands == 3
    t += 0.05

    # Hands returning resets the missing-hand streak and stops hands_not_visible immediately.
    p_back, _ = runner.process_landmarks(
        RawFrameLandmarks(
            timestamp_s=t,
            left_hand=last_good.left_hand,
            right_hand=last_good.right_hand,
            pose=last_good.pose,
        )
    )
    assert runner._consecutive_missing_hands == 0
    assert not str(p_back.get("reason", "")).startswith("hands_not_visible")
    assert p_back["validity"] == {"left_hand": True, "right_hand": True, "torso": True}

    # Explicit reset clears buffered landmarks and missing-hand streak.
    runner.process_landmarks(RawFrameLandmarks(timestamp_s=t + 0.05))
    assert runner._consecutive_missing_hands == 1
    runner.reset()
    assert len(runner._landmark_window) == 0
    assert runner._consecutive_missing_hands == 0


def test_uncertain_payload_flag_and_ws_reset_clears_window(tmp_path: Path) -> None:
    stats = LiveVisionStats()
    ev = DecisionEvent(
        event_type="accepted",
        state="Accepted",
        timestamp_s=1.0,
        label="HELP",
        confidence=0.50,
        margin=0.08,
        event_id="evt-1",
    )
    uncertain_payload = decision_event_to_payload(
        ev, session_id="s1", top_candidates=[], stats=stats, uncertain=True
    )
    assert uncertain_payload["uncertain"] is True

    confident_payload = decision_event_to_payload(
        ev, session_id="s1", top_candidates=[], stats=stats, uncertain=False
    )
    assert "uncertain" not in confident_payload

    # Verify WS /vision reset calls runner.reset() so stale landmarks are cleared.
    bundle_dir = _make_tiny_bundle(tmp_path / "real")
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({"manifest_version": "test", "clips": {}}), encoding="utf-8")
    settings = Settings(
        sarvam_api_key="",
        mock_sarvam=True,
        offline_demo_mode=False,
        persist_audio=False,
        model_dir=bundle_dir,
        manifest_path=manifest,
    )
    reset_calls = []

    class _StubRunner:
        def __init__(self, **kwargs) -> None:
            self._session_id = kwargs.get("session_id")
            self._on_event = kwargs.get("on_event")
            self.engine = type("_E", (), {"reset": lambda _self: reset_calls.append("engine_only")})()

        def start(self) -> None:
            if self._on_event is not None:
                self._on_event(
                    {"event": "status", "session_id": self._session_id, "camera_active": True}
                )

        def stop(self) -> dict[str, bool]:
            return {"devices_released": True}

        def reset(self) -> None:
            reset_calls.append("runner_reset")

    app = create_app(settings=settings, vision_runner_factory=_StubRunner)
    client = TestClient(app)
    with client.websocket_connect("/vision", headers={"origin": "http://localhost:5173"}) as ws:
        ws.receive_json()
        ws.send_json({"action": "start", "session_id": "reset-sess", "send_preview": False})
        deadline = time.monotonic() + 2.0
        while time.monotonic() < deadline:
            msg = ws.receive_json()
            if msg.get("event") == "status" and msg.get("camera_active"):
                break
        ws.send_json({"action": "reset"})
        msg = ws.receive_json()
        while msg.get("event") != "reset_ok":
            msg = ws.receive_json()
        assert reset_calls == ["runner_reset"]
        ws.send_json({"action": "stop"})
        while ws.receive_json().get("event") != "stopped":
            pass


def _always_yes_runner() -> LiveVisionRunner:
    bundle = SimpleNamespace(min_confidence=0.45, min_margin=0.05, background_label="BACKGROUND",
                             predict_window_proba=lambda _: {"YES": 0.9, "NO": 0.05, "BACKGROUND": 0.05})
    return LiveVisionRunner(session_id="regression", bundle=bundle, config=LiveVisionConfig(send_preview=False))


def test_missing_hands_cannot_finish_candidate_and_bad_geometry_is_invalid() -> None:
    runner = _always_yes_runner()
    f = make_synthetic_frame_sequence("HELP", num_frames=5, seed=42)[0]
    for t in (0.0, 0.1, 0.2, 0.3):
        runner.process_landmarks(RawFrameLandmarks(timestamp_s=t, left_hand=f.left_hand, right_hand=f.right_hand, pose=f.pose))
    p, event = runner.process_landmarks(RawFrameLandmarks(timestamp_s=0.5, pose=f.pose))
    assert event.event_type != "accepted" and p["reason"] == "tracking_gap"
    p, event = runner.process_landmarks(RawFrameLandmarks(timestamp_s=0.6, left_hand=np.zeros((21, 3)), pose=np.zeros((17, 3))))
    assert event.event_type != "accepted"
    assert p["validity"] == {"left_hand": False, "right_hand": False, "torso": False}
    runner.process_landmarks(RawFrameLandmarks(timestamp_s=0.7))
    assert not runner._landmark_window
    for t in (0.8, 0.9, 1.0, 1.3):
        p, event = runner.process_landmarks(RawFrameLandmarks(timestamp_s=t, left_hand=f.left_hand, right_hand=f.right_hand, pose=f.pose))
    assert event.event_type == "accepted" and p["uncertain"] is True


def test_reset_discards_frame_in_flight(monkeypatch) -> None:
    runner = _always_yes_runner()
    entered, release = threading.Event(), threading.Event()
    outputs = []
    runner._on_event = outputs.append
    def extract(*_args):
        entered.set()
        assert release.wait(3)
        runner._stop_event.set()
        return RawFrameLandmarks(timestamp_s=1.0)
    monkeypatch.setattr("src.vision.live.process_camera_frame", extract)
    runner._latest_frame = (object(), 1.0)
    worker = threading.Thread(target=runner._infer_loop, daemon=True)
    worker.start()
    try:
        assert entered.wait(3)
        runner.reset()
        assert runner.reset_generation == 1
    finally:
        release.set()
        worker.join(5)
    assert not worker.is_alive()
    assert not outputs and not runner._landmark_window


def test_negation_scope_conjunction_and_swapped_items() -> None:
    tokens = ["NO", "FOOD", "WATER", "PLEASE"]
    assert any("Negation scope" in msg for msg in check_meaning(tokens, "I do not want food or water.", "I do not want food or water.", "en-IN"))
    assert any("Negation scope changed" in msg for msg in check_meaning(tokens, "No food. Water please.", "\u092a\u093e\u0928\u0940 \u0928\u0939\u0940\u0902\u0964 \u0916\u093e\u0928\u093e \u091a\u093e\u0939\u093f\u090f\u0964", "hi-IN"))
    assert not any("Negation scope" in msg for msg in check_meaning(tokens, "No food. Water please.", "\u0916\u093e\u0928\u093e \u0928\u0939\u0940\u0902\u0964 \u092a\u093e\u0928\u0940 \u091a\u093e\u0939\u093f\u090f\u0964", "hi-IN"))


def test_negation_scope_commas_and_neither_nor() -> None:
    for sentence in ("No food and water, please.", "I do not want food or water, please.",
                     "I do not want food, or water.", "Neither food nor water.",
                     "Neither food nor water, please."):
        messages = check_meaning(["NO", "FOOD", "WATER", "PLEASE"], sentence, sentence, "en-IN")
        assert any("Negation scope" in msg for msg in messages), (sentence, messages)
        assert not any("English negation differs" in msg for msg in messages)


def test_negation_scope_quoted_inflected_hindi() -> None:
    messages = check_meaning(["NO", "FOOD", "WATER"], "No food. Water please.",
                             "\u092a\u093e\u0928\u0940 \u0928\u0939\u0940\u0902\u0964 '\u0916\u093e\u0928\u0947' \u0915\u0940 \u091c\u093c\u0930\u0942\u0930\u0924 \u0939\u0948\u0964", "hi-IN")
    assert any("Negation scope changed" in msg and "FOOD" in msg for msg in messages), messages
    assert any("Negation scope changed" in msg and "WATER" in msg for msg in messages), messages


def test_tracking_gap_pauses_candidate_and_preserves_neutral_release() -> None:
    engine = GestureDecisionEngine()
    yes = {"YES": .95, "BACKGROUND": .05}
    neutral = {"BACKGROUND": .95, "YES": .05}
    assert engine.update(0.0, yes).event_type == "candidate"
    engine.update(.10, yes)
    assert engine.tracking_gap(.133).event_type == "none"
    assert engine.state == "Candidate"
    assert engine.update(.166, yes).event_type == "candidate"
    assert engine.update(.32, yes).event_type == "accepted"
    engine.tracking_gap(.35)
    engine.update(.40, neutral)
    engine.tracking_gap(.45)
    assert engine.update(.66, neutral).event_type == "released"
    assert engine.rejected_count == 0


def test_sustained_tracking_gap_cancels_candidate_without_rejection() -> None:
    engine = GestureDecisionEngine()
    yes = {"YES": .95, "BACKGROUND": .05}
    engine.update(0.0, yes)
    engine.update(.20, yes)
    engine.tracking_gap(.23)
    engine.tracking_gap(.26)
    assert engine.tracking_gap(.29, sustained=True).event_type == "none"
    assert engine.state == "Idle"
    assert engine.update(.31, yes).event_type == "candidate"
    assert engine.rejected_count == 0


def test_camera_confirmation_is_enforced_by_http_api() -> None:
    app = create_app(settings=Settings(sarvam_api_key="", mock_sarvam=True, offline_demo_mode=False, persist_audio=False))
    client = TestClient(app)
    session = "camera-ack-test"
    app.state.pipeline.record_camera_event(session_id=session, event_id="yes-1", label="yes")
    app.state.pipeline.record_camera_event(session_id=session, event_id="help-1", label="HELP", uncertain=True)
    payload = {"session_id": session, "glosses": ["YES", "HELP"], "target_lang": "en-IN"}
    assert client.post("/draft", json=payload).status_code >= 400
    edit = client.post("/session/edit", json={**payload, "resolved_camera_event_ids": ["wrong-id", "yes-1"]})
    assert edit.status_code == 200
    assert edit.json()["pending_camera_event_ids"] == ["help-1"]
    assert client.post("/draft", json=payload).status_code >= 400
    edit = client.post("/session/edit", json={**payload, "resolved_camera_event_ids": ["help-1"]})
    assert edit.json()["pending_camera_event_ids"] == []
    assert client.post("/draft", json=payload).status_code == 200
    assert client.post("/draft", json={**payload, "session_id": "manual-only"}).status_code == 200


def test_lightweight_frame_validity_matches_full_extractor() -> None:
    sample = make_synthetic_frame_sequence("HELP", num_frames=5, seed=42)[0]
    for frame in (sample, RawFrameLandmarks(timestamp_s=1.0),
                  RawFrameLandmarks(timestamp_s=2.0, left_hand=np.zeros((21, 3)), pose=np.zeros((17, 3))),
                  RawFrameLandmarks(timestamp_s=3.0, right_hand=sample.right_hand, pose=sample.pose)):
        expected = tuple(bool(v > .5) for v in extract_frame_features(frame, WristTrackingState())[VALIDITY_SLICE])
        assert frame_validity(frame) == expected
