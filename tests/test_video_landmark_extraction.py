"""Regression checks for archived pilot MP4 extraction."""
from pathlib import Path
from unittest.mock import Mock

import cv2
import numpy as np
import pytest

from scripts.extract_video_landmarks import extract_recording, indexed_path, write_sample
from src.vision.features import extract_window_features, make_synthetic_frame_sequence
from src.vision.metadata import RecordingMetadata
from src.vision.recorder import load_feature_npz


def record(**changes):
    values = dict(
        clip_id="clip", recording_id="clip", label="HELP", signer_id="S01",
        session_id="sess01", frame_count=4, frame_width=6, frame_height=4,
        duration_seconds=1.2, fps=3.33, raw_file="clip.mp4", feature_file="clip.npz",
        training_consent_recorded=True, mirrored_preview=True,
    )
    values.update(changes)
    return RecordingMetadata(**values)


@pytest.mark.parametrize("mirrored_preview", [True, False])
def test_extraction_uses_capture_duration_and_mirrors_once(monkeypatch, mirrored_preview):
    frame = np.zeros((4, 6, 3), dtype=np.uint8)
    frame[:, 0] = 123
    capture = Mock()
    capture.isOpened.return_value = True
    capture.read.side_effect = [(True, frame)] * 4 + [(False, None)]
    monkeypatch.setattr(cv2, "VideoCapture", lambda *_: capture)
    extractor = Mock()
    landmarks = make_synthetic_frame_sequence("HELP", num_frames=4)

    def process(bgr, timestamp, *, mirrored):
        assert mirrored
        assert np.array_equal(bgr[:, -1], frame[:, 0])
        assert not bgr[:, 0].any()
        sample = landmarks.pop(0)
        sample.timestamp_s = timestamp
        return sample

    extractor.process_bgr.side_effect = process
    result = extract_recording(record(mirrored_preview=mirrored_preview), Path("clip.mp4"), extractor)
    assert result.features.shape == (30, 142)
    assert result.raw_frame_count == 4
    assert [call.args[1] for call in extractor.process_bgr.call_args_list] == pytest.approx([0, 0.4, 0.8, 1.2])
    capture.release.assert_called_once()


def test_truncated_video_releases_capture(monkeypatch):
    capture = Mock()
    capture.isOpened.return_value = True
    capture.read.return_value = (False, None)
    monkeypatch.setattr(cv2, "VideoCapture", lambda *_: capture)
    with pytest.raises(ValueError, match="Decoded 0 of 4"):
        extract_recording(record(), Path("clip.mp4"), Mock())
    capture.release.assert_called_once()


@pytest.mark.parametrize("name", ["../clip.mp4", "other/clip.mp4", r"other\clip.mp4", "clip.exe", "C:clip.mp4"])
def test_indexed_paths_reject_invalid_names(tmp_path, name):
    with pytest.raises(ValueError):
        indexed_path(tmp_path, name, ".mp4")


def test_sample_preserves_identity_and_requires_explicit_overwrite(tmp_path):
    path = tmp_path / "clip.npz"
    meta = record()
    result = extract_window_features(make_synthetic_frame_sequence("HELP"))
    info = write_sample(path, meta, result)
    assert info["accepted"]
    sample = load_feature_npz(path)
    assert sample["recording_id"] == meta.recording_id
    assert sample["signer_id"] == meta.signer_id
    assert sample["label"] == meta.label
    assert sample["detector_input"] == "mirrored_raw_v1"
    before = path.read_bytes()
    with pytest.raises(FileExistsError):
        write_sample(path, meta, result)
    assert path.read_bytes() == before
    assert write_sample(path, meta, result, overwrite=True)["shape_ok"]
    assert list(tmp_path.iterdir()) == [path]


def test_low_evidence_is_saved_but_rejected(tmp_path):
    path = tmp_path / "clip.npz"
    result = extract_window_features(make_synthetic_frame_sequence(
        "BACKGROUND", hide_left_hand=True, hide_right_hand=True
    ))
    info = write_sample(path, record(label="BACKGROUND"), result)
    assert not info["accepted"]
    assert not load_feature_npz(path)["accepted"]


def test_legacy_real_features_require_reextraction(tmp_path):
    from scripts.prepare_dataset import _verify_and_split
    from scripts.train_baseline import _validated_sample
    from src.vision.recorder import save_feature_npz
    meta = record()
    features = extract_window_features(make_synthetic_frame_sequence("HELP"))
    save_feature_npz(tmp_path / "clip.npz", features, label=meta.label,
        clip_id=meta.clip_id, recording_id=meta.recording_id,
        signer_id=meta.signer_id, session_id=meta.session_id)
    with pytest.raises(ValueError, match="Unverified detector orientation"):
        _validated_sample(meta, tmp_path)
    with pytest.raises(ValueError, match="Unverified detector orientation"):
        _verify_and_split([meta], tmp_path, is_synthetic=False)
    write_sample(tmp_path / "clip.npz", meta, features, overwrite=True)
    assert _validated_sample(meta, tmp_path)["detector_input"] == "mirrored_raw_v1"
