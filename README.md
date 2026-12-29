# SignSetu

**Sarvam Year-End Hackathon 2026 · Open Initiative**

SignSetu is a limited-vocabulary, two-way communication assistant for a college help desk. A Deaf student selects (or, in Phases 3–5, signs) deliberate isolated glosses, reviews and confirms the proposed sentence in English, Hindi, or Odia, and plays speech output via Bulbul. The staff member's spoken reply is transcribed via Saaras as a full caption first, then mapped strictly to rights-cleared local sign clips when available.

> **Current status (29 Dec 2026):** Five-sign pilot model `0.7.1-both-hands` achieved 83.1% raw top-1 accuracy (51/65 usable positives accepted correctly; 9/12 background rejections) on held-out sessions of the same signer. No unseen-signer or physical hosted-camera accuracy claim. All four core Sarvam integrations and four optional integrations have recorded live smoke evidence; the optional integrations remain off by default. Human meaning review of all 20 golden cases, English playback review and final demo remain pending. The public repository contains no private model weights or verified sign clips.

## Architecture

- **Frontend (Phase 2 & 5):** React 19 + TypeScript + Vite bound to `127.0.0.1:5173` (`frontend/src/`)
- **Service (Phase 1, 2 & 5):** FastAPI defaults to `127.0.0.1:8000` locally, and serves the same-origin UI and WebSocket on Render (`src/app/main.py`)
- **Vision & ML (Phase 3–5):** OpenCV + MediaPipe Tasks (`hand_landmarker.task` + `pose_landmarker_lite.task` in gitignored `models/mediapipe/`) + shared `(30, 142)` feature contract + balanced Random Forest (`scikit-learn`) + `GestureDecisionEngine` (`Idle → Candidate → Accepted → Release`)
- **Sarvam boundary (`src/sarvam/`):**
  - **Drafting & concept mapping:** `sarvam-105b-conversations` (`chat.completions`, JSON mode, bounded 384-token draft budget)
  - **Translation:** `mayura:v1` (optional formal mode via `sarvam-translate:v1`; bypassed for `en-IN` → `en-IN`)
  - **Text-to-speech:** `bulbul:v4-flash` (strict language/voice allowlist, WAV output)
  - **Speech-to-text:** `saaras:v4` (default `transcribe` mode, validated PCM WAV input)
  - **Modes:** `mock` (default, zero outbound calls), `offline_demo` (curated examples, zero live claims), `live` (requires `SARVAM_API_KEY` and `MOCK_SARVAM=false`)

## Setup

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Keep `.env` local (it is gitignored). To run live Sarvam calls, set `SARVAM_API_KEY` and `MOCK_SARVAM=false` in `.env`.

## Run & Verify

```powershell
# 1. Automated backend test suite (Phases 0–6, zero network)
.\.venv\Scripts\python.exe -m pytest -v

# 2. Download MediaPipe Tasks bundles locally (only needed for Phase 3–5 webcam capture)
.\.venv\Scripts\python.exe scripts/download_mediapipe_models.py

# 3. Conversation smoke CLI (mock mode, Odia / Hindi)
.\.venv\Scripts\python.exe scripts/smoke_conversation.py --mock --lang od-IN
.\.venv\Scripts\python.exe scripts/smoke_conversation.py --mock --lang hi-IN

# 4. Curated offline demo examples
.\.venv\Scripts\python.exe scripts/smoke_conversation.py --offline

# 5. Repository hygiene, secret-scan & Markdown link audit
.\.venv\Scripts\python.exe scripts/audit_repo.py

# 6. Live Sarvam smoke test (requires SARVAM_API_KEY in .env)
.\.venv\Scripts\python.exe scripts/smoke_conversation.py --live --lang od-IN --audio path\to\reply.wav

# 7. Start local FastAPI service (loopback-only)
.\.venv\Scripts\uvicorn.exe src.app.main:app --host 127.0.0.1 --port 8000

# 8. Install (from lockfile), test, build, and run the React + TypeScript frontend (loopback-only)
npm --prefix frontend ci
npm --prefix frontend run typecheck
npm --prefix frontend run test
npm --prefix frontend run build
npm --prefix frontend run dev
```

Open `http://127.0.0.1:5173` once both services are running.

## Hosted browser camera (Render)

The hosted service cannot access a visitor's webcam through server-side OpenCV. `CAMERA_MODE=browser` uses `getUserMedia` in the visitor's HTTPS browser and pinned, same-origin MediaPipe hand/pose detector assets. Only numeric hand landmarks and six shoulder/elbow/wrist coordinates go over `/vision`; images, facial points and audio are not uploaded by the camera path. The same server-side sliding window, classifier and confirmation/rejection gate produce the five supported sign tokens. Without a model, a clearly labeled webcam preview (no recognition or upload) and manual selection remain available.

The Docker build includes public MediaPipe detector assets and scikit-learn; **it does not contain the trained classifier**. Do not commit, publish, upload to a third party, or distribute private weights without consent/authorization for that use. After confirming private server inference is permitted, the service owner can add private runtime secret files `metadata.json` and `model.joblib.gz.b64` in Render. From the authorized local bundle, create the latter locally (never Git):

```powershell
.\.venv\Scripts\python.exe -c "import base64,gzip,pathlib; p=pathlib.Path('models/current/0.7.1-both-hands'); (p/'model.joblib.gz.b64').write_bytes(base64.b64encode(gzip.compress((p/'model.joblib').read_bytes())))"
```

Set `MODEL_DIR=/etc/secrets`, `CAMERA_MODE=browser`, `PERSIST_AUDIO=false`, and keep optional features off. Render supports secret files at `/etc/secrets/<filename>` in runtime Docker services ([documentation](https://render.com/docs/docker-secrets)). This is not a public download; the service must load only trusted operator-provisioned artifacts because joblib uses pickle. If no authorized runtime classifier is installed, `/capabilities` intentionally reports recognition unavailable. It does not fabricate gestures or use unverified model files.

On the deployed HTTPS site, open `/health` and `/capabilities`, check `camera_source=browser`, `camera_recognition_available=true` and the bundle version; allow camera access, perform signs, then stop and verify the camera light turns off. Browser inference and actual hardware acceptance are still required; Chrome/Edge recommended for the rehearsal. Public limits are `PUBLIC_REQUESTS_PER_MINUTE=30`, `PUBLIC_REQUEST_BUDGET=300` per server process and three in-flight paid requests. These are demo request bounds, not billing/production authentication guarantees.

## Meaning review before speech

1. Select the intended sign tokens and choose the output language. Click **Review & Draft**.
2. Read the English sentence and target-language text. If warnings appear, or either text changes, Confirm & Speak is locked. UNKNOWN must be replaced in the token buffer.
3. Correct both texts or clarify the tokens/context and regenerate. A fluent reviewer must verify translations the signer cannot evaluate. If editing English in a non-English turn, update the translation too; the app does not automatically retranslate edited text.
4. Check the explicit meaning-review confirmation and select **Save reviewed message**. The server checks exact numeric identifiers, recognizable polarity and clause scope, likely English names, and a few other observable cues. A successful save replaces the prior draft; it never generates sound.
5. Select **Confirm & Speak** separately. These limited checks and user confirmation reduce unintended speech but do not prove semantic accuracy, especially across languages. Ambiguous drafts require clarification. Some legitimate phrasing may be conservatively blocked; revise the tokens or use clearer clauses.

The CLI full-conversation smoke can now stop at speech when meaning review is required. Use `--draft-only` for inspecting generated drafts, and the browser for correction and confirmation. `--tts-text` in isolated TTS tests is for explicitly supplied test text, not an automatic workaround.

## Service Contracts

| Endpoint | Purpose |
|---|---|
| `GET /health` | Liveness, active mode, key presence boolean |
| `GET /capabilities` | Model availability, manual vs recognized labels, clips, languages, privacy flags |
| `GET /offline-examples` | Explicitly labeled curated offline examples |
| `POST /session/edit` | Update tokens/language, bump revision, invalidate prior drafts |
| `POST /draft` | Draft sentence + translation with schema, polarity, name, number checks |
| `POST /draft/review` | Save explicitly human-verified English and target texts; check factual mismatches and invalidate the previous draft |
| `POST /speak` | Speak **only** an explicitly confirmed, current-revision draft owned by the session, with no unresolved review requirement |
| `POST /caption` | Validate PCM WAV (rejects silence/spoofed MIME/renamed WebM) and transcribe |
| `POST /concepts` | Map caption strictly to rights-cleared local clips in `assets/sign_cards/manifest.json` |
| `GET /sign-clips/{clip_id}` | Serve **only** rights-cleared, local manifest-listed sign clips (blocks path traversal) |
| `DELETE /session` | Release resources, clear drafts/caches, remove temp directories |
| `WS /vision` | Origin-checked local or browser-landmark recognition WebSocket (`start`, `stop`, `reset`, `ping`); falls back to `manual_selection` when model or camera is unavailable |

## Privacy & Safety Defaults

- Local mode defaults to loopback-only binding (`127.0.0.1`). Hosted mode uses HTTPS and same-origin APIs, with origin checks and bounded live paid requests (not user authentication).
- API key stays strictly in Python environment variables; never exposed to clients or logs.
- `PERSIST_AUDIO=false` by default; no conversation history persisted; telemetry logs exclude message text, prompts, and transcripts.
- Manual-only vocabulary is never reported as recognized signs.
- No unverified sign clips are included or invented.

## Documentation

- [Implementation guide](guide.md)
- [Test and submission checklist](release.md)
- [Build log & measurements](docs/what_we_build.md)
- [Architecture decisions](docs/arch_graph.md)
- [Backlog](docs/futher_features.md)
- [Hackathon reference](SARVAM_HACKATHON_2026.md)

## Rebuild landmarks from an archived pilot

Keep the consented original MP4s and their unchanged index in the ignored
`data/raw/` directory. The extractor requires the recorder's metadata and
the local MediaPipe task files. Run a small check first, then the full batch.

```powershell
.\.venv\Scripts\python.exe scripts/extract_video_landmarks.py --sample-per-label 1 --landmarks-dir data/landmarks/step2_smoke
.\.venv\Scripts\python.exe scripts/extract_video_landmarks.py --landmarks-dir data/landmarks/canonical
```

The output uses the existing `(30, 142)` feature contract and metadata IDs.
The recorder writes MP4s at 30 FPS, so the extractor approximates original
timestamps by evenly spacing frames over the indexed capture duration.
Low-evidence clips are saved with `accepted=false`; the current dataset
preparation and training scripts exclude them. Inspect quality by label
(including background) before training. Extraction failures produce a
nonzero exit status. Use `--overwrite` explicitly to rebuild existing output.
Neither videos nor generated landmarks belong in Git.


### Local pilot training and evaluation

After extracting all features, run the following. All real features must have the new mirrored_raw_v1 detector-input marker; older arrays are intentionally rejected. Re-extract the entire consented index rather than mixing old and new features. Keep existing bundles and reports untouched while evaluating a candidate. Dataset preparation returns
nonzero when individual clips are rejected; inspect the report before training.

```powershell
.\.venv\Scripts\python.exe scripts/prepare_dataset.py --landmarks-dir data/landmarks/canonical --out-splits data/private/canonical_splits.json --report data/private/canonical_dataset_report.json
.\.venv\Scripts\python.exe scripts/train_baseline.py --landmarks-dir data/landmarks/canonical --bundle-dir models/current/candidate --report data/private/canonical_baseline_report.json --bundle-version 0.5.0-candidate
```

A clean install uses `opencv-contrib-python` (required by MediaPipe), which
also provides the OpenCV base modules. Avoid installing both OpenCV wheels in
the same new environment. Set `MODEL_DIR` to the actual versioned bundle directory, e.g. `models/current/0.7.1-both-hands`.
Check `/capabilities` before starting the camera. See the measured
[dataset](models/reports/phase3_video_extraction_report.json),
[baseline](models/reports/phase4_baseline_report.json) and
[local integration](models/reports/post_pilot_integration_report.json) reports.
Training consent does not authorize redistribution of videos or weights.
