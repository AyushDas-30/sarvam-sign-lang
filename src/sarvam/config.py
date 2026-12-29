"""Environment configuration and verified capability matrix for SignSetu."""

from __future__ import annotations

import os
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv

ActiveMode = Literal["live", "mock", "offline_demo"]

PROJECT_ROOT = Path(__file__).resolve().parents[2]
MANIFEST_PATH = PROJECT_ROOT / "assets" / "sign_cards" / "manifest.json"
LABELS_PATH = PROJECT_ROOT / "data" / "metadata" / "labels.json"
GOLDEN_CASES_PATH = PROJECT_ROOT / "data" / "metadata" / "golden_cases.json"
CAMPUS_FAQ_PATH = PROJECT_ROOT / "data" / "metadata" / "campus_faq.json"
CAMPUS_VOCAB_PATH = PROJECT_ROOT / "data" / "metadata" / "campus_vocab.json"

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

PROMPT_VERSION = "draft-v1.2"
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

    # Optional Phase 1-4 expansion integrations (all default OFF until verified).
    enable_prism: bool = False
    prism_model: str = "sarvam-prism"
    prism_confidence_threshold: float = 0.65

    enable_dictate: bool = False
    dictate_model: str = "dictate-v1-2026-11-05"

    enable_doc_ai: bool = False
    doc_ai_max_bytes: int = 2 * 1024 * 1024
    doc_ai_max_pages: int = 5
    doc_ai_poll_timeout_seconds: float = 30.0
    doc_ai_poll_interval_seconds: float = 1.0

    enable_faq_embeddings: bool = False
    embeddings_model: str = "embeddinggemma-2"
    embeddings_url: str = "https://api.sarvam.ai/v2/embeddings"
    faq_min_similarity: float = 0.35

    app_host: str = "127.0.0.1"
    app_port: int = 8000
    camera_mode: Literal["local", "browser"] = "local"
    # Public demo limits are process-wide and intentionally conservative.
    public_requests_per_minute: int = 30
    public_request_budget: int = 300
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
    campus_faq_path: Path = field(default=CAMPUS_FAQ_PATH)
    campus_vocab_path: Path = field(default=CAMPUS_VOCAB_PATH)

    def __post_init__(self) -> None:
        if self.camera_mode not in {"local", "browser"}:
            raise ValueError("CAMERA_MODE must be local or browser.")
        if self.public_requests_per_minute < 1 or self.public_request_budget < 1:
            raise ValueError("Public request limits must be positive.")
        for name in ("prism_confidence_threshold", "faq_min_similarity"):
            value = getattr(self, name)
            if not math.isfinite(value) or not 0 < value <= 1:
                raise ValueError(f"{name.upper()} must be finite and in (0, 1].")
        if not 1 <= self.doc_ai_max_pages <= 5:
            raise ValueError("DOC_AI_MAX_PAGES must be between 1 and 5.")
        if not 1 <= self.doc_ai_max_bytes <= 2 * 1024 * 1024:
            raise ValueError("DOC_AI_MAX_BYTES must be between 1 byte and 2 MiB.")
        for name in ("doc_ai_poll_timeout_seconds", "doc_ai_poll_interval_seconds"):
            value = getattr(self, name)
            if not math.isfinite(value) or not 0 < value <= 120:
                raise ValueError(f"{name.upper()} must be finite and in (0, 120].")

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
                "prism": self.prism_model,
                "dictate": self.dictate_model,
                "embeddings": self.embeddings_model,
            },
            "features": {
                "prism": self.enable_prism,
                "dictate": self.enable_dictate,
                "doc_ai": self.enable_doc_ai,
                "faq_embeddings": self.enable_faq_embeddings,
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
    allowed_origins_list = [o.strip().rstrip("/") for o in origins_raw.split(",") if o.strip()]
    render_url = os.getenv("RENDER_EXTERNAL_URL", "").strip().rstrip("/")
    if render_url and render_url not in allowed_origins_list:
        allowed_origins_list.append(render_url)
    allowed_origins = tuple(allowed_origins_list)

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
        enable_prism=_parse_bool(os.getenv("ENABLE_PRISM"), default=False),
        prism_model=os.getenv("SARVAM_PRISM_MODEL", "sarvam-prism").strip(),
        prism_confidence_threshold=float(os.getenv("PRISM_CONFIDENCE_THRESHOLD", "0.65")),
        enable_dictate=_parse_bool(os.getenv("ENABLE_DICTATE"), default=False),
        dictate_model=os.getenv("SARVAM_DICTATE_MODEL", "dictate-v1-2026-11-05").strip(),
        enable_doc_ai=_parse_bool(os.getenv("ENABLE_DOC_AI"), default=False),
        doc_ai_max_bytes=int(os.getenv("DOC_AI_MAX_BYTES", str(2 * 1024 * 1024))),
        doc_ai_max_pages=int(os.getenv("DOC_AI_MAX_PAGES", "5")),
        doc_ai_poll_timeout_seconds=float(os.getenv("DOC_AI_POLL_TIMEOUT_SECONDS", "30")),
        doc_ai_poll_interval_seconds=float(os.getenv("DOC_AI_POLL_INTERVAL_SECONDS", "1")),
        enable_faq_embeddings=_parse_bool(os.getenv("ENABLE_FAQ_EMBEDDINGS"), default=False),
        embeddings_model=os.getenv("SARVAM_EMBEDDINGS_MODEL", "embeddinggemma-2").strip(),
        embeddings_url=os.getenv("SARVAM_EMBEDDINGS_URL", "https://api.sarvam.ai/v2/embeddings").strip(),
        faq_min_similarity=float(os.getenv("FAQ_MIN_SIMILARITY", "0.35")),
        app_host=os.getenv("APP_HOST", "127.0.0.1").strip(),
        app_port=int(os.getenv("APP_PORT", "8000")),
        camera_mode=os.getenv("CAMERA_MODE", "local").strip(),
        public_requests_per_minute=int(os.getenv("PUBLIC_REQUESTS_PER_MINUTE", "30")),
        public_request_budget=int(os.getenv("PUBLIC_REQUEST_BUDGET", "300")),
        allowed_origins=allowed_origins,
        timeout_seconds=float(os.getenv("SARVAM_TIMEOUT_SECONDS", "15")),
        max_audio_bytes=int(os.getenv("MAX_AUDIO_BYTES", str(5 * 1024 * 1024))),
        max_audio_seconds=float(os.getenv("MAX_AUDIO_SECONDS", "30")),
    )
