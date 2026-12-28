# What We Built | SignSetu Build Log

Measured results, phase status, and blockers. Dates in IST. Leave unmeasured values as `Unmeasured`.

## Environment Snapshot (25 Dec 2026)

- **Repo**: `https://github.com/AyushDas-30/sarvam-sign-lang.git` (branch `main`, initial commit `36cb459`)
- **OS**: Windows 11 Home Single Language (PowerShell 5.1)
- **RAM**: 15.43 GB total (~2.63 GB free during setup)
- **Python**: 3.13.5 (64-bit) — isolated venv at `.venv`
- **Node / npm**: v26.13.1 / 11.20.0
- **Detected devices**: `HP True Vision FHD Camera` (OK), `Microphone Array` (OK), `Headset Microphone` (OK), `Speaker` / `Headphone` (OK)
- **External tools**: `ffmpeg` not installed (audio path enforces validated mono WAV upload/conversion boundary; browser-side WebM decoding notes added for Phase 2)
- **Sarvam API key**: Not set in environment or `.env` during Phase 0–1 (all automated checks ran in strict zero-network `MOCK_SARVAM=true` mode and explicit `OFFLINE_DEMO_MODE` fixture mode)

## Phase 0 · Setup — Status (25 Dec 2026)

- **Architecture decision**: React + TypeScript frontend + local FastAPI Python service bound to `127.0.0.1` (single UI path, per `guide.md` §3).
- **Repo layout created**: `.gitignore`, `.env.example`, `src/{app,vision,ml,sarvam,pipeline}`, `assets/sign_cards/manifest.json`, `data/metadata/{labels,golden_cases}.json`, `models/reports/`, `docs/{what_we_build,futher_features,arch_graph}.md`, `tests/`, `scripts/`.
- **Blockers / User Actions Required**:
  - Confirm Luma team registration and Open Initiative track selection.
  - Confirm public visibility of `https://github.com/AyushDas-30/sarvam-sign-lang.git` in a signed-out browser.
  - Create `.env` from `.env.example`, add `SARVAM_API_KEY`, verify Indus credit balance, and run `scripts/smoke_conversation.py --live` for real Sarvam output & caption verification.
- **Dependency check**:
  - Installed and pinned in `requirements.txt`: `sarvamai==0.1.52`, `fastapi==0.168.5`, `pydantic==2.14.4`, `uvicorn==0.58.0`, `python-dotenv==1.2.4`, `python-multipart==0.0.37`, `httpx==0.29.0`, `pytest==9.2.0`.
  - Confirmed `mediapipe` (latest `1.5.0`) has packages available for Python 3.13 (deferred installation to Phase 3).
  - Verified actual `sarvamai 0.1.52` SDK signatures: `chat.completions` (`sarvam-105b-conversations`), `text.translate` (`mayura:v1`, `sarvam-translate:v1`), `text_to_speech.convert` (`language_code=...`, `output_audio_codec="wav"`, `bulbul:v4-flash`), `speech_to_text.transcribe` (`saaras:v4`, `mode="transcribe"`).

## Phase 1 · Conversation — Status (25 Dec 2026)

- Implemented `src/sarvam/` (config, errors, schemas, validators, client with zero-network mock guard & bounded retry policy, deterministic mocks with Unicode concept tokenization, explicitly labeled offline examples).
- Implemented `src/pipeline/` (deduplicated revision-checked token buffer, session-scoped cache, session teardown, conversation orchestrator).
- Implemented `src/app/` FastAPI loopback service (`GET /health`, `GET /capabilities`, `GET /offline-examples`, `POST /session/edit`, `POST /draft`, `POST /speak`, `POST /caption`, `POST /concepts`, `DELETE /session`, `WS /vision` stub reporting `model_unavailable`).
- Implemented `scripts/smoke_conversation.py` supporting `--mock`, `--offline`, and `--live` modes.
- **Automated test results (25 Dec 2026 IST)**: `25 passed, 1 warning in 1.87s` (`.venv\Scripts\python.exe -m pytest -v`).
  - Covers Phase 0 config/layout/manifest/golden cases, buffer deduplication & revisions, T01, T02 (API), T06, T07 (mock/validator), T08 (mock), T09, T10 (API), T11 (fault injection), T12, T13, T15 (API), and stubbed live SDK adapter signatures/retry policy.
- **Smoke CLI checks (25 Dec 2026 IST)**:
  - `--mock --lang od-IN`: drafted `"I need help."`, translated `"ମୋତେ ସାହାଯ୍ୟ ଦରକାର।"`, synthesized WAV (`b64_len=20328`), captioned Odia sample, matched 0 clips with all 5 Odia tokens preserved in `unsupported_spans` and `caption_only=True`, closed session cleanly.
  - `--mock --lang hi-IN`: drafted `"I need help."`, translated `"मुझे मदद चाहिए।"`, synthesized WAV (`b64_len=16060`), captioned Hindi sample, matched 0 clips with all 10 Hindi tokens preserved in `unsupported_spans` and `caption_only=True`, closed session cleanly.
  - `--offline`: emitted 3 explicitly labeled `offline_demo` examples (`live_recognition: false`, `live_synthesis: false`).
- Live API latency/credits/audio playback: **Unmeasured** (no `SARVAM_API_KEY` present).
- ISL signer / Deaf user review: **Pending Phase 3**.

## Phase 2 · Interface — Status (25 Dec 2026)

- **Frontend stack (`frontend/`)**: React 19 + TypeScript 5.7 + Vite 6 bound strictly to `127.0.0.1:5173`, with `frontend/package-lock.json` committed.
- **Core modules implemented**:
  - `src/lib/api.ts`: typed loopback API client with `AbortController`, revision guards, and `WS /vision` helper.
  - `src/lib/buffer.ts`: pure token buffer helpers with `event_id` deduplication and revision bumps (side effects kept outside React state updaters for StrictMode safety).
  - `src/lib/audio.ts`: browser-side 16 kHz mono 16-bit PCM WAV recorder & Web Audio decoder (no `ffmpeg` needed; inspects real `RIFF`/`WAVE` headers), explicit consent gating, mic error recovery text, and mock-only synthetic test WAV helper.
  - `src/components/StudentPanel.tsx`: camera unavailable/fallback status + framing hint, output language/voice/pace/formal controls, pilot vs manual-only sign chips, custom name/number token input, editable token tray (Move, Replace, Remove), Undo, confirmation-gated Clear, draft review with warnings & editable override text, explicit Confirm & Speak, Replay Audio, and Show Text fallback.
  - `src/components/StaffPanel.tsx`: privacy notice + explicit consent checkbox before push-to-talk recording, WAV/audio upload conversion, manual typed-reply fallback, persistent full caption card (`Noto Sans Odia` / `Noto Sans Devanagari` / `Inter`), verified clip lookup with `show_caption_only` safety notice and unsupported spans highlighted.
  - `src/components/OfflineExamplesPanel.tsx`: explicitly labeled `offline_demo` examples (`live_recognition: false`, `live_synthesis: false`).
  - `src/components/DevDiagnosticsPanel.tsx`: collapsed-by-default diagnostics & session teardown (`DELETE /session`), logging zero message text, prompts, or credentials.
  - `src/components/FullTextModal.tsx`: high-contrast full-text display modal with `Esc` close.
- **Backend hardening**: added `GET /sign-clips/{clip_id}` in `src/app/main.py` serving strictly rights-cleared local manifest entries with directory containment check; bumped health/app metadata to `phase-2-interface` / `0.2.0-phase2`. Added `tests/test_phase2_sign_clips.py`.
- **Verification note**:
  - `npm --prefix frontend run typecheck` (`tsc --noEmit`): passed.
  - `npm --prefix frontend run test` (`vitest run`): **13 passed (13)** across `audio_and_buffer.test.ts` (4) and `App.test.tsx` (9), covering T02, T06, T08, T10 (backend error & browser mic denial), T13, T14, T15, consent gating, and PCM WAV encoding/header checks.
  - `npm --prefix frontend run build` (`tsc -b && vite build`): passed in `710ms` (`dist/index.html 0.80 kB`, `dist/assets/index-CjWnyRf2.css 12.46 kB`, `dist/assets/index-BzMg4GiJ.js 280.25 kB`).
  - Python `py_compile` passed on `src/app/main.py` and `tests/test_phase2_sign_clips.py`; **pytest was not re-run on this machine** because no `.venv` with `fastapi`/`pytest` is installed in this workspace checkout (run `.\.venv\Scripts\python.exe -m pytest -v` once `.venv` is restored).
  - Live browser audio/mic hardware exchange & live Sarvam API playback: **Unmeasured** (pending `.venv` + `SARVAM_API_KEY`).

## Phase 3 · Data — Status (26 Dec 2026)

- **Dependencies installed & pinned in `requirements.txt`**: `numpy==2.5.5`, `opencv-python==5.1.0.95`, `mediapipe==1.5.0`.
  - **Important compatibility finding**: `mediapipe==1.5.0` on Python 3.13 exposes **`mp.tasks`** only (`has solutions: False, has tasks: True`). `src/vision/extractor.py` supports `mp.tasks` (`HandLandmarker` + `PoseLandmarker`) with local `.task` bundles stored in gitignored `models/mediapipe/` via `scripts/download_mediapipe_models.py` (and retains legacy `mp.solutions` fallback for older installs).
- **Camera probe finding**: Windows MSMF backend opened camera index 0 (`HP True Vision FHD Camera`) then returned read error `-1072873822` (common when privacy shutter/permission blocks capture or DSHOW is needed). `record_clip_from_camera` supports `--camera-backend auto|dshow|msmf` with clean `release()` in `finally`.
- **Implemented Phase 3 modules & metadata**:
  - `data/metadata/feature_spec.json` and `data/metadata/recordings_template.json` (public-safe schemas; no PII or real consent forms committed).
  - `src/vision/metadata.py`: `RecordingMetadata` with email/PII rejection, safe relative paths, and consent/synthetic training gates (`validate_ready_for_training`).
  - `src/vision/features.py`: shared `(30, 142)` feature extractor (`FEATURE_VERSION = "1.0.0"`) with aspect-scaled pixels, palm/shoulder normalization with tiny-denominator guards, mirrored-preview X-flip preserving anatomical left/right slots, timestamp-based velocity reset across gaps, validity-aware interpolation so dropped frames never blend toward zero, zeroing of invalid slots, finite-only guarantee, low-evidence window rejection, and `(710,)` Random Forest pooling.
  - `src/vision/extractor.py`: local MediaPipe wrapper (`mp.tasks` + legacy `mp.solutions`).
  - `src/vision/recorder.py`, `scripts/record_pilot.py`, `scripts/replay_sample.py`, `scripts/prepare_dataset.py`, `scripts/download_mediapipe_models.py`.
  - `src/ml/splits.py`: signer-disjoint splitting (`signer_disjoint_3way`, `signer_holdout_2way_session_val`, `session_holdout_1signer` marking unseen-signer eval **UNAVAILABLE**) keeping all `recording_id` derivatives together.
- **Automated verification (26 Dec 2026 IST)**:
  - `.\.venv\Scripts\python.exe -m pytest -v` → **42 passed, 1 warning in 3.18s** (Phases 0, 1, 2 `test_phase2_sign_clips.py`, and Phase 3 `test_phase3_features.py` + `test_phase3_splits.py`).
  - `scripts/replay_sample.py --synthetic-dry-run` → all 6 classes verified `shape=[30, 142]`, `all_finite=true`, `masks_zeroed_ok=true`, including hidden left hand (`YES`).
  - `scripts/prepare_dataset.py --synthetic-dry-run` → 36 synthetic clips across 3 synthetic signers split cleanly (`signer_disjoint_3way`, zero leakage); report saved to `models/reports/phase3_synthetic_dryrun_report.json` (explicitly labeled synthetic dry-run only).
  - **Real MediaPipe Tasks smoke test (26 Dec 2026 IST)**: downloaded `hand_landmarker.task` (7.46 MB) and `pose_landmarker_lite.task` (5.51 MB) into gitignored `models/mediapipe/`; initialized `MediaPipeLandmarkExtractor` (`backend: tasks`), ran `process_bgr` on a `480×640` BGR frame → `vec_shape: (142,) finite: True flags: [0.0, 0.0, 0.0]`, closed cleanly.
  - **Phase 2 backend test verification**: `tests/test_phase2_sign_clips.py` now ran and passed inside the 42-test suite.

## Phase 4 · Recognition — Status (26 Dec 2026)

- **Dependencies installed & pinned in `requirements.txt`**: `scikit-learn==1.10.0`, `joblib==1.6.0` (plus `scipy==1.18.1`).
- **Implemented Phase 4 modules**:
  - `src/ml/bundle.py`: versioned model bundle save/load (`model.joblib` + `metadata.json` with `bundle_version`, `labels`, `feature_version`, `window_steps`, `forest_feature_dim`, `thresholds`, dependency versions, `is_synthetic_smoke_bundle`, aggregate report). Refuses incompatible feature/shape/label-order bundles, path traversal, and synthetic bundles when `allow_synthetic=False`.
  - `src/ml/train.py`: balanced Random Forest baseline (`n_jobs=1` for predictable RAM), training-only modest speed-jitter + Gaussian noise augmentation (never mirroring, invalid masks kept strictly zeroed), validation-only confidence & margin grid tuning, separate validation & final test metrics (Macro-F1, per-class precision/recall, top-1, top-3, confusion matrix, unknown/background rejection rate).
  - `src/ml/decision.py`: `GestureDecisionEngine` (`Idle` → `Candidate` → `Accepted` → sustained neutral release → `Idle`; `suggest_review` on idle timeout without automatic speech; one event per hold with unique `event_id`).
  - `scripts/train_baseline.py`: CLI supporting real consented recordings and `--synthetic-dry-run` (keeps `models/current/` empty until real human recordings are trained).
- **Temporal alternative decision**: PyTorch GRU / 1D CNN intentionally deferred until real human pilot confusion matrices show sequence/direction errors dominating the Random Forest baseline.
- **Automated verification (26 Dec 2026 IST)**:
  - `.\.venv\Scripts\python.exe -m pytest -v` → **48 passed** (Phases 0–4, including `test_phase4_ml.py` covering augmentation, RF train/tune/eval/bundle round-trip, incompatible-bundle rejections, `T03` hold-release-repeat decision logic, and `T04` noise rejection + no auto-speech).
  - `scripts/train_baseline.py --synthetic-dry-run` → exited 0; 108 synthetic clips across 3 synthetic signers (`signer_disjoint_3way`, zero leakage); report saved to `models/reports/phase4_synthetic_dryrun_report.json` (explicitly labeled synthetic dry-run only — **not** deployed to `models/current/` and **not** counted as real ISL accuracy).
- **Real recognition metrics**: **Unmeasured** (awaiting consented Phase 3 pilot recordings). `GET /capabilities` remains `camera_recognition_available: false` until a real non-synthetic bundle is installed in `models/current/`.

## Phase 5 · Integration — Status (27 Dec 2026)

- **Built on `main` (`fddd8bc`) without merging `phase3-4-data-baseline` (`7073352`)** per user instruction, keeping zero file overlap with `recorder.py`, `record_pilot.py`, `splits.py`, and `train_baseline.py` so the branch merges cleanly later.
- **Backend live vision (`src/vision/live.py`, `src/pipeline/conversation.py`, `src/app/main.py`)**:
  - `inspect_model_bundle_status`: validates `models/current/` using `load_model_bundle(allow_synthetic=False)` so synthetic/corrupt/incompatible bundles are refused honestly in `GET /capabilities` (and `BACKGROUND` is excluded from `recognizable_labels`).
  - `LiveVisionRunner`: local OpenCV capture (prefers `dshow` with frame-read check on Windows) + MediaPipe Tasks extractor (unflipped input) + shared `(30, 142)` window extractor + `ModelBundle` + `GestureDecisionEngine`. Uses a single-slot latest-frame buffer (discards stale frames if inference lags), zero cloud calls on the camera loop, optional throttled loopback-only JPEG preview, and guaranteed device release on stop, disconnect, camera loss, or `DELETE /session`.
  - `VisionSessionManager` + `WS /vision`: supports `start`, `stop`, `reset`, `ping` with strict origin validation, lock-serialized outbound sends, server-side `event_id` deduplication into the unified session buffer, and automatic camera release on `DELETE /session`.
- **Frontend live camera integration (`frontend/src/`)**:
  - Updated `types/api.ts`, `StudentPanel.tsx`, `DevDiagnosticsPanel.tsx`, `App.tsx`, and `app.css` with Start/Stop Local Camera controls, loopback preview + framing guide, live `Idle/Candidate/Accepted/Review` state, top-3 candidate confidence bars, review-only pause banner (never auto-speaks), camera-lost fallback keeping existing edited tokens, and deduplicated status notices.
  - Accepted camera tokens flow into the exact same `appendToken(..., { eventId, source: "camera" })` buffer with `Cam` badges, identical Replace/Move/Undo/Remove editing, and draft invalidation.
- **Automated verification (27 Dec 2026 IST)**:
  - `.\.venv\Scripts\python.exe -m pytest -v` → **52 passed** across Phases 0–5 (48 prior + 4 in `tests/test_phase5_integration.py`, covering synthetic/corrupt bundle rejection, hold-release-repeat + missing-hand abstention, camera loss fallback + release, and end-to-end `WS /vision` dedup + draft/speak + `DELETE /session` camera release).
  - `npm --prefix frontend ci`, `typecheck`, `vitest run` (**14 passed** including `vision_phase5.test.tsx`), and `vite build` (`dist/assets/index-DiTN41aY.js 285.34 kB`).
- **Measured local stage latency (`models/reports/phase5_latency_report.json`)**:
  - Hardware: Windows 11, Python 3.13.5, Intel64 Family 6 Model 170 Stepping 4.
  - Local feature extraction + Random Forest (200 trees) + `GestureDecisionEngine` (60 warm synthetic windows; excludes MediaPipe frame capture & live Sarvam cloud calls): cold **49.592 ms**, warm median **59.546 ms**, p95 **121.652 ms**, min **32.937 ms**, max **746.801 ms** (`16.79 Hz` theoretical ceiling).
- **Still pending / unmeasured**:
  - Live webcam human hold/repeat/correction/rejection test on the merged `phase3-4-data-baseline` `S01` real bundle (`models/current/`).
  - Uncached live Sarvam API conversation & Indus credit measurement (awaiting `SARVAM_API_KEY`).

## Phase 6 · Reliability — Status (27 Dec 2026)

- **Built & pushed on branch `phase-5`** (keeping `main` and `phase3-4-data-baseline` untouched).
- **Bugs & inconsistencies caught and fixed during Phase 6**:
  1. `src/sarvam/mocks.py`: golden case `G10` (`["NO", "I", "NO", "UNDERSTAND"]`) omitted `"not"` — fixed to `"No, I do not understand."` (**20/20** automated golden contract checks now pass; `human_reviewed: false` honestly recorded in `models/reports/phase6_golden_cases_report.json`).
  2. `src/app/main.py`: `WS /vision` now flushes stale queued pre-stop frames before emitting `stopped` so clients immediately receive `devices_released: true`.
  3. `frontend/src/components/StudentPanel.tsx` & `App.tsx`: review-suggestion banner said *"Request Draft"* instead of actual button label **"Review & Draft"** — aligned both copy strings.
  4. `README.md`: refreshed stale Phase 0–2 wording, `WS /vision` docs, `npm ci`, `download_mediapipe_models.py`, and `audit_repo.py` commands.
  5. `frontend/vite.config.ts`: raised Vitest `testTimeout` to `15000ms` to prevent Windows parallel jsdom timeouts.
- **Verification results (27 Dec 2026 IST)**:
  - `scripts/audit_repo.py` (`models/reports/phase6_repo_audit.json`): **87 tracked files**, zero forbidden files, zero secrets, zero metadata emails, zero `.env` in Git history (`security_checks_passed: true`). One pre-existing broken link noted in `guide.md` (`review.md`, archived outside this repo).
  - `pip check`: `No broken requirements found.`
  - `.\.venv\Scripts\python.exe -m pytest -v`: **57 passed** across Phases 0–6 (after `WS /vision` stop-flush fix; `test_phase6_reliability.py` 5/5 + `test_phase5_integration.py` 4/4 re-verified).
  - Frontend: `typecheck` (`tsc --noEmit`) passed, `vitest run` **15/15 passed** across 4 test files (including `accessibility_phase6.test.tsx`), `vite build` succeeded (`dist/assets/index-BN6tfGeP.js 285.35 kB`).
  - **Fresh clean-directory smoke (`T16`)**: extracted `git archive HEAD` into a temp directory and ran `smoke_conversation.py --mock --lang od-IN` and `--lang hi-IN` (`exit: 0`).
  - **Resource snapshot**: `15.43 GB` total RAM (`2.29 GB` free during concurrent test run); 40 repeated create-draft-speak-close sessions stayed well below `5 MB` delta via `tracemalloc`.
- **Still pending human / live checks**:
  - Fluent human review of `data/metadata/golden_cases.json` (`human_reviewed: 0/20`) on live Sarvam 105B / Mayura outputs.
  - Real hardware browser screen-reader check & physical webcam/mic demo rehearsal.
  - Live `SARVAM_API_KEY` smoke test & Indus credit delta.
- **Real human data status (still pending)**:
  - Pilot human ISL recordings (`I`, `NEED`, `HELP`, `YES`, `NO` + `BACKGROUND` subtypes): **0 recorded yet** (require signer verification, private consent in `data/private/`, and physical webcam capture via `scripts/record_pilot.py`).
  - Rights-cleared reference clips in `assets/sign_cards/manifest.json`: **0 yet**.
  - Unseen-signer data & fluent ISL signer review: **Unmeasured / Pending**.


## Live Sarvam API Verification & Bulbul Speaker Fix (28 Dec 2026 IST, on `main` `6a3fd4e`)

- **Merged `main` (`6a3fd4e`) baseline check**:
  - `.\.venv\Scripts\python.exe -m pytest -q` → **81 passed, 1 warning in 29.78s** (after speaker fix: **81 passed, 1 warning in 16.94s**).
  - `npm --prefix frontend run typecheck` + `npm --prefix frontend run build` → **passed in 1.96s** (`dist/assets/index-qg3hfxpJ.js 289.97 kB`, `index-DpWeBE3W.css 13.92 kB`).
  - `npm --prefix frontend run test` → **16 passed (16)** across 4 test files on `6a3fd4e`.
- **Live bug caught & fixed (`bulbul:v4-flash` speaker IDs)**:
  - Bare speaker names (`"shubh"`, `"priya"`, `"kavya"`, `"rahul"`) returned HTTP `400`: `Speaker 'shubh' is not compatible with model bulbul:v4-flash`.
  - Updated `src/sarvam/config.py`, `src/pipeline/conversation.py`, `frontend/src/App.tsx`, `frontend/src/components/StudentPanel.tsx`, and `tests/test_phase1_acceptance.py` to use full verified `bulbul:v4-flash` IDs returned by the live API:
    - `od-IN`: `subhashree_or_customer` (default), `debasish_or_narration`, `rashmita_or_companion`, `manas_or_customer`
    - `hi-IN`: `shubh_hi_customer` (default), `priya_hi_recovery`, `kavya_hi_conversational`, `rahul_hi_conversational`
    - `en-IN`: `shubh_en_narration` (default), `simran_en_conversation`, `dev_en_conversational`, `ishita_en_customer`
- **Real live round-trip results (`MOCK_SARVAM=false`, zero audio saved to disk, no credentials printed)**:
  - **Odia (`od-IN`)**:
    - `sarvam-105b-conversations` draft (`1571 ms`): `"I need help."`
    - `mayura:v1` translate (`649 ms`): `"ମୋତେ ସାହାଯ୍ୟ ଆବଶ୍ୟକ।"`
    - `bulbul:v4-flash` (`subhashree_or_customer`, `506 ms`): `70,960 bytes` WAV
    - `saaras:v4` STT (`656 ms`): **`'ମୋତେ ସାହାଯ୍ୟ ଆବଶ୍ୟକ।'`** (`detected_language=od-IN`, exact match)
    - `concepts`: `clips=0`, `show_caption_only=True` (no unverified clips invented)
  - **Hindi (`hi-IN`)**:
    - `sarvam-105b-conversations` draft (`969 ms`): `"I need help."`
    - `mayura:v1` translate (`639 ms`): `"मुझे सहायता चाहिए।"`
    - `bulbul:v4-flash` (`shubh_hi_customer`, `406 ms`): `45,908 bytes` WAV
    - `saaras:v4` STT (`257 ms`): **`'मुझे सहायता चाहिए।'`** (`detected_language=hi-IN`, exact match)
    - `concepts`: `clips=0`, `show_caption_only=True`
  - Marked `tested_live: True` for `od-IN` and `hi-IN` in `src/sarvam/config.py` (`en-IN` stays `False` until a live `en-IN` call runs).
  - Note: sending a 0.6s synthetic sine tone to `saaras:v4` returned an empty transcript, which our client cleanly rejected with `MalformedResponseError` instead of inventing a caption.
  - Indus credit delta before/after: **Unmeasured** (recheck balance in Indus dashboard).

## Post-Top-Up Dataset & Baseline Retrain (`0.3.0-s01`, 28 Dec 2026 IST)

- **Updated `S01` dataset (`218` total clips, `154` usable / accepted, `64` low-evidence rejected)**:
  - `S01/sess01` (`100` accepted): `BACKGROUND` 16, `HELP` 23, `I` 7, `NEED` 8, `NO` 15, `YES` 31 (`train=80`, `val=20`).
  - `S01/sess02` (`54` accepted, held-out test session): `BACKGROUND` 12 (`random_movement` 5, `transition` 2, `unrelated_gesture` 5), `HELP` 8, `I` 9, `NEED` 8, `NO` 7, `YES` 10.
- **Updated local bundle `models/current/` (`0.3.0-s01`, `models/reports/phase4_baseline_report.json`)**:
  - Strategy: `session_holdout_1signer` (`zero_recording_leakage: true`, `unseen_signer_eval_available: false`).
  - Validation-tuned thresholds: `min_confidence=0.45`, `min_margin=0.05` (val `unknown_rejection_rate=1.0`, `3/3`).
  - Held-out `sess02` (`n=54`):
    - **Unknown rejection (`BACKGROUND`, `n=12`): `83.33%` (10/12 rejected)** (was `null` / 0 clips in `0.2.0-s01-local`).
    - **Raw top-3 accuracy: `90.74%`** (up from `85.71%`); **Raw top-1: `48.15%`**; **Raw Macro-F1: `0.4553`**.
    - **Rejection-gated positives (`n=42`): `47.62%` (20/42 accepted correct, up from `35.71%`)**.
    - **`YES` F1 jumped `0.1818 → 0.6087` (recall `1/10 → 7/10`)**; **`HELP` recall jumped `50% → 87.5%`**; `NEED` F1 `0.8000` (`6/8`); remaining weak classes: `I` (`1/9`, confused 7× with `HELP`) and `NO` (`2/7`, confused 3× with `YES` — class imbalance `YES=31` vs `I=7`, `NO=15` in `sess01`).
    - `holdout_quality_gate`: `20/50` (`0.40`, up from `0.30`).
- **Added `pytest.ini`** ignoring the upstream Starlette `httpx`/`httpx2` `TestClient` deprecation warning.

## Balanced `S01` Dataset & Baseline Retrain (`0.4.0-s01`, 28 Dec 2026 IST)

- **Updated `S01` dataset (`244` total clips, `180` accepted, `64` low-evidence rejected)**:
  - `S01/sess01` (`126` accepted): `BACKGROUND` 16, `HELP` 23, `I` 19, `NEED` 14, `NO` 23, `YES` 31 (`train=100`, `val=26`).
  - `S01/sess02` (`54` accepted, held-out test): `BACKGROUND` 12, `HELP` 8, `I` 9, `NEED` 8, `NO` 7, `YES` 10.
- **Updated local bundle `models/current/` (`0.4.0-s01`, `models/reports/phase4_baseline_report.json`)**:
  - Strategy: `session_holdout_1signer` (`zero_recording_leakage: true`, `unseen_signer_eval_available: false`).
  - Validation (`n=26`): raw top-1 `0.6923`, raw top-3 `1.0000`, Macro-F1 `0.7110`, tuned thresholds `min_confidence=0.45`, `min_margin=0.05` (val `unknown_rejection_rate=1.0`, `3/3`).
  - Held-out `sess02` (`n=54`):
    - **Unknown rejection (`BACKGROUND`, `n=12`): `91.67%` (11/12 rejected)** (up from `83.33%`).
    - **Raw top-3 accuracy: `98.15%` (53/54)** (up from `90.74%`).
    - **Raw top-1 accuracy: `64.81%` (35/54)** (up from `48.15%`).
    - **Raw Macro-F1: `0.6414`** (up from `0.4553`).
    - **Rejection-gated positives correct (`n=42`): `61.90%` (26/42)** (up from `47.62%`).
    - **Per-class F1 / recall:** `NEED` `0.9412` (`8/8`), `I` `0.8421` (`8/9`, jumped from `1/9`), `HELP` `0.7000` (`7/8`), `YES` `0.6316` (`6/10`), `NO` `0.4000` (`3/7`).
    - `holdout_quality_gate`: `26/50` (`0.52`, up from `0.40`).
- **Remaining limitation (disclose honestly in README/demo):** single signer only (`unseen_signer_eval_available: false`); `NO` vs `YES` remains the main confusion (`2` `NO`→`YES`, `2` `YES`→`NO`).

## 28 Dec 2026 | First live Sarvam draft verification

- User-run VS Code smoke command: `.\.venv\Scripts\python.exe scripts/smoke_conversation.py --live --lang en-IN --draft-only --no-retries`.
- Screenshot evidence: `sarvam-105b-conversations` returned `I need help.` for `I NEED HELP`; no warnings; `mode=live`, `status=ok`, `cache_hit=false`, **2430.26 ms**. English-to-English translation bypassed; no real translation, TTS or STT was tested in this run. Session closed successfully. One successful uncached draft service event with retries disabled.
- Starting Indus balance: 1,100 credits; ending balance and billed units not yet verified. T07 and T08 remain partial.


## 28 Dec 2026 | Multilingual translation and Bulbul diagnosis

- Real user-run smoke results (12:09 IST): Odia draft 1438.69 ms, Mayura translation 765.63 ms, TTS failure 140.64 ms; Hindi draft 1203.60 ms, Mayura translation 732.84 ms, TTS failure 136.81 ms. Both drafts and translations succeeded without warnings; no WAV files were produced. Failed-call billing and ending credits remain unverified.
- Confirmed contract mismatch: `bulbul:v4-flash` requires persona IDs; the previous adapter submitted the bare v3 voice alias `shubh`. Official reference: https://docs.sarvam.ai/api/api-guides-tutorials/text-to-speech/how-to/change-the-speaker-voice. Map the existing UI aliases to SDK-listed v4 IDs (`shubh_enhi_companion`, `priya_hi_recovery`, `rahul_hi_conversational`, `kavya_hi_conversational`); v3 names remain unchanged when using v3. Safe TTS HTTP 400/422 errors now identify request rejection without exposing secrets or conversation content.
- 32 targeted regression/acceptance tests passed; the corrected v4 request still needs a live retest in the user's local terminal. `--tts-only --tts-text` isolates TTS and `--tts-output` writes a private local WAV for listening. T08 stays partial until real audio playback is confirmed.


**28 Dec follow-up:** Ayush confirmed fixed Bulbul v4 Odia and Hindi audio works. Both private WAV files independently inspected: mono 16-bit PCM at 22,050 Hz, Odia 2.88 s (127,052 bytes), Hindi 1.52 s (67,076 bytes). No successful cloud TTS timing captured yet; human speech STT, English TTS, full golden-case human review and ending credits remain pending. The new `--stt-only` smoke stage supports an isolated call with the generated WAVs; synthetic loopback is not human-speech accuracy evidence.


### 28 Dec | All four core APIs live smoke results

User terminal screenshot (13:15 IST) confirms corrected Bulbul and Saaras loopback. Successful uncached service latencies (ms):

| Service | Odia | Hindi |
|---|---:|---:|
| Sarvam 105B draft | 1438.69 | 1203.60 |
| Mayura translation | 765.63 | 732.84 |
| Bulbul v4 Flash TTS (corrected persona) | 2236.52 | 1675.07 |
| Saaras v4 STT (generated speech) | 1908.79 | 1382.13 |

English draft: 2430.26 ms. There are nine observed successful live service events and two earlier TTS failures, with no automatic retries in these runs; provider billing is not inferred from event counts. English translation bypass and failed managed SDK initialization are not live calls. Ending Indus balance pending. User confirmed TTS playback; no real human STT, complete fluent golden-case review, English TTS or alternate voice listening yet. T07/T08 remain partially verified. New local `scripts/record_reply.py` records consented human WAVs privately for this next test; physical microphone not yet tested.


**28 Dec 13:19 IST | Real Odia human speech:** Ayush recorded an eight-second consented sample via Headset Microphone (Realtek); live `saaras:v4` transcription returned `od-IN`, status `ok`, no cache hit, latency **2005.00 ms**; input 705,644 bytes. The screenshot visibly preserves room number **204**. Exact Odia wording has not been independently reviewed. This is real human speech evidence (not a TTS loopback); Hindi and English human samples are pending. Total observed successful live service events for this test sequence: ten. Ending Indus balance remains pending.


**28 Dec 13:21 IST | Human STT in all three target languages:** Hindi and English user-run `saaras:v4` smoke tests passed, uncached, status `ok`. Hindi **1963.50 ms**, English **3013.24 ms**, both 8 s / 705,644 bytes and room number **204** preserved. English caption: `Please go to room number 204, you will get help there.` Together with Odia (2005.00 ms), this establishes three individual human-speech smoke results, not population-level accuracy. Hindi/Odia exact wording should be reviewed by a fluent speaker. Total observed successful live service events: twelve; final balance unmeasured.


## 28 Dec | Combined teammate and Ayush integration

- Integrated the exact remote `main` changes from `ce53899a9c72ad8f32471289ae0d9e14059e6bea` into the local working files without overwriting the private dataset, `.env`, or model bundle. Both API evidence histories remain above. Remote model report `0.4.0-s01` records teammate measurements; local `models/current` remains `0.2.0-s01-local` until an authorized private handoff.
- Unified on the teammate's explicit language-specific Bulbul v4 Flash persona IDs; the capabilities and validation now also select a compatible v3 allowlist when the optional v3 model is configured. Retained safe SDK/HTTP failure handling, isolated smoke stages, private reply recorder and golden-case worksheet. Frontend tests reflect the actual v4 voice IDs.
- Managed Git metadata was read-only during the file merge; Ayush successfully synchronized local HEAD to `ce53899` in the normal terminal afterward. Integrated changes remain uncommitted and unpushed.

Combined regression verification: **87/87 pytest**, **16/16 Vitest**, TypeScript typecheck and production build all passed. This is a working-tree integration test, not a fresh run on the teammate's private 0.4.0 bundle. Live retest of final persona configuration remains pending; Git HEAD is synchronized.


## 28 Dec | Post-integration software audit

92 backend tests and 17 frontend tests passed; TypeScript and Vite production build passed. Camera recording, indexed MP4 extraction and live inference now use the same mirrored_raw_v1 detector input independent of preview. Raw video remains unflipped. Six real archived clips decoded successfully (two accepted, four low-evidence rejected); no new model accuracy was measured. Unknown-sign drafts cannot trigger TTS even with confirmation or text override. The UI blocks its button and keyboard shortcut. The repository audit found zero matching secrets, forbidden tracked artifacts, metadata emails, committed .env files or broken tracked Markdown links (101 tracked files; four new nonignored files separately scanned). Existing private model and teammate reports have not been overwritten. New real training requires fully re-extracted canonical features. Model handoff/evaluation, actual webcam/browser rehearsal, final live round-trip checks, credits, and human review remain pending.


## 28 Dec 15:22 IST | Integrated live Odia round trip

User's VS Code terminal screenshot confirms successful uncached end-to-end CLI run with the final integrated configuration and consented human Odia sample. Draft: I need help. No warnings. Sarvam 105B conversation 1756.17 ms; Mayura v1 translation 832.80 ms; Bulbul v4 Flash TTS (subhashree_or_customer) 686.11 ms; Saaras v4 STT 819.61 ms. Total measured cloud service latency 4094.69 ms (not wall-clock duration). Caption preserves room number 204; exact Odia wording still requires fluent review. Manifest-only lookup 0.01 ms returned zero verified clips and deliberately used caption-only fallback. Session closed, draft cleared and devices released; camera not involved. Audio generated but playback was not verified in this particular run. Hindi and English integrated live runs, human golden review, credits and browser/hardware rehearsal remain pending.


## 28 Dec 15:25 IST | Integrated live Hindi and English round trips

User's VS Code screenshot confirms both live CLI runs succeeded with the final integrated persona configuration, no warnings, no cache hits and no automatic retries. All three target languages have now passed an integrated CLI smoke run with consented human reply audio.

| Service latency (ms) | Odia | Hindi | English |
|---|---:|---:|---:|
| Sarvam 105B draft | 1756.17 | 1189.11 | 997.64 |
| Mayura v1 translation | 832.80 | 736.10 | 0.00 (bypassed) |
| Bulbul v4 Flash TTS | 686.11 | 630.94 | 487.43 |
| Saaras v4 STT | 819.61 | 932.79 | 1030.93 |
| Total measured cloud service latency | 4094.69 | 3488.94 | 2516.00 |

Hindi speaker shubh_hi_customer and English speaker shubh_en_narration successfully generated audio. Both captions preserved room number 204; English caption: Please go to room number 204, you will get help there. Both sessions closed with drafts cleared and devices released, no physical camera involved. Zero verified clips matched; caption-only fallback worked. English-to-English translation appropriately bypassed. Successful synthesis does not establish listening quality; English playback and fluent Hindi/Odia review remain pending. These are individual smoke runs, not aggregate latency or accuracy benchmarks. Golden-case human review, credit balance, product feedback and physical browser rehearsal remain open.


## 28 Dec 15:28 IST | First live golden-case batch

All 20 cases attempted with no retries: 15 returned schema-valid responses (75% response completion), 5 rejected as malformed JSON (G04, G10, G12, G19, G20). No case marked human-approved. JSON errors were unterminated strings or missing comma delimiters; the 128-token generation limit is a likely contributing cause, not confirmed by provider finish metadata in that run. The private original worksheet remains unchanged.

Source-meaning spot check: G05 changed document identifier 2 into the verb phrase "form two"; G07 addressed Aarav instead of introducing the speaker; G08 changed the scope of negation from food only to both food and water; G11 was incomplete, G13 was fragmentary and G14 changed a question into a statement. G18 had UNKNOWN warning but provider omitted it from unsupported concepts; the backend already blocks speech for UNKNOWN. These issues are not captured by response completion or simple keyword checks.

Mitigation: draft-v1.1 uses a bounded 384-token allowance, concise ambiguity warnings, stronger preservation of numeric identifiers, names, role direction, negation scope and questions. Provider length-truncated or missing-choice responses are rejected explicitly without automatic retry; strict schema and token echo checks remain. UNKNOWN is now deterministically added to unsupported concepts. No golden answers are hard-coded. The new prompt needs live regression; do not mark the original 5 errors or meaning failures fixed until retested. First rerun the affected subset on a new private worksheet after confirming remaining credits, then review the full 20-case suite under the final prompt. Keep fluent human review separate from assistant analysis.

Post-mitigation backend verification: 95/95 pytest passed, including provider truncation, empty choices, and deterministic UNKNOWN validation. Live v1.1 outcomes still pending.


## 28 Dec 15:32 IST | Targeted live regression (draft-v1.1)

All 12 selected cases returned valid responses (12/12) with zero automatic retries; all five previously malformed cases (G04, G10, G12, G19, G20) returned successfully. Combined across original and retest, all 20 case IDs have produced a valid response at least once, but only 12 were exercised with the final prompt. This is response completion, not semantic accuracy.

Source-meaning inspection: G05 now preserves form number 2; G08 now preserves the intended food/water contrast; G12 preserves name and number; G18 explicitly lists UNKNOWN as unsupported and the existing speech guard remains. G07 still treats Aarav as an addressee rather than introducing the signer, G11 remains fragmentary, G14 remains a statement rather than a request; G04/G13/G19 are also awkward or fragmentary, and G10/G20 need contextual review. Ambiguity warnings are present. No case has been independently human-approved. Do not describe this as 100% semantic accuracy. User confirmation and manual correction remain necessary.

Next: run the eight previously unaffected cases under the final prompt (G01 G02 G03 G06 G09 G15 G16 G17) using a separate private worksheet; then fluent reviewers assess the two final-prompt worksheets. Original and retest evidence retained.


## 28 Dec 15:34 IST | Final-prompt golden-case coverage complete

The remaining 8/8 cases returned valid responses in the user terminal, completing all 20/20 cases under draft-v1.1 (12-case retest plus 8-case final batch); zero malformed responses and no automatic retries. The combined worksheet confirms 34 successful uncached cloud service events. This is 100% response completion for this single suite, not semantic accuracy. G09 dropped the explicit YES acknowledgment; G15 retained role direction but not expected future tense; G16 and G17 produced appropriate ambiguity/contradiction warnings. Existing G07/G11/G14 and fragmentary cases still require meaning review. Assistant consolidated source-sentence observations in the ignored private worksheet data/private/golden_live_combined_human_review.md, retaining all original results. Independent human review remains 0/20; no semantic pass rate claimed. Ending credit balance, English audio playback, product feedback and physical browser/camera rehearsal remain pending.

## 28 Dec | Meaning-review safeguards implemented

- [x] Editable English source and selected-language translation; any edit or warning locks speaking, replay and the confirmed-text display. A separate explicit meaning-review confirmation saves a new current draft; it never triggers audio. UNKNOWN must be replaced, and stale or cross-session drafts and changed direct speech overrides are rejected server-side.
- [x] Local conservative rules protect exact numeric identifiers (including leading zeros and Indic digits), recognizable negation/contrasts, likely English names and self-introduction, explicit YES, question cues and invented age. Hindi gender-marked wording generates an advisory. Every AI warning requires review; legitimate phrasing may sometimes need clarification. The rules are not a multilingual semantic verifier and cannot guarantee translated name/role/tense fidelity. A fluent person must review both texts; edited English is not automatically retranslated.
- [x] Offline replay of the original, saved final-prompt responses: all 20/20 would be speech-locked pending review; four (G07, G08, G09, G20) trigger concrete local correction requirements; G18 also remains unconditionally blocked until UNKNOWN is replaced. G15 gets a gender advisory. This is a replay of previous outputs, not new live validation or a semantic accuracy score. No new Sarvam requests were made. Private replay evidence: `data/private/golden_meaning_gate_replay.json`.
- [x] Verification: 103/103 backend tests, 18/18 frontend tests, TypeScript typecheck and production build passed. Regression tests check the new restrictions, confirmation sequence, keyboard guard and stale/cross-session safety.
- [ ] Independent fluent review of the 20 cases and corrected translations. Rehearse actual browser correction and speech in all three languages with a real API key kept locally. Verify English audio listening. Do not claim all translation errors are fixed or semantic accuracy is 100%.
- [ ] Teammate model handoff, unseen-signer evaluation and actual webcam/browser accessibility/teardown, clean checkout, final evidence and submission remain outstanding. No commit or push performed.
