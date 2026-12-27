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
- **Real human pilot recording & first honest baseline (26 Dec 2026 IST)**:
  - Recreated local `.venv` from `requirements.txt` and downloaded `hand_landmarker.task` (7.46 MB) + `pose_landmarker_lite.task` (5.51 MB) into gitignored `models/mediapipe/`.
  - Live webcam probe (`scripts/record_pilot.py --probe-camera` outside sandbox): `index=0` opened and delivered `640×480` frames on `dshow`, `msmf`, and `default` (`Recommended: --camera 0 --camera-backend dshow`); indices `1` and `2` not present.
  - Hardened `src/vision/recorder.py` and `scripts/record_pilot.py`: `auto` prefers `dshow` and verifies actual frame reads before accepting a backend (preventing MSMF `-1072873822` silent hangs), aborts cleanly after consecutive read failures without saving empty clips, runs MediaPipe on **unflipped** frames (`mirrored=False`) while mirroring only the preview window, and adds `--probe-camera` + `--count` batch recording.
  - Fixed split bugs in `src/ml/splits.py` (single-session fallback now stratifies per class instead of slicing alphabetically by `clip_id`) and `scripts/train_baseline.py` (filter accepted valid windows *before* splitting so classes don't vanish from val/test).
  - `.\.venv\Scripts\python.exe -m pytest -q` → **53 passed, 1 warning in 5.13s**.
  - **Recorded `S01` dataset (161 clips total; 106 accepted, 55 low-evidence rejected)**:
    - `S01/sess01` (111 total, 64 accepted): `BACKGROUND` 36 (16 accepted: `random_movement` 6, `unrelated_gesture` 9, `transition` 1, `idle` 0, `partial_hands` 0; avg 17.8 FPS on accepted), `HELP` 15 (11), `I` 15 (7), `NEED` 15 (8), `NO` 15 (15), `YES` 15 (7).
    - `S01/sess02` (50 total, 42 accepted): `HELP` 10 (8), `I` 10 (9), `NEED` 10 (8), `NO` 10 (7), `YES` 10 (10), `BACKGROUND` 0.
    - Note: `sess01` positives averaged `7.5–15 FPS` while `sess02` positives improved to `15–18.7 FPS`.
  - **Real session-holdout baseline (`models/reports/phase4_baseline_report.json`, saved to gitignored `models/current/` as `0.1.0-s01-pilot`)**:
    - Strategy: `session_holdout_1signer` (`train=64` from `sess01`, `val=0`, `test=42` from `sess02`, zero recording leakage, **`unseen_signer_eval_available: false`**).
    - Raw test (`n=42`): top-1 **0.5476** (23/42), **top-3 0.9524 (40/42)**, Macro-F1 **0.4243**.
      - `NEED`: F1 **0.9412** (8/8 recall)
      - `HELP`: F1 **0.7000** (7/8 recall)
      - `NO`: F1 **0.5714** (6/7 recall)
      - `I`: F1 **0.3333** (2/9 recall — confused 5× with `HELP`, 2× with `BACKGROUND`; `L` validity shifted `0.32 → 0.74` across sessions)
      - `YES`: F1 **0.0000** (0/10 recall — confused 8× with `NO`, 1× `I`, 1× `BACKGROUND`; `NO` had 15 vs `YES` 7 clips in `sess01` at 7.5 FPS)
    - Rejection-gated test: `val` was empty (`sess02` had 0 `BACKGROUND`), so thresholds fell back to untuned defaults (`min_confidence=0.75`, `min_margin=0.15`), accepting only 6/42 positives (35 false rejections).
  - **Next steps / blockers**:
    - Phase 5 implemented below (`WS /vision` live camera + `GestureDecisionEngine`).
    - Add `BACKGROUND` + validation session (`sess03` or `S02` second signer) so threshold tuning isn't stuck on default `0.75` and unseen-signer eval becomes available.
    - Run live Sarvam verification (`SARVAM_API_KEY` + `scripts/smoke_conversation.py --live`).
    - Rights-cleared reference clips in `assets/sign_cards/manifest.json`: **0 yet**.
    - Fluent ISL signer review: **Pending**.

## Phase 5 · Integration — Status (26 Dec 2026)

- **Backend live vision stack**:
  - Updated `src/pipeline/conversation.py` (`get_model_bundle`, `get_capabilities`): validates `models/current/` and `models/mediapipe/*.task` honestly, refuses synthetic/incompatible bundles, and exposes only real trained `positive_labels` in `recognizable_labels` plus bundle thresholds and `unseen_signer_eval_available`.
  - Created `src/vision/service.py` (`LiveVisionService`, `VisionStartConfig`): single-owner OpenCV capture + unflipped MediaPipe extraction (`mirrored=False`) + sliding `1.2s` `(30, 142)` window + `ModelBundle` inference + `GestureDecisionEngine`, throttled mirrored JPEG thumbnail preview (`~7 FPS`, `320×240`) over loopback WS only, `camera_lost` read-failure recovery back to manual selection, and guaranteed release on stop/error/disconnect.
  - Upgraded `WS /vision` and `DELETE /session` in `src/app/main.py`: strict origin validation, `start` / `stop` / `set_has_tokens` / `reset` actions, backpressure dropping transient predictions before critical events (`accepted`, `released`, `suggest_review`, `error`, `stopped`), and camera release on session teardown.
- **Frontend integration (`frontend/src/`)**:
  - Updated `types/api.ts`, `App.tsx`, `components/StudentPanel.tsx`, and `styles/app.css`: **Start/Stop Camera Recognition**, confidence slider (defaults to bundle threshold), mirrored local preview, state badge (`Idle`/`Candidate`/`Accepted`/`Review`), `L Hand` / `R Hand` / `Torso` indicators, live `top-3` bars, manual **Add Top Sign** button, `FPS`/latency readout, deduplicated `Cam` token ingestion into the unified revision-gated buffer, and review-only pause banner (`never auto-speaks`).
- **Pre-Phase 5 checkpoint pushed**: commit `7073352` pushed to branch `origin/phase3-4-data-baseline` (`main` untouched remotely per user choice).
- **Automated verification (26 Dec 2026 IST)**:
  - `.\.venv\Scripts\python.exe -m pytest -q` → **56 passed, 1 warning in 5.81s** (includes new `tests/test_phase5_vision.py`).
  - `npm --prefix frontend run typecheck` (`tsc --noEmit`) → **passed**.
  - `npm --prefix frontend run test` (`vitest run`) → **14 passed (14)** across `audio_and_buffer.test.ts` (4) and `App.test.tsx` (10, including Phase 5 WS deduplication & no-auto-speech test).
  - `npm --prefix frontend run build` (`tsc -b && vite build`) → **passed in 1.50s** (`dist/assets/index-BTJPCJFh.js 286.39 kB`, `index-Cxvqv0x7.css 13.73 kB`).
- **Live end-to-end camera rehearsal (26 Dec 2026 IST)**:
  - **Camera + local model verified by user** in browser (`http://127.0.0.1:5173` ↔ `127.0.0.1:8000` via `WS /vision`) running local `models/current/model.joblib` (`0.1.0-s01-pilot`, trained on `S01/sess01` accepted clips).
  - User-observed informal live accuracy: **~80% average** across tested signs (qualitative self-test — formal held-out session-2 test remains `top-1 54.8% / top-3 95.2%` in `models/reports/phase4_baseline_report.json`, and `unseen_signer_eval_available` remains `false`). User plans to re-record/improve sign accuracy after integration.
  - Exact live FPS / extract+infer ms breakdown and explicit hold/repeat/camera-loss drill timings: **Unmeasured** (log during Phase 6 reliability checks).
  - Live uncached Sarvam API exchange (`SARVAM_API_KEY` + `MOCK_SARVAM=false`): **Pending** (check Indus credits and run `scripts/smoke_conversation.py --live` before Phase 7 release).
- **Phase 5 status**: Code, automated tests, and local webcam-to-UI recognition **complete**; proceed to **Phase 6 · Reliability** (record exact FPS/latency, live Sarvam smoke test, failure drills, accessibility audit, and fresh-checkout check).
