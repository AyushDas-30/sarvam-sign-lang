"""Pydantic schemas for optional Sarvam expansion features (Phases 1-4)."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from src.sarvam.config import ActiveMode


class PrismCheckResult(BaseModel):
    """Advisory meaning-verification result from sarvam-prism (never overrides deterministic checks)."""

    status: Literal["ok", "needs_review", "unavailable", "disabled"]
    advisory: bool = True
    model: str
    intent: str | None = None
    confidence: float | None = None
    checks: dict[str, Any] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)
    latency_ms: float | None = None
    mode: ActiveMode


class DictateResult(BaseModel):
    """Raw transcript and polished text from Sarvam Dictate (never overwrites raw captions)."""

    request_id: str | None = None
    raw_transcript: str
    polished_text: str
    language_code: str
    degraded: str | None = None
    model: str
    duration_seconds: float
    mode: ActiveMode


class DocAIPageBlock(BaseModel):
    page: int
    text: str
    source_type: str = "parse"


class DocAIJobResult(BaseModel):
    job_id: str
    session_id: str
    filename: str
    status: Literal["pending", "running", "completed", "partially_completed", "failed", "rejected", "cancelled"]
    page_count: int = 0
    source_lang: str = "en-IN"
    pages: list[DocAIPageBlock] = Field(default_factory=list)
    extracted_text: str = ""
    warnings: list[str] = Field(default_factory=list)
    provider_notice: str = (
        "Document bytes were submitted for external Document AI parsing. "
        "Do not upload ID cards, student records, or private forms; provider-side deletion is not guaranteed."
    )
    mode: ActiveMode


class DocAIExplainResult(BaseModel):
    job_id: str
    source_excerpt: str
    plain_language: str
    translated_text: str
    target_lang: str
    warnings: list[str] = Field(default_factory=list)
    requires_confirmation: bool = True
    mode: ActiveMode


class FAQHit(BaseModel):
    id: str
    title: str
    category: str
    question: str
    answer: str
    citation: str
    score: float


class FAQSearchResult(BaseModel):
    query: str
    model: str
    abstained: bool
    reason: str | None = None
    threshold: float
    best_similarity: float | None = None
    scope_match_count: int = 0
    hits: list[FAQHit] = Field(default_factory=list)
    explanation: str | None = None
    warnings: list[str] = Field(default_factory=list)
    mode: ActiveMode
