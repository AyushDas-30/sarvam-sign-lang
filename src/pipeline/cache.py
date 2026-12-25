"""Session-scoped in-memory caches (never shared across sessions, cleared on DELETE /session)."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Any


def _stable_key(payload: dict[str, Any]) -> str:
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def make_draft_cache_key(
    *,
    glosses: list[str],
    context: str | None,
    target_lang: str,
    prompt_version: str,
    llm_model: str,
    translate_model: str,
    formal: bool,
) -> str:
    return _stable_key(
        {
            "kind": "draft",
            "glosses": list(glosses),
            "context": context or "",
            "target_lang": target_lang,
            "prompt_version": prompt_version,
            "llm_model": llm_model,
            "translate_model": translate_model,
            "formal": formal,
        }
    )


def make_audio_cache_key(
    *,
    exact_text: str,
    language_code: str,
    tts_model: str,
    voice: str,
    pace: float,
) -> str:
    return _stable_key(
        {
            "kind": "tts",
            "exact_text": exact_text,
            "language_code": language_code,
            "tts_model": tts_model,
            "voice": voice,
            "pace": round(float(pace), 3),
        }
    )


@dataclass
class SessionCache:
    """Private cache belonging to exactly one session."""

    drafts: dict[str, dict[str, Any]] = field(default_factory=dict)
    audio: dict[str, dict[str, Any]] = field(default_factory=dict)
    draft_hits: int = 0
    audio_hits: int = 0

    def clear(self) -> None:
        self.drafts.clear()
        self.audio.clear()
        self.draft_hits = 0
        self.audio_hits = 0
