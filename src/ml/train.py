"""Random Forest baseline training, train-only augmentation, evaluation, and rejection tuning."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import confusion_matrix, f1_score, precision_recall_fscore_support

from src.ml.bundle import DEFAULT_BACKGROUND_LABEL
from src.vision.features import (
    ELBOW_REL_SLICE,
    INTER_WRIST_SLICE,
    LEFT_HAND_SLICE,
    RIGHT_HAND_SLICE,
    TOTAL_FEATURE_DIM,
    VALIDITY_SLICE,
    VELOCITY_SLICE,
    WINDOW_STEPS,
    WRIST_REL_SLICE,
    pool_forest_features,
)


def _apply_zero_masks(window: np.ndarray) -> np.ndarray:
    """Keep invalid feature slots strictly zeroed after any perturbation."""
    out = window.copy()
    left_invalid = out[:, 139] < 0.5
    right_invalid = out[:, 140] < 0.5
    torso_invalid = out[:, 141] < 0.5
    out[left_invalid, LEFT_HAND_SLICE] = 0.0
    out[right_invalid, RIGHT_HAND_SLICE] = 0.0
    out[torso_invalid, WRIST_REL_SLICE] = 0.0
    out[torso_invalid, ELBOW_REL_SLICE] = 0.0
    out[torso_invalid, VELOCITY_SLICE] = 0.0
    out[torso_invalid, 138] = 0.0
    return np.nan_to_num(out, nan=0.0, posinf=0.0, neginf=0.0).astype(np.float32)


def augment_training_window(
    window: np.ndarray,
    rng: np.random.Generator,
    *,
    noise_std: float = 0.015,
    speed_jitter: float = 0.12,
) -> np.ndarray:
    """Apply modest coordinate noise + speed jitter on TRAINING clips ONLY (never mirror!)."""
    arr = np.asarray(window, dtype=np.float32)
    if arr.shape != (WINDOW_STEPS, TOTAL_FEATURE_DIM):
        raise ValueError(f"Expected ({WINDOW_STEPS}, {TOTAL_FEATURE_DIM}), got {arr.shape}")

    # Modest speed jitter via gentle time-warp resampling around [0, 1].
    # Interpolate each group using ONLY valid observations (matching src/vision/features.py)
    # so single dropped frames never pull valid coordinates toward zero.
    rate = float(rng.uniform(1.0 - speed_jitter, 1.0 + speed_jitter))
    t_src = np.linspace(0.0, 1.0, WINDOW_STEPS)
    unclipped = (t_src - 0.5) * rate + 0.5
    t_dst = np.clip(unclipped, 0.0, 1.0)
    warped = np.zeros_like(arr)
    nearest = np.clip(np.round(t_dst * (WINDOW_STEPS - 1)).astype(int), 0, WINDOW_STEPS - 1)
    warped[:, VALIDITY_SLICE] = arr[nearest, VALIDITY_SLICE]

    def _interp_valid(col_slice: slice, valid_col: int) -> None:
        valid_mask = arr[:, valid_col] > 0.5
        if not np.any(valid_mask):
            warped[:, col_slice] = 0.0
            return
        v_times = t_src[valid_mask]
        v_vals = arr[valid_mask, col_slice]
        for c in range(v_vals.shape[1]):
            if len(v_times) == 1:
                warped[:, col_slice.start + c] = v_vals[0, c]
            else:
                warped[:, col_slice.start + c] = np.interp(t_dst, v_times, v_vals[:, c]).astype(np.float32)

    _interp_valid(LEFT_HAND_SLICE, 139)
    _interp_valid(RIGHT_HAND_SLICE, 140)
    _interp_valid(WRIST_REL_SLICE, 141)
    _interp_valid(ELBOW_REL_SLICE, 141)
    _interp_valid(VELOCITY_SLICE, 141)
    _interp_valid(INTER_WRIST_SLICE, 141)

    # Chain rule: time-warping by `rate` scales wrist XY velocity magnitude by `rate`.
    warped[:, VELOCITY_SLICE] *= np.float32(rate)

    # Modest Gaussian coordinate noise on continuous features only.
    noise = rng.normal(0.0, noise_std, size=(WINDOW_STEPS, 139)).astype(np.float32)
    warped[:, :139] += noise
    # A clipped sampling position is stationary; do not invent velocity there,
    # including through the noise perturbation.
    warped[(unclipped < 0.0) | (unclipped > 1.0), VELOCITY_SLICE] = 0.0
    return _apply_zero_masks(warped)


def expand_training_set(
    windows: list[np.ndarray],
    labels: list[str],
    *,
    augmentations_per_clip: int = 2,
    seed: int = 42,
    noise_std: float = 0.015,
    speed_jitter: float = 0.12,
) -> tuple[np.ndarray, np.ndarray]:
    """Pool training windows and append modest augmented copies (NEVER call on val/test!)."""
    rng = np.random.default_rng(seed)
    x_list: list[np.ndarray] = []
    y_list: list[str] = []
    for win, lbl in zip(windows, labels):
        x_list.append(pool_forest_features(win))
        y_list.append(lbl)
        for _ in range(augmentations_per_clip):
            aug = augment_training_window(win, rng, noise_std=noise_std, speed_jitter=speed_jitter)
            x_list.append(pool_forest_features(aug))
            y_list.append(lbl)
    return np.stack(x_list, axis=0).astype(np.float32), np.asarray(y_list)


def pool_dataset(windows: list[np.ndarray]) -> np.ndarray:
    """Pool eval/test windows without augmentation."""
    return np.stack([pool_forest_features(w) for w in windows], axis=0).astype(np.float32)


def train_random_forest(
    x_train: np.ndarray,
    y_train: np.ndarray,
    *,
    n_estimators: int = 200,
    max_depth: int | None = 16,
    random_state: int = 42,
) -> tuple[RandomForestClassifier, list[str]]:
    """Train the balanced Random Forest baseline on pooled `(N, 710)` features."""
    clf = RandomForestClassifier(
        n_estimators=n_estimators,
        max_depth=max_depth,
        min_samples_leaf=1,
        class_weight="balanced",
        random_state=random_state,
        n_jobs=1,  # Keep memory predictable on low-RAM machines.
    )
    clf.fit(x_train, y_train)
    ordered_labels = [str(c) for c in clf.classes_]
    return clf, ordered_labels


@dataclass
class RejectionThresholds:
    min_confidence: float = 0.75
    min_margin: float = 0.15
    background_label: str = DEFAULT_BACKGROUND_LABEL


def predict_with_rejection(
    proba: np.ndarray,
    labels: list[str],
    thresholds: RejectionThresholds,
) -> list[str]:
    """Return accepted class label or `UNKNOWN` if below confidence/margin or predicted as background."""
    preds: list[str] = []
    for row in proba:
        order = np.argsort(row)[::-1]
        top_idx = int(order[0])
        top_score = float(row[top_idx])
        second_score = float(row[int(order[1])]) if len(order) > 1 else 0.0
        top_label = labels[top_idx]
        if (
            top_label == thresholds.background_label
            or top_score < thresholds.min_confidence
            or (top_score - second_score) < thresholds.min_margin
        ):
            preds.append("UNKNOWN")
        else:
            preds.append(top_label)
    return preds


def tune_rejection_thresholds(
    classifier: RandomForestClassifier,
    labels: list[str],
    x_val: np.ndarray,
    y_val: np.ndarray,
    *,
    background_label: str = DEFAULT_BACKGROUND_LABEL,
) -> tuple[RejectionThresholds, dict[str, Any]]:
    """Tune confidence & margin thresholds strictly on validation data.

    Balances high unknown/background rejection against positive recall and macro-F1.
    """
    if len(y_val) == 0:
        default = RejectionThresholds(min_confidence=0.75, min_margin=0.15, background_label=background_label)
        return default, {"tuned": False, "reason": "empty_validation_split"}

    proba = classifier.predict_proba(x_val)
    conf_grid = (0.45, 0.55, 0.65, 0.75, 0.85)
    margin_grid = (0.05, 0.10, 0.15, 0.25)

    best_score = -1.0
    best_thresh = RejectionThresholds(min_confidence=0.75, min_margin=0.15, background_label=background_label)
    best_stats: dict[str, Any] = {}

    y_true_eff = ["UNKNOWN" if y == background_label else str(y) for y in y_val]
    has_bg = any(t == "UNKNOWN" for t in y_true_eff)
    pos_labels = sorted({t for t in y_true_eff if t != "UNKNOWN"})

    for conf in conf_grid:
        for margin in margin_grid:
            cand = RejectionThresholds(min_confidence=conf, min_margin=margin, background_label=background_label)
            preds = predict_with_rejection(proba, labels, cand)

            pos_f1 = (
                float(f1_score(y_true_eff, preds, labels=pos_labels, average="macro", zero_division=0))
                if pos_labels
                else 0.0
            )
            if has_bg:
                bg_idx = [i for i, t in enumerate(y_true_eff) if t == "UNKNOWN"]
                unk_rej = sum(1 for i in bg_idx if preds[i] == "UNKNOWN") / float(len(bg_idx))
            else:
                unk_rej = 1.0

            # Favor safe rejection slightly while keeping positive macro-F1 strong.
            combined = 0.65 * pos_f1 + 0.35 * unk_rej
            if combined > best_score:
                best_score = combined
                best_thresh = cand
                bg_count = sum(1 for t in y_true_eff if t == "UNKNOWN")
                tune_warnings: list[str] = []
                if has_bg and bg_count < 5:
                    tune_warnings.append(
                        f"Validation has only {bg_count} background sample(s); threshold may over-accept unseen noise."
                    )
                if conf == conf_grid[0] or margin == margin_grid[0]:
                    tune_warnings.append(
                        "Selected threshold sits at the permissive grid floor; verify false activations on live webcam."
                    )
                best_stats = {
                    "tuned": True,
                    "objective_score": round(combined, 4),
                    "positive_macro_f1": round(pos_f1, 4),
                    "unknown_rejection_rate": round(unk_rej, 4) if has_bg else None,
                    "min_confidence": conf,
                    "min_margin": margin,
                    "warnings": tune_warnings,
                }

    return best_thresh, best_stats


def evaluate_predictions(
    classifier: RandomForestClassifier,
    labels: list[str],
    x_eval: np.ndarray,
    y_eval: np.ndarray,
    thresholds: RejectionThresholds,
) -> dict[str, Any]:
    """Compute complete aggregate metrics for one split (validation OR test, kept separate)."""
    if len(y_eval) == 0:
        return {"sample_count": 0, "note": "empty_split"}

    proba = classifier.predict_proba(x_eval)
    y_true = [str(y) for y in y_eval]
    raw_preds = [labels[int(np.argmax(row))] for row in proba]
    gated_preds = predict_with_rejection(proba, labels, thresholds)

    # Top-1 and Top-3 raw accuracy.
    top1_hits = sum(1 for t, p in zip(y_true, raw_preds) if t == p)
    k = min(3, len(labels))
    top3_hits = 0
    for t, row in zip(y_true, proba):
        top_k = [labels[int(i)] for i in np.argsort(row)[::-1][:k]]
        if t in top_k:
            top3_hits += 1

    # Raw classification metrics across all classes present in labels.
    macro_f1_raw = float(f1_score(y_true, raw_preds, labels=labels, average="macro", zero_division=0))
    prec, rec, f1_per, sup = precision_recall_fscore_support(
        y_true, raw_preds, labels=labels, average=None, zero_division=0
    )
    per_class = {
        lbl: {
            "precision": round(float(p), 4),
            "recall": round(float(r), 4),
            "f1": round(float(f), 4),
            "support": int(s),
        }
        for lbl, p, r, f, s in zip(labels, prec, rec, f1_per, sup)
    }

    cm_raw = confusion_matrix(y_true, raw_preds, labels=labels).tolist()

    # Rejection-gated metrics: background counts as unrelated/unknown trial.
    bg = thresholds.background_label
    bg_indices = [i for i, t in enumerate(y_true) if t == bg]
    pos_indices = [i for i, t in enumerate(y_true) if t != bg]

    unk_rejected = sum(1 for i in bg_indices if gated_preds[i] == "UNKNOWN")
    pos_accepted_correct = sum(1 for i in pos_indices if gated_preds[i] == y_true[i])
    pos_false_reject = sum(1 for i in pos_indices if gated_preds[i] == "UNKNOWN")

    return {
        "sample_count": len(y_true),
        "labels_order": list(labels),
        "raw_top1_accuracy": round(top1_hits / len(y_true), 4),
        "raw_top3_accuracy": round(top3_hits / len(y_true), 4),
        "raw_macro_f1": round(macro_f1_raw, 4),
        "per_class": per_class,
        "confusion_matrix_raw": cm_raw,
        "rejection_gated": {
            "thresholds": {
                "min_confidence": thresholds.min_confidence,
                "min_margin": thresholds.min_margin,
                "background_label": bg,
            },
            "background_trials": len(bg_indices),
            "background_rejected": unk_rejected,
            "unknown_rejection_rate": round(unk_rejected / len(bg_indices), 4) if bg_indices else None,
            "positive_trials": len(pos_indices),
            "positive_accepted_correct": pos_accepted_correct,
            "positive_correct_rate": round(pos_accepted_correct / len(pos_indices), 4) if pos_indices else None,
            "positive_false_rejections": pos_false_reject,
        },
        "calibration_note": (
            "Random Forest probabilities are uncalibrated vote fractions. "
            "Thresholds were tuned on validation data; consider Platt/isotonic calibration "
            "once larger multi-signer datasets are collected."
        ),
    }
