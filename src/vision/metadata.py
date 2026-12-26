"""Public-safe metadata schemas for Phase 3 sign recordings and verification."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

PILOT_LABELS = ("I", "NEED", "HELP", "YES", "NO")
BACKGROUND_LABEL = "BACKGROUND"
ALLOWED_PHASE3_LABELS = PILOT_LABELS + (BACKGROUND_LABEL,)
BACKGROUND_SUBTYPES = (
    "idle",
    "random_movement",
    "unrelated_gesture",
    "transition",
    "partial_hands",
)

_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")


def _reject_pii(value: str | None, field_name: str) -> str | None:
    if value is None:
        return None
    if _EMAIL_RE.search(value):
        raise ValueError(f"Field '{field_name}' must not contain email addresses or private contact info.")
    return value


class RecordingMetadata(BaseModel):
    """Non-identifying metadata for one isolated recording (raw media stays gitignored)."""

    model_config = ConfigDict(extra="forbid")

    clip_id: str = Field(min_length=1, max_length=128)
    recording_id: str = Field(min_length=1, max_length=128)
    label: str = Field(min_length=1, max_length=64)
    background_subtype: Optional[Literal["idle", "random_movement", "unrelated_gesture", "transition", "partial_hands"]] = None
    signer_id: str = Field(min_length=1, max_length=32, description="Anonymous ID such as S01, S02.")
    session_id: str = Field(min_length=1, max_length=64)
    reference_source: str = Field(default="unverified_placeholder", max_length=200)
    variant: str = Field(default="unverified", max_length=100)
    reviewer: Optional[str] = Field(default=None, max_length=100)
    orientation: str = Field(default="front", max_length=32)
    lighting: str = Field(default="unknown", max_length=64)
    fps: float = Field(gt=0, le=240, default=30.0)
    frame_width: int = Field(gt=0, default=640)
    frame_height: int = Field(gt=0, default=480)
    mirrored_preview: bool = True
    duration_seconds: float = Field(gt=0, default=1.0)
    frame_count: int = Field(ge=0, default=0)
    training_consent_recorded: bool = False
    public_clip_rights_cleared: bool = False
    weight_redistribution_cleared: bool = False
    feature_version: str = "1.0.0"
    feature_file: Optional[str] = None
    raw_file: Optional[str] = None
    synthetic: bool = False
    notes: Optional[str] = Field(default=None, max_length=300)

    @field_validator("label")
    @classmethod
    def normalize_label(cls, v: str) -> str:
        norm = v.strip().upper().replace(" ", "_")
        if not norm:
            raise ValueError("label cannot be empty")
        return norm

    @field_validator("signer_id", "notes", "reference_source", "reviewer")
    @classmethod
    def check_no_email(cls, v: str | None, info) -> str | None:  # type: ignore[no-untyped-def]
        return _reject_pii(v, info.field_name)

    @field_validator("feature_file", "raw_file")
    @classmethod
    def check_relative_safe_path(cls, v: str | None) -> str | None:
        if v is None:
            return None
        p = Path(v)
        if p.is_absolute() or ".." in p.parts:
            raise ValueError("Metadata file paths must be relative and must not contain '..'.")
        return v


def validate_ready_for_training(records: list[RecordingMetadata], *, allow_synthetic: bool = False) -> list[RecordingMetadata]:
    """Filter/validate recordings allowed in dataset preparation (blocks missing consent)."""
    accepted: list[RecordingMetadata] = []
    for rec in records:
        if rec.synthetic and not allow_synthetic:
            raise ValueError(f"Synthetic record '{rec.clip_id}' blocked when allow_synthetic=False.")
        if not rec.synthetic and not rec.training_consent_recorded:
            raise ValueError(
                f"Recording '{rec.clip_id}' is missing training_consent_recorded=True. "
                "Keep private consent records in data/private/ and mark the flag only after consent."
            )
        accepted.append(rec)
    return accepted


def load_recordings_metadata(path: Path) -> list[RecordingMetadata]:
    """Load a JSON list (or {'records': [...]}) of RecordingMetadata entries."""
    raw = json.loads(path.read_text(encoding="utf-8"))
    items = raw["records"] if isinstance(raw, dict) and "records" in raw else raw
    if not isinstance(items, list):
        raise ValueError("Recordings metadata JSON must be a list or contain a 'records' list.")
    return [RecordingMetadata.model_validate(item) for item in items]


def save_recordings_metadata(path: Path, records: list[RecordingMetadata]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema_version": "1.0.0",
        "records": [r.model_dump(mode="json") for r in records],
    }
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
