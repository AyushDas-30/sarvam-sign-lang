"""Validation helpers for draft fidelity, JSON parsing, audio integrity, and clip manifests."""

from __future__ import annotations

import io
import json
import math
import re
import struct
import wave
from pathlib import Path

from pydantic import ValidationError

from src.sarvam.config import ALLOWED_AUDIO_MIME_TYPES, ALLOWED_TTS_PACES, language_matrix_for_model
from src.sarvam.errors import (
    AudioValidationError,
    MalformedResponseError,
    UnsupportedOptionError,
)
from src.sarvam.schemas import ConceptLLMOutput, DraftLLMOutput

NEGATION_WORDS = frozenset(
    {"no", "not", "never", "none", "don't", "do not", "cannot", "can't", "won't"}
)
COMMON_GLOSSES = frozenset(
    {
        "I",
        "YOU",
        "NEED",
        "WANT",
        "HELP",
        "YES",
        "NO",
        "NOT",
        "WATER",
        "WHERE",
        "OFFICE",
        "ROOM",
        "FORM",
        "SUBMIT",
        "PLEASE",
        "THANK_YOU",
        "NAME",
        "FOOD",
        "HELLO",
        "UNDERSTAND",
        "UNKNOWN",
    }
)


def extract_json_object(raw_text: str) -> dict[str, object]:
    """Parse strict JSON object from model output, rejecting malformed responses."""
    if not isinstance(raw_text, str) or not raw_text.strip():
        raise MalformedResponseError(
            "Model returned an empty response.",
            recovery_action="Edit the message manually or retry drafting.",
        )

    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)

    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise MalformedResponseError(
            f"Model returned malformed JSON: {exc.msg}",
            recovery_action="Keep your tokens and retry drafting, or edit text manually.",
        ) from exc

    if not isinstance(data, dict):
        raise MalformedResponseError(
            "Model response JSON must be an object.",
            recovery_action="Retry drafting or edit text manually.",
        )
    return data


def _norm_token(token: str) -> str:
    return re.sub(r"\s+", "_", token.strip().upper())


def _extract_numbers(text: str) -> list[str]:
    return re.findall(r"\b\d+(?:\.\d+)?\b", text)


def _has_negation_text(text: str) -> bool:
    lower = text.lower()
    if "do not" in lower or "don't" in lower or "cannot" in lower or "can't" in lower:
        return True
    words = set(re.findall(r"[a-z']+", lower))
    return bool(words & {"no", "not", "never", "none", "neither", "nor"})


def validate_input_glosses(glosses: list[str]) -> list[str]:
    """Normalize and reject empty gloss lists."""
    cleaned = [g.strip() for g in glosses if g and g.strip()]
    if not cleaned:
        raise UnsupportedOptionError(
            "At least one sign token is required to build a draft.",
            code="empty_glosses",
            recovery_action="Select at least one manual sign token before drafting.",
        )
    return cleaned


def validate_draft_output(raw_text: str, input_glosses: list[str]) -> tuple[DraftLLMOutput, list[str]]:
    """Validate draft LLM output against schema, echoed tokens, numbers, names, and polarity."""
    data = extract_json_object(raw_text)
    try:
        parsed = DraftLLMOutput.model_validate(data)
    except ValidationError as exc:
        raise MalformedResponseError(
            f"Draft JSON failed schema validation: {exc.error_count()} error(s).",
            recovery_action="Keep your tokens and edit text manually or retry once.",
        ) from exc

    expected_norm = [_norm_token(g) for g in input_glosses]
    actual_norm = [_norm_token(g) for g in parsed.glosses]
    if actual_norm != expected_norm:
        raise MalformedResponseError(
            "Draft echoed glosses do not match the approved input tokens.",
            code="gloss_mismatch",
            recovery_action="Your original tokens were kept. Please retry drafting or edit manually.",
        )

    sentence = parsed.sentence.strip()
    if not sentence:
        raise MalformedResponseError(
            "Draft sentence cannot be empty.",
            recovery_action="Retry drafting or enter text manually.",
        )

    warnings = list(parsed.ambiguity_warnings)

    # Check preserved numbers.
    input_numbers = [n for g in input_glosses for n in _extract_numbers(g)]
    output_numbers = set(_extract_numbers(sentence))
    missing_numbers = [n for n in input_numbers if n not in output_numbers]
    if missing_numbers:
        warnings.append(
            f"Missing number(s) from draft: {', '.join(missing_numbers)}. Please verify before speaking."
        )

    # Check preserved likely proper names (non-common gloss tokens that are alpha and >= 2 chars).
    lower_sentence = sentence.lower()
    for g in input_glosses:
        norm = _norm_token(g)
        if norm in COMMON_GLOSSES or norm.isdigit():
            continue
        if re.fullmatch(r"[A-Za-z][A-Za-z\-']+", g.strip()) and len(g.strip()) >= 2:
            if g.strip().lower() not in lower_sentence:
                warnings.append(
                    f"Missing name or term '{g.strip()}' in draft. Please verify before speaking."
                )

    # Check polarity / negation preservation.
    input_has_no = "NO" in expected_norm or "NOT" in expected_norm
    input_has_yes = "YES" in expected_norm
    output_has_neg = _has_negation_text(sentence)

    if input_has_no and input_has_yes:
        warnings.append(
            "Contradiction detected: both YES and NO appear in tokens. Confirm intended meaning."
        )
    elif input_has_no and not output_has_neg:
        warnings.append(
            "Polarity warning: negation token (NO/NOT) may be missing from the draft sentence."
        )
    elif not input_has_no and output_has_neg:
        warnings.append(
            "Polarity warning: draft contains negation not present in input tokens."
        )

    # Check unknown token marker.
    if "UNKNOWN" in expected_norm:
        if "UNKNOWN" not in [_norm_token(token) for token in parsed.unsupported_concepts]:
            parsed.unsupported_concepts.append("UNKNOWN")
        warnings.append(
            "Unknown sign token present. Replace or remove it before speaking."
        )

    # Check overly terse/incomplete single non-response token.
    if len(expected_norm) == 1 and expected_norm[0] not in {"YES", "NO", "HELLO", "HELP", "THANK_YOU"}:
        warnings.append(
            "Single incomplete token may be ambiguous. Add more context or edit the sentence."
        )

    return parsed, warnings


def validate_concept_output(raw_text: str) -> ConceptLLMOutput:
    """Validate reverse concept-mapping JSON output."""
    data = extract_json_object(raw_text)
    try:
        return ConceptLLMOutput.model_validate(data)
    except ValidationError as exc:
        raise MalformedResponseError(
            f"Concept mapping JSON failed schema validation: {exc.error_count()} error(s).",
            recovery_action="Full caption is preserved. Replay manually if needed.",
        ) from exc


def validate_tts_options(language_code: str, voice: str, pace: float = 1.0, *, model: str = "bulbul:v4-flash") -> None:
    """Validate TTS language, voice, and pace against the verified allowlist."""
    lang_info = language_matrix_for_model(model).get(language_code)
    if lang_info is None or not lang_info.get("output_speech"):
        raise UnsupportedOptionError(
            f"TTS language '{language_code}' is not enabled.",
            code="unsupported_language",
            recovery_action="Keep the text visible on screen or choose en-IN, hi-IN, or od-IN.",
        )

    allowed_voices = lang_info.get("voices", [])
    if voice not in allowed_voices:  # type: ignore[operator]
        raise UnsupportedOptionError(
            f"Voice '{voice}' is not enabled for language '{language_code}'.",
            code="unsupported_voice",
            recovery_action=f"Choose an enabled voice ({', '.join(allowed_voices)}) or keep the text readable.",  # type: ignore[arg-type]
        )

    min_pace, max_pace = ALLOWED_TTS_PACES
    if not (min_pace <= pace <= max_pace):
        raise UnsupportedOptionError(
            f"Pace {pace} is outside the allowed range [{min_pace}, {max_pace}].",
            code="unsupported_pace",
            recovery_action=f"Select a pace between {min_pace} and {max_pace}.",
        )


def validate_wav_audio(
    audio_bytes: bytes,
    content_type: str | None,
    *,
    max_bytes: int,
    max_seconds: float,
    silence_rms_threshold: float = 15.0,
) -> float:
    """Validate uploaded audio bytes as real PCM WAV and reject silence/spoofed MIME types.

    Renaming a WebM file to .wav will fail header inspection immediately.
    Returns duration in seconds.
    """
    if not audio_bytes:
        raise AudioValidationError(
            "No audio data received.",
            code="empty_audio",
            recovery_action="Record a short message again or type your reply.",
        )

    if len(audio_bytes) > max_bytes:
        raise AudioValidationError(
            f"Audio exceeds maximum allowed size ({max_bytes} bytes).",
            code="audio_too_large",
            recovery_action="Record a shorter clip and try again.",
        )

    norm_mime = (content_type or "").split(";", 1)[0].strip().lower()
    if norm_mime and norm_mime not in ALLOWED_AUDIO_MIME_TYPES:
        raise AudioValidationError(
            f"Unsupported audio MIME type '{norm_mime}'. Convert to mono PCM WAV before uploading.",
            code="unsupported_mime",
            recovery_action="Upload a mono PCM WAV recording (do not simply rename WebM/MP3).",
        )

    # Check RIFF/WAVE signature directly before parsing.
    if len(audio_bytes) < 12 or audio_bytes[:4] != b"RIFF" or audio_bytes[8:12] != b"WAVE":
        raise AudioValidationError(
            "File is not a valid WAV container (missing RIFF/WAVE header).",
            code="malformed_wav",
            recovery_action="Convert audio to valid PCM WAV (renaming WebM does not convert it) or type your reply.",
        )

    try:
        with wave.open(io.BytesIO(audio_bytes), "rb") as wf:
            channels = wf.getnchannels()
            sample_width = wf.getsampwidth()
            sample_rate = wf.getframerate()
            num_frames = wf.getnframes()
            raw_frames = wf.readframes(num_frames)
    except (wave.Error, EOFError, struct.error) as exc:
        raise AudioValidationError(
            f"Malformed WAV audio data: {exc}",
            code="malformed_wav",
            recovery_action="Re-record in PCM WAV format or type your reply manually.",
        ) from exc

    if sample_rate <= 0 or channels <= 0 or num_frames <= 0:
        raise AudioValidationError(
            "Audio recording contains zero frames.",
            code="empty_audio",
            recovery_action="Speak into the microphone and try again, or type your reply.",
        )

    duration = num_frames / float(sample_rate)
    if duration > max_seconds:
        raise AudioValidationError(
            f"Audio duration ({duration:.1f}s) exceeds limit ({max_seconds:.1f}s).",
            code="audio_too_long",
            recovery_action="Keep spoken replies short and try again.",
        )

    # Silence check for 16-bit PCM (common WAV format).
    if sample_width == 2 and len(raw_frames) >= 2:
        sample_count = len(raw_frames) // 2
        # Stride sample if very large to keep check fast and lightweight.
        step = max(1, sample_count // 16000)
        sq_sum = 0.0
        n = 0
        for i in range(0, sample_count, step):
            (val,) = struct.unpack_from("<h", raw_frames, i * 2)
            sq_sum += val * val
            n += 1
        rms = math.sqrt(sq_sum / max(1, n))
        if rms < silence_rms_threshold:
            raise AudioValidationError(
                "Recording appears silent. No caption was invented.",
                code="silent_audio",
                recovery_action="Check microphone permission/volume, speak closer to the mic, or type your reply.",
            )

    return duration


def load_clip_manifest(manifest_path: Path) -> tuple[str, dict[str, dict[str, str]]]:
    """Load local rights-cleared sign clip manifest. Resolves IDs strictly server-side."""
    if not manifest_path.exists():
        return "missing", {}
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    version = str(data.get("manifest_version", "unknown"))
    raw_clips = data.get("clips", {})
    if not isinstance(raw_clips, dict):
        return version, {}
    safe_clips: dict[str, dict[str, str]] = {}
    for clip_id, meta in raw_clips.items():
        if not isinstance(meta, dict):
            continue
        # Only allow entries with explicit rights clearance and a safe relative asset path.
        if not meta.get("rights_cleared"):
            continue
        rel_path = str(meta.get("asset_path", ""))
        if not rel_path or ".." in Path(rel_path).parts or Path(rel_path).is_absolute():
            continue
        safe_clips[str(clip_id)] = {
            "gloss": str(meta.get("gloss", clip_id)),
            "asset_path": rel_path,
            "attribution": str(meta.get("attribution", "")),
        }
    return version, safe_clips
