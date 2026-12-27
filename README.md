# SignSetu

**Sarvam Year-End Hackathon 2026 · Open Initiative**

SignSetu is a limited-vocabulary, two-way communication assistant for a college help desk. A Deaf student selects (or, in Phases 3–5, signs) deliberate isolated glosses, reviews and confirms the proposed sentence in English, Hindi, or Odia, and plays speech output via Bulbul. The staff member's spoken reply is transcribed via Saaras as a full caption first, then mapped strictly to rights-cleared local sign clips when available.

> **Current local status (27 Dec 2026):** The pipeline is verified in mock and offline modes. A private real S01 pilot model (five signs) was trained from 161 indexed videos and installed locally in ignored `models/current/`. A fresh checkout requires the privately authorized dataset or model bundle. Correct acceptance after both quality and classifier gates is 15/50 (30%); 8 of 42 usable test clips received a wrong accepted label. Review and manual correction remain essential. No unseen-signer or final background test, no verified public clips, and no live API/hardware pass yet. For live Sarvam, set `SARVAM_API_KEY`, `MOCK_SARVAM=false`, and `OFFLINE_DEMO_MODE=false` in local `.env`.

## Architecture

- **Frontend (Phase 2 & 5):** React 19 + TypeScript + Vite bound to `127.0.0.1:5173` (`frontend/src/`)
- **Local service (Phase 1, 2 & 5):** FastAPI bound to `127.0.0.1:8000` (`src/app/main.py`)
- **Vision & ML (Phase 3–5):** OpenCV + MediaPipe Tasks (`hand_landmarker.task` + `pose_landmarker_lite.task` in gitignored `models/mediapipe/`) + shared `(30, 142)` feature contract + balanced Random Forest (`scikit-learn`) + `GestureDecisionEngine` (`Idle → Candidate → Accepted → Release`)
- **Sarvam boundary (`src/sarvam/`):**
  - **Drafting & concept mapping:** `sarvam-105b-conversations` (`chat.completions`, JSON mode, bounded 128-token draft budget)
  - **Translation:** `mayura:v1` (optional formal mode via `sarvam-translate:v1`; bypassed for `en-IN` → `en-IN`)
  - **Text-to-speech:** `bulbul:v4-flash` (strict language/voice allowlist, WAV output)
  - **Speech-to-text:** `saaras:v4` (default `transcribe` mode, validated PCM WAV input)
  - **Modes:** `mock` (default, zero outbound calls), `offline_demo` (curated examples, zero live claims), `live` (requires `SARVAM_API_KEY` and `MOCK_SARVAM=false`)

## Setup

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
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

## Service Contracts

| Endpoint | Purpose |
|---|---|
| `GET /health` | Liveness, active mode, key presence boolean |
| `GET /capabilities` | Model availability, manual vs recognized labels, clips, languages, privacy flags |
| `GET /offline-examples` | Explicitly labeled curated offline examples |
| `POST /session/edit` | Update tokens/language, bump revision, invalidate prior drafts |
| `POST /draft` | Draft sentence + translation with schema, polarity, name, number checks |
| `POST /speak` | Speak **only** an explicitly confirmed, current-revision draft owned by the session |
| `POST /caption` | Validate PCM WAV (rejects silence/spoofed MIME/renamed WebM) and transcribe |
| `POST /concepts` | Map caption strictly to rights-cleared local clips in `assets/sign_cards/manifest.json` |
| `GET /sign-clips/{clip_id}` | Serve **only** rights-cleared, local manifest-listed sign clips (blocks path traversal) |
| `DELETE /session` | Release resources, clear drafts/caches, remove temp directories |
| `WS /vision` | Origin-checked local camera + recognition WebSocket (`start`, `stop`, `reset`, `ping`); falls back to `manual_selection` when model or camera is unavailable |

## Privacy & Safety Defaults

- Loopback-only binding (`127.0.0.1`) with strict CORS & WebSocket origin checks.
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
.\.venv\Scripts\python.exe scripts/extract_video_landmarks.py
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

After extracting all features, run the following. Dataset preparation returns
nonzero when individual clips are rejected; inspect the report before training.

```powershell
.\.venv\Scripts\python.exe scripts/prepare_dataset.py
.\.venv\Scripts\python.exe scripts/train_baseline.py --bundle-version 0.2.0-s01-local
```

A clean install uses `opencv-contrib-python` (required by MediaPipe), which
also provides the OpenCV base modules. Avoid installing both OpenCV wheels in
the same new environment. The private bundle loads from `models/current/`.
Check `/capabilities` before starting the camera. See the measured
[dataset](models/reports/phase3_video_extraction_report.json),
[baseline](models/reports/phase4_baseline_report.json) and
[local integration](models/reports/post_pilot_integration_report.json) reports.
Training consent does not authorize redistribution of videos or weights.
