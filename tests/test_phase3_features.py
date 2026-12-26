"""Phase 3 tests for the shared (30, 142) feature contract and T05 invariants."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from src.vision.features import (
    ELBOW_REL_SLICE,
    FEATURE_VERSION,
    FOREST_FEATURE_DIM,
    INTER_WRIST_SLICE,
    LEFT_HAND_SLICE,
    POSE_LEFT_ELBOW,
    POSE_LEFT_SHOULDER,
    POSE_LEFT_WRIST,
    POSE_RIGHT_ELBOW,
    POSE_RIGHT_SHOULDER,
    POSE_RIGHT_WRIST,
    RIGHT_HAND_SLICE,
    TOTAL_FEATURE_DIM,
    VALIDITY_SLICE,
    VELOCITY_SLICE,
    WINDOW_STEPS,
    WRIST_REL_SLICE,
    RawFrameLandmarks,
    WristTrackingState,
    extract_frame_features,
    extract_window_features,
    make_synthetic_frame_sequence,
    pool_forest_features,
)


def test_feature_spec_matches_constants() -> None:
    spec_path = Path(__file__).resolve().parents[1] / "data" / "metadata" / "feature_spec.json"
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    assert spec["feature_version"] == FEATURE_VERSION
    assert spec["tensor_shape"] == [WINDOW_STEPS, TOTAL_FEATURE_DIM]
    assert spec["pooled_forest_dim"] == FOREST_FEATURE_DIM


def test_window_shape_and_pooled_forest_shape() -> None:
    frames = make_synthetic_frame_sequence("HELP", num_frames=24, fps=30.0, seed=7)
    res = extract_window_features(frames)
    assert res.accepted is True
    assert res.rejection_reason is None
    assert res.features.shape == (30, 142)
    assert res.validity_mask.shape == (30, 3)
    assert res.features.dtype == np.float32
    assert np.all(np.isfinite(res.features))
    assert np.all(res.validity_mask == 1.0)

    pooled = pool_forest_features(res.features)
    assert pooled.shape == (710,)
    assert np.all(np.isfinite(pooled))


def test_t05_hide_one_hand_keeps_finite_and_zeros_slot() -> None:
    frames = make_synthetic_frame_sequence("I", num_frames=30, hide_left_hand=True, seed=1)
    res = extract_window_features(frames)
    assert res.accepted is True  # Right hand still valid!
    assert np.all(np.isfinite(res.features))
    assert np.all(res.features[:, 139] == 0.0)
    assert np.all(res.features[:, LEFT_HAND_SLICE] == 0.0)
    assert np.all(res.features[:, 140] == 1.0)
    assert np.any(res.features[:, RIGHT_HAND_SLICE] != 0.0)


def test_t05_missing_pose_zeros_torso_and_velocity_but_keeps_hands() -> None:
    frames = make_synthetic_frame_sequence("NEED", num_frames=30, hide_pose=True, seed=2)
    res = extract_window_features(frames)
    assert res.accepted is True
    assert np.all(np.isfinite(res.features))
    assert np.all(res.features[:, 141] == 0.0)
    assert np.all(res.features[:, WRIST_REL_SLICE] == 0.0)
    assert np.all(res.features[:, ELBOW_REL_SLICE] == 0.0)
    assert np.all(res.features[:, VELOCITY_SLICE] == 0.0)
    assert np.all(res.features[:, INTER_WRIST_SLICE] == 0.0)
    assert np.all(res.features[:, 139] == 1.0)
    assert np.all(res.features[:, 140] == 1.0)


def test_t05_tiny_scale_denominators_and_nans_rejected_safely() -> None:
    tiny_hand = np.zeros((21, 3), dtype=np.float64)
    tiny_hand[:, :] = [0.5, 0.5, 0.0]  # zero palm scale!
    bad_pose = np.zeros((17, 3), dtype=np.float64)
    bad_pose[POSE_LEFT_SHOULDER] = [0.5, 0.5, 0.0]
    bad_pose[POSE_RIGHT_SHOULDER] = [0.501, 0.5, 0.0]  # ~0.64 px shoulder width!

    state = WristTrackingState()
    vec = extract_frame_features(
        RawFrameLandmarks(timestamp_s=0.0, left_hand=tiny_hand, right_hand=None, pose=bad_pose),
        state,
    )
    assert np.all(np.isfinite(vec))
    assert vec[139] == 0.0
    assert vec[140] == 0.0
    assert vec[141] == 0.0
    assert np.all(vec[:139] == 0.0)

    nan_hand = tiny_hand.copy()
    nan_hand[3, 1] = np.nan
    vec2 = extract_frame_features(
        RawFrameLandmarks(timestamp_s=0.033, left_hand=nan_hand, right_hand=None, pose=None),
        state,
    )
    assert np.all(np.isfinite(vec2))
    assert vec2[139] == 0.0


def test_t05_mirrored_preview_preserves_anatomical_slots_and_flips_x() -> None:
    raw_frames = make_synthetic_frame_sequence("HELP", num_frames=10, mirrored=False, seed=3)
    mir_frames = make_synthetic_frame_sequence("HELP", num_frames=10, mirrored=True, seed=3)

    r_raw = extract_window_features(raw_frames)
    r_mir = extract_window_features(mir_frames)

    assert r_raw.accepted and r_mir.accepted
    # Both hands remain in the SAME anatomical slots (left stayed left, right stayed right).
    assert np.all(r_mir.features[:, 139] == 1.0)
    assert np.all(r_mir.features[:, 140] == 1.0)
    # Wrist X offset relative to shoulder midpoint flips sign under mirror; Y is unchanged!
    assert np.allclose(r_mir.features[:, 126], -r_raw.features[:, 126], atol=1e-4)
    assert np.allclose(r_mir.features[:, 127], r_raw.features[:, 127], atol=1e-4)


def test_velocity_resets_across_gap_and_single_dropped_frame_survives() -> None:
    frames = make_synthetic_frame_sequence("YES", num_frames=15, fps=30.0, seed=5)
    # Simulate a single dropped frame (both hands & pose missing at index 5)
    frames[5] = RawFrameLandmarks(timestamp_s=frames[5].timestamp_s)
    res_drop = extract_window_features(frames)
    assert res_drop.accepted is True
    assert res_drop.dropped_gap_resets >= 1
    assert np.all(np.isfinite(res_drop.features))

    # Simulate a huge timestamp gap (> 0.25s) -> velocity at frame after gap must be 0.
    state = WristTrackingState()
    f0 = make_synthetic_frame_sequence("NO", num_frames=2, fps=30.0, seed=6)
    _ = extract_frame_features(f0[0], state)
    f_after_gap = RawFrameLandmarks(
        timestamp_s=1.5,  # 1.5s gap!
        left_hand=f0[1].left_hand,
        right_hand=f0[1].right_hand,
        pose=f0[1].pose,
    )
    vec_gap = extract_frame_features(f_after_gap, state)
    assert np.all(vec_gap[VELOCITY_SLICE] == 0.0)
    assert state.gap_resets >= 1


def test_insufficient_valid_evidence_rejected() -> None:
    # Only 2 valid frames out of 20 -> rejected!
    frames = make_synthetic_frame_sequence("HELP", num_frames=20, fps=30.0, seed=8)
    for i in range(2, 20):
        frames[i] = RawFrameLandmarks(timestamp_s=frames[i].timestamp_s)
    res = extract_window_features(frames)
    assert res.accepted is False
    assert res.rejection_reason is not None
    assert "insufficient" in res.rejection_reason


def test_empty_window_rejected() -> None:
    res = extract_window_features([])
    assert res.accepted is False
    assert res.features.shape == (30, 142)
    assert np.all(res.features == 0.0)


def test_pool_forest_rejects_bad_shape() -> None:
    with pytest.raises(ValueError):
        pool_forest_features(np.zeros((10, 142), dtype=np.float32))
