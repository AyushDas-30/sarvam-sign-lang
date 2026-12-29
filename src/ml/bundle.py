"""Versioned model bundle packaging and strict compatibility loader (guide.md §5)."""

from __future__ import annotations

import json
import base64
import gzip
import io
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import numpy as np

from src.vision.features import (
    DEFAULT_WINDOW_DURATION_S,
    FEATURE_VERSION,
    FOREST_FEATURE_DIM,
    TOTAL_FEATURE_DIM,
    WINDOW_STEPS,
    pool_forest_features,
)

BUNDLE_SCHEMA_VERSION = "1.0.0"
DEFAULT_BACKGROUND_LABEL = "BACKGROUND"


class IncompatibleBundleError(ValueError):
    """Raised when a model bundle is corrupt, missing metadata, or incompatible."""


@dataclass
class ModelBundle:
    classifier: Any
    metadata: dict[str, Any]

    @property
    def labels(self) -> list[str]:
        return list(self.metadata["labels"])

    @property
    def positive_labels(self) -> list[str]:
        bg = self.background_label
        return [lbl for lbl in self.labels if lbl != bg]

    @property
    def background_label(self) -> str:
        return str(self.metadata.get("thresholds", {}).get("background_label", DEFAULT_BACKGROUND_LABEL))

    @property
    def min_confidence(self) -> float:
        return float(self.metadata["thresholds"]["min_confidence"])

    @property
    def min_margin(self) -> float:
        return float(self.metadata["thresholds"]["min_margin"])

    @property
    def is_synthetic(self) -> bool:
        return bool(self.metadata.get("is_synthetic_smoke_bundle", False))

    def predict_window_proba(self, window_30x142: np.ndarray) -> dict[str, float]:
        """Pool a `(30, 142)` window and return finite class probabilities keyed by label."""
        pooled = pool_forest_features(window_30x142).reshape(1, -1)
        if pooled.shape[1] != FOREST_FEATURE_DIM:
            raise IncompatibleBundleError(
                f"Expected pooled feature dim {FOREST_FEATURE_DIM}, got {pooled.shape[1]}."
            )
        probs = np.asarray(self.classifier.predict_proba(pooled)[0], dtype=np.float64)
        if probs.shape[0] != len(self.labels) or not np.all(np.isfinite(probs)):
            raise IncompatibleBundleError("Classifier returned invalid probability vector.")
        return {label: float(p) for label, p in zip(self.labels, probs)}


def _collect_dependency_versions() -> dict[str, str]:
    versions: dict[str, str] = {"python": sys.version.split()[0], "numpy": np.__version__, "joblib": joblib.__version__}
    try:
        import sklearn

        versions["scikit-learn"] = sklearn.__version__
    except ImportError:
        versions["scikit-learn"] = "missing"
    return versions


def save_model_bundle(
    bundle_dir: Path,
    *,
    classifier: Any,
    labels: list[str],
    min_confidence: float,
    min_margin: float,
    evaluation_report: dict[str, Any],
    bundle_version: str = "0.1.0",
    model_type: str = "random_forest_baseline",
    background_label: str = DEFAULT_BACKGROUND_LABEL,
    window_duration_seconds: float = DEFAULT_WINDOW_DURATION_S,
    is_synthetic_smoke_bundle: bool = False,
) -> Path:
    """Save weights and complete compatibility metadata together."""
    cls_labels = [str(c) for c in getattr(classifier, "classes_", [])]
    if cls_labels != list(labels):
        raise ValueError(f"Label order mismatch: metadata={labels} vs classifier.classes_={cls_labels}")

    bundle_dir.mkdir(parents=True, exist_ok=True)
    weights_path = bundle_dir / "model.joblib"
    metadata_path = bundle_dir / "metadata.json"

    joblib.dump(classifier, weights_path)

    metadata: dict[str, Any] = {
        "bundle_schema_version": BUNDLE_SCHEMA_VERSION,
        "bundle_version": bundle_version,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "model_type": model_type,
        "labels": list(labels),
        "feature_version": FEATURE_VERSION,
        "window_steps": WINDOW_STEPS,
        "per_step_dim": TOTAL_FEATURE_DIM,
        "forest_feature_dim": FOREST_FEATURE_DIM,
        "window_duration_seconds": float(window_duration_seconds),
        "preprocessing": {
            "pooling": "mean,std,early_0_10,middle_10_20,late_20_30",
            "mirrored_augmentation_used": False,
            "invalid_slots_zeroed": True,
        },
        "thresholds": {
            "min_confidence": round(float(min_confidence), 4),
            "min_margin": round(float(min_margin), 4),
            "background_label": background_label,
        },
        "dependency_versions": _collect_dependency_versions(),
        "is_synthetic_smoke_bundle": bool(is_synthetic_smoke_bundle),
        "weights_file": weights_path.name,
        "evaluation_summary": evaluation_report,
    }
    metadata_path.write_text(json.dumps(metadata, indent=2, ensure_ascii=False), encoding="utf-8")
    return bundle_dir


def load_model_bundle(bundle_dir: Path, *, allow_synthetic: bool = False) -> ModelBundle:
    """Load a versioned model bundle and refuse any incompatible or unverified artifact."""
    metadata_path = bundle_dir / "metadata.json"
    if not metadata_path.is_file():
        raise IncompatibleBundleError(f"Missing bundle metadata at {metadata_path}.")

    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    if metadata.get("feature_version") != FEATURE_VERSION:
        raise IncompatibleBundleError(
            f"Incompatible feature_version: bundle={metadata.get('feature_version')!r}, runtime={FEATURE_VERSION!r}."
        )
    if int(metadata.get("window_steps", -1)) != WINDOW_STEPS:
        raise IncompatibleBundleError(
            f"Incompatible window_steps: bundle={metadata.get('window_steps')!r}, runtime={WINDOW_STEPS!r}."
        )
    if int(metadata.get("per_step_dim", -1)) != TOTAL_FEATURE_DIM:
        raise IncompatibleBundleError(
            f"Incompatible per_step_dim: bundle={metadata.get('per_step_dim')!r}, runtime={TOTAL_FEATURE_DIM!r}."
        )
    if int(metadata.get("forest_feature_dim", -1)) != FOREST_FEATURE_DIM:
        raise IncompatibleBundleError(
            f"Incompatible forest_feature_dim: bundle={metadata.get('forest_feature_dim')!r}, runtime={FOREST_FEATURE_DIM!r}."
        )
    if metadata.get("is_synthetic_smoke_bundle") and not allow_synthetic:
        raise IncompatibleBundleError(
            "Refusing to load synthetic dry-run smoke bundle for real recognition."
        )

    weights_name = str(metadata.get("weights_file", "model.joblib"))
    weights_path = (bundle_dir / weights_name).resolve()
    try:
        weights_path.relative_to(bundle_dir.resolve())
    except ValueError as exc:
        raise IncompatibleBundleError("Bundle weights_file escapes bundle directory.") from exc
    # A deployment can provision a private text secret rather than baking
    # weights into a public image/repository. Only trusted operator files are loaded.
    encoded_path = weights_path.with_suffix(weights_path.suffix + ".gz.b64")
    if not weights_path.is_file() and not encoded_path.is_file():
        raise IncompatibleBundleError("Missing private model weights. Manual selection remains available.")

    labels = list(metadata.get("labels", []))
    if not labels:
        raise IncompatibleBundleError("Bundle metadata contains no labels.")

    thresholds = metadata.get("thresholds", {})
    if "min_confidence" not in thresholds or "min_margin" not in thresholds:
        raise IncompatibleBundleError("Bundle metadata is missing validation-tuned rejection thresholds.")

    if weights_path.is_file():
        classifier = joblib.load(weights_path)
    else:
        try:
            if encoded_path.stat().st_size > 8 * 1024 * 1024:
                raise ValueError("Encoded secret too large")
            encoded = base64.b64decode(encoded_path.read_bytes().strip(), validate=True)
            with gzip.GzipFile(fileobj=io.BytesIO(encoded)) as compressed:
                raw = compressed.read(16 * 1024 * 1024 + 1)
            if len(raw) > 16 * 1024 * 1024:
                raise ValueError("Decompressed model too large")
            classifier = joblib.load(io.BytesIO(raw))
        except Exception as exc:
            raise IncompatibleBundleError("Private encoded model cannot be loaded.") from exc
    cls_labels = [str(c) for c in getattr(classifier, "classes_", [])]
    if cls_labels != labels:
        raise IncompatibleBundleError(
            f"Label order mismatch inside bundle: metadata={labels} vs classifier={cls_labels}."
        )

    return ModelBundle(classifier=classifier, metadata=metadata)
