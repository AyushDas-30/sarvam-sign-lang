"""Shared landmark feature contract for recording, training, and live inference.

Tensor contract (guide.md §5):
    - Window shape: (30, 142), dtype float32
    - Per-step 142 features:
        [0:63]    Left hand: 21 wrist-relative XYZ landmarks / palm scale
        [63:126]  Right hand: 21 wrist-relative XYZ landmarks / palm scale
        [126:130] Left & right wrist XY relative to shoulder midpoint / shoulder width
        [130:134] Left & right elbow XY relative to own shoulder / shoulder width
        [134:138] Left & right wrist XY velocities from timestamps (reset after gap)
        [138:139] Inter-wrist XY distance in shoulder widths
        [139:142] Validity flags [left_hand_valid, right_hand_valid, torso_valid]
    - Pooled Random Forest input: (710,) = [mean, std, early, middle, late] * 142
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import numpy as np

FEATURE_VERSION = "1.0.0"
WINDOW_STEPS = 30
DEFAULT_WINDOW_DURATION_S = 1.0
HAND_POINTS = 21
HAND_DIM = HAND_POINTS * 3  # 63
TOTAL_FEATURE_DIM = 142
FOREST_FEATURE_DIM = TOTAL_FEATURE_DIM * 5  # 710

LEFT_HAND_SLICE = slice(0, 63)
RIGHT_HAND_SLICE = slice(63, 126)
WRIST_REL_SLICE = slice(126, 130)
ELBOW_REL_SLICE = slice(130, 134)
VELOCITY_SLICE = slice(134, 138)
INTER_WRIST_SLICE = slice(138, 139)
VALIDITY_SLICE = slice(139, 142)

# Standard MediaPipe Pose indices
POSE_LEFT_SHOULDER = 11
POSE_RIGHT_SHOULDER = 12
POSE_LEFT_ELBOW = 13
POSE_RIGHT_ELBOW = 14
POSE_LEFT_WRIST = 15
POSE_RIGHT_WRIST = 16

# Hand landmark indices
HAND_WRIST = 0
HAND_MIDDLE_MCP = 9

# Scale and gap guards (in aspect-scaled pixel units and seconds)
MIN_PALM_SCALE_PX = 5.0
MIN_SHOULDER_WIDTH_PX = 20.0
MAX_VELOCITY_GAP_S = 0.25
DEFAULT_MIN_VALID_FRAMES = 3
DEFAULT_MIN_VALID_RATIO = 0.30


@dataclass
class RawFrameLandmarks:
    """Device-agnostic landmark snapshot for one video frame.

    Coordinates are expected in normalized image space [0, 1] (x, y) and relative depth (z),
    matching MediaPipe outputs. `left_hand` and `right_hand` must hold ANATOMICAL
    left and right hands. If `mirrored=True`, X is flipped via `1.0 - x` without
    swapping anatomical slots.
    """

    timestamp_s: float
    frame_width: int = 640
    frame_height: int = 480
    left_hand: Optional[np.ndarray] = None   # shape (21, 3)
    right_hand: Optional[np.ndarray] = None  # shape (21, 3)
    pose: Optional[np.ndarray] = None        # shape (>=17, >=2), rows are MediaPipe Pose indices
    mirrored: bool = False


@dataclass
class WindowExtractionResult:
    """Result of turning timestamped raw frames into a `(30, 142)` feature window."""

    features: np.ndarray          # shape (30, 142), float32, always finite
    validity_mask: np.ndarray     # shape (30, 3), float32 in {0.0, 1.0}
    accepted: bool
    rejection_reason: Optional[str]
    valid_frame_ratio: float
    valid_frame_count: int
    raw_frame_count: int
    dropped_gap_resets: int
    feature_version: str = FEATURE_VERSION


@dataclass
class WristTrackingState:
    prev_left_xy_norm: Optional[np.ndarray] = None
    prev_right_xy_norm: Optional[np.ndarray] = None
    prev_timestamp_s: Optional[float] = None
    gap_resets: int = 0


def _to_pixel_coords(points: Optional[np.ndarray], width: int, height: int, mirrored: bool) -> Optional[np.ndarray]:
    if points is None:
        return None
    arr = np.asarray(points, dtype=np.float64)
    if arr.ndim != 2 or arr.shape[1] < 2:
        return None
    if not np.all(np.isfinite(arr[:, : min(3, arr.shape[1])])):
        return None
    w = max(1.0, float(width))
    h = max(1.0, float(height))
    out = np.zeros((arr.shape[0], 3), dtype=np.float64)
    xs = (1.0 - arr[:, 0]) if mirrored else arr[:, 0]
    out[:, 0] = xs * w
    out[:, 1] = arr[:, 1] * h
    if arr.shape[1] >= 3:
        out[:, 2] = arr[:, 2] * w
    return out


def _normalize_hand(hand_px: Optional[np.ndarray], min_palm_scale: float = MIN_PALM_SCALE_PX) -> tuple[np.ndarray, float]:
    if hand_px is None or hand_px.shape != (HAND_POINTS, 3):
        return np.zeros(HAND_DIM, dtype=np.float32), 0.0
    if not np.all(np.isfinite(hand_px)):
        return np.zeros(HAND_DIM, dtype=np.float32), 0.0
    wrist = hand_px[HAND_WRIST]
    middle_mcp = hand_px[HAND_MIDDLE_MCP]
    palm_scale = float(np.linalg.norm(middle_mcp - wrist))
    if not np.isfinite(palm_scale) or palm_scale < min_palm_scale:
        return np.zeros(HAND_DIM, dtype=np.float32), 0.0
    rel = (hand_px - wrist) / palm_scale
    if not np.all(np.isfinite(rel)):
        return np.zeros(HAND_DIM, dtype=np.float32), 0.0
    return rel.reshape(HAND_DIM).astype(np.float32), 1.0


def frame_validity(frame: RawFrameLandmarks) -> tuple[bool, bool, bool]:
    """Check current-frame geometry without computing pose/velocity features."""
    left_px = _to_pixel_coords(frame.left_hand, frame.frame_width, frame.frame_height, frame.mirrored)
    right_px = _to_pixel_coords(frame.right_hand, frame.frame_width, frame.frame_height, frame.mirrored)
    pose_px = _to_pixel_coords(frame.pose, frame.frame_width, frame.frame_height, frame.mirrored)
    _, left_valid = _normalize_hand(left_px)
    _, right_valid = _normalize_hand(right_px)
    torso_valid = False
    if pose_px is not None and pose_px.shape[0] > POSE_RIGHT_WRIST:
        width = float(np.linalg.norm(pose_px[POSE_LEFT_SHOULDER, :2] - pose_px[POSE_RIGHT_SHOULDER, :2]))
        torso_valid = bool(np.isfinite(width) and width >= MIN_SHOULDER_WIDTH_PX)
    return bool(left_valid), bool(right_valid), torso_valid


def extract_frame_features(
    frame: RawFrameLandmarks,
    state: WristTrackingState,
    *,
    min_palm_scale_px: float = MIN_PALM_SCALE_PX,
    min_shoulder_width_px: float = MIN_SHOULDER_WIDTH_PX,
    max_velocity_gap_s: float = MAX_VELOCITY_GAP_S,
) -> np.ndarray:
    """Extract a single finite 142-dim vector while updating velocity tracking state."""
    feat = np.zeros(TOTAL_FEATURE_DIM, dtype=np.float32)

    left_px = _to_pixel_coords(frame.left_hand, frame.frame_width, frame.frame_height, frame.mirrored)
    right_px = _to_pixel_coords(frame.right_hand, frame.frame_width, frame.frame_height, frame.mirrored)
    pose_px = _to_pixel_coords(frame.pose, frame.frame_width, frame.frame_height, frame.mirrored)

    left_vec, left_valid = _normalize_hand(left_px, min_palm_scale=min_palm_scale_px)
    right_vec, right_valid = _normalize_hand(right_px, min_palm_scale=min_palm_scale_px)
    feat[LEFT_HAND_SLICE] = left_vec
    feat[RIGHT_HAND_SLICE] = right_vec

    # Torso geometry (shoulders + elbows + wrists)
    torso_valid = 0.0
    curr_left_norm: Optional[np.ndarray] = None
    curr_right_norm: Optional[np.ndarray] = None

    if pose_px is not None and pose_px.shape[0] > POSE_RIGHT_WRIST:
        ls = pose_px[POSE_LEFT_SHOULDER, :2]
        rs = pose_px[POSE_RIGHT_SHOULDER, :2]
        shoulder_width = float(np.linalg.norm(ls - rs))
        if np.isfinite(shoulder_width) and shoulder_width >= min_shoulder_width_px:
            torso_valid = 1.0
            midpoint = (ls + rs) * 0.5

            # Prefer hand wrist when hand is valid (more accurate), else pose wrist.
            lw = left_px[HAND_WRIST, :2] if (left_valid > 0 and left_px is not None) else pose_px[POSE_LEFT_WRIST, :2]
            rw = right_px[HAND_WRIST, :2] if (right_valid > 0 and right_px is not None) else pose_px[POSE_RIGHT_WRIST, :2]

            if np.all(np.isfinite(lw)):
                curr_left_norm = (lw - midpoint) / shoulder_width
                feat[126:128] = curr_left_norm.astype(np.float32)
            if np.all(np.isfinite(rw)):
                curr_right_norm = (rw - midpoint) / shoulder_width
                feat[128:130] = curr_right_norm.astype(np.float32)

            le = pose_px[POSE_LEFT_ELBOW, :2]
            re = pose_px[POSE_RIGHT_ELBOW, :2]
            if np.all(np.isfinite(le)):
                feat[130:132] = ((le - ls) / shoulder_width).astype(np.float32)
            if np.all(np.isfinite(re)):
                feat[132:134] = ((re - rs) / shoulder_width).astype(np.float32)

            if curr_left_norm is not None and curr_right_norm is not None:
                dist = float(np.linalg.norm(curr_left_norm - curr_right_norm))
                if np.isfinite(dist):
                    feat[138] = np.float32(dist)

    # Timestamp-based wrist XY velocities; ALWAYS reset across gaps or invalid frames.
    dt = (frame.timestamp_s - state.prev_timestamp_s) if state.prev_timestamp_s is not None else None
    gap_ok = dt is not None and np.isfinite(dt) and 0.0 < dt <= max_velocity_gap_s
    if not gap_ok and state.prev_timestamp_s is not None:
        state.gap_resets += 1

    if gap_ok and dt is not None:
        if curr_left_norm is not None and state.prev_left_xy_norm is not None:
            vel_l = (curr_left_norm - state.prev_left_xy_norm) / dt
            if np.all(np.isfinite(vel_l)):
                feat[134:136] = vel_l.astype(np.float32)
        elif curr_left_norm is not None and state.prev_left_xy_norm is None:
            state.gap_resets += 1

        if curr_right_norm is not None and state.prev_right_xy_norm is not None:
            vel_r = (curr_right_norm - state.prev_right_xy_norm) / dt
            if np.all(np.isfinite(vel_r)):
                feat[136:138] = vel_r.astype(np.float32)
        elif curr_right_norm is not None and state.prev_right_xy_norm is None:
            state.gap_resets += 1

    # Update tracking state (keep velocity reset until both prev and curr are valid)
    state.prev_left_xy_norm = curr_left_norm.copy() if curr_left_norm is not None else None
    state.prev_right_xy_norm = curr_right_norm.copy() if curr_right_norm is not None else None
    state.prev_timestamp_s = frame.timestamp_s if np.isfinite(frame.timestamp_s) else None

    feat[139] = np.float32(left_valid)
    feat[140] = np.float32(right_valid)
    feat[141] = np.float32(torso_valid)

    # Guarantee strictly finite output; zero any accidental overflow/NaN.
    if not np.all(np.isfinite(feat)):
        feat = np.nan_to_num(feat, nan=0.0, posinf=0.0, neginf=0.0).astype(np.float32)

    return feat


def _resample_sequence(
    timestamps: np.ndarray,
    raw_features: np.ndarray,
    target_steps: int,
) -> np.ndarray:
    """Resample `(N, 142)` timestamped features to `(target_steps, 142)` while preserving validity masks."""
    n = raw_features.shape[0]
    if n == 0:
        return np.zeros((target_steps, TOTAL_FEATURE_DIM), dtype=np.float32)
    if n == 1:
        return np.repeat(raw_features[:1], target_steps, axis=0).astype(np.float32)

    t_start = float(timestamps[0])
    t_end = float(timestamps[-1])
    if not np.isfinite(t_start) or not np.isfinite(t_end) or t_end <= t_start:
        # Degenerate timestamps -> uniform index grid
        src_grid = np.linspace(0.0, 1.0, n)
        dst_grid = np.linspace(0.0, 1.0, target_steps)
    else:
        src_grid = timestamps
        dst_grid = np.linspace(t_start, t_end, target_steps)

    # Nearest-frame lookup for discrete validity flags & mask-safe interpolation.
    nearest_idx = np.clip(
        np.searchsorted(src_grid, dst_grid, side="left"),
        0,
        n - 1,
    )
    # Pick whichever neighbor (i-1 vs i) is actually closer in timestamp.
    for k in range(target_steps):
        idx = nearest_idx[k]
        if idx > 0 and abs(src_grid[idx - 1] - dst_grid[k]) <= abs(src_grid[idx] - dst_grid[k]):
            nearest_idx[k] = idx - 1

    out = np.zeros((target_steps, TOTAL_FEATURE_DIM), dtype=np.float32)
    # Copy discrete validity flags from nearest observed frame (never invent fractional flags).
    out[:, VALIDITY_SLICE] = raw_features[nearest_idx, VALIDITY_SLICE]

    # Interpolate each feature group using ONLY valid observations (so single dropped
    # frames never pull valid coordinates toward zero), while keeping invalid slots zeroed.
    def _interp_group(col_slice: slice, valid_col: int) -> None:
        valid_mask = raw_features[:, valid_col] > 0.5
        if not np.any(valid_mask):
            out[:, col_slice] = 0.0
            return
        v_times = src_grid[valid_mask]
        v_vals = raw_features[valid_mask, col_slice]
        cols = v_vals.shape[1]
        for c in range(cols):
            if len(v_times) == 1:
                out[:, col_slice.start + c] = v_vals[0, c]
            else:
                out[:, col_slice.start + c] = np.interp(dst_grid, v_times, v_vals[:, c]).astype(np.float32)

    _interp_group(LEFT_HAND_SLICE, 139)
    _interp_group(RIGHT_HAND_SLICE, 140)
    _interp_group(WRIST_REL_SLICE, 141)
    _interp_group(ELBOW_REL_SLICE, 141)
    _interp_group(VELOCITY_SLICE, 141)
    _interp_group(INTER_WRIST_SLICE, 141)

    # Zero masked slots whenever nearest observed validity flag is 0.
    left_invalid = out[:, 139] < 0.5
    right_invalid = out[:, 140] < 0.5
    torso_invalid = out[:, 141] < 0.5

    out[left_invalid, LEFT_HAND_SLICE] = 0.0
    out[right_invalid, RIGHT_HAND_SLICE] = 0.0
    out[torso_invalid, WRIST_REL_SLICE] = 0.0
    out[torso_invalid, ELBOW_REL_SLICE] = 0.0
    out[torso_invalid, VELOCITY_SLICE] = 0.0
    out[torso_invalid, INTER_WRIST_SLICE] = 0.0

    return np.nan_to_num(out, nan=0.0, posinf=0.0, neginf=0.0).astype(np.float32)


def extract_window_features(
    frames: list[RawFrameLandmarks],
    *,
    target_steps: int = WINDOW_STEPS,
    min_valid_frames: int = DEFAULT_MIN_VALID_FRAMES,
    min_valid_ratio: float = DEFAULT_MIN_VALID_RATIO,
    max_velocity_gap_s: float = MAX_VELOCITY_GAP_S,
) -> WindowExtractionResult:
    """Extract a validated `(30, 142)` tensor from timestamped frames.

    Handles single-frame drops without treating them as continuous absence,
    resets velocities across gaps, zeros invalid slots, and rejects windows
    with insufficient hand evidence.
    """
    if not frames:
        zeros = np.zeros((target_steps, TOTAL_FEATURE_DIM), dtype=np.float32)
        return WindowExtractionResult(
            features=zeros,
            validity_mask=zeros[:, VALIDITY_SLICE].copy(),
            accepted=False,
            rejection_reason="empty_window",
            valid_frame_ratio=0.0,
            valid_frame_count=0,
            raw_frame_count=0,
            dropped_gap_resets=0,
        )

    ordered = sorted(frames, key=lambda f: f.timestamp_s)
    state = WristTrackingState()
    raw_feats = np.stack(
        [
            extract_frame_features(f, state, max_velocity_gap_s=max_velocity_gap_s)
            for f in ordered
        ],
        axis=0,
    )
    timestamps = np.array([f.timestamp_s for f in ordered], dtype=np.float64)

    # Frame counts as valid evidence if at least one hand is validly tracked.
    hand_present = (raw_feats[:, 139] > 0.5) | (raw_feats[:, 140] > 0.5)
    valid_count = int(hand_present.sum())
    valid_ratio = valid_count / float(len(ordered))

    resampled = _resample_sequence(timestamps, raw_feats, target_steps)
    mask = resampled[:, VALIDITY_SLICE].copy()

    rejection_reason: Optional[str] = None
    if valid_count < min_valid_frames:
        rejection_reason = f"insufficient_valid_frames ({valid_count} < {min_valid_frames})"
    elif valid_ratio < min_valid_ratio:
        rejection_reason = f"insufficient_valid_ratio ({valid_ratio:.2f} < {min_valid_ratio:.2f})"

    return WindowExtractionResult(
        features=resampled,
        validity_mask=mask,
        accepted=rejection_reason is None,
        rejection_reason=rejection_reason,
        valid_frame_ratio=round(valid_ratio, 4),
        valid_frame_count=valid_count,
        raw_frame_count=len(ordered),
        dropped_gap_resets=state.gap_resets,
    )


def pool_forest_features(window: np.ndarray) -> np.ndarray:
    """Pool `(30, 142)` window into `(710,)` vector: mean, std, early, middle, late means."""
    arr = np.asarray(window, dtype=np.float32)
    if arr.shape != (WINDOW_STEPS, TOTAL_FEATURE_DIM):
        raise ValueError(f"Expected shape ({WINDOW_STEPS}, {TOTAL_FEATURE_DIM}), got {arr.shape}")
    mean_all = arr.mean(axis=0)
    std_all = arr.std(axis=0)
    early = arr[:10].mean(axis=0)
    middle = arr[10:20].mean(axis=0)
    late = arr[20:30].mean(axis=0)
    pooled = np.concatenate([mean_all, std_all, early, middle, late], axis=0).astype(np.float32)
    return np.nan_to_num(pooled, nan=0.0, posinf=0.0, neginf=0.0).astype(np.float32)


def make_synthetic_frame_sequence(
    label: str,
    *,
    num_frames: int = 30,
    fps: float = 30.0,
    mirrored: bool = False,
    seed: int = 0,
    hide_left_hand: bool = False,
    hide_right_hand: bool = False,
    hide_pose: bool = False,
) -> list[RawFrameLandmarks]:
    """Deterministic synthetic landmarks for tests and dry-run pipeline checks ONLY."""
    rng = np.random.default_rng(seed)
    label_offset = (sum(ord(c) for c in label) % 11) * 0.015
    frames: list[RawFrameLandmarks] = []

    base_hand = np.zeros((HAND_POINTS, 3), dtype=np.float64)
    base_hand[0] = [0.0, 0.0, 0.0]
    for i in range(1, HAND_POINTS):
        finger = (i - 1) // 4
        joint = (i - 1) % 4 + 1
        base_hand[i] = [0.018 * (finger - 2), -0.022 * joint, -0.002 * joint]
    # Make sure wrist->middle MCP (idx 9) is clearly non-zero.
    base_hand[9] = [0.0, -0.055, 0.0]

    for i in range(num_frames):
        t = i / fps
        phase = i / max(1, num_frames - 1)
        drift_x = 0.04 * np.sin(np.pi * phase) + label_offset
        drift_y = -0.03 * phase

        lh = None if hide_left_hand else (base_hand + np.array([0.36 + drift_x, 0.52 + drift_y, 0.0]) + rng.normal(0, 0.001, base_hand.shape))
        rh = None if hide_right_hand else (base_hand + np.array([0.64 - drift_x, 0.52 + drift_y, 0.0]) + rng.normal(0, 0.001, base_hand.shape))

        pose = None
        if not hide_pose:
            pose = np.zeros((17, 3), dtype=np.float64)
            pose[POSE_LEFT_SHOULDER] = [0.38, 0.35, 0.0]
            pose[POSE_RIGHT_SHOULDER] = [0.62, 0.35, 0.0]
            pose[POSE_LEFT_ELBOW] = [0.33, 0.50, 0.0]
            pose[POSE_RIGHT_ELBOW] = [0.67, 0.50, 0.0]
            pose[POSE_LEFT_WRIST] = [0.36 + drift_x, 0.52 + drift_y, 0.0]
            pose[POSE_RIGHT_WRIST] = [0.64 - drift_x, 0.52 + drift_y, 0.0]

        frames.append(
            RawFrameLandmarks(
                timestamp_s=t,
                frame_width=640,
                frame_height=480,
                left_hand=lh,
                right_hand=rh,
                pose=pose,
                mirrored=mirrored,
            )
        )
    return frames
