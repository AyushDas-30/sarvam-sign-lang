# SignSetu

**Sarvam Year-End Hackathon 2026 · Open Initiative**

SignSetu is a limited-vocabulary, two-way communication assistant for a college help desk. A Deaf student selects (or, in Phases 3–5, signs) deliberate isolated glosses, reviews and confirms the proposed sentence in English, Hindi, or Odia, and plays speech output via Bulbul. The staff member's spoken reply is transcribed via Saaras as a full caption first, then mapped strictly to rights-cleared local sign clips when available.

> **Current status (25 Dec 2026):** **Phase 0 (Setup)**, **Phase 1 (Conversation core)**, and **Phase 2 (React + TypeScript Interface)** are implemented and verified in zero-network mock and offline demo modes. Live Sarvam execution is wired against `sarvamai==0.1.52` and activates once you add `SARVAM_API_KEY` to `.env`. Camera/MediaPipe recognition is scheduled for Phases 3–5.

## Architecture

- **Frontend (Phase 2, active):** React 19 + TypeScript + Vite bound to `127.0.0.1:5173` (`frontend/src/`)
- **Local service (Phase 1–2, active):** FastAPI bound to `127.0.0.1:8000` (`src/app/main.py`)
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
# 1. Automated Phase 0–1 test suite (zero network)
.\.venv\Scripts\python.exe -m pytest -v

# 2. Conversation smoke CLI (mock mode, Odia / Hindi)
.\.venv\Scripts\python.exe scripts/smoke_conversation.py --mock --lang od-IN
.\.venv\Scripts\python.exe scripts/smoke_conversation.py --mock --lang hi-IN

# 3. Curated offline demo examples
.\.venv\Scripts\python.exe scripts/smoke_conversation.py --offline

# 4. Live Sarvam smoke test (requires SARVAM_API_KEY in .env)
.\.venv\Scripts\python.exe scripts/smoke_conversation.py --live --lang od-IN --audio path\to\reply.wav

# 5. Start local FastAPI service (loopback-only)
.\.venv\Scripts\uvicorn.exe src.app.main:app --host 127.0.0.1 --port 8000

# 6. Install, test, build, and run the Phase 2 React + TypeScript frontend (loopback-only)
npm --prefix frontend install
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
| `WS /vision` | Origin-checked WebSocket stub returning `manual_selection` fallback until Phase 5 |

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
