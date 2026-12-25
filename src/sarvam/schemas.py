"""Pydantic schemas for Sarvam adapters and local service contracts."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

ModeType = Literal["live", "mock", "offline_demo"]


class DraftLLMOutput(BaseModel):
    """Strict schema expected from Sarvam 105B forward drafting (guide.md §4)."""

    model_config = ConfigDict(extra="forbid")

    sentence: str = Field(min_length=1, max_length=500)
    glosses: list[str] = Field(min_length=1)
    unsupported_concepts: list[str] = Field(default_factory=list)
    requires_confirmation: Literal[True] = True
    ambiguity_warnings: list[str] = Field(default_factory=list)


class ConceptLLMOutput(BaseModel):
    """Strict schema expected from Sarvam 105B reverse concept mapping."""

    model_config = ConfigDict(extra="forbid")

    clip_ids: list[str] = Field(default_factory=list)
    unsupported_spans: list[str] = Field(default_factory=list)
    negation_or_qualifier_risk: bool = False
    reason: str | None = None


class TranslationResult(BaseModel):
    source_text: str
    translated_text: str
    source_lang: str
    target_lang: str
    model: str
    bypassed: bool = False
    mode: ModeType = "mock"


class TTSResult(BaseModel):
    audio_base64: str
    mime_type: str = "audio/wav"
    language_code: str
    voice: str
    pace: float = 1.0
    model: str
    duration_ms: int | None = None
    cache_hit: bool = False
    mode: ModeType = "mock"


class STTResult(BaseModel):
    transcript: str
    detected_language: str
    stt_mode: str = "transcribe"
    model: str
    duration_seconds: float
    mode: ModeType = "mock"


class ResolvedClip(BaseModel):
    clip_id: str
    gloss: str
    asset_path: str
    attribution: str | None = None


class ConceptLookupResult(BaseModel):
    caption: str
    vocabulary_version: str
    clips: list[ResolvedClip] = Field(default_factory=list)
    unsupported_spans: list[str] = Field(default_factory=list)
    show_caption_only: bool = False
    reason: str | None = None
    mode: ModeType = "mock"


class UsageEvent(BaseModel):
    """Safe telemetry record — NEVER contains credentials, message text, or transcripts."""

    service: str
    model: str
    latency_ms: float
    status: str
    mode: ModeType
    cache_hit: bool = False
    input_units: int | None = None
