"""Deterministic, zero-network mocks for Sarvam 105B, Mayura, Bulbul, and Saaras."""

from __future__ import annotations

import base64
import io
import json
import math
import re
import struct
import wave
from dataclasses import dataclass, field

from src.sarvam.errors import (
    AuthError,
    DepletedCreditsError,
    MalformedResponseError,
    RateLimitError,
    TimeoutError_,
    TTSFailureError,
)
from src.sarvam.validators import COMMON_GLOSSES


def generate_test_wav(
    duration_seconds: float = 0.6,
    sample_rate: int = 16000,
    frequency_hz: float = 440.0,
    amplitude: float = 0.25,
) -> bytes:
    """Create a valid mono 16-bit PCM WAV buffer in memory (zero disk I/O)."""
    num_frames = max(1, int(sample_rate * duration_seconds))
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        frames = bytearray()
        for i in range(num_frames):
            sample = int(32767 * amplitude * math.sin(2 * math.pi * frequency_hz * i / sample_rate))
            frames.extend(struct.pack("<h", sample))
        wf.writeframes(bytes(frames))
    return buf.getvalue()


MOCK_TRANSLATIONS: dict[tuple[str, str], str] = {
    ("I need help.", "od-IN"): "ମୋତେ ସାହାଯ୍ୟ ଦରକାର।",
    ("I need help.", "hi-IN"): "मुझे मदद चाहिए।",
    ("I do not need help.", "od-IN"): "ମୋତେ ସାହାଯ୍ୟ ଦରକାର ନାହିଁ।",
    ("I do not need help.", "hi-IN"): "मुझे मदद नहीं चाहिए।",
    ("I need water, please.", "hi-IN"): "कृपया मुझे पानी चाहिए।",
    ("I need water, please.", "od-IN"): "ଦୟାକରି ମୋତେ ପାଣି ଦରକାର।",
    ("Where is the office?", "od-IN"): "ଅଫିସ୍ କେଉଁଠାରେ ଅଛି?",
    ("Where is the office?", "hi-IN"): "ऑफिस कहाँ है?",
    ("I need form 2.", "od-IN"): "ମୋତେ ଫର୍ମ 2 ଦରକାର।",
    ("I need form 2.", "hi-IN"): "मुझे फॉर्म 2 चाहिए।",
    ("Thank you for your help.", "hi-IN"): "आपकी मदद के लिए धन्यवाद।",
    ("Thank you for your help.", "od-IN"): "ଆପଣଙ୍କର ସାହାଯ୍ୟ ପାଇଁ ଧନ୍ୟବାଦ।",
    ("Yes.", "od-IN"): "ହଁ।",
    ("Yes.", "hi-IN"): "हाँ।",
    ("No.", "od-IN"): "ନା।",
    ("No.", "hi-IN"): "नहीं।",
}

NEGATION_TRIGGERS = (
    "no ",
    "not ",
    "never",
    "cannot",
    "can't",
    "don't",
    "rescheduled",
    "cancelled",
    "canceled",
    "unless",
    "except",
    "nahi",
    "nahin",
    "ନାହିଁ",
    "नहीं",
)


@dataclass
class MockFaultConfig:
    """Optional fault injection hooks for automated reliability tests (T06, T11)."""

    draft_error: str | None = None
    translate_error: str | None = None
    tts_error: str | None = None
    stt_error: str | None = None
    concept_error: str | None = None
    draft_delay_seconds: float = 0.0
    custom_draft_raw: str | None = None
    custom_stt_transcript: str | None = None
    custom_stt_lang: str | None = None
    call_counts: dict[str, int] = field(default_factory=dict)

    def bump(self, service: str) -> None:
        self.call_counts[service] = self.call_counts.get(service, 0) + 1

    def maybe_raise(self, fault: str | None, service: str) -> None:
        if not fault:
            return
        if fault == "auth":
            raise AuthError(
                f"Simulated authentication failure in {service}.",
                recovery_action="Check SARVAM_API_KEY in .env; automatic retries stopped.",
            )
        if fault == "credits":
            raise DepletedCreditsError(
                f"Simulated depleted credits in {service}.",
                recovery_action="Check Indus balance; automatic retries stopped.",
            )
        if fault == "rate_limit":
            raise RateLimitError(
                f"Simulated rate limit (429) in {service}.",
                retry_after_seconds=0.01,
                recovery_action="Wait briefly and retry manually. Your draft is preserved.",
            )
        if fault == "timeout":
            raise TimeoutError_(
                f"Simulated request timeout in {service}.",
                recovery_action="Your draft is preserved. Retry manually or continue in offline mode.",
            )
        if fault == "malformed_json":
            raise MalformedResponseError(
                f"Simulated malformed JSON from {service}.",
                recovery_action="Your tokens and draft were preserved. Edit manually or retry.",
            )
        if fault == "tts_failed":
            raise TTSFailureError(
                "Simulated Bulbul speech synthesis failure.",
                recovery_action="Read or show the translated text directly on screen.",
            )


def mock_draft_raw_json(glosses: list[str]) -> str:
    """Produce realistic structured JSON mimicking Sarvam 105B forward drafting."""
    norm = [g.strip().upper().replace(" ", "_") for g in glosses]
    unsupported: list[str] = []
    warnings: list[str] = []

    if "UNKNOWN" in norm:
        unsupported.append("UNKNOWN")
        warnings.append("Unknown sign token included; replace before confirming.")

    # Preserve exact common phrasing for pilot & golden examples.
    joined = " ".join(norm)
    if joined == "I NEED HELP":
        sentence = "I need help."
    elif joined == "I NO NEED HELP":
        sentence = "I do not need help."
    elif joined == "I NEED WATER PLEASE":
        sentence = "I need water, please."
    elif joined == "WHERE OFFICE":
        sentence = "Where is the office?"
    elif joined == "I NEED FORM 2":
        sentence = "I need form 2."
    elif joined == "THANK_YOU HELP":
        sentence = "Thank you for your help."
    elif joined == "YES":
        sentence = "Yes."
    elif joined == "NO":
        sentence = "No."
    elif joined == "YES NO":
        sentence = "Yes and no."
        warnings.append("Conflicting YES and NO tokens detected.")
    elif joined == "I NO NEED WATER":
        sentence = "I do not need water."
    elif joined == "NO I NO UNDERSTAND":
        sentence = "No, I do not understand."
    elif joined == "NO FOOD WATER PLEASE":
        sentence = "No food, water please."
    elif joined == "OFFICE ROOM 204 WHERE":
        sentence = "Where is office room 204?"
    elif joined == "YOU HELP I":
        sentence = "Can you help me?"
    elif joined == "I HELP YOU":
        sentence = "I will help you."
    else:
        # Generic faithful assembly preserving names, numbers, and negation.
        parts: list[str] = []
        has_neg = False
        is_question = "WHERE" in norm
        for orig, n in zip(glosses, norm):
            if n == "NO":
                has_neg = True
                parts.append("no")
            elif n == "THANK_YOU":
                parts.append("thank you")
            elif n in COMMON_GLOSSES:
                parts.append(orig.strip().lower().replace("_", " "))
            else:
                # Preserve exact casing of proper names / numbers.
                parts.append(orig.strip())
        body = " ".join(parts)
        if has_neg and "not" not in body.lower() and "no" not in body.lower():
            body = "not " + body
        sentence = body[0].upper() + body[1:] if body else ""
        sentence = sentence + ("?" if is_question and not sentence.endswith("?") else "." if sentence and sentence[-1] not in ".?!" else "")

    payload = {
        "sentence": sentence,
        "glosses": list(glosses),
        "unsupported_concepts": unsupported,
        "requires_confirmation": True,
        "ambiguity_warnings": warnings,
    }
    return json.dumps(payload, ensure_ascii=False)


def mock_translate_text(text: str, source_lang: str, target_lang: str, model: str) -> str:
    """Deterministic zero-network translation fixture for en-IN, hi-IN, od-IN."""
    key = (text.strip(), target_lang)
    if key in MOCK_TRANSLATIONS:
        return MOCK_TRANSLATIONS[key]
    if target_lang == "hi-IN":
        return f"[MOCK {model} hi-IN] {text}"
    if target_lang == "od-IN":
        return f"[MOCK {model} od-IN] {text}"
    return text


def mock_tts_audio_b64(text: str, language_code: str, voice: str, pace: float) -> tuple[str, int]:
    """Generate a short deterministic valid WAV clip in memory for mock TTS playback."""
    base_freq = {"en-IN": 440.0, "hi-IN": 523.25, "od-IN": 587.33}.get(language_code, 440.0)
    duration = max(0.35, min(1.5, len(text) * 0.025 / max(0.5, pace)))
    wav_bytes = generate_test_wav(duration_seconds=duration, frequency_hz=base_freq, amplitude=0.2)
    return base64.b64encode(wav_bytes).decode("ascii"), int(duration * 1000)


def mock_stt_transcript(
    source_hint: str, stt_mode: str, custom_transcript: str | None = None, custom_lang: str | None = None
) -> tuple[str, str]:
    """Return realistic mock Saaras transcript without inventing text on silence."""
    if custom_transcript is not None:
        return custom_transcript, custom_lang or source_hint or "en-IN"
    if stt_mode == "translate":
        return "Your appointment has been rescheduled to Thursday afternoon.", (
            source_hint if source_hint and source_hint != "auto" else "od-IN"
        )
    if source_hint == "od-IN":
        return "ଆପଣଙ୍କର ଆପଏଣ୍ଟମେଣ୍ଟ ଗୁରୁବାର ଅପରାହ୍ନକୁ ଘୁଞ୍ଚାଯାଇଛି।", "od-IN"
    if source_hint == "hi-IN":
        return "आपकी अपॉइंटमेंट गुरुवार दोपहर के लिए बदल दी गई है।", "hi-IN"
    return "Your appointment has been rescheduled to Thursday afternoon.", "en-IN"


def mock_concept_raw_json(caption: str, available_clips: dict[str, dict[str, str]]) -> str:
    """Map caption tokens to ONLY allowed local manifest clip IDs, never inventing signs."""
    lower = caption.lower()
    # Preserve both Latin and Indic script tokens (strip punctuation only).
    raw_tokens = re.findall(r"[^\s,.;:!?।\"'()\[\]{}]+", caption)
    words = [t.lower() for t in raw_tokens if t.strip()]

    # Build lookup by normalized gloss name strictly from manifest entries.
    gloss_to_clip: dict[str, str] = {}
    for clip_id, meta in available_clips.items():
        gloss_to_clip[meta["gloss"].strip().lower().replace("_", " ")] = clip_id

    matched_ids: list[str] = []
    unsupported_spans: list[str] = []
    stopwords = {"your", "has", "been", "to", "the", "a", "an", "is", "are", "please", "in", "for", "of"}

    for word in words:
        if word in gloss_to_clip:
            cid = gloss_to_clip[word]
            if cid not in matched_ids:
                matched_ids.append(cid)
        elif word not in stopwords:
            if word not in unsupported_spans:
                unsupported_spans.append(word)

    has_risk = any(trigger in lower for trigger in NEGATION_TRIGGERS)
    reason = None
    if not available_clips:
        reason = "No verified local sign clips are installed yet. Full caption is shown alone."
    elif has_risk:
        reason = "Negation or scheduling qualifier detected; verify the full caption instead of relying on isolated clips."

    return json.dumps(
        {
            "clip_ids": [] if (has_risk and not matched_ids) else matched_ids,
            "unsupported_spans": unsupported_spans,
            "negation_or_qualifier_risk": has_risk,
            "reason": reason,
        },
        ensure_ascii=False,
    )
