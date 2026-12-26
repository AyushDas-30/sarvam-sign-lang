"""Phase 4 tests for augmentation, Random Forest baseline, bundle safety, and decision engine."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from src.ml.bundle import IncompatibleBundleError, load_model_bundle, save_model_bundle
from src.ml.decision import GestureDecisionEngine
from src.ml.train import (
    RejectionThresholds,
    augment_training_window,
    evaluate_predictions,
    expand_training_set,
    pool_dataset,
    predict_with_rejection,
    train_random_forest,
    tune_rejection_thresholds,
)
from src.vision.features import extract_window_features, make_synthetic_frame_sequence


def _make_dataset(labels: tuple[str, ...], reps: int, seed_start: int):
    windows = []
    ys = []
    seed = seed_start
    for lbl in labels:
        for _ in range(reps):
            seed += 1
            frames = make_synthetic_frame_sequence(lbl, num_frames=30, seed=seed, hide_left_hand=(lbl == "NO"))
            res = extract_window_features(frames)
            windows.append(res.features)
            ys.append(lbl)
    return windows, ys


def test_augmentation_preserves_shape_finiteness_and_zero_masks() -> None:
    frames = make_synthetic_frame_sequence("YES", num_frames=30, hide_left_hand=True, seed=1)
    win = extract_window_features(frames).features
    rng = np.random.default_rng(123)
    aug = augment_training_window(win, rng)
    assert aug.shape == (30, 142)
    assert aug.dtype == np.float32
    assert np.all(np.isfinite(aug))
    # Invalid left hand stays strictly zeroed after noise + jitter.
    assert np.all(aug[:, 139] == 0.0)
    assert np.all(aug[:, :63] == 0.0)
    # Valid right hand should show modest perturbation (not identical, not exploded).
    assert not np.allclose(aug[:, 63:126], win[:, 63:126])
    assert float(np.max(np.abs(aug[:, 63:126] - win[:, 63:126]))) < 0.5


def test_train_tune_eval_and_bundle_roundtrip(tmp_path: Path) -> None:
    classes = ("I", "NEED", "HELP", "YES", "NO", "BACKGROUND")
    train_w, train_y = _make_dataset(classes, reps=4, seed_start=10)
    val_w, val_y = _make_dataset(classes, reps=2, seed_start=200)
    test_w, test_y = _make_dataset(classes, reps=2, seed_start=400)

    x_train, y_train = expand_training_set(train_w, train_y, augmentations_per_clip=2, seed=42)
    assert x_train.shape == (len(train_w) * 3, 710)

    clf, labels = train_random_forest(x_train, y_train, n_estimators=40, random_state=42)
    assert labels == sorted(classes)

    x_val = pool_dataset(val_w)
    y_val = np.asarray(val_y)
    thresholds, tuning = tune_rejection_thresholds(clf, labels, x_val, y_val)
    assert tuning["tuned"] is True

    val_metrics = evaluate_predictions(clf, labels, x_val, y_val, thresholds)
    test_metrics = evaluate_predictions(clf, labels, pool_dataset(test_w), np.asarray(test_y), thresholds)
    assert val_metrics["sample_count"] == len(val_w)
    assert test_metrics["sample_count"] == len(test_w)
    assert len(test_metrics["confusion_matrix_raw"]) == len(labels)
    assert "raw_top1_accuracy" in test_metrics
    assert "raw_top3_accuracy" in test_metrics
    assert "raw_macro_f1" in test_metrics
    assert test_metrics["rejection_gated"]["background_trials"] == 2

    bundle_dir = tmp_path / "bundle"
    save_model_bundle(
        bundle_dir,
        classifier=clf,
        labels=labels,
        min_confidence=thresholds.min_confidence,
        min_margin=thresholds.min_margin,
        evaluation_report={"test_macro_f1": test_metrics["raw_macro_f1"]},
        is_synthetic_smoke_bundle=True,
    )

    # Synthetic bundle MUST be refused unless allow_synthetic=True!
    with pytest.raises(IncompatibleBundleError, match="synthetic"):
        load_model_bundle(bundle_dir, allow_synthetic=False)

    loaded = load_model_bundle(bundle_dir, allow_synthetic=True)
    assert loaded.labels == labels
    probs = loaded.predict_window_proba(test_w[0])
    assert set(probs.keys()) == set(labels)
    assert abs(sum(probs.values()) - 1.0) < 1e-5


def test_bundle_rejects_incompatible_metadata(tmp_path: Path) -> None:
    classes = ("HELP", "BACKGROUND")
    train_w, train_y = _make_dataset(classes, reps=3, seed_start=1)
    x_train, y_train = expand_training_set(train_w, train_y, augmentations_per_clip=1)
    clf, labels = train_random_forest(x_train, y_train, n_estimators=20)
    bundle_dir = tmp_path / "b"
    save_model_bundle(
        bundle_dir,
        classifier=clf,
        labels=labels,
        min_confidence=0.75,
        min_margin=0.15,
        evaluation_report={},
        is_synthetic_smoke_bundle=False,
    )

    meta_path = bundle_dir / "metadata.json"
    orig_meta = json.loads(meta_path.read_text(encoding="utf-8"))

    # Wrong feature_version
    bad = dict(orig_meta, feature_version="9.9.9")
    meta_path.write_text(json.dumps(bad), encoding="utf-8")
    with pytest.raises(IncompatibleBundleError, match="feature_version"):
        load_model_bundle(bundle_dir)

    # Wrong window_steps
    bad = dict(orig_meta, window_steps=60)
    meta_path.write_text(json.dumps(bad), encoding="utf-8")
    with pytest.raises(IncompatibleBundleError, match="window_steps"):
        load_model_bundle(bundle_dir)

    # Tampered label order
    bad = dict(orig_meta, labels=list(reversed(labels)))
    meta_path.write_text(json.dumps(bad), encoding="utf-8")
    with pytest.raises(IncompatibleBundleError, match="Label order"):
        load_model_bundle(bundle_dir)

    # Path traversal weights_file
    bad = dict(orig_meta, weights_file="../evil.joblib")
    meta_path.write_text(json.dumps(bad), encoding="utf-8")
    with pytest.raises(IncompatibleBundleError, match="escapes"):
        load_model_bundle(bundle_dir)


def test_predict_with_rejection_rules() -> None:
    labels = ["HELP", "I", "BACKGROUND"]
    th = RejectionThresholds(min_confidence=0.75, min_margin=0.15, background_label="BACKGROUND")
    proba = np.array(
        [
            [0.85, 0.10, 0.05],  # clear HELP -> HELP
            [0.60, 0.20, 0.20],  # low conf -> UNKNOWN
            [0.76, 0.65, 0.01],  # narrow margin -> UNKNOWN
            [0.05, 0.05, 0.90],  # background -> UNKNOWN
        ]
    )
    assert predict_with_rejection(proba, labels, th) == ["HELP", "UNKNOWN", "UNKNOWN", "UNKNOWN"]


def test_t03_decision_hold_release_repeat() -> None:
    engine = GestureDecisionEngine(
        min_confidence=0.75,
        min_margin=0.15,
        min_stable_ms=250.0,
        neutral_release_ms=300.0,
    )
    help_probs = {"HELP": 0.92, "NEED": 0.05, "BACKGROUND": 0.03}
    idle_probs = {"HELP": 0.05, "NEED": 0.05, "BACKGROUND": 0.90}

    # Hold HELP for 3.0 seconds (steps of 100ms).
    accepted_events = []
    for i in range(31):
        ev = engine.update(i * 0.1, help_probs)
        if ev.event_type == "accepted":
            accepted_events.append(ev)
    assert len(accepted_events) == 1
    assert accepted_events[0].label == "HELP"

    # Brief drop (200ms < 300ms neutral release) must NOT allow repeat.
    engine.update(3.1, idle_probs)
    engine.update(3.2, idle_probs)
    ev_no_repeat = engine.update(3.3, help_probs)
    assert ev_no_repeat.event_type != "accepted"

    # Sustained neutral release (>= 300ms), then hold HELP again -> 2nd accepted event!
    released = False
    for t in (3.4, 3.5, 3.6, 3.7, 3.8):
        if engine.update(t, idle_probs).event_type == "released":
            released = True
    assert released is True

    for t in (3.9, 4.0, 4.1, 4.2, 4.3):
        ev = engine.update(t, help_probs)
        if ev.event_type == "accepted":
            accepted_events.append(ev)
    assert len(accepted_events) == 2
    assert accepted_events[0].event_id != accepted_events[1].event_id


def test_t04_decision_rejects_noise_and_never_auto_speaks() -> None:
    engine = GestureDecisionEngine(
        min_confidence=0.75,
        min_margin=0.15,
        min_stable_ms=250.0,
        idle_review_timeout_s=1.0,
    )
    noisy_stream = [
        {"BACKGROUND": 0.90, "HELP": 0.10},
        {"HELP": 0.55, "NEED": 0.45},       # ambiguous margin
        {"HELP": 0.80, "NEED": 0.10},       # brief flicker (< 250ms)
        {"NEED": 0.82, "HELP": 0.08},       # switches class before stabilizing
        {"BACKGROUND": 0.85, "NEED": 0.15},
    ]
    for i, probs in enumerate(noisy_stream):
        ev = engine.update(i * 0.1, probs)
        assert ev.event_type != "accepted"

    # Accept one valid sign, then sit idle past timeout -> suggests review ONLY (no speech event).
    valid = {"HELP": 0.95, "BACKGROUND": 0.05}
    idle = {"BACKGROUND": 0.95, "HELP": 0.05}
    assert any(engine.update(1.0 + i * 0.1, valid).event_type == "accepted" for i in range(5))
    events = [engine.update(2.0 + i * 0.2, idle) for i in range(10)]
    assert any(e.event_type == "suggest_review" for e in events)
    assert all(e.event_type != "speak" for e in events)
