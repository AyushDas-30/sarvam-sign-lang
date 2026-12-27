# Architecture Graph & Decisions | SignSetu

Major architectural decisions for SignSetu. Updated at phase boundaries.

## ADR-001: Single Frontend Stack (Phase 0)
- **Decision**: React + TypeScript frontend communicating with a local FastAPI Python backend bound to `127.0.0.1`.
- **Rationale**: Matches `guide.md` §3 default, cleanly separates local Python device ownership (OpenCV/MediaPipe/Sarvam key) from browser UI, and avoids maintaining two frontends.

## ADR-002: Strict Mode Separation (Phase 1)
- **Decision**: Three explicit modes returned in `GET /capabilities` and every response:
  - `live`: requires `SARVAM_API_KEY`, `MOCK_SARVAM=false`, `OFFLINE_DEMO_MODE=false`.
  - `mock`: deterministic zero-network fixtures (`MOCK_SARVAM=true`); fails immediately if outbound network access is attempted.
  - `offline_demo`: curated static examples (`OFFLINE_DEMO_MODE=true`); never claims live recognition or synthesis.
- **Rationale**: Prevents silent fallback, accidental spend, or misleading claims during demos and tests.

## ADR-003: Revision-Gated Drafts & Human Confirmation (Phase 1)
- **Decision**: Every token edit or target language change increments session `revision` and invalidates prior drafts. `POST /speak` requires `confirmed=true`, a valid `draft_id` owned by the same `session_id`, and an exact `revision` match.
- **Rationale**: Ensures stale LLM/translation responses can never overwrite newer edits or trigger speech autonomously.

## ADR-004: Privacy & Device Boundary (Phase 0–1)
- **Decision**: Bind FastAPI to `127.0.0.1`, restrict HTTP CORS and WebSocket origins, keep `SARVAM_API_KEY` solely in Python env, disable persistent history/audio by default (`PERSIST_AUDIO=false`), never log message text/transcripts/credentials, and resolve sign clip IDs strictly server-side against `assets/sign_cards/manifest.json`.
- **Rationale**: Protects user privacy, API credentials, and prevents LLM hallucinated clip IDs or path traversal.

## Data Flow (Phase 1 Active Path)

```mermaid
flowchart LR
    U[Manual tokens / CLI / UI] --> B[Session Buffer + Revision]
    B --> D[Sarvam 105B Draft]
    D --> V[Schema + Polarity/Number/Name Check]
    V --> T[Mayura Translate if non-English]
    T --> R[Review + Explicit Confirm]
    R --> S[Bulbul TTS]
    M[Short Audio WAV] --> A[Saaras STT transcribe/translate]
    A --> C[Full Caption Display]
    C --> K[105B Concept Map + Manifest Filter]
    K --> L[Local Verified Clips Only]
```

## ADR-005: Shared `(30, 142)` Feature Contract & MediaPipe Tasks API (Phase 3)
- **Decision**: All recording, training, and live inference share `src/vision/features.py` (`feature_version="1.0.0"`, tensor `(30, 142)`, pooled RF vector `(710,)`). Raw MediaPipe extraction lives behind `src/vision/extractor.py` supporting `mediapipe==1.5.0`'s `mp.tasks` API (local `.task` bundles in gitignored `models/mediapipe/`) and legacy `mp.solutions`.
- **Rationale**: Prevents train/serve skew, keeps frames strictly on-device, guarantees finite masked tensors across dropouts and mirrored previews, and separates synthetic pipeline verification from real consented human recordings.

## ADR-006: Versioned Model Bundle & Decision Gate (Phase 4)
- **Decision**: Package Random Forest weights with `metadata.json` (`src/ml/bundle.py`) enforcing strict compatibility on `feature_version`, `window_steps`, `per_step_dim`, `forest_feature_dim`, `labels == classifier.classes_`, and rejecting synthetic smoke bundles in production. Gate predictions through `GestureDecisionEngine` (`src/ml/decision.py`) for hold suppression, ~250 ms stability, sustained neutral release, and review-only idle timeout.
- **Rationale**: Refuses silent train/serve mismatches, keeps synthetic dry-runs isolated from `models/current/`, and prevents duplicate tokens or autonomous speech. PyTorch GRU / 1D CNN is deferred until real confusion matrices warrant it.

## ADR-007: Live Loopback Vision Loop & Unified Deduplicated Buffer (Phase 5)
- **Decision**: Local Python (`src/vision/live.py`) owns OpenCV capture, MediaPipe Tasks inference, and RF classification in separate threads connected by a single latest-frame slot (dropping stale frames when inference lags). `WS /vision` serializes outbound events with an asyncio lock, validates origins, streams optional loopback-only JPEG previews, appends `accepted` tokens with `event_id` dedup to the server session buffer, and guarantees camera release on `stop`, disconnect, `camera_lost`, or `DELETE /session`. The React client feeds `accepted` tokens into the exact same editable buffer as manual chips.
- **Rationale**: Zero camera frames ever leave the device, cloud latency never blocks the camera loop, and any camera/model failure drops straight back to manual selection without losing user tokens.

## ADR-005: Browser-Side PCM WAV Capture & Clip Serving (Phase 2)
- **Decision**: Capture push-to-talk microphone audio in the browser via Web Audio API and encode genuine 16 kHz mono 16-bit PCM WAV buffers (decoding uploaded non-WAV files via `AudioContext.decodeAudioData` instead of renaming containers). Serve local verified clips strictly through `GET /sign-clips/{clip_id}` after manifest rights-clearance and `relative_to` containment checks.
- **Rationale**: Eliminates any `ffmpeg` requirement on Windows while preserving strict backend `RIFF`/`WAVE` validation and preventing path traversal or unverified clip exposure.

## ADR-006: Pure Revision Buffer & Stale-Response Cancellation (Phase 2)
- **Decision**: Frontend tracks a local `bufferRef` revision synchronized via `POST /session/edit`. Every token edit or language switch aborts in-flight `POST /draft` calls, increments a request sequence counter, marks any displayed draft outdated, revokes object URLs, and locks **Confirm & Speak** until a fresh draft returns for the current revision. Side effects execute outside React state updaters to remain StrictMode-safe.
- **Rationale**: Guarantees late network responses cannot overwrite newer edits or unlock speech playback for outdated text (T06).
