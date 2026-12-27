"""Conversation orchestrator: capabilities, forward turn, reverse turn, and revision gating."""

from __future__ import annotations

import json
import uuid
from typing import Any

from src.pipeline.cache import make_audio_cache_key, make_draft_cache_key
from src.pipeline.session import DraftRecord, SessionManager
from src.sarvam.client import SarvamService
from src.sarvam.config import (
    DEFAULT_VOICE_BY_LANG,
    INITIAL_LANGUAGE_MATRIX,
    PROMPT_VERSION,
    Settings,
)
from src.sarvam.errors import (
    ConfirmationRequiredError,
    StaleRevisionError,
    UnsupportedOptionError,
)
from src.sarvam.schemas import ConceptLookupResult, STTResult, TTSResult
from src.sarvam.validators import load_clip_manifest, validate_tts_options
from src.ml.bundle import IncompatibleBundleError, ModelBundle, load_model_bundle

DEFAULT_MEDIAPIPE_DIR = "models/mediapipe"


class ConversationPipeline:
    """Coordinates session state, caching, validation, and SarvamService calls."""

    def __init__(self, settings: Settings, sarvam: SarvamService | None = None) -> None:
        self.settings = settings
        self.sarvam = sarvam or SarvamService(settings)
        self.sessions = SessionManager(default_target_lang=settings.default_target_lang)
        self._cached_bundle: ModelBundle | None = None
        self._cached_bundle_mtime: float | None = None

    def get_model_bundle(self) -> tuple[ModelBundle | None, str | None]:
        """Load and validate the local model bundle honestly (refuses synthetic/incompatible bundles)."""
        model_dir = self.settings.model_dir
        meta_path = model_dir / "metadata.json"
        if not model_dir.exists() or not meta_path.is_file():
            self._cached_bundle = None
            self._cached_bundle_mtime = None
            return (
                None,
                "Trained recognition model bundle not installed (Phase 3–5 pending). Manual sign selection is active.",
            )

        mtime = meta_path.stat().st_mtime
        if self._cached_bundle is not None and self._cached_bundle_mtime == mtime:
            return self._cached_bundle, None

        try:
            bundle = load_model_bundle(model_dir, allow_synthetic=False)
        except (IncompatibleBundleError, OSError, json.JSONDecodeError, ValueError) as exc:
            self._cached_bundle = None
            self._cached_bundle_mtime = None
            return None, f"Model bundle unavailable ({exc}). Manual sign selection is active."

        self._cached_bundle = bundle
        self._cached_bundle_mtime = mtime
        return bundle, None

    def get_capabilities(self) -> dict[str, Any]:
        """Report honest model/camera/clip/language/mode availability."""
        bundle, bundle_reason = self.get_model_bundle()
        hand_task = self.settings.model_dir.parent / "mediapipe" / "hand_landmarker.task"
        pose_task = self.settings.model_dir.parent / "mediapipe" / "pose_landmarker_lite.task"
        tasks_ready = hand_task.is_file() and pose_task.is_file()

        camera_available = bundle is not None and tasks_ready
        camera_reason: str | None = None
        recognizable_labels: list[str] = []
        bundle_info: dict[str, Any] | None = None

        if bundle is None:
            camera_reason = bundle_reason
        elif not tasks_ready:
            camera_reason = (
                "MediaPipe task model bundles missing in models/mediapipe/. "
                "Run scripts/download_mediapipe_models.py. Manual sign selection is active."
            )
        else:
            recognizable_labels = bundle.positive_labels
            bundle_info = {
                "bundle_version": bundle.metadata.get("bundle_version"),
                "model_type": bundle.metadata.get("model_type"),
                "feature_version": bundle.metadata.get("feature_version"),
                "min_confidence": bundle.min_confidence,
                "min_margin": bundle.min_margin,
                "unseen_signer_eval_available": bool(
                    bundle.metadata.get("evaluation_summary", {}).get("unseen_signer_eval_available", False)
                ),
            }

        manifest_version, clips = load_clip_manifest(self.settings.manifest_path)

        labels_meta: dict[str, Any] = {"pilot_signs": [], "candidate_additions": []}
        if self.settings.labels_path.exists():
            labels_meta = json.loads(self.settings.labels_path.read_text(encoding="utf-8"))

        manual_vocab = [s["gloss"] for s in labels_meta.get("pilot_signs", [])] + [
            s["gloss"] for s in labels_meta.get("candidate_additions", [])
        ]

        return {
            "active_mode": self.settings.active_mode,
            "has_api_key": self.settings.has_api_key,
            "camera_recognition_available": camera_available,
            "camera_status_reason": camera_reason,
            "recognizable_labels": recognizable_labels,  # Only labels from a validated non-synthetic bundle!
            "model_bundle": bundle_info,
            "manual_labels": manual_vocab,
            "verified_clips_count": len(clips),
            "verified_clip_ids": sorted(clips.keys()),
            "manifest_version": manifest_version,
            "languages": INITIAL_LANGUAGE_MATRIX,
            "default_target_lang": self.settings.default_target_lang,
            "models": self.settings.safe_summary()["models"],
            "privacy": {
                "persist_audio": self.settings.persist_audio,
                "camera_frames_sent_to_cloud": False,
                "credentials_exposed_to_browser": False,
            },
        }

    def create_draft(
        self,
        *,
        session_id: str,
        glosses: list[str],
        target_lang: str | None = None,
        context: str | None = None,
        formal: bool = False,
        request_revision: int | None = None,
    ) -> dict[str, Any]:
        """Generate a reviewable draft for the current revision; reject stale responses."""
        state = self.sessions.get_or_create(session_id)
        lang = (target_lang or state.buffer.target_lang).strip()

        if lang not in INITIAL_LANGUAGE_MATRIX:
            raise UnsupportedOptionError(
                f"Target language '{lang}' is not enabled yet.",
                code="unsupported_language",
                recovery_action="Select en-IN, hi-IN, or od-IN.",
            )

        with state.lock:
            # If caller passes an explicit older revision than the current buffer, reject immediately.
            if request_revision is not None and request_revision < state.buffer.revision:
                raise StaleRevisionError(
                    "Draft request is stale because tokens or language changed.",
                    recovery_action="Request a fresh draft for the current tokens.",
                )

            state.buffer.set_target_lang(lang)
            state.buffer.replace_all(glosses, source="manual")
            active_revision = state.buffer.revision
            active_glosses = state.buffer.gloss_list()
            if not active_glosses:
                raise UnsupportedOptionError(
                    "At least one sign token is required to build a draft.",
                    code="empty_glosses",
                    recovery_action="Select at least one manual sign token before drafting.",
                )
            state.invalidate_drafts()

        # Check session-scoped draft cache (safe, non-sensitive key).
        translate_model = (
            self.settings.translate_formal_model if formal else self.settings.translate_model
        )
        cache_key = make_draft_cache_key(
            glosses=active_glosses,
            context=context,
            target_lang=lang,
            prompt_version=PROMPT_VERSION,
            llm_model=self.settings.llm_model,
            translate_model=translate_model,
            formal=formal,
        )

        cached = state.cache.drafts.get(cache_key)
        cache_hit = False
        if cached is not None:
            source_sentence = cached["source_sentence"]
            translated_text = cached["translated_text"]
            warnings = list(cached["warnings"])
            unsupported = list(cached["unsupported_concepts"])
            state.cache.draft_hits += 1
            cache_hit = True
        else:
            # Perform network/mock calls OUTSIDE the session lock so edits during slow requests
            # can advance state.buffer.revision immediately (T06).
            draft_out, warnings = self.sarvam.draft_sentence(active_glosses, context=context)
            translation = self.sarvam.translate(
                draft_out.sentence,
                lang,
                source_lang="en-IN",
                formal=formal,
            )
            source_sentence = draft_out.sentence
            translated_text = translation.translated_text
            unsupported = list(draft_out.unsupported_concepts)
            # Store in session cache only.
            state.cache.drafts[cache_key] = {
                "source_sentence": source_sentence,
                "translated_text": translated_text,
                "warnings": list(warnings),
                "unsupported_concepts": list(unsupported),
            }

        # Re-check revision after slow call finishes — NEVER overwrite newer edits (T06)!
        with state.lock:
            if state.buffer.revision != active_revision:
                raise StaleRevisionError(
                    "Draft response arrived after tokens or language changed and was discarded.",
                    recovery_action="Review your updated tokens and request a new draft.",
                )

            draft_id = uuid.uuid4().hex
            record = DraftRecord(
                draft_id=draft_id,
                session_id=state.session_id,
                revision=active_revision,
                glosses=active_glosses,
                source_sentence=source_sentence,
                translated_text=translated_text,
                target_lang=lang,
                warnings=warnings,
                unsupported_concepts=unsupported,
                requires_confirmation=True,
                cache_hit=cache_hit,
                mode=self.settings.active_mode,
            )
            state.drafts[draft_id] = record
            state.latest_draft_id = draft_id

        return {
            "draft_id": record.draft_id,
            "session_id": record.session_id,
            "revision": record.revision,
            "glosses": record.glosses,
            "source_sentence": record.source_sentence,
            "translated_text": record.translated_text,
            "target_lang": record.target_lang,
            "warnings": record.warnings,
            "unsupported_concepts": record.unsupported_concepts,
            "requires_confirmation": True,
            "cache_hit": record.cache_hit,
            "mode": record.mode,
        }

    def edit_session_tokens(
        self,
        *,
        session_id: str,
        glosses: list[str] | None = None,
        target_lang: str | None = None,
    ) -> dict[str, Any]:
        """Edit tokens or language on a session, bumping revision and invalidating drafts."""
        state = self.sessions.get_or_create(session_id)
        with state.lock:
            if target_lang is not None:
                state.buffer.set_target_lang(target_lang.strip())
            if glosses is not None:
                state.buffer.replace_all(glosses, source="manual")
            state.invalidate_drafts()
            return {
                "session_id": state.session_id,
                "revision": state.buffer.revision,
                "glosses": state.buffer.gloss_list(),
                "target_lang": state.buffer.target_lang,
            }

    def speak_confirmed_draft(
        self,
        *,
        session_id: str,
        draft_id: str,
        revision: int,
        confirmed: bool,
        override_text: str | None = None,
        voice: str | None = None,
        pace: float = 1.0,
    ) -> TTSResult:
        """Synthesize speech ONLY for an explicitly confirmed, current-revision draft owned by session."""
        if not confirmed:
            raise ConfirmationRequiredError(
                "Explicit user confirmation is required before speaking.",
                recovery_action="Review the sentence and translation, then press Speak to confirm.",
            )

        state = self.sessions.get(session_id)
        if state is None:
            raise StaleRevisionError(
                "Draft session was not found or has been closed.",
                code="session_not_found",
                http_status=404,
                recovery_action="Create a new draft before speaking.",
            )

        with state.lock:
            record = state.drafts.get(draft_id)
            if record is None or record.session_id != session_id:
                raise StaleRevisionError(
                    "Draft ID does not belong to this session.",
                    code="draft_not_found",
                    http_status=404,
                    recovery_action="Create a fresh draft in your current session.",
                )
            if record.superseded or record.revision != state.buffer.revision or revision != record.revision:
                raise StaleRevisionError(
                    "Draft revision is outdated; speech playback was blocked.",
                    recovery_action="Draft changed after review. Confirm the latest draft before speaking.",
                )
            lang = record.target_lang
            text_to_speak = override_text.strip() if override_text and override_text.strip() else record.translated_text

        chosen_voice = voice or DEFAULT_VOICE_BY_LANG.get(lang, "shubh")
        validate_tts_options(lang, chosen_voice, pace)

        # Key audio cache strictly by exact text + lang + model + voice + pace (session-scoped).
        audio_key = make_audio_cache_key(
            exact_text=text_to_speak,
            language_code=lang,
            tts_model=self.settings.tts_model,
            voice=chosen_voice,
            pace=pace,
        )
        cached = state.cache.audio.get(audio_key)
        if cached is not None:
            state.cache.audio_hits += 1
            return TTSResult(
                audio_base64=cached["audio_base64"],
                mime_type=cached["mime_type"],
                language_code=lang,
                voice=chosen_voice,
                pace=pace,
                model=self.settings.tts_model,
                duration_ms=cached.get("duration_ms"),
                cache_hit=True,
                mode=self.settings.active_mode,
            )

        result = self.sarvam.synthesize_speech(
            text_to_speak,
            language_code=lang,
            voice=chosen_voice,
            pace=pace,
        )
        # Do not cache if the session was closed/edited during synthesis.
        if self.sessions.get(session_id) is state:
            with state.lock:
                if state.buffer.revision == revision:
                    state.cache.audio[audio_key] = {
                        "audio_base64": result.audio_base64,
                        "mime_type": result.mime_type,
                        "duration_ms": result.duration_ms,
                    }
        return result

    def caption_audio(
        self,
        *,
        session_id: str,
        audio_bytes: bytes,
        content_type: str | None = "audio/wav",
        source_hint: str = "auto",
        stt_mode: str = "transcribe",
    ) -> STTResult:
        """Transcribe short reply audio; cleans up any temp data immediately."""
        state = self.sessions.get_or_create(session_id)
        temp_file = None
        try:
            # Verify no audio persists when PERSIST_AUDIO=false; keep processing strictly in memory.
            result = self.sarvam.transcribe_audio(
                audio_bytes,
                content_type=content_type,
                source_hint=source_hint,
                stt_mode=stt_mode,
            )
            with state.lock:
                state.last_caption = result.transcript
            return result
        finally:
            if temp_file is not None:
                temp_file.unlink(missing_ok=True)
            if not self.settings.persist_audio:
                state.cleanup_temp()

    def lookup_concepts(
        self,
        *,
        caption: str,
        vocabulary_version: str | None = None,
    ) -> ConceptLookupResult:
        """Look up rights-cleared local clips for a caption without inventing signs."""
        return self.sarvam.map_concepts_to_clips(caption, vocabulary_version=vocabulary_version)

    def close_session(self, session_id: str) -> dict[str, Any]:
        """Release resources, clear drafts, caches, and temp files for a session."""
        return self.sessions.delete(session_id)
