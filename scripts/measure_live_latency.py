r"""Measure Phase 5 local vision/inference stage latency (cold & warm) on this machine.

Does NOT touch live Sarvam API credits and does NOT claim real human recognition accuracy.
Records actual feature-extraction, Random Forest inference, and decision-gate timings
using deterministic synthetic windows so hardware headroom can be verified cleanly.

Usage:
    .\.venv\Scripts\python.exe scripts\measure_live_latency.py --report models\reports\phase5_latency_report.json
"""

from __future__ import annotations

import argparse
import json
import platform
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.ml.bundle import load_model_bundle, save_model_bundle  # noqa: E402
from src.ml.train import expand_training_set, train_random_forest  # noqa: E402
from src.vision.features import extract_window_features, make_synthetic_frame_sequence  # noqa: E402
from src.vision.live import LiveVisionConfig, LiveVisionRunner  # noqa: E402


def _pct(values: list[float], q: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    idx = min(len(s) - 1, max(0, int(round(q * (len(s) - 1)))))
    return round(s[idx], 3)


def main() -> int:
    parser = argparse.ArgumentParser(description="Benchmark Phase 5 local inference latency.")
    parser.add_argument("--iterations", type=int, default=60)
    parser.add_argument("--report", type=Path, default=ROOT / "models" / "reports" / "phase5_latency_report.json")
    args = parser.parse_args()

    with tempfile.TemporaryDirectory(prefix="signsetu_lat_") as tmp:
        bdir = Path(tmp) / "bundle"
        classes = ("I", "NEED", "HELP", "YES", "NO", "BACKGROUND")
        windows, labels = [], []
        seed = 1
        for lbl in classes:
            for _ in range(3):
                seed += 1
                frames = make_synthetic_frame_sequence(lbl, num_frames=30, seed=seed)
                windows.append(extract_window_features(frames).features)
                labels.append(lbl)
        x_tr, y_tr = expand_training_set(windows, labels, augmentations_per_clip=1, seed=7)
        clf, ordered = train_random_forest(x_tr, y_tr, n_estimators=200, random_state=7)
        save_model_bundle(
            bdir,
            classifier=clf,
            labels=ordered,
            min_confidence=0.75,
            min_margin=0.15,
            evaluation_report={"note": "latency benchmark synthetic bundle"},
            is_synthetic_smoke_bundle=True,
        )
        bundle = load_model_bundle(bdir, allow_synthetic=True)

        runner = LiveVisionRunner(
            session_id="bench",
            bundle=bundle,
            config=LiveVisionConfig(send_preview=False),
        )
        seq = make_synthetic_frame_sequence("HELP", num_frames=30, seed=99)
        for f in seq[:-1]:
            runner.process_landmarks(f)

        # Cold single call (first warm-up of sklearn thread/predict path)
        t0 = time.perf_counter()
        runner.process_landmarks(seq[-1])
        cold_ms = round((time.perf_counter() - t0) * 1000.0, 3)

        # Warm steady-state iterations
        warm_ms: list[float] = []
        for i in range(args.iterations):
            frame = seq[i % len(seq)]
            frame_copy = type(frame)(
                timestamp_s=1.0 + (i + 1) * 0.033,
                frame_width=frame.frame_width,
                frame_height=frame.frame_height,
                left_hand=frame.left_hand,
                right_hand=frame.right_hand,
                pose=frame.pose,
                mirrored=False,
            )
            t1 = time.perf_counter()
            runner.process_landmarks(frame_copy)
            warm_ms.append((time.perf_counter() - t1) * 1000.0)

    median_ms = _pct(warm_ms, 0.50)
    p95_ms = _pct(warm_ms, 0.95)
    report = {
        "report_type": "phase5_local_stage_latency_benchmark",
        "disclaimer": (
            "Measures local feature extraction + Random Forest (200 trees) + GestureDecisionEngine "
            "using synthetic landmarks (excludes MediaPipe frame capture and live Sarvam cloud calls)."
        ),
        "hardware": {
            "platform": platform.platform(),
            "python": sys.version.split()[0],
            "processor": platform.processor(),
        },
        "sample_size_warm": args.iterations,
        "cold_first_window_ms": cold_ms,
        "warm_window_ms": {
            "median": median_ms,
            "p95": p95_ms,
            "min": round(min(warm_ms), 3),
            "max": round(max(warm_ms), 3),
        },
        "theoretical_max_inference_hz": round(1000.0 / median_ms, 2) if median_ms > 0 else None,
        "notes": [
            "End-to-end turn latency also includes live camera capture FPS, MediaPipe Tasks inference, ~250 ms stability gate, and Sarvam cloud draft/translate/TTS time.",
            "Measure full real end-to-end turn once live SARVAM_API_KEY and human camera capture are active.",
        ],
    }
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
