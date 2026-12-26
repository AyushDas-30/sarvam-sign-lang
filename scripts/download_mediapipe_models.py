r"""Download official MediaPipe Tasks model bundles into gitignored models/mediapipe/.

Usage:
    .\.venv\Scripts\python.exe scripts\download_mediapipe_models.py
"""

from __future__ import annotations

import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGET_DIR = ROOT / "models" / "mediapipe"

MODELS = {
    "hand_landmarker.task": (
        "https://storage.googleapis.com/mediapipe-models/hand_landmarker/"
        "hand_landmarker/float16/1/hand_landmarker.task"
    ),
    "pose_landmarker_lite.task": (
        "https://storage.googleapis.com/mediapipe-models/pose_landmarker/"
        "pose_landmarker_lite/float16/1/pose_landmarker_lite.task"
    ),
}


def main() -> int:
    TARGET_DIR.mkdir(parents=True, exist_ok=True)
    for filename, url in MODELS.items():
        dest = TARGET_DIR / filename
        if dest.is_file() and dest.stat().st_size > 100_000:
            print(f"Already exists: {dest} ({dest.stat().st_size / 1_048_576:.2f} MB)")
            continue
        print(f"Downloading {filename} ...")
        urllib.request.urlretrieve(url, dest)
        print(f"Saved: {dest} ({dest.stat().st_size / 1_048_576:.2f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
