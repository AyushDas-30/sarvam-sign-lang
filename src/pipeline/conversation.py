"""Conversation orchestrator: capabilities, forward turn, reverse turn, and revision gating."""

from __future__ import annotations

import json
import uuid
from typing import Any

from src.pipeline.cache import make_audio_cache_key, make_draft_cache_key
from src.pipeline.session import DraftRecord, SessionManager
from src.sarvam.client import SarvamService
from src.sarvam.config import (
    INITIAL_LANGUAGE_MATRIX,
    PROMPT_VERSION,
    Settings,
    default_voice_for_model,
    language_matrix_for_model,
)
from src.sarvam.errors import (
    ConfirmationRequiredError,
    StaleRevisionError,
    UnsupportedOptionError,
)
from src.sarvam.expansion_service import (
    SarvamExpansionService,
    check_document_facts_preserved,
)
from src.sarvam.meaning import check_meaning, generated_advisories
from src.sarvam.schemas import ConceptLookupResult, STTResult, TTSResult
from src.sarvam.schemas_expansion import (
    DictateResult,
    DocAIExplainResult,
    DocAIJobResult,
    FAQSearchResult,
)
from src.sarvam.validators import load_clip_manifest, validate_tts_options
from src.vision.live import VisionSessionManager, inspect_model_bundle_status


class ConversationPipeline:
    """Coordinates session state, caching, validation, and SarvamService calls."""

    def __init__(
        self,
        settings: Settings,
        sarvam: SarvamService | None = None,
        vision_manager: VisionSessionManager | None = None,
        expansion: SarvamExpansionService | None = None,
    ) -> None:
        self.settings = settings
        self.sarvam = sarvam or SarvamService(settings)
        self.expansion = expansion or SarvamExpansionService(settings, sarvam=self.sarvam)
        self.vision_manager = vision_manager or VisionSessionManager()
        self.sessions = SessionManager(default_target_lang=settings.default_target_lang, on_evict=self.vision_manager.stop_session)

    def get_capabilities(self) -> dict[str, Any]:
        """Report honest model/camera/clip/language/mode availability."""
        bundle_info = inspect_model_bundle_status(self.settings.model_dir, allow_synthetic=False)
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
            "camera_recognition_available": bool(bundle_info["available"]),
            "camera_source": self.settings.camera_mode,
            "camera_status_reason": ("Hosted classifier is not provisioned. Use manual signs until an authorized model is installed."
                                     if self.settings.camera_mode == "browser" and not bundle_info["available"] else bundle_info["reason"]),
            "recognizable_labels": list(bundle_info["recognizable_labels"]),  # Never list manual-only labels!
            "manual_labels": manual_vocab,
            "model_bundle": {
                "bundle_version": bundle_info["bundle_version"],
                "feature_version": bundle_info["feature_version"],
                "model_type": bundle_info["model_type"],
                "thresholds": bundle_info["thresholds"],
            }
            if bundle_info["available"]
            else None,
            "verified_clips_count": len(clips),
            "verified_clip_ids": sorted(clips.keys()),
            "manifest_version": manifest_version,
            "languages": language_matrix_for_model(self.settings.tts_model),
            "default_target_lang": self.settings.default_target_lang,
            "models": self.settings.safe_summary()["models"],
            "features": self.settings.safe_summary()["features"],
            "privacy": {
                "persist_audio": self.settings.persist_audio,
                "camera_frames_sent_to_cloud": False,
                "camera_landmarks_sent_to_server": self.settings.camera_mode == "browser",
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
            if request_revision is not None and request_revision != state.buffer.revision:
                raise StaleRevisionError(
                    "Draft request is stale because tokens or language changed.",
                    recovery_action="Request a fresh draft for the current tokens.",
                )
            self._require_camera_review(state)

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
            generation = state.generation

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

        with state.lock:
            cached = state.cache.drafts.get(cache_key)
        cache_hit = False
        if cached is not None:
            source_sentence = cached["source_sentence"]
            translated_text = cached["translated_text"]
            warnings = list(cached["warnings"])
            unsupported = list(cached["unsupported_concepts"])
            prism_review = cached.get("prism_review")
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
            prism_review = None
            if self.settings.enable_prism:
                prism_res = self.expansion.check_draft_with_prism(
                    active_glosses,
                    source_sentence,
                    target_lang=lang,
                    context=context,
                )
                prism_review = prism_res.model_dump()
                warnings = [*warnings, *prism_res.warnings]
            warnings = list(dict.fromkeys([*warnings, *check_meaning(
                active_glosses, source_sentence, translated_text, lang,
                mock=self.settings.active_mode == "mock",
            ), *generated_advisories(source_sentence, translated_text, lang, glosses=active_glosses)]))
            # Build cache entry; publish only if session is still current.
            entry = {
                "source_sentence": source_sentence,
                "translated_text": translated_text,
                "warnings": list(warnings),
                "unsupported_concepts": list(unsupported),
                "prism_review": prism_review,
            }

        # Re-check revision after slow call finishes — NEVER overwrite newer edits (T06)!
        with state.lock:
            if state.closed or self.sessions.get(session_id) is not state or state.generation != generation or state.buffer.revision != active_revision:
                raise StaleRevisionError(
                    "Draft response arrived after tokens or language changed and was discarded.",
                    recovery_action="Review your updated tokens and request a new draft.",
                )

            if not cache_hit and (prism_review is None or prism_review.get("status") in {"ok", "disabled"}):
                state.cache.drafts[cache_key] = entry
                while len(state.cache.drafts) > 32:
                    state.cache.drafts.pop(next(iter(state.cache.drafts)))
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
                review_required=bool(
                    warnings
                    or unsupported
                    or (prism_review is not None and prism_review.get("status") not in {"ok", "disabled"})
                ),
                requires_confirmation=True,
                cache_hit=cache_hit,
                mode=self.settings.active_mode,
                prism_review=prism_review,
            )
            state.drafts[draft_id] = record
            state.latest_draft_id = draft_id
            while len(state.drafts) > 32:
                state.drafts.pop(next(iter(state.drafts)))

        return self._draft_response(record)

    @staticmethod
    def _draft_response(record: DraftRecord) -> dict[str, Any]:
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
            "review_required": record.review_required,
            "manually_reviewed": record.manually_reviewed,
            "requires_confirmation": True,
            "cache_hit": record.cache_hit,
            "mode": record.mode,
            "prism_review": record.prism_review,
        }

    def review_draft(
        self, *, session_id: str, draft_id: str, revision: int,
        source_sentence: str, translated_text: str, meaning_confirmed: bool,
    ) -> dict[str, Any]:
        """Save a human-reviewed text pair as a new draft; never call AI or play audio here."""
        if not meaning_confirmed:
            raise ConfirmationRequiredError(
                "Explicit meaning review of both texts is required.",
                recovery_action="Correct or clarify the message, then confirm that both texts express your intent.",
            )
        source = source_sentence.strip()
        target = translated_text.strip()
        if not source or not target or len(source) > 500 or len(target) > 500:
            raise UnsupportedOptionError("Both reviewed texts must contain 1–500 characters.",
                                         code="invalid_review_text")
        state = self.sessions.get(session_id)
        if state is None:
            raise StaleRevisionError("Draft session was not found.", code="session_not_found", http_status=404)
        with state.lock:
            original = state.drafts.get(draft_id)
            if original is None or original.session_id != session_id:
                raise StaleRevisionError("Draft ID does not belong to this session.",
                                         code="draft_not_found", http_status=404)
            if (state.closed or self.sessions.get(session_id) is not state
                    or original.superseded or state.latest_draft_id != draft_id
                    or revision != original.revision or revision != state.buffer.revision):
                raise StaleRevisionError("Review is outdated. Request a fresh draft.")
            if any(gloss.strip().upper() == "UNKNOWN" for gloss in original.glosses):
                raise UnsupportedOptionError("Unknown sign must be corrected before speaking.", code="unknown_token",
                                             recovery_action="Remove or replace UNKNOWN and generate a fresh draft.")
            issues = check_meaning(original.glosses, source, target, original.target_lang,
                                   mock=self.settings.active_mode == "mock")
            if issues:
                raise UnsupportedOptionError(
                    "Meaning correction still required: " + " ".join(issues),
                    code="meaning_correction_required",
                    recovery_action="Correct both texts or edit the sign tokens, then review again.",
                )
            # If English changed while the target stayed identical, the reviewer must
            # deliberately edit/re-enter the target meaning via a new generated draft
            # or a corrected translation, rather than accidentally confirming stale text.
            if (original.target_lang != "en-IN" and source != original.source_sentence.strip()
                    and target == original.translated_text.strip()):
                raise UnsupportedOptionError(
                    "The English text changed but its translation did not.",
                    code="translation_review_required",
                    recovery_action="Update the target-language text to match, or clarify your tokens/context and regenerate.",
                )
            state.invalidate_drafts()
            record = DraftRecord(
                draft_id=uuid.uuid4().hex, session_id=session_id, revision=revision,
                glosses=list(original.glosses), source_sentence=source, translated_text=target,
                target_lang=original.target_lang, warnings=[], unsupported_concepts=[],
                review_required=False, manually_reviewed=True, mode=original.mode,
            )
            state.drafts[record.draft_id] = record
            state.latest_draft_id = record.draft_id
            while len(state.drafts) > 32:
                state.drafts.pop(next(iter(state.drafts)))
            return self._draft_response(record)

    def edit_session_tokens(
        self,
        *,
        session_id: str,
        glosses: list[str] | None = None,
        target_lang: str | None = None,
        resolved_camera_event_ids: list[str] | None = None,
    ) -> dict[str, Any]:
        """Edit tokens or language on a session, bumping revision and invalidating drafts."""
        state = self.sessions.get_or_create(session_id)
        with state.lock:
            if target_lang is not None:
                if target_lang.strip() not in INITIAL_LANGUAGE_MATRIX:
                    raise UnsupportedOptionError("Unsupported target language.")
                state.buffer.set_target_lang(target_lang.strip())
            if glosses is not None:
                state.buffer.replace_all(glosses, source="manual")
            if resolved_camera_event_ids:
                resolved = state.pending_camera_event_ids.intersection(resolved_camera_event_ids)
                if resolved:
                    state.pending_camera_event_ids.difference_update(resolved)
                    # A confirmation changes review state even if the glosses are identical.
                    state.buffer.revision += 1
            state.invalidate_drafts()
            return {
                "session_id": state.session_id,
                "revision": state.buffer.revision,
                "glosses": state.buffer.gloss_list(),
                "target_lang": state.buffer.target_lang,
                "pending_camera_event_ids": sorted(state.pending_camera_event_ids),
            }

    @staticmethod
    def _require_camera_review(state: Any) -> None:
        if state.pending_camera_event_ids:
            raise ConfirmationRequiredError(
                "Unverified camera signs remain in this session.", code="camera_review_required",
                recovery_action="Confirm, replace or remove each flagged camera event, or close the session and start again.",
            )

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
            self._require_camera_review(state)
            if any(gloss.strip().upper() == "UNKNOWN" for gloss in record.glosses):
                raise UnsupportedOptionError(
                    "Unknown sign must be corrected before speaking.",
                    code="unknown_token",
                    recovery_action="Remove or replace UNKNOWN and generate a fresh draft.",
                )
            if record.review_required:
                raise ConfirmationRequiredError(
                    "This draft needs meaning review before speech.",
                    code="meaning_review_required",
                    recovery_action="Resolve warnings and save the reviewed English and target texts before confirming speech.",
                )
            if override_text is not None and override_text.strip() != record.translated_text.strip():
                raise ConfirmationRequiredError(
                    "Edited text must be saved and reviewed before speech.",
                    code="meaning_review_required",
                    recovery_action="Save both reviewed texts, then confirm the new draft.",
                )
            generation = state.generation
            lang = record.target_lang
            text_to_speak = record.translated_text

        chosen_voice = voice or default_voice_for_model(self.settings.tts_model, lang)
        validate_tts_options(lang, chosen_voice, pace, model=self.settings.tts_model)

        # Key audio cache strictly by exact text + lang + model + voice + pace (session-scoped).
        audio_key = make_audio_cache_key(
            exact_text=text_to_speak,
            language_code=lang,
            tts_model=self.settings.tts_model,
            voice=chosen_voice,
            pace=pace,
        )
        with state.lock:
            if state.closed or state.generation != generation or self.sessions.get(session_id) is not state:
                raise StaleRevisionError("Speech was cancelled before synthesis.")
            cached = state.cache.audio.get(audio_key)
            if cached is not None and not state.closed and state.generation == generation and self.sessions.get(session_id) is state:
                state.cache.audio_hits += 1
                return TTSResult(
                    audio_base64=cached["audio_base64"], mime_type=cached["mime_type"],
                    language_code=lang, voice=chosen_voice, pace=pace,
                    model=self.settings.tts_model, duration_ms=cached.get("duration_ms"),
                    cache_hit=True, mode=self.settings.active_mode,
                )

        result = self.sarvam.synthesize_speech(
            text_to_speak, language_code=lang, voice=chosen_voice, pace=pace,
        )
        with state.lock:
            if state.closed or self.sessions.get(session_id) is not state or state.generation != generation or state.buffer.revision != revision:
                raise StaleRevisionError("Speech response discarded because the reviewed draft changed or session closed.")
            state.cache.audio[audio_key] = {
                "audio_base64": result.audio_base64, "mime_type": result.mime_type,
                "duration_ms": result.duration_ms,
            }
            while len(state.cache.audio) > 8:
                state.cache.audio.pop(next(iter(state.cache.audio)))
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
        with state.lock:
            state.caption_generation += 1
            generation = state.caption_generation
        try:
            # Verify no audio persists when PERSIST_AUDIO=false; keep processing strictly in memory.
            result = self.sarvam.transcribe_audio(
                audio_bytes,
                content_type=content_type,
                source_hint=source_hint,
                stt_mode=stt_mode,
            )
            with state.lock:
                if state.closed or self.sessions.get(session_id) is not state or state.caption_generation != generation:
                    raise StaleRevisionError("Caption response discarded because session or reply changed.")
                state.last_caption = result.transcript
            return result
        finally:
            if temp_file is not None:
                temp_file.unlink(missing_ok=True)
            if not self.settings.persist_audio:
                state.cleanup_temp()

    def dictate_audio(
        self,
        *,
        session_id: str,
        audio_bytes: bytes,
        content_type: str | None = "audio/wav",
        language_code: str = "en-IN",
        mode: str = "transcribe",
    ) -> DictateResult:
        """Return raw + polished reply text via Dictate without overwriting visible raw captions."""
        state = self.sessions.get_or_create(session_id)
        try:
            result = self.expansion.dictate_audio(
                audio_bytes,
                content_type=content_type,
                language_code=language_code,
                mode=mode,
            )
            with state.lock:
                if state.closed or self.sessions.get(session_id) is not state:
                    raise StaleRevisionError("Dictate reply arrived after session closure.")
            return result
        finally:
            if not self.settings.persist_audio:
                state.cleanup_temp()

    def parse_document(
        self,
        *,
        session_id: str,
        pdf_bytes: bytes,
        filename: str,
        content_type: str | None = "application/pdf",
        language: str = "en-IN",
        consent_external_processing: bool = False,
        request_id: str | None = None,
    ) -> DocAIJobResult:
        """Parse a public/synthetic PDF notice mapped strictly to the initiating session."""
        state = self.sessions.get_or_create(session_id)
        rid = request_id or uuid.uuid4().hex
        with state.lock:
            if state.closed or rid in state.pending_doc_requests or len(state.pending_doc_requests) >= 2:
                raise UnsupportedOptionError("Another document request is already pending.", code="document_busy", http_status=409)
            state.pending_doc_requests.add(rid)
        try:
            result = self.expansion.parse_document(
                pdf_bytes,
                filename=filename,
                session_id=session_id,
                content_type=content_type,
                language=language,
                consent_external_processing=consent_external_processing,
                is_cancelled=lambda: state.closed or rid not in state.pending_doc_requests,
            )
            with state.lock:
                if state.closed or self.sessions.get(session_id) is not state or rid not in state.pending_doc_requests or result.status == "cancelled":
                    raise StaleRevisionError(
                        "Document parse result discarded because the session or job was closed.",
                        recovery_action="Start a new upload if you still need this notice.",
                    )
                state.doc_jobs[result.job_id] = result
                while len(state.doc_jobs) > 8:
                    state.doc_jobs.pop(next(iter(state.doc_jobs)))
            return result
        finally:
            with state.lock:
                state.pending_doc_requests.discard(rid)

    def get_document_job(self, *, session_id: str, job_id: str) -> DocAIJobResult | None:
        state = self.sessions.get(session_id)
        if state is None:
            return None
        with state.lock:
            return state.doc_jobs.get(job_id)

    def delete_document_job(self, *, session_id: str, job_id: str) -> bool:
        state = self.sessions.get(session_id)
        if state is None:
            return False
        with state.lock:
            if job_id in state.pending_doc_requests:
                state.pending_doc_requests.discard(job_id)
                return True
            removed = state.doc_jobs.pop(job_id, None) is not None
            if removed:
                state.cancelled_doc_jobs.add(job_id)
                if len(state.cancelled_doc_jobs) > 32:
                    state.cancelled_doc_jobs.pop()
            return removed

    def explain_document(
        self,
        *,
        session_id: str,
        job_id: str,
        target_lang: str | None = None,
    ) -> DocAIExplainResult | None:
        state = self.sessions.get(session_id)
        if state is None:
            return None
        with state.lock:
            job = state.doc_jobs.get(job_id)
        if job is None:
            return None
        lang = (target_lang or state.buffer.target_lang or "en-IN").strip()
        if lang not in INITIAL_LANGUAGE_MATRIX:
            raise UnsupportedOptionError(
                f"Target language '{lang}' is not enabled yet.",
                code="unsupported_language",
                recovery_action="Select en-IN, hi-IN, or od-IN.",
            )
        source_excerpt = job.extracted_text[:2000].strip()
        warnings = list(job.warnings)
        if len(job.extracted_text) > 2000:
            warnings.append("Summary covers only the first 2,000 characters; read all parsed pages above.")
        if self.settings.active_mode == "mock":
            # Keep exact source dates/numbers in the mock plain-language explanation.
            plain_language = f"Plain-language summary (mock): {job.pages[0].text}" if job.pages else source_excerpt
        elif job.source_lang != "en-IN":
            plain_language = source_excerpt
            warnings.append("Non-English notice: showing the original excerpt before translation; verify the declared source language.")
        else:
            client = self.sarvam._ensure_live_allowed()
            resp = client.chat.completions(
                model=self.settings.llm_model,
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "Rewrite this public college notice in 2-3 short, plain-language English sentences "
                            "for a student help desk. Preserve ALL notice numbers, dates, times, form IDs, and room "
                            "numbers exactly. Do not invent instructions."
                        ),
                    },
                    {"role": "user", "content": source_excerpt},
                ],
                temperature=0.0,
                max_tokens=220,
                request_options=self.sarvam._request_options(),
            )
            choices = getattr(resp, "choices", None) or []
            content = getattr(getattr(choices[0], "message", None), "content", None) if choices else None
            if not isinstance(content, str) or not content.strip():
                plain_language = source_excerpt
                warnings.append("Plain-language simplification unavailable; showing source text directly.")
            else:
                candidate = content.strip()
                # Until the team has a verified fact-level validator, do not present
                # an invented paraphrase as trustworthy. Preserve the source verbatim.
                if candidate != source_excerpt:
                    warnings.append("Generated simplification cannot be verified verbatim; showing the original excerpt for review.")
                    plain_language = source_excerpt
                else:
                    plain_language = candidate
        translation = self.sarvam.translate(plain_language, lang, source_lang=job.source_lang)
        warnings.extend(check_document_facts_preserved(source_excerpt, plain_language, translation.translated_text))
        with state.lock:
            if state.closed or self.sessions.get(session_id) is not state or state.doc_jobs.get(job_id) is not job:
                raise StaleRevisionError("Document explanation arrived after the notice or session was cleared.")
        return DocAIExplainResult(
            job_id=job_id,
            source_excerpt=source_excerpt,
            plain_language=plain_language,
            translated_text=translation.translated_text,
            target_lang=lang,
            warnings=list(dict.fromkeys(warnings)),
            requires_confirmation=True,
            mode=self.settings.active_mode,
        )

    def search_faq(
        self,
        *,
        query: str,
        top_k: int = 3,
        explain: bool = False,
    ) -> FAQSearchResult:
        return self.expansion.search_faq(query, top_k=top_k, explain=explain)

    def lookup_concepts(
        self,
        *,
        caption: str,
        vocabulary_version: str | None = None,
    ) -> ConceptLookupResult:
        """Look up rights-cleared local clips for a caption without inventing signs."""
        return self.sarvam.map_concepts_to_clips(caption, vocabulary_version=vocabulary_version)

    def record_camera_event(
        self,
        *,
        session_id: str,
        event_id: str,
        label: str,
        allow_create: bool = True,
        uncertain: bool = False,
    ) -> dict[str, Any]:
        """Append a deduplicated camera token into the unified session buffer."""
        state = self.sessions.get_or_create(session_id) if allow_create else self.sessions.get(session_id)
        if state is None:
            return {"session_id": session_id, "appended": False, "glosses": []}
        with state.lock:
            if state.closed or self.sessions.get(session_id) is not state:
                return {"session_id": session_id, "appended": False, "glosses": []}
            appended = len(state.buffer.tokens) < 50 and state.buffer.append(label, event_id=event_id, source="camera")
            if appended:
                if uncertain or label.strip().upper() in {"YES", "NO"}:
                    state.pending_camera_event_ids.add(event_id)
                state.invalidate_drafts()
            return {
                "session_id": state.session_id,
                "appended": appended,
                "event_id": event_id,
                "label": label,
                "revision": state.buffer.revision,
                "glosses": state.buffer.gloss_list(),
            }

    def close_session(self, session_id: str) -> dict[str, Any]:
        """Release resources (including any active local camera), clear drafts, caches, and temp files."""
        vision_res = self.vision_manager.stop_session(session_id)
        result = self.sessions.delete(session_id)
        result["camera_stopped"] = bool(vision_res.get("stopped", False))
        result["devices_released"] = bool(
            result.get("devices_released", True) and vision_res.get("devices_released", True)
        )
        return result
