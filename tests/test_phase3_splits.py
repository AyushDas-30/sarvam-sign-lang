"""Phase 3 tests for metadata safety, consent checks, and signer-disjoint splits."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.ml.splits import split_by_signer, verify_split_disjointness
from src.vision.features import extract_window_features, make_synthetic_frame_sequence
from src.vision.metadata import (
    PILOT_LABELS,
    RecordingMetadata,
    validate_ready_for_training,
)
from src.vision.recorder import inspect_feature_sample, load_feature_npz, save_feature_npz


def _rec(clip_id: str, recording_id: str, label: str, signer: str, session: str, *, consent: bool = True, synthetic: bool = False) -> RecordingMetadata:
    return RecordingMetadata(
        clip_id=clip_id,
        recording_id=recording_id,
        label=label,
        signer_id=signer,
        session_id=session,
        training_consent_recorded=consent,
        synthetic=synthetic,
    )


def test_metadata_rejects_pii_and_path_traversal() -> None:
    with pytest.raises(ValueError):
        RecordingMetadata(
            clip_id="c1",
            recording_id="c1",
            label="HELP",
            signer_id="S01",
            session_id="sess01",
            notes="Contact student@example.com",
        )
    with pytest.raises(ValueError):
        RecordingMetadata(
            clip_id="c2",
            recording_id="c2",
            label="HELP",
            signer_id="S01",
            session_id="sess01",
            feature_file="../secret.npz",
        )


def test_consent_and_synthetic_gates() -> None:
    no_consent = _rec("c1", "c1", "I", "S01", "sess01", consent=False)
    with pytest.raises(ValueError, match="training_consent_recorded"):
        validate_ready_for_training([no_consent], allow_synthetic=False)

    syn = _rec("s1", "s1", "I", "SYN01", "sess01", consent=False, synthetic=True)
    with pytest.raises(ValueError, match="Synthetic"):
        validate_ready_for_training([syn], allow_synthetic=False)
    assert len(validate_ready_for_training([syn], allow_synthetic=True)) == 1


def test_split_3_signers_fully_disjoint() -> None:
    records = [
        _rec(f"{s}_{lbl}_{w}", f"{s}_{lbl}", lbl, s, "sess01")
        for s in ("S01", "S02", "S03")
        for lbl in PILOT_LABELS
        for w in ("w1", "w2")  # Two derivatives sharing same recording_id!
    ]
    split = split_by_signer(records)
    checks = verify_split_disjointness(split)
    assert split.strategy == "signer_disjoint_3way"
    assert split.unseen_signer_eval_available is True
    assert checks["zero_recording_leakage"] is True
    assert checks["zero_test_signer_leakage"] is True
    assert checks["val_signers_disjoint_from_train"] is True


def test_split_2_signers_reserves_unseen_test_signer() -> None:
    records = [
        _rec(f"S01_{sess}_{lbl}", f"S01_{sess}_{lbl}", lbl, "S01", sess)
        for sess in ("sess01", "sess02")
        for lbl in PILOT_LABELS
    ] + [
        _rec(f"S02_sess01_{lbl}", f"S02_sess01_{lbl}", lbl, "S02", "sess01")
        for lbl in PILOT_LABELS
    ]
    split = split_by_signer(records)
    checks = verify_split_disjointness(split)
    assert split.strategy == "signer_holdout_2way_session_val"
    assert split.unseen_signer_eval_available is True
    assert checks["zero_recording_leakage"] is True
    assert checks["zero_test_signer_leakage"] is True
    assert {r.signer_id for r in split.test} == {"S02"}
    assert {r.session_id for r in split.val} == {"sess02"}


def test_split_1_signer_marks_unseen_unavailable() -> None:
    records = [
        _rec(f"S01_{sess}_{lbl}", f"S01_{sess}_{lbl}", lbl, "S01", sess)
        for sess in ("sess01", "sess02", "sess03")
        for lbl in PILOT_LABELS
    ]
    split = split_by_signer(records)
    assert split.strategy == "session_holdout_1signer"
    assert split.unseen_signer_eval_available is False
    assert any("UNAVAILABLE" in w for w in split.warnings)
    assert verify_split_disjointness(split)["zero_recording_leakage"] is True


def test_split_1_signer_single_session_is_class_stratified() -> None:
    records = [
        _rec(f"S01_sess01_{lbl}_{i:02d}", f"S01_sess01_{lbl}_{i:02d}", lbl, "S01", "sess01")
        for lbl in PILOT_LABELS
        for i in range(5)
    ]
    split = split_by_signer(records)
    assert split.strategy == "session_holdout_1signer"
    assert split.unseen_signer_eval_available is False
    assert {r.label for r in split.train} == set(PILOT_LABELS)
    assert {r.label for r in split.val} == set(PILOT_LABELS)
    assert {r.label for r in split.test} == set(PILOT_LABELS)
    assert verify_split_disjointness(split)["zero_recording_leakage"] is True


def test_npz_save_load_and_inspect_roundtrip(tmp_path: Path) -> None:
    frames = make_synthetic_frame_sequence("HELP", num_frames=30, hide_right_hand=True, seed=11)
    res = extract_window_features(frames)
    npz_path = save_feature_npz(
        tmp_path / "sample.npz",
        res,
        label="HELP",
        clip_id="S01_sess01_HELP_001",
        recording_id="S01_sess01_HELP_001",
        signer_id="S01",
        session_id="sess01",
        synthetic=True,
    )
    loaded = load_feature_npz(npz_path)
    info = inspect_feature_sample(loaded)
    assert info["shape"] == [30, 142]
    assert info["shape_ok"] is True
    assert info["all_finite"] is True
    assert info["masks_zeroed_ok"] is True
    assert info["left_hand_valid_ratio"] == 1.0
    assert info["right_hand_valid_ratio"] == 0.0
