"""Environment configuration and verified capability matrix for SignSetu."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv

ActiveMode = Literal["live", "mock", "offline_demo"]

PROJECT_ROOT = Path(__file__).resolve().parents[2]
MANIFEST_PATH = PROJECT_ROOT / "assets" / "sign_cards" / "manifest.json"
LABELS_PATH = PROJECT_ROOT / "data" / "metadata" / "labels.json"
GOLDEN_CASES_PATH = PROJECT_ROOT / "data" / "metadata" / "golden_cases.json"

# Track text/translation, input speech, and output speech separately (guide.md §4).
INITIAL_LANGUAGE_MATRIX: dict[str, dict[str, object]] = {
    "en-IN": {
        "label": "English (India)",
        "text_translation": True,  # Bypassed when source == target == en-IN
        "input_speech": True,
        "output_speech": True,
        "tested_live": False,
        "voices": [
            "shubh_en_narration",
            "simran_en_conversation",
            "dev_en_conversational",
            "ishita_en_customer",
        ],
    },
    "hi-IN": {
        "label": "Hindi",
        "text_translation": True,
        "input_speech": True,
        "output_speech": True,
        "tested_live": True,
        "voices": [
            "shubh_hi_customer",
            "priya_hi_recovery",
            "kavya_hi_conversational",
            "rahul_hi_conversational",
        ],
    },
    "od-IN": {
        "label": "Odia",
        "text_translation": True,
        "input_speech": True,
        "output_speech": True,
        "tested_live": True,
        "voices": [
            "subhashree_or_customer",
            "debasish_or_narration",
            "rashmita_or_companion",
            "manas_or_customer",
        ],
    },
}

DEFAULT_VOICE_BY_LANG: dict[str, str] = {
    "en-IN": "shubh_en_narration",
    "hi-IN": "shubh_hi_customer",
    "od-IN": "subhashree_or_customer",
}

# The UI advertises actual provider IDs, not aliases. Keep the optional v3
# configuration usable without sending v4 persona IDs to a v3 model.
BULBUL_V3_VOICES: dict[str, list[str]] = {
    "en-IN": ["shubh", "priya", "rahul"],
    "hi-IN": ["shubh", "priya", "kavya"],
    "od-IN": ["shubh", "priya"],
}


def language_matrix_for_model(model: str) -> dict[str, dict[str, object]]:
    """Return a fresh capability matrix with model-compatible speaker IDs."""
    matrix = {lang: {**info, "voices": list(info["voices"])} for lang, info in INITIAL_LANGUAGE_MATRIX.items()}
    if model == "bulbul:v3":
        for lang, info in matrix.items():
            info["voices"] = list(BULBUL_V3_VOICES[lang])
            info["tested_live"] = False
    return matrix


def default_voice_for_model(model: str, language_code: str) -> str:
    """Choose the default voice exposed for the selected model and language."""
    if model == "bulbul:v3":
        return BULBUL_V3_VOICES[language_code][0]
    return DEFAULT_VOICE_BY_LANG[language_code]

ALLOWED_TTS_PACES = (0.5, 2.0)  # min, max inclusive
ALLOWED_STT_MODES = ("transcribe", "translate", "verbatim", "translit", "codemix")
ALLOWED_AUDIO_MIME_TYPES = (
    "audio/wav",
    "audio/x-wav",
    "audio/wave",
)

PROMPT_VERSION = "draft-v1.1"
CONCEPT_PROMPT_VERSION = "concepts-v1.0"


def _parse_bool(value: str | None, default: bool) -> bool:
    if value is None or value.strip() == "":
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    sarvam_api_key: str = ""
    mock_sarvam: bool = True
    offline_demo_mode: bool = False
    persist_audio: bool = False
    model_dir: Path = PROJECT_ROOT / "models" / "current"
    default_target_lang: str = "od-IN"

    llm_model: str = "sarvam-105b-conversations"
    translate_model: str = "mayura:v1"
    translate_formal_model: str = "sarvam-translate:v1"
    tts_model: str = "bulbul:v4-flash"
    stt_model: str = "saaras:v4"

    app_host: str = "127.0.0.1"
    app_port: int = 8000
    allowed_origins: tuple[str, ...] = (
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    )

    timeout_seconds: float = 15.0
    max_output_tokens_draft: int = 384
    max_output_tokens_concepts: int = 256
    max_retries: int = 1
    max_audio_bytes: int = 5 * 1024 * 1024
    max_audio_seconds: float = 30.0

    manifest_path: Path = field(default=MANIFEST_PATH)
    labels_path: Path = field(default=LABELS_PATH)
    golden_cases_path: Path = field(default=GOLDEN_CASES_PATH)

    @property
    def active_mode(self) -> ActiveMode:
        if self.offline_demo_mode:
            return "offline_demo"
        if self.mock_sarvam:
            return "mock"
        return "live"

    @property
    def has_api_key(self) -> bool:
        return bool(self.sarvam_api_key and self.sarvam_api_key.strip())

    def safe_summary(self) -> dict[str, object]:
        """Return non-sensitive settings metadata suitable for logs or capabilities."""
        return {
            "active_mode": self.active_mode,
            "has_api_key": self.has_api_key,
            "persist_audio": self.persist_audio,
            "default_target_lang": self.default_target_lang,
            "models": {
                "llm": self.llm_model,
                "translate": self.translate_model,
                "translate_formal": self.translate_formal_model,
                "tts": self.tts_model,
                "stt": self.stt_model,
            },
        }


def load_settings(dotenv_path: Path | None = None) -> Settings:
    """Load settings from environment (and optional .env file) safely."""
    if dotenv_path is not None:
        load_dotenv(dotenv_path=dotenv_path, override=False)
    else:
        default_env = PROJECT_ROOT / ".env"
        if default_env.exists():
            load_dotenv(dotenv_path=default_env, override=False)

    origins_raw = os.getenv(
        "ALLOWED_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
    )
    allowed_origins = tuple(o.strip() for o in origins_raw.split(",") if o.strip())

    model_dir_raw = os.getenv("MODEL_DIR", "models/current")
    model_dir = Path(model_dir_raw)
    if not model_dir.is_absolute():
        model_dir = PROJECT_ROOT / model_dir

    return Settings(
        sarvam_api_key=os.getenv("SARVAM_API_KEY", "").strip(),
        mock_sarvam=_parse_bool(os.getenv("MOCK_SARVAM"), default=True),
        offline_demo_mode=_parse_bool(os.getenv("OFFLINE_DEMO_MODE"), default=False),
        persist_audio=_parse_bool(os.getenv("PERSIST_AUDIO"), default=False),
        model_dir=model_dir,
        default_target_lang=os.getenv("DEFAULT_TARGET_LANG", "od-IN").strip(),
        llm_model=os.getenv("SARVAM_LLM_MODEL", "sarvam-105b-conversations").strip(),
        translate_model=os.getenv("SARVAM_TRANSLATE_MODEL", "mayura:v1").strip(),
        translate_formal_model=os.getenv(
            "SARVAM_TRANSLATE_FORMAL_MODEL", "sarvam-translate:v1"
        ).strip(),
        tts_model=os.getenv("SARVAM_TTS_MODEL", "bulbul:v4-flash").strip(),
        stt_model=os.getenv("SARVAM_STT_MODEL", "saaras:v4").strip(),
        app_host=os.getenv("APP_HOST", "127.0.0.1").strip(),
        app_port=int(os.getenv("APP_PORT", "8000")),
        allowed_origins=allowed_origins,
        timeout_seconds=float(os.getenv("SARVAM_TIMEOUT_SECONDS", "15")),
        max_audio_bytes=int(os.getenv("MAX_AUDIO_BYTES", str(5 * 1024 * 1024))),
        max_audio_seconds=float(os.getenv("MAX_AUDIO_SECONDS", "30")),
    )
