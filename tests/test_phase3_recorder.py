"""Unit tests for recorder backend fallback, canonical detector extraction, and read-failure guards."""

from __future__ import annotations

import sys
import types
from pathlib import Path

import numpy as np
import pytest

from src.vision.features import RawFrameLandmarks, make_synthetic_frame_sequence
from src.vision.recorder import _backend_candidates, open_camera_stream, record_clip_from_camera


class _FakeCapture:
    def __init__(self, *, opened: bool, frames: list[tuple[bool, np.ndarray | None]], read_delay_s: float = 0.0) -> None:
        self._opened = opened
        self._frames = list(frames)
        self._read_delay_s = read_delay_s
        self.released = False
        self.props: list[tuple[int, float]] = []

    def isOpened(self) -> bool:
        return self._opened

    def set(self, prop_id: int, value: float) -> bool:
        self.props.append((prop_id, value))
        return True

    def read(self) -> tuple[bool, np.ndarray | None]:
        if self._read_delay_s > 0:
            import time

            time.sleep(self._read_delay_s)
        if not self._frames:
            return False, None
        return self._frames.pop(0)

    def release(self) -> None:
        self.released = True


class _FakeWriter:
    def __init__(self, path: str, fourcc: int, fps: float, size: tuple[int, int]) -> None:
        self.path = Path(path)
        self.frames_written = 0
        self.released = False
        self.path.write_bytes(b"fake")

    def write(self, frame: np.ndarray) -> None:
        self.frames_written += 1

    def release(self) -> None:
        self.released = True


def _install_fake_cv2(monkeypatch: pytest.MonkeyPatch, cap_factory) -> None:
    fake_cv2 = types.SimpleNamespace(
        CAP_DSHOW=700,
        CAP_MSMF=1400,
        CAP_PROP_FRAME_WIDTH=3,
        CAP_PROP_FRAME_HEIGHT=4,
        VideoCapture=cap_factory,
        VideoWriter=_FakeWriter,
        VideoWriter_fourcc=lambda *chars: 0,
        flip=lambda frame, mode: frame[:, ::-1, :].copy(),
        putText=lambda *args, **kwargs: None,
        imshow=lambda *args, **kwargs: None,
        waitKey=lambda *args, **kwargs: 0xFF,
        destroyAllWindows=lambda: None,
        FONT_HERSHEY_SIMPLEX=0,
    )
    monkeypatch.setitem(sys.modules, "cv2", fake_cv2)


def test_backend_candidates_order_and_validation(monkeypatch: pytest.MonkeyPatch) -> None:
    _install_fake_cv2(monkeypatch, lambda *args: None)
    auto = _backend_candidates("auto")
    assert [name for name, _ in auto] == ["dshow", "msmf", "default"]
    assert [name for name, _ in _backend_candidates("dshow")] == ["dshow"]
    assert [name for name, _ in _backend_candidates("msmf")] == ["msmf"]
    with pytest.raises(ValueError, match="Unsupported camera_backend"):
        _backend_candidates("bogus")


def test_open_camera_stream_falls_back_when_first_backend_opens_but_fails_read(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    frame = np.zeros((480, 640, 3), dtype=np.uint8)
    created: list[tuple[tuple, _FakeCapture]] = []

    def factory(*args):
        if args == (0, 700):
            # Simulate backend that opens (isOpened=True) but fails every read() like MSMF -1072873822.
            cap = _FakeCapture(opened=True, frames=[(False, None)] * 10)
        elif args == (0, 1400):
            cap = _FakeCapture(opened=True, frames=[(True, frame)] * 3)
        else:
            cap = _FakeCapture(opened=False, frames=[])
        created.append((args, cap))
        return cap

    _install_fake_cv2(monkeypatch, factory)
    cap, backend_name = open_camera_stream(camera_index=0, camera_backend="auto")
    assert backend_name == "msmf"
    assert created[0][1].released is True  # Failed backend released cleanly
    assert cap is created[1][1]
    assert cap.released is False


@pytest.mark.parametrize("mirrored_preview", [True, False])
def test_record_clip_uses_canonical_detector_frame_and_keeps_shared_cap_open(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    mirrored_preview: bool,
) -> None:
    # Left half is value 10, right half is value 200 so flipping is immediately detectable.
    frame = np.zeros((48, 64, 3), dtype=np.uint8)
    frame[:, :32, :] = 10
    frame[:, 32:, :] = 200

    synth_frames = make_synthetic_frame_sequence("HELP", num_frames=10, fps=30.0, seed=42)
    seen_calls: list[tuple[int, bool]] = []

    class _FakeExtractor:
        def process_bgr(self, frame_bgr: np.ndarray, timestamp_s: float, *, mirrored: bool = False) -> RawFrameLandmarks:
            seen_calls.append((int(frame_bgr[0, 0, 0]), mirrored))
            idx = min(len(seen_calls) - 1, len(synth_frames) - 1)
            ref = synth_frames[idx]
            return RawFrameLandmarks(
                timestamp_s=timestamp_s,
                frame_width=frame_bgr.shape[1],
                frame_height=frame_bgr.shape[0],
                left_hand=ref.left_hand,
                right_hand=ref.right_hand,
                pose=ref.pose,
                mirrored=mirrored,
            )

    _install_fake_cv2(monkeypatch, lambda *args: None)
    shared_cap = _FakeCapture(opened=True, frames=[(True, frame)] * 40, read_delay_s=0.025)

    meta, result = record_clip_from_camera(
        extractor=_FakeExtractor(),
        clip_id="S01_sess01_HELP_test",
        label="HELP",
        signer_id="S01",
        session_id="sess01",
        raw_dir=tmp_path / "raw",
        landmarks_dir=tmp_path / "landmarks",
        duration_seconds=0.15,
        warmup_seconds=0.0,
        mirrored_preview=mirrored_preview,
        training_consent_recorded=True,
        show_preview=False,
        cap=shared_cap,
    )

    assert len(seen_calls) >= 1
    assert all(px == 200 and mirrored is True for px, mirrored in seen_calls)
    assert shared_cap.released is False
    assert (tmp_path / "landmarks" / f"{meta.clip_id}.npz").is_file()
    assert meta.mirrored_preview is mirrored_preview
    assert result.features.shape == (30, 142)


def test_record_clip_aborts_on_repeated_read_failures_without_saving_empty_clip(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    class _FailExtractor:
        def process_bgr(self, *args, **kwargs):
            raise AssertionError("Extractor should not be called when reads fail")

    _install_fake_cv2(monkeypatch, lambda *args: None)
    broken_cap = _FakeCapture(opened=True, frames=[(False, None)] * 10)

    with pytest.raises(RuntimeError, match="stopped returning frames"):
        record_clip_from_camera(
            extractor=_FailExtractor(),
            clip_id="S01_sess01_HELP_broken",
            label="HELP",
            signer_id="S01",
            session_id="sess01",
            raw_dir=tmp_path / "raw",
            landmarks_dir=tmp_path / "landmarks",
            duration_seconds=0.5,
            warmup_seconds=0.5,
            show_preview=False,
            cap=broken_cap,
            max_consecutive_failures=3,
        )

    assert not (tmp_path / "landmarks" / "S01_sess01_HELP_broken.npz").exists()
    assert not (tmp_path / "raw" / "S01_sess01_HELP_broken.mp4").exists()
