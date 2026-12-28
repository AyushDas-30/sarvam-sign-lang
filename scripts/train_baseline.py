r"""Train and evaluate the Phase 4 Random Forest baseline and save a versioned model bundle.

Usage (real consented recordings):
    .\.venv\Scripts\python.exe scripts\train_baseline.py --metadata data\raw\recordings_index.json --landmarks-dir data\landmarks --bundle-dir models\current

Usage (pipeline dry-run with clearly labeled synthetic data; keeps models/current/ empty!):
    .\.venv\Scripts\python.exe scripts\train_baseline.py --synthetic-dry-run --report models\reports\phase4_synthetic_dryrun_report.json
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.ml.bundle import load_model_bundle, save_model_bundle  # noqa: E402
from src.ml.splits import split_by_signer  # noqa: E402
from src.ml.train import (  # noqa: E402
    evaluate_predictions,
    expand_training_set,
    pool_dataset,
    train_random_forest,
    tune_rejection_thresholds,
)
from src.vision.features import (  # noqa: E402
    FEATURE_VERSION,
    extract_window_features,
    make_synthetic_frame_sequence,
)
from src.vision.metadata import (  # noqa: E402
    ALLOWED_PHASE3_LABELS,
    RecordingMetadata,
    load_recordings_metadata,
    validate_ready_for_training,
)
from src.vision.extractor import DETECTOR_INPUT_CONTRACT
from src.vision.recorder import inspect_feature_sample, load_feature_npz, save_feature_npz  # noqa: E402


def _make_synthetic_pilot(tmp_dir: Path) -> tuple[list[RecordingMetadata], Path]:
    """Generate deterministic multi-signer synthetic clips for pipeline verification ONLY."""
    records: list[RecordingMetadata] = []
    seed = 500
    for signer in ("SYN_S01", "SYN_S02", "SYN_S03"):
        for session in ("sess01", "sess02"):
            for label in ALLOWED_PHASE3_LABELS:
                for rep in range(3):  # 3 reps * 2 sessions * 6 classes = 36 per signer, 108 total
                    seed += 1
                    clip_id = f"{signer}_{session}_{label}_{rep}_{seed}"
                    frames = make_synthetic_frame_sequence(
                        label,
                        seed=seed,
                        hide_left_hand=(label == "BACKGROUND" and rep == 2),
                    )
                    res = extract_window_features(frames)
                    npz_path = tmp_dir / f"{clip_id}.npz"
                    save_feature_npz(
                        npz_path,
                        res,
                        label=label,
                        clip_id=clip_id,
                        recording_id=clip_id,
                        signer_id=signer,
                        session_id=session,
                        synthetic=True,
                    )
                    records.append(
                        RecordingMetadata(
                            clip_id=clip_id,
                            recording_id=clip_id,
                            label=label,
                            background_subtype="idle" if label == "BACKGROUND" else None,
                            signer_id=signer,
                            session_id=session,
                            reference_source="synthetic_dry_run_only",
                            variant="synthetic",
                            fps=30.0,
                            frame_count=len(frames),
                            duration_seconds=1.0,
                            feature_version=FEATURE_VERSION,
                            feature_file=npz_path.name,
                            synthetic=True,
                        )
                    )
    return records, tmp_dir


def _validated_sample(rec: RecordingMetadata, landmarks_dir: Path):
    if not rec.feature_file:
        raise ValueError("Missing indexed feature file")
    root = landmarks_dir.resolve()
    path = (root / rec.feature_file).resolve()
    if not path.is_relative_to(root):
        raise ValueError("Feature path escapes dataset")
    sample = load_feature_npz(path)
    if not rec.synthetic and sample["detector_input"] != DETECTOR_INPUT_CONTRACT:
        raise ValueError("Unverified detector orientation: re-extract all indexed raw videos before training.")
    for field in ("clip_id", "recording_id", "signer_id", "session_id", "label", "synthetic", "feature_version"):
        if sample[field] != getattr(rec, field):
            raise ValueError(f"Feature metadata mismatch: {field}")
    if sample["feature_version"] != FEATURE_VERSION:
        raise ValueError("Incompatible feature version")
    info = inspect_feature_sample(sample)
    if not (info["shape_ok"] and info["all_finite"] and info["masks_zeroed_ok"]):
        raise ValueError("Feature integrity check failed")
    return sample


def _load_windows(records: list[RecordingMetadata], landmarks_dir: Path) -> tuple[list[np.ndarray], list[str]]:
    samples = [(r, _validated_sample(r, landmarks_dir)) for r in records]
    return ([np.asarray(s["features"], dtype=np.float32) for r, s in samples if s["accepted"]],
            [r.label for r, s in samples if s["accepted"]])


def run_training_pipeline(
    records: list[RecordingMetadata],
    landmarks_dir: Path,
    bundle_dir: Path,
    *,
    is_synthetic: bool,
    augmentations_per_clip: int = 2,
    n_estimators: int = 200,
    bundle_version: str = "0.1.0",
) -> dict[str, Any]:
    # Keep the quality gate fixed, split the usable recordings before augmentation.
    # Rejected clips remain in the source index and are counted in the report.
    usable = [r for r in records if _validated_sample(r, landmarks_dir)["accepted"]]
    split = split_by_signer(usable)
    train_w, train_y = _load_windows(split.train, landmarks_dir)
    val_w, val_y = _load_windows(split.val, landmarks_dir)
    test_w, test_y = _load_windows(split.test, landmarks_dir)

    if not train_w:
        raise RuntimeError("Training split has zero valid feature windows.")

    x_train, y_train_arr = expand_training_set(
        train_w,
        train_y,
        augmentations_per_clip=augmentations_per_clip,
    )
    x_val = pool_dataset(val_w) if val_w else np.zeros((0, 710), dtype=np.float32)
    y_val_arr = np.asarray(val_y)
    x_test = pool_dataset(test_w) if test_w else np.zeros((0, 710), dtype=np.float32)
    y_test_arr = np.asarray(test_y)

    clf, ordered_labels = train_random_forest(x_train, y_train_arr, n_estimators=n_estimators)
    thresholds, tuning_info = tune_rejection_thresholds(clf, ordered_labels, x_val, y_val_arr)

    val_metrics = evaluate_predictions(clf, ordered_labels, x_val, y_val_arr, thresholds)
    test_metrics = evaluate_predictions(clf, ordered_labels, x_test, y_test_arr, thresholds)

    # Include rejected positive clips from the held-out session as failures
    # when reporting end-to-end clip acceptance (not just classifier accuracy).
    holdout_sessions = {(r.signer_id, r.session_id) for r in split.test}
    session_holdout = not any((r.signer_id, r.session_id) in holdout_sessions for r in split.train + split.val)
    holdout = [r for r in records if (r.signer_id, r.session_id) in holdout_sessions] if session_holdout else split.test
    all_positive = sum(r.label != "BACKGROUND" for r in holdout)
    correct = test_metrics.get("rejection_gated", {}).get("positive_accepted_correct", 0)
    report: dict[str, Any] = {
        "input_recordings": len(records),
        "usable_recordings": len(usable),
        "rejected_low_evidence": len(records) - len(usable),
        "holdout_quality_gate": {
            "session_or_signer_holdout": session_holdout,
            "indexed_clips": len(holdout),
            "usable_clips": len(split.test),
            "positive_trials": all_positive,
            "positive_correct_after_quality_and_classifier_gates": correct,
            "positive_correct_rate": round(correct / all_positive, 4) if all_positive else None,
        },
        "report_type": "synthetic_phase4_dry_run" if is_synthetic else "real_phase4_baseline",
        "disclaimer": (
            "Synthetic dry-run ONLY — verifies training, rejection tuning, bundle packaging, "
            "and compatibility checks. NOT real human ISL accuracy and NOT deployed to models/current/."
            if is_synthetic
            else "Real baseline metrics on consented recordings. Keep val and test splits strictly separate."
        ),
        "model_type": "random_forest_baseline",
        "bundle_version": bundle_version,
        "feature_version": FEATURE_VERSION,
        "augmentations_per_train_clip": augmentations_per_clip,
        "train_rows_after_augmentation": int(x_train.shape[0]),
        "labels_order": ordered_labels,
        "split_summary": split.summary(),
        "threshold_tuning": tuning_info,
        "validation_metrics": val_metrics,
        "final_test_metrics": test_metrics,
        "temporal_alternative_decision": (
            "PyTorch GRU / 1D CNN deferred until real human pilot confusion matrix shows "
            "sequence or direction errors dominating the Random Forest baseline."
        ),
    }

    save_model_bundle(
        bundle_dir,
        classifier=clf,
        labels=ordered_labels,
        min_confidence=thresholds.min_confidence,
        min_margin=thresholds.min_margin,
        evaluation_report={
            "report_type": report["report_type"],
            "unseen_signer_eval_available": split.unseen_signer_eval_available,
            "val_raw_macro_f1": val_metrics.get("raw_macro_f1"),
            "test_raw_macro_f1": test_metrics.get("raw_macro_f1"),
            "test_unknown_rejection_rate": (
                test_metrics.get("rejection_gated", {}).get("unknown_rejection_rate")
                if isinstance(test_metrics.get("rejection_gated"), dict)
                else None
            ),
        },
        bundle_version=bundle_version,
        background_label=thresholds.background_label,
        is_synthetic_smoke_bundle=is_synthetic,
    )

    # Reload round-trip sanity check right after saving.
    reloaded = load_model_bundle(bundle_dir, allow_synthetic=is_synthetic)
    report["bundle_reload_verified"] = reloaded.labels == ordered_labels
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Train and evaluate SignSetu Phase 4 baseline.")
    parser.add_argument("--metadata", type=Path, default=ROOT / "data" / "raw" / "recordings_index.json")
    parser.add_argument("--landmarks-dir", type=Path, default=ROOT / "data" / "landmarks")
    parser.add_argument("--bundle-dir", type=Path, default=ROOT / "models" / "current")
    parser.add_argument("--report", type=Path, default=ROOT / "models" / "reports" / "phase4_baseline_report.json")
    parser.add_argument("--augmentations", type=int, default=2)
    parser.add_argument("--estimators", type=int, default=200)
    parser.add_argument("--bundle-version", default="0.1.0")
    parser.add_argument("--synthetic-dry-run", action="store_true")
    args = parser.parse_args()

    if args.synthetic_dry_run:
        with tempfile.TemporaryDirectory(prefix="signsetu_p4_") as tmp:
            tmp_dir = Path(tmp)
            records, landmarks_dir = _make_synthetic_pilot(tmp_dir / "landmarks")
            records = validate_ready_for_training(records, allow_synthetic=True)
            report = run_training_pipeline(
                records,
                landmarks_dir,
                tmp_dir / "bundle",
                is_synthetic=True,
                augmentations_per_clip=args.augmentations,
                n_estimators=min(args.estimators, 100),
                bundle_version=f"{args.bundle_version}-synthetic",
            )
            args.report.parent.mkdir(parents=True, exist_ok=True)
            args.report.write_text(json.dumps(report, indent=2), encoding="utf-8")
            print(json.dumps(report, indent=2))
            return 0

    if not args.metadata.exists():
        print(
            f"Metadata file not found: {args.metadata}. Record consented pilot clips first (Phase 3) "
            "or run with --synthetic-dry-run.",
            file=sys.stderr,
        )
        return 2

    records = validate_ready_for_training(load_recordings_metadata(args.metadata), allow_synthetic=False)
    report = run_training_pipeline(
        records,
        args.landmarks_dir,
        args.bundle_dir,
        is_synthetic=False,
        augmentations_per_clip=args.augmentations,
        n_estimators=args.estimators,
        bundle_version=args.bundle_version,
    )
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
