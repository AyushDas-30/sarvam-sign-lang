# SignSetu
**Developed by Team shannon**<br>
**Sarvam Year-End Hackathon 2026 · Open Initiative**

A two-way, multilingual communication assistant designed to make college help desks more accessible to Deaf and hard-of-hearing students, while allowing staff to communicate through readable captions and supported sign-language assistance.

[Live application](https://signsetu-shannon.onrender.com/) · [GitHub repository](https://github.com/AyushDas-30/sarvam-sign-lang) · [Sarvam API documentation](https://docs.sarvam.ai/) · [Hackathon](https://www.sarvam.ai/year-end-hackathon)

> **Prototype status:** SignSetu recognizes a limited pilot vocabulary of five isolated sign glosses. It also supports a larger manually selected vocabulary. It is not an unrestricted sign-language interpreter, does not replace a qualified interpreter, and requires the user's explicit confirmation before speaking a generated message.

> **Evidence snapshot — 29 December 2026:** This documentation describes the repository at commit [a9bd302](https://github.com/AyushDas-30/sarvam-sign-lang/commit/a9bd3025f83bab46644d383e57e28e3305ffefe2). Earlier measured results are identified by their evaluation context. The supplied live application link is the team's latest deployment URL; its current uptime and hosted recognition are not established by the repository alone.

---
## Table of contents
- [Project motive](#project-motive-and-problem-statement) · [Solution](#solution-overview) · [Features](#features) · [Signs and languages](#supported-signs-and-languages)
- [Architecture](#architecture) · [How Sarvam powers SignSetu](#how-sarvam-powers-signsetu) · [Core integrations](#core-sarvam-integrations) · [Optional integrations](#optional-sarvam-integrations) · [Standalone workflows](#standalone-sarvam-workflows)
- [Technology stack](#technology-stack) · [Repository structure](#repository-structure) · [Installation](#installation-and-startup) · [Configuration](#configuration) · [Using the application](#using-the-application)
- [Hosted deployment](#hosted-deployment) · [Recognition and evaluation](#sign-recognition-and-model-evaluation) · [Model training and future vocabulary expansion](#model-training-and-future-vocabulary-expansion)
- [API reference](#api-reference) · [Error handling](#error-handling) · [Security, privacy and accessibility](#security-privacy-and-accessibility) · [Testing](#testing-and-verification)
- [Limitations](#limitations) · [Roadmap](#roadmap) · [Submission](#submission-and-documentation) · [Team shannon](#team-shannon)

---

## Project motive and problem statement
A conversation at a college help desk should not depend on whether both people can hear, speak, or understand the same language.
A Deaf student may need assistance submitting a form, locating a room, understanding a notice, asking for water or help, or clarifying an instruction. Staff may understand the local spoken language but may not know the student's preferred sign language. A companion or interpreter may not be available at the moment of the request.
Typing is an important accessibility option, but it is not the only way a person should be expected to communicate.
The communication problem is two-directional:

- The student's intended message must reach the staff member without changing what the student meant.
- The staff member's reply must remain accessible to the student even when it cannot be represented using a verified sign clip.
- Local spoken-language support matters, particularly in multilingual Indian institutions.
- A tool must not silently turn a wrong recognition, negation, name, or room number into a spoken statement.
- Users should be able to correct, cancel, or fall back to text without losing control of the conversation.
### Our goal
SignSetu is a focused proof of concept for a shared help-desk conversation.
Instead of claiming to translate every sign, it combines a small, explicitly recognized vocabulary, a broader manual input option, language services, and human review. Its primary goal is useful communication with transparent limitations.
The name combines **sign** and **setu** (bridge): a bridge between signing, text, and speech.
### Design priorities
| Priority | Design response |
|---|---|
| User agency | No autonomous speech. Draft, review, and speak are separate steps. |
| Faithful meaning | Preserve names, numbers, negation, and actor direction where detectable. |
| Availability | Manual selection and typed replies remain usable if hardware fails. |
| Multilingual access | English, Hindi, and Odia core language paths. |
| Privacy | Process camera landmarks locally on the capture device; use bounded, consent-aware external processing. |
| Honest scope | Distinguish recognized signs, manual vocabulary, verified clips, and unfinished features. |
| Reproducibility | Versioned code, models, test fixtures, configuration, and sanitized reports. |

SignSetu is not a medical, emergency, legal, or professional interpreting service. For high-stakes communication, qualified human support remains necessary.

---
## Solution overview
The application has two coordinated conversation panels:

1. **Student side:** enter sign glosses with the camera or manual chips, edit the sequence, select the language, and request a proposed sentence. Review both source and translated text, correct the message if required, and select **Confirm & Speak** only when satisfied.
2. **Staff side:** record, upload or type a reply. Validate audio, transcribe with Saaras, and display the complete caption before attempting concept-to-clip lookup. Preserve unsupported phrases as text.

Both sides can communicate without a camera. Recognition is an additional input method, not a prerequisite for accessibility.

---
## Features
### 1. Isolated sign recognition
- Five pilot glosses: `I`, `NEED`, `HELP`, `YES`, and `NO`.
- Local OpenCV or browser MediaPipe hand and upper-body landmark capture.
- Shared feature processing for training, local inference, and browser-landmark recognition.
- Versioned Random Forest classifier with confidence and top-two-margin rejection.
- Background rejection, missing-tracking safeguards, stable candidate and release detection.
- One accepted token per sustained sign; repeat only following release.
- Borderline signs and recognized YES/NO require acknowledgment before drafting.
- Explicit preview-only mode if a compatible authorized classifier is unavailable.
### 2. Manual vocabulary and token editor
- Select additional manual glosses without claiming they are trained signs.
- Append, reorder, replace, remove, undo or clear tokens.
- Camera and manual input share the same editable buffer and revision safeguards.
### 3. Controlled sentence drafting
- Sarvam 105B proposes a natural-language sentence from ordered glosses using structured output.
- Local checks flag possible negation, contrast, names, numeric identifiers, actor direction, contradictory input and UNKNOWN.
- These limited checks do not establish multilingual semantic correctness.
### 4. Explicit meaning review
1. Draft warnings or text edits lock speech.
2. Review the English source and target translation, and correct both where needed.
3. Seek a fluent reviewer for translations the user cannot assess.
4. Explicitly confirm the meaning review and save the reviewed message.
5. Select **Confirm & Speak** separately.

Editing English does not automatically retranslate the selected target text. Speech is never triggered automatically by a camera event or draft.
### 5. Multilingual translation
- Mayura translates English to Hindi or Odia, and English-to-English is bypassed.
- Formal translation is an optional model-supported mode.
- Source and target text remain available for review and correction.
### 6. Confirmed text-to-speech
- Bulbul generates WAV speech from a current, explicitly confirmed draft.
- Validated language, voice and pace options; stale or cross-session drafts are rejected.
- Session-scoped caching; changed text cannot reuse old speech.
- Reviewed text remains readable if audio fails.
### 7. Staff speech-to-text and typed replies
- Saaras converts consented staff audio into complete captions.
- Browser push-to-talk capture, genuine PCM WAV encoding, upload validation and typed fallback.
- Visible recording status and permission-error recovery without invented captions.
### 8. Caption-to-sign assistance
- 105B proposes concept mappings; the backend filters against an approved local manifest.
- Unsupported spans remain visible as text and invented clip IDs are rejected.
- The public manifest is empty: actual clip playback requires separately authorized, human-verified material.
### 9. Optional campus tools
| Feature | Sarvam product | Purpose |
|---|---|---|
| Advisory meaning check | Prism | Flag actor, intent and polarity errors |
| Polished reply review | Dictate | Compare raw and polished staff replies |
| Notice reader | Document AI | Extract and explain consented PDF notices |
| Grounded FAQ search | Token Factory Embeddings | Retrieve sourced FAQ answers or abstain |

These integrations have recorded live smoke evidence and remain **off by default**, including on the public deployment.
### 10. Accessible onboarding and resilience
- Keyboard navigation, readable text, named controls, error and recording status.
- Separate Content Studio onboarding audio workflow; full video and accessibility acceptance pending.
- If the camera fails, continue manually; if the microphone fails, type; if speech fails, retain text; if a clip is unsupported, retain the entire caption.
- On provider errors, display a safe recovery action instead of pretending live processing succeeded.

---
## Supported signs and languages
### Pilot camera recognition
| Gloss | Intent category | Scope |
|---|---|---|
| `I` | Pronoun / self reference | Pilot class |
| `NEED` | Request / need | Pilot class |
| `HELP` | Assistance | Pilot class |
| `YES` | Affirmative response | Pilot class; explicit review required from camera |
| `NO` | Negative response | Pilot class; explicit review required from camera |
| `BACKGROUND` | Neutral or unrelated movement | Rejection class, not an output gloss |

These are English identifiers for the pilot labels, not a comprehensive linguistic description of Indian Sign Language (ISL). Their variants and deployment suitability require fluent signer and Deaf-user validation.
### Additional manual candidates
The metadata includes candidate glosses such as:

| Category | Candidate manual glosses |
|---|---|
| Basic needs | `WATER`, `FOOD` |
| Directions and forms | `WHERE`, `OFFICE`, `FORM` |
| Politeness | `PLEASE`, `THANK_YOU`, `HELLO` |
| Reference | `NAME`, `YOU` |

These are not additional trained recognition classes. The fixture vocabulary may also include names and numeric identifiers for meaning-review testing.
### Core language matrix
| Language | Application code | Draft output | Translation | Speech / caption |
|---|---|---|---|---|
| English | `en-IN` | English source | Bypass for English target | Supported core path |
| Hindi | `hi-IN` | English source | English to Hindi | Supported core path |
| Odia | `od-IN` | English source | English to Odia | Supported core path |

- The app validates language and voice selections against its configured model-specific allowlist.
- Dictate's provider-side Odia code is adapted from `od-IN` to `or-IN` and normalized back.
- Language availability in an API does not prove fluent quality.
- Recorded live Hindi/Odia audio listening passed; independent English listening review was still pending in the recorded evidence.
- Additional languages should be added only after verifying the complete draft, translation, speech, and caption path.

---
## Architecture
### System architecture diagram
```mermaid
flowchart TD
    ST["Deaf student"] --> UI["React + TypeScript frontend"]
    SF["Help desk staff"] --> UI

    subgraph Capture["Input on user's device"]
        CA["Browser camera / local OpenCV"] --> MP["MediaPipe hand + pose landmarks"]
        MI["Microphone / audio file"] --> WAV["Validated PCM WAV"]
        MT["Manual gloss selection"]
        TXT["Typed staff reply"]
    end

    UI --> CA
    UI --> MI
    UI --> MT
    UI --> TXT

    subgraph API["FastAPI backend"]
        MP --> WS["WebSocket /vision"]
        WS --> FE["Shared 30 x 142 feature window"]
        FE --> RF["Versioned Random Forest"]
        RF --> DG["Confidence, margin and release gate"]
        DG --> BUF["Editable session token buffer"]
        MT --> BUF
        BUF --> DR["Draft service and revision guard"]
        DR --> VR["Schema and meaning safeguards"]
        VR --> REV["Explicit human meaning review"]
        REV --> SP["Current draft confirmation"]
        WAV --> CAP["Caption service"]
        TXT --> FULL["Full readable caption"]
        CAP --> FULL
        FULL --> MAP["Concept lookup + allowlist"]
        MAP --> CLIP["Verified local clip manifest"]
        OPT["Optional integrated campus tools"]
    end

    subgraph Sarvam["Sarvam cloud services"]
        LLM["Sarvam 105B"]
        MAY["Mayura / Sarvam Translate"]
        BUL["Bulbul TTS"]
        SAA["Saaras STT"]
        PRI["Prism"]
        DIC["Dictate"]
        DOC["Document AI"]
        EMB["Token Factory Embeddings"]
    end

    DR <--> LLM
    VR <--> MAY
    SP <--> BUL
    CAP <--> SAA
    MAP <--> LLM
    OPT <--> PRI
    OPT <--> DIC
    OPT <--> DOC
    OPT <--> EMB

    BUL --> UI
    REV --> UI
    FULL --> UI
    CLIP --> UI
    OPT --> UI
```
### Architecture responsibilities
| Layer | Responsibility |
|---|---|
| React UI | Accessible student and staff panels, edit actions, language and voice selection |
| Browser / OpenCV capture | Capture local frames or audio with appropriate permissions |
| MediaPipe | Detect hand and pose landmarks without sending camera imagery to Sarvam |
| WebSocket vision | Transfer events; for hosted recognition, transfer numeric landmarks |
| Feature pipeline | Build consistent masked timestamps and feature windows |
| Classifier | Estimate probabilities of pilot labels and background |
| Decision engine | Reject unreliable evidence, stabilize and suppress duplicates |
| Session pipeline | Store revisions, tokens, drafts and scoped caches in memory |
| Sarvam adapters | Isolate provider calls, model configuration and failure handling |
| Manifest resolver | Serve only allowed local clips |
| Optional tools | Feature-flagged staff assistance and campus information retrieval |
### Student message sequence
```mermaid
sequenceDiagram
    actor Student
    participant UI as Frontend
    participant API as FastAPI
    participant ML as Vision / classifier
    participant LLM as Sarvam 105B
    participant TR as Mayura
    participant TTS as Bulbul

    Student->>UI: Sign or select manual glosses
    opt Camera recognition available
        UI->>ML: Landmark window via vision path
        ML-->>UI: Candidate / accepted / uncertain event
    end
    Student->>UI: Correct or acknowledge tokens
    UI->>API: POST /session/edit
    API-->>UI: Current revision
    Student->>UI: Review and draft
    UI->>API: POST /draft
    API->>LLM: Structured gloss-to-sentence request
    LLM-->>API: Draft and warnings
    opt Non-English target
        API->>TR: Translate reviewed draft candidate
        TR-->>API: Target-language draft
    end
    API-->>UI: Proposed text and review requirements
    Student->>UI: Review both texts
    opt Correction or review required
        UI->>API: POST /draft/review
        API-->>UI: New current reviewed draft
    end
    Student->>UI: Confirm and speak
    UI->>API: POST /speak with confirmed draft
    API->>TTS: Approved current text only
    TTS-->>API: WAV
    API-->>UI: Audio and confirmed text
```

A newer session revision invalidates old drafts. Late requests cannot authorize speech for an earlier token sequence.
### Staff reply and caption flow
```mermaid
flowchart TD
    REPLY["Staff reply"] --> AUDIO{"Audio or text?"}
    AUDIO -->|"Spoken / uploaded"| VALID["PCM, duration and non-silence checks"]
    VALID -->|"Invalid"| RETRY["Explain error; type or record again"]
    VALID -->|"Valid"| STT["Saaras transcription"]
    AUDIO -->|"Typed"| CP["Full caption"]
    STT --> CP
    CP --> DISPLAY["Always show complete readable reply"]
    CP --> CONCEPT["105B concept lookup"]
    CONCEPT --> RIGHTS{"All proposed clips approved and local?"}
    RIGHTS -->|"Supported concepts"| PLAY["Show verified clips with caption"]
    RIGHTS -->|"Missing / uncertain"| ONLY["Caption only or supported subset"]
    PLAY --> DISPLAY
    ONLY --> DISPLAY
```
### Recognition subsystem
Camera landmarks pass through geometric validity and masking, a timestamped 30 × 142 feature window, 710 pooled features, Random Forest probabilities, confidence and margin rejection, and a stable hold/release decision engine. Accepted tokens are delivered to the shared editable buffer for user review; no classification event automatically generates speech.

### Local vs hosted camera processing
| Property | Local application | Hosted Render application |
|---|---|---|
| Capture | Python OpenCV on the user's machine | HTTPS browser `getUserMedia` |
| Landmark detection | Local MediaPipe Tasks | Browser MediaPipe Tasks bundle |
| Classifier | Local authorized bundle | Runtime-provisioned authorized bundle |
| Image transport | Optional loopback-only preview | Camera images remain in browser |
| Vision WebSocket | Local events | Numeric hand/upper-body landmarks and events |
| Fallback | Manual chips | Manual chips, optional preview-only mode |

The cloud server cannot open a visitor's webcam with its own OpenCV process. The browser-based pipeline solves this by extracting landmarks on the visitor's device and submitting only validated numeric data for server-side recognition.

---
## How Sarvam powers SignSetu
Sarvam provides the Indian-language intelligence and voice services used in SignSetu.
Our custom computer-vision pipeline recognizes isolated sign tokens; Sarvam's models help transform those tokens into useful communication. Sarvam does **not** recognize the signs directly in this project.
### All Sarvam products considered
| Product | Integration type | Status / purpose |
|---|---|---|
| Sarvam 105B | Core code | Structured drafting and concept lookup |
| Mayura / Sarvam Translate | Core code | Hindi and Odia translation |
| Bulbul | Core code | Reviewed text to speech |
| Saaras | Core code | Staff audio to caption |
| Prism | Optional code | Advisory meaning verification |
| Dictate | Optional code | Raw and polished reply comparison |
| Document AI | Optional code | PDF notice extraction and review |
| Token Factory Embeddings | Optional code | Grounded FAQ retrieval |
| Voice Agents | Standalone dashboard plan | Deferred; not accepted as an app integration |
| Content Studio | Standalone dashboard artifact | Live audio smoke passed; full tutorial pending |
| Cowork | Standalone dashboard experiment | Not accepted; deferred after critical negation failure |

**Eight direct code integrations** are included in the application architecture. The three standalone workflows are documented separately and are not counted as code-backed integrations.
### Why Sarvam matters
- Indian-language support helps a shared help desk communicate beyond English.
- The LLM helps turn incomplete gloss sequences into a readable candidate sentence.
- Translation and synthesis provide a spoken message in the selected language.
- Transcription makes the staff member's response accessible without requiring them to type.
- Optional language understanding and retrieval tools support review of intent, notices, and campus information.
- A consistent server-side adapter keeps provider configuration, API keys, and failure handling out of the browser.
## Core Sarvam integrations
### Sarvam 105B — drafting and concept mapping
| Configuration | Value |
|---|---|
| Model | `sarvam-105b-conversations` |
| Interface | Chat completions, JSON mode |
| Draft prompt | `draft-v1.2` |
| Concept prompt | `concepts-v1.0` |
| Draft output budget | 384 tokens |
| Concept output budget | 256 tokens |

The draft adapter converts an ordered list of glosses into a short English source sentence. Its structured output includes the proposed sentence, corresponding glosses, ambiguity warnings, and unsupported concepts.
Example intended draft:

- Input: `I`, `NEED`, `HELP`
- English candidate: **I need help.**
- The candidate is reviewed before any speech is made.

The same model also helps select relevant concepts from a staff caption. The backend validates the result against the allowed clip manifest.
A language model can hallucinate or reverse meaning. Structured responses, local checks, independent review, and an explicit confirmation gate reduce but do not eliminate this risk.
### Mayura / Sarvam Translate — multilingual messages
| Configuration | Value |
|---|---|
| Default model | `mayura:v1` |
| Optional formal model | `sarvam-translate:v1` |
| Core targets | English, Hindi, Odia |
| English to English | Bypassed |

Mayura allows the student to choose the language understood by the staff member.
For an English draft such as **I need help**, the selected Hindi or Odia candidate remains visible alongside the source text. This makes review possible before constructing the final audio request.
The translation step must preserve the intended speaker, negation, names, and numeric identifiers. A human must check any meaning that cannot be confidently assessed.
### Bulbul — text-to-speech
| Configuration | Value |
|---|---|
| Model | `bulbul:v4-flash` |
| Output | WAV audio |
| Pace range | 0.5–2.0, subject to configured validation |
| Input | Current reviewed, explicitly confirmed draft |

Bulbul speaks a sentence so staff can hear it without needing to know sign language.
The application does not pass unconfirmed camera tokens directly to TTS. It checks session ownership, draft identity, revision, and review status before synthesis.
An identical confirmed request in the same session and voice context may use cached audio. Changes to message, voice, or session must not reuse inappropriate audio.
### Saaras — speech-to-text
| Configuration | Value |
|---|---|
| Model | `saaras:v4` |
| Default mode | `transcribe` |
| Audio | Validated PCM WAV |
| Maximum default audio | 30 seconds / 5 MiB |

Saaras transcribes staff audio into a readable caption. The original meaning should be preserved rather than rewritten into an incomplete list of signs.
For example, a staff instruction may be **Submit Form 2 at Room 204.**
The complete caption remains accessible even when no verified clip represents the instruction.
Supported service modes in the adapter are transcribe, translate, verbatim, translit, and codemix; the conversation defaults to transcription.
## Optional Sarvam integrations
These tools are feature-flagged and intended for controlled use. Public deployment keeps them disabled pending appropriate authentication, quotas, calibration, and acceptance testing.
### Prism — advisory meaning verification
- Flag: `ENABLE_PRISM=false`
- Model: `sarvam-prism`
- Provider route: `POST /v2/systemone`
- Default confidence threshold: 0.65
- App integration: advisory result attached to drafting.

Prism compares the intended request and the draft for possible meaning problems. It can flag actor reversal, polarity changes, or inadequate confidence.
Its status can be `ok`, `needs_review`, `unavailable`, or `disabled`. An `ok` status **never** bypasses mandatory local checks or human confirmation.
Recorded live examples: valid actor score 0.9767, reversed-polarity score 0.0401, reversed-actor score 0.0635. These are individual smoke examples, not general accuracy measurements.
### Dictate — raw versus polished staff reply
- Flag: `ENABLE_DICTATE=false`
- Model: `dictate-v1-2026-11-05`
- Provider route: `POST /v2/dictate`
- Application route: `POST /dictate`

Dictate can remove disfluencies and produce cleaner staff wording, while retaining the raw transcript for comparison.

- Audio is validated before processing.
- Live external processing requires explicit consent.
- Raw and polished text are displayed for human review.
- Synthetic campus vocabulary helps retain terms such as Form 2 and Room 204.
- A degraded or unavailable result must not be presented as successful polishing.
- Odia provider-language mapping is handled explicitly; its live acceptance is pending.

The recorded English smoke case preserved room 204 and form 2, producing nonempty raw and polished output.
### Document AI — accessible PDF notice reader
- Flag: `ENABLE_DOC_AI=false`
- Provider path: `POST /doc-ai/v1/job/parse`
- Local limit: 2 MiB and five pages
- Default polling timeout: 30 seconds
- Default poll interval: one second

A staff member can consent to upload a synthetic or approved notice and obtain extracted text.
The application validates the PDF, tracks a session-scoped job, displays extracted page content, and can produce a plain-language explanation and target-language text.
Users must review the original notice and explanation together, paying special attention to dates, identifiers, and numbers. Partial or failed extraction is explicit. Local job deletion is not a promise of deletion by the external provider.
The live smoke case was a one-page synthetic PDF; facts, session isolation, and local cleanup were checked.
### Token Factory Embeddings — grounded campus FAQ
- Flag: `ENABLE_FAQ_EMBEDDINGS=false`
- Model: `embeddinggemma-2`
- Provider endpoint: `https://api.sarvam.ai/v2/embeddings`
- Default similarity threshold: 0.35
- Application route: `POST /faq/search`
- Knowledge base: [campus_faq.json](data/metadata/campus_faq.json)

The assistant embeds a query and searches the approved FAQ corpus using cosine similarity plus scope-term matching. If a supported result is found, the app displays the original answer and source citation. An optional 105B explanation remains grounded in retrieved context.
The FAQ is a **synthetic demonstration dataset**, not real university policy.

| Example | Expected behaviour |
|---|---|
| When is the help desk open? | Retrieve the relevant synthetic FAQ entry |
| Where can I submit Form 2? | Retrieve the synthetic form-submission entry |
| What is my exam grade? | Abstain rather than invent private information |

Recorded similarity examples: known 0.8433, paraphrase 0.8263, unrelated 0.5168. The unrelated query had zero scope matches and correctly abstained. Multilingual retrieval calibration remains pending.
## Standalone Sarvam workflows
### Voice Agents
Proposed optional hearing-visitor or staff FAQ assistant using the approved FAQ corpus.
The setup is intended to be browser-only, opt-in, grounded in FAQ entries, and to hand off unknown questions to a human. It is not the main accessibility interface and should not replace text.

**Status:** Deferred. Dashboard access returned HTTP 403 in the recorded attempt. No accepted or public agent is claimed.
### Content Studio
Purpose: create an accessible multilingual onboarding tutorial for SignSetu.
The draft walkthrough uses manual input, explicit draft review, confirm-and-speak, and a typed staff reply, with English captions and intended Hindi/Odia versions.

**Recorded dashboard evidence:** stock English TTS, Hindi and Odia audio dubbing, and WAV export completed on 29 December. Full video, caption timing, fluent listening review, and share verification remain pending.

Resources:

- [Tutorial package](docs/content_studio/README.md)
- [English tutorial script](docs/content_studio/tutorial_script_en.md)
- [English subtitle draft](docs/content_studio/signsetu_onboarding_en.srt)
- [Dashboard verification log](docs/content_studio/dashboard_verification_log.md)
### Cowork
A planned staff assistance workflow drafts an escalation note using the synthetic FAQ, identifies missing information, and requires human review.

**Status:** Deferred / not accepted. A critical negation failure persisted during authorized Playground testing. It was not deployed. No real student data or public share link is claimed.

See [Standalone workflows](docs/standalone_sarvam_workflows.md) and [Expansion status](docs/sarvam_expansion_status.md) for the recorded distinctions.

---
## Technology stack
| Component | Technology |
|---|---|
| Frontend | React 19, TypeScript, Vite, CSS |
| Backend | Python 3.13, FastAPI, Uvicorn |
| Local camera | OpenCV, MediaPipe Tasks |
| Browser camera | MediaPipe Tasks Vision, HTTPS browser permissions |
| Feature computation | NumPy |
| Machine learning | scikit-learn Random Forest, joblib |
| Language integration | Sarvam Python SDK and API adapters |
| PDF handling | pypdf with Document AI |
| Communication | HTTP REST, WebSocket |
| Backend tests | pytest |
| Frontend tests | Vitest, Testing Library |
| Configuration | python-dotenv, environment variables |
| Deployment | Docker, Render |

Pinned versions are defined in [requirements.txt](requirements.txt), [requirements-cloud.txt](requirements-cloud.txt), and [frontend/package.json](frontend/package.json). Install from the existing lockfile instead of manually guessing versions.
## Repository structure
```text
sarvam-sign-lang/
├── README.md, guide.md, release.md, SARVAM_HACKATHON_2026.md
├── .env.example, .gitignore
├── Dockerfile, render.yaml
├── requirements.txt, requirements-cloud.txt
├── frontend/                # React, Vite, TypeScript, lockfile, UI tests
│   └── src/                 # App, components, lib, styles, types
├── src/
│   ├── app/                 # FastAPI routes
│   ├── ml/                  # Training, bundles, decision gate, splits
│   ├── pipeline/            # Buffer, session, conversation, cache
│   ├── sarvam/              # Providers, schemas, errors, meaning checks
│   └── vision/              # Features, capture, browser and live inference
├── scripts/                 # Setup, training, verification, smoke tests
├── data/metadata/           # Synthetic fixtures and feature definitions
├── models/reports/          # Sanitized aggregate evaluation reports
├── assets/sign_cards/       # Verified sign-clip manifest
├── tests/                   # Python test suite
└── docs/                    # Architecture, evidence and expansion guides
```

Private recordings, extracted landmark arrays, consent records, credentials, and trained model artifacts are intentionally absent from the public repository.
## Installation and startup
### Requirements
- Git.
- Python 3.13 (development and hosted runtime).
- Node.js and npm (Docker uses Node 22).
- A supported modern browser.
- Optional working camera and microphone.
- An authorized Sarvam API key for live requests.
- A compatible privately authorized classifier bundle if camera recognition is required.
### Step 1 — Clone the repository
```powershell
git clone https://github.com/AyushDas-30/sarvam-sign-lang.git
cd sarvam-sign-lang
git switch main
git rev-parse HEAD
```
### Step 2 — Create the Python environment
Windows PowerShell:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip check
```

Linux/macOS equivalent, where compatible dependency wheels are available:

```bash
python3.13 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m pip check
```
### Step 3 — Configure the backend
```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Leave the default mock configuration for a no-credit smoke test. For real calls, obtain an authorized key from [Indus key management](https://indus.sarvam.ai/key-management) and set it only in the local ignored `.env` file:

```dotenv
SARVAM_API_KEY=
MOCK_SARVAM=false
OFFLINE_DEMO_MODE=false
PERSIST_AUDIO=false
```

Fill in the actual key privately. Never put it in source, the frontend environment, screenshots, commit messages, or this README.
### Step 4 — Download optional camera detector assets
```powershell
.\.venv\Scripts\python.exe scripts/download_mediapipe_models.py
.\.venv\Scripts\python.exe scripts/record_pilot.py --probe-camera
```

The public detector assets are not the trained sign classifier. Manual selection does not require a classifier; recognition requires a compatible versioned bundle.
### Step 5 — Install the frontend
```powershell
npm.cmd --prefix frontend ci
```
### Step 6 — Start the backend (Terminal 1)
```powershell
.\.venv\Scripts\python.exe -m uvicorn src.app.main:app --host 127.0.0.1 --port 8000
```
### Step 7 — Start the frontend (Terminal 2)
```powershell
npm.cmd --prefix frontend run dev
```

Open <http://127.0.0.1:5173>. FastAPI provides local [health](http://127.0.0.1:8000/health), [capabilities](http://127.0.0.1:8000/capabilities), and [API docs](http://127.0.0.1:8000/docs).
Keep both terminals running. Press Ctrl+C in each terminal to shut down the local services.
## Configuration
| Variable | Default | Purpose |
|---|---|---|
| `SARVAM_API_KEY` | Empty | Private server-side credential |
| `MOCK_SARVAM` | true | Deterministic mock services, zero outbound network |
| `OFFLINE_DEMO_MODE` | false | Explicit curated offline examples mode; current UI panel removed |
| `PERSIST_AUDIO` | false | Disable default persistent audio |
| `DEFAULT_TARGET_LANG` | od-IN | Default message language |
| `MODEL_DIR` | models/current | Authorized classifier directory |
| `CAMERA_MODE` | local | Local or browser landmark mode |
| `APP_HOST` / `APP_PORT` | 127.0.0.1 / 8000 | Local API binding |
| `ALLOWED_ORIGINS` | Local Vite origins | HTTP / WebSocket origin policy |
| `SARVAM_TIMEOUT_SECONDS` | 15 | Default provider timeout |
| `MAX_AUDIO_BYTES` | 5242880 | Maximum staff audio bytes |
| `MAX_AUDIO_SECONDS` | 30 | Maximum staff audio duration |
| `PUBLIC_REQUESTS_PER_MINUTE` | 30 | Public request limiter |
| `PUBLIC_REQUEST_BUDGET` | 300 | Per-process public request budget |
| `ENABLE_PRISM` | false | Advisory verification |
| `ENABLE_DICTATE` | false | Staff Dictate tool |
| `ENABLE_DOC_AI` | false | PDF processing |
| `ENABLE_FAQ_EMBEDDINGS` | false | Campus FAQ vector retrieval |
| `PRISM_CONFIDENCE_THRESHOLD` | 0.65 | Advisory threshold |
| `FAQ_MIN_SIMILARITY` | 0.35 | FAQ retrieval threshold |
| `DOC_AI_MAX_BYTES` | 2097152 | PDF upload size |
| `DOC_AI_MAX_PAGES` | 5 | PDF page limit |
| `DOC_AI_POLL_TIMEOUT_SECONDS` | 30 | Document job polling bound |
| `DOC_AI_POLL_INTERVAL_SECONDS` | 1 | Document poll interval |

For model IDs and other provider options, see [.env.example](.env.example). If needed, the local frontend can set `VITE_API_BASE_URL=http://127.0.0.1:8000` using [frontend/.env.example](frontend/.env.example).
### Operating modes
- **Mock:** default, deterministic training/demo fixtures, no paid outbound requests.
- **Live:** requires a real key and explicit configuration.
- **Offline demo:** documented backend/CLI support for curated examples, not live inference; the dedicated frontend panel and developer diagnostics panel were removed at the latest documented commit.

Never describe mock output or offline fixtures as a successful live provider test.
## Using the application
### Walkthrough A — manual input
1. Start in mock mode, then switch to authorized live mode after setup verification.
2. Choose the student language, enter `I`, `NEED`, `HELP` and select **Review & Draft**.
3. Review English and translated text; resolve warnings, correct both as needed and save the reviewed message.
4. Select **Confirm & Speak**, verifying no speech precedes approval.
5. Type `Submit Form 2 at Room 204.` in the staff panel, select **Show Caption**, and verify both identifiers.

**Expected result:** a request for help is spoken only after confirmation; the complete staff caption remains readable. Mock output is not proof of live service execution.

### Walkthrough B — authorized recognition
1. Install detector assets and an authorized bundle, set `MODEL_DIR`, restart and inspect `/capabilities`.
2. Start recognition and grant camera permission. Perform a supported isolated sign until accepted; hold to verify no duplicates, then return to neutral and repeat.
3. Acknowledge uncertain signs and recognized YES/NO, correct mistakes and follow the draft-and-confirm workflow.
4. Stop the camera and verify the indicator goes off.

**Expected result:** accepted tokens enter the same editable buffer as manual tokens. Do not claim recognition if `camera_recognition_available` is false.

### Walkthrough C — staff reply and failure recovery
1. Record consented synthetic staff audio or upload a valid audio sample. Check the live Saaras caption.
2. Type an unsupported reply such as *Your appointment has been rescheduled to Thursday afternoon.* Confirm the entire caption remains visible, even with no matched clips.
3. Deny microphone access or submit a silent/invalid sample; verify a useful error and typed fallback, not a fabricated reply.

### Walkthrough D — optional campus tools
Enable one feature at a time in a controlled local environment. Restart the service after changing flags.

| Tool | Example | Expected behaviour |
|---|---|---|
| Prism | Review a draft with reversed polarity | Flag for review; never authorize speech |
| Dictate | Consented scripted reply mentioning room 204 and form 2 | Compare raw/polished text and verify preserved facts |
| Document AI | Upload an approved one-page synthetic notice | Show extracted text; require review of explanation |
| FAQ | Ask where to submit Form 2 | Show sourced synthetic FAQ answer |
| FAQ refusal | Ask for a private exam grade | Abstain and direct user to human staff |

Keep the public deployment's optional flags disabled. Do not use real personal data in these examples.
## Hosted deployment
### Live application
**Team deployment:** [https://signsetu-shannon.onrender.com/](https://signsetu-shannon.onrender.com/)

The app is designed for a single Render Docker web service serving both FastAPI and the production frontend from the same origin.

- The multi-stage [Dockerfile](Dockerfile) builds the React application using Node 22 and installs the cloud Python dependencies.
- Browser MediaPipe Tasks Vision assets are pinned and copied into the frontend during build.
- The final image uses Python 3.13 and serves the compiled frontend, API, and WebSocket.
- [render.yaml](render.yaml) configures a free-plan Singapore service with `/health` as its health check.
- The API key is supplied as a deployment environment secret.
- Camera processing switches to `CAMERA_MODE=browser`.
- The Docker image does not contain private sign classifier weights.
### Deploy the service
1. Create a Render web service connected to the public repository.
2. Choose Docker runtime and the intended reviewed branch.
3. Configure the server-side key privately and use the committed environment defaults (note: `render.yaml` sets `MOCK_SARVAM="false"` for live inference, while local `.env.example` / code defaults to `true`).
4. Keep `PERSIST_AUDIO=false` and all four optional integration flags disabled.
5. Set `CAMERA_MODE=browser` and `MODEL_DIR=/etc/secrets` if authorized private recognition is provisioned.
6. Deploy and open the generated HTTPS URL.
7. Inspect `/health` and `/capabilities`; test manual input before camera recognition.
8. Review server logs for errors without exposing credentials or actual conversation content.
### Provision optional recognition on Render
Only provision the trusted model after confirming that the team has permission for private server inference. Training permission does not automatically authorize cloud processing or redistribution.
The compatible private bundle contains `metadata.json` and `model.joblib`. These must not be committed or exposed publicly.
To create the runtime compressed/Base64 artifact from an authorized local bundle:

```powershell
.\.venv\Scripts\python.exe -c "import base64,gzip,pathlib; p=pathlib.Path('models/current/0.7.1-both-hands'); (p/'model.joblib.gz.b64').write_bytes(base64.b64encode(gzip.compress((p/'model.joblib').read_bytes())))"
```

Use the Render [secret files mechanism](https://render.com/docs/docker-secrets) for the authorized `metadata.json` and `model.joblib.gz.b64` runtime files. The expected mount is `/etc/secrets`.
Joblib uses pickle-based deserialization. Load only trusted, authorized artifacts; never accept an arbitrary user-uploaded classifier. If no approved model is available, the deployed service should remain manual-only or preview-only.
### Hosted acceptance checklist
- Inspect `/health` and `/capabilities`; confirm the active mode is as expected.
- Verify `camera_source=browser` and the expected bundle version when recognition is enabled.
- Grant browser camera permission, verify supported signs, and check hold/release behaviour.
- Confirm failed recognition retains manual entry.
- Stop the camera and verify release of the camera device.
- Test a real uncached draft, translation, speech and caption.
- Confirm the user's browser never receives the Sarvam API key.
- Validate the deployed revision and HTTPS URL before judging.

Configured public bounds are 30 requests/minute, a 300-request per-process budget, and three simultaneous paid requests. These are demonstration controls, not comprehensive authentication, per-user quotas, or provider billing guarantees.

---
## Sign recognition and model evaluation
### Shared feature contract
`data/metadata/feature_spec.json` describes the versioned landmark window used both at training and inference:

| Feature slice | Dimension |
|---|---:|
| Left hand XYZ, 21 landmarks | 63 |
| Right hand XYZ, 21 landmarks | 63 |
| Wrist XY relative to shoulders | 4 |
| Elbow XY relative to shoulders | 4 |
| Wrist XY velocity | 4 |
| Inter-wrist distance | 1 |
| Left-hand, right-hand, torso validity | 3 |
| **Total per timestep** | **142** |

Thirty timesteps form a `(30, 142)` tensor. The Random Forest uses five pooled summaries (mean, standard deviation, and early/middle/late means), giving `710` features.
Landmarks use normalized geometry, anatomical hand slots, valid-only interpolation, gap-aware velocity, and masking of unavailable measurements. The current real feature contract includes the `mirrored_raw_v1` detector-input marker.
### Decision engine
The classifier predicts label probabilities, but acceptance is a separate decision:

- Reject invalid geometry, missing evidence, background and weak margins.
- Require a stable candidate for approximately 250 ms.
- Hold the accepted state until sustained neutral release before accepting a repeat.
- Reset stale candidates when tracking gaps exceed the supported bounds.
- Clear the window after sustained missing-hand evidence.
- Use unique event IDs to prevent duplicate camera tokens.
- Require confirmation of borderline events and recognized YES/NO in the session before drafting or speaking.
### Measured pilot results
Source: [0.7.1 both-hands QA report](docs/qa_0.7.1_both_hands_results.md) and [baseline evaluation JSON](models/reports/phase4_0.7.1_both_hands_report.json).

| Metric | 0.7.1-both-hands |
|---|---:|
| Indexed recordings | 278 |
| Usable recordings | 229 |
| Rejected low-evidence recordings | 49 |
| Train / validation / test | 122 / 30 / 77 |
| Held-out raw top-1 | 83.1% |
| Held-out raw top-3 | 98.7% |
| Held-out raw macro F1 | 0.787 |
| Usable positive trials accepted correctly | 51 / 65 (78.5%) |
| All indexed held-out positive trials accepted correctly | 51 / 70 (72.9%) |
| Usable background trials rejected | 9 / 12 (75.0%) |
| YES raw recall | 18 / 20 (90.0%) |
| NO raw recall | 19 / 20 (95.0%) |
| Wrong gated YES/NO predictions in evaluated YES/NO clips | 0 / 40 |
| Minimum confidence / top-two margin | 0.45 / 0.25 |
| Unseen signer evaluation | Not available |

The test used held-out sessions of one signer (S01), including closely spaced recording sessions. This is a session-held-out pilot evaluation, not an independent-signer or broad real-world accuracy claim.
### Model progression
| Bundle | Usable / indexed | Raw top-1 | Usable positive gated correct | Background rejected |
|---|---:|---:|---:|---:|
| 0.4.0-s01 | 180/244 | 64.8% | 26/42 | 11/12 |
| 0.5.0-candidate | 181/244 | 64.8% | 29/42 | 9/12 |
| 0.6.0-candidate | 181/244 | 66.7% | 30/42 | 8/12 |
| 0.7.0-clean-yn (left) | 163/207 | 80.7% | 37/45 | 10/12 |
| 0.7.1-both-hands | 229/278 | 83.1% | 51/65 | 9/12 |

Evaluation support changed across versions. The latest bundle improves raw accuracy, but its gated rate and background performance do not improve every metric. Validation had only three background samples, so thresholds need additional calibration. HELP can still be confused with NEED.
## Model training and future vocabulary expansion
### Reproducing training with an authorized archive
Preserve the private original videos, recording index, and consent records. They are not part of the repository and should not be published. Public reports document aggregate results.

```powershell
.\.venv\Scripts\python.exe scripts/download_mediapipe_models.py
.\.venv\Scripts\python.exe scripts/extract_video_landmarks.py --sample-per-label 1 --landmarks-dir data/landmarks/step2_smoke
.\.venv\Scripts\python.exe scripts/extract_video_landmarks.py --landmarks-dir data/landmarks/canonical
.\.venv\Scripts\python.exe scripts/prepare_dataset.py --landmarks-dir data/landmarks/canonical --out-splits data/private/canonical_splits.json --report data/private/canonical_dataset_report.json
.\.venv\Scripts\python.exe scripts/train_baseline.py --landmarks-dir data/landmarks/canonical --bundle-dir models/current/candidate --report data/private/canonical_baseline_report.json --bundle-version candidate
```

The extractor requires the index and MediaPipe task assets. It approximates timestamps for archived 30 FPS videos using the indexed capture duration. Inspect errors and quality rejection counts: a rejected sample is not a training example. Use `--overwrite` only deliberately. Do not mix incompatible feature versions.
Preserve existing bundles. Compare candidate reports before switching `MODEL_DIR`; never use a synthetic dry-run classifier as a live recognition model.
### Future vocabulary expansion
- Stage 1: stabilize the five existing signs with multiple independent signers and diverse conditions.
- Stage 2: prioritize ten to fifteen genuinely useful signs for campus requests, subject to fluent ISL review.
- Stage 3: expand toward fifteen to twenty reliable signs after independent evaluation, not merely according to a target class count.
- Add distinctions between similar gestures and collect representative background/transition examples.
- Standardize consent, annotation, anatomical hand usage, sign variants, lighting, and camera framing.
- Group dataset splits by signer and session before augmentation to avoid data leakage.
- Evaluate raw top-1, macro F1, per-class recall, gated coverage, false acceptance, rejection, and latency.
- Compare new models against the previous verified bundle and preserve rollback options.
- Consider a temporal GRU or 1D CNN only if measured sequence errors justify the complexity.
- Validate each new clip separately for linguistic correctness, attribution and authorized playback.
- Continue to distinguish recognized, manual-only, rejected and unknown signs.
## API reference
Interactive local OpenAPI documentation is at [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs).

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/health` | Server liveness and operational mode |
| GET | `/capabilities` | Model, vocabulary, language, privacy and available features |
| POST | `/session/edit` | Update token buffer and revision |
| POST | `/draft` | Generate a checked sentence and translation |
| POST | `/draft/review` | Save explicitly human-reviewed draft |
| POST | `/speak` | Synthesize current confirmed draft only |
| POST | `/caption` | Validate and transcribe staff audio |
| POST | `/concepts` | Map caption to approved clips |
| GET | `/sign-clips/{clip_id}` | Serve an authorized manifest clip |
| DELETE | `/session` | End session and release local resources |
| WS | `/vision` | Camera control and recognition events |
| GET | `/offline-examples` | Curated backend offline fixtures |
| GET | `/offline-examples/{example_id}` | Retrieve a curated example |
| POST | `/dictate` | Optional raw/polished reply |
| POST | `/documents/parse` | Optional consented PDF processing |
| GET | `/documents/{job_id}` | Retrieve session-scoped document job |
| DELETE | `/documents/{job_id}` | Remove local job state |
| POST | `/documents/{job_id}/explain` | Reviewable explanation |
| POST | `/faq/search` | Grounded FAQ search |

The vision WebSocket supports start, stop, reset and ping, with validated browser landmark ingestion in hosted mode. Refer to [API implementation](src/app/main.py), [core schemas](src/sarvam/schemas.py) and [expansion schemas](src/sarvam/schemas_expansion.py) for exact request bodies and contracts.
## Error handling
| Condition | Error / action |
|---|---|
| API key invalid | `auth_error` (401); correct server credential, do not endlessly retry |
| Credits depleted | `credits_depleted` (402); check balance or use explicit mock mode |
| Provider throttles requests | `rate_limited` (429); bounded retry, then manual recovery |
| Provider times out | `timeout` (504); retain input and retry deliberately |
| Invalid JSON / response | `malformed_response` (502); never interpret arbitrary malformed output as a valid message |
| Unavailable model voice / language | `unsupported_option` (400); select an allowed option |
| Invalid WAV or silence | `invalid_audio` (400); record valid audio or type |
| TTS fails | `tts_failed` (502); keep reviewed text |
| Offline / blocked network | Explicit mode or network error, no fabricated live response |
| Old token revision | `stale_revision` (409); regenerate draft |
| Unconfirmed speech | `confirmation_required` (400); review and confirm current draft |
| Camera access failure | Manual selection with reason |
| Missing private classifier | Preview-only or manual mode |
| Low recognition confidence | Rejection or uncertainty confirmation |
| No verified sign clip | Caption only |
| PDF rejected | Use valid approved PDF within configured bounds |
| No supported FAQ result | Abstain and refer to human help |

Typed provider errors contain a safe message, retryability, recovery guidance, and retry timing when available. Server-side retry configuration is bounded; authentication, credit and malformed-response problems must not trigger repeated attempts.
### Common local startup problems
| Symptom | Check |
|---|---|
| Python dependency install fails | Confirm Python 3.13 and install in a clean virtual environment |
| `npm` not recognized | Install Node.js and open a new terminal |
| PowerShell script policy blocks npm | Use `npm.cmd` |
| UI cannot reach API | Confirm FastAPI port 8000 and local Vite origin |
| Port already in use | Stop the old process or reconcile frontend/backend configured ports |
| Camera exists but unavailable | Check privacy shutter, OS permissions, competing apps; use supported camera backend probe |
| Camera recognizes nothing | Inspect `/capabilities`, model version, valid bundle, lighting and tracked hands |
| Wrong or repeated gesture | Release to neutral, correct token, review before speech |
| Speech stays locked | Resolve pending camera events, warnings, text edits and revision mismatch |
| Optional tools absent | Check relevant default-off feature flag; enable only in controlled testing |
| Hosted camera preview has no tokens | Check actual private inference bundle and browser mode, not merely detector assets |

Do not revoke or regenerate API keys unless necessary. Never expose them when collecting logs.
## Security, privacy and accessibility
- Keys and model files are server-side, excluded from Git and never passed to browser code.
- The local server defaults to loopback-only binding with allowed HTTP/WebSocket origins.
- Hosted browser camera mode sends numeric hand and six upper-body landmark coordinates, not camera imagery, face landmarks or microphone audio through the vision path.
- Audio requested for speech-to-text and text required for language processing are separate provider requests; use only consented or synthetic examples.
- Default audio persistence is false; local resources and session caches are cleared during teardown.
- API responses and telemetry must not expose keys, raw conversations, prompts or transcripts.
- Session-scoped drafts, document jobs and caching prevent ordinary cross-session mix-ups; this is not full identity authentication.
- Approved clip IDs are resolved to contained local files. Unverified, missing or unsafe paths are blocked.
- Public request bounds help control demo costs but are not a production billing or abuse-prevention guarantee.
- Preserve captions, keyboard focus, text fallback and visible status regardless of audio or camera availability.
- Provide a full readable reply even when the selected sign vocabulary is insufficient.
- Actual accessibility evaluation with Deaf users, fluent ISL users and assistive technologies is needed before broader deployment.
- Use institutional approval and data-processing review before handling real student information.
## Testing and verification
### Network-free checks
```powershell
.\.venv\Scripts\python.exe -m pytest -v
.\.venv\Scripts\python.exe scripts/smoke_conversation.py --mock --lang od-IN
.\.venv\Scripts\python.exe scripts/smoke_conversation.py --mock --lang hi-IN
.\.venv\Scripts\python.exe scripts/smoke_expansion.py --mock --feature all
npm.cmd --prefix frontend run typecheck
npm.cmd --prefix frontend run test
npm.cmd --prefix frontend run build
.\.venv\Scripts\python.exe scripts/audit_repo.py --include-untracked
git diff --check
```
### Controlled live checks
Use an authorized key only after mock verification. A deliberate live test may incur credits.

```powershell
.\.venv\Scripts\python.exe scripts/smoke_conversation.py --live --lang od-IN --draft-only
.\.venv\Scripts\python.exe scripts/smoke_conversation.py --live --lang hi-IN --draft-only
.\.venv\Scripts\python.exe scripts/smoke_conversation.py --live --lang en-IN --stt-only --audio path\to\consented_reply.wav
.\.venv\Scripts\python.exe scripts/review_golden_cases.py --live --output data/private/golden-review.md
```

For an explicit repeatable TTS test, use supplied review-approved text with `--tts-only --tts-text`; do not use it to bypass an unresolved conversation review. The full smoke test can stop before speech when the review gate is locked.
### Recorded test evidence
| Check | Recorded evidence | Qualification |
|---|---|---|
| Expanded pre-deployment backend regression | 144 pytest passed | Recorded earlier checkout; rerun on submitted commit |
| Expanded frontend regression | 24 Vitest passed | Recorded earlier checkout |
| TypeScript and production build | Passed | Recorded earlier checkout |
| Repository audit | Passed | Pattern-based checks, not exhaustive security verification |
| 20 synthetic golden cases | Structurally valid responses / mock coverage | Independent fluent review remained 0/20 |
| Physical hosted camera | Pending acceptance | No independent hosted accuracy claimed |
| Pilot model evaluation | Reported in model section | Held-out sessions of one signer |
### Recorded live integration smoke results
| Integration | Recorded result |
|---|---|
| 105B | Draft latency: Odia 1756 ms, Hindi 1189 ms, English 998 ms |
| Mayura | Odia 833 ms, Hindi 736 ms, English bypass |
| Bulbul | Odia 686 ms, Hindi 631 ms, English 487 ms |
| Saaras | Odia 820 ms, Hindi 933 ms, English 1031 ms |
| Prism | Advisory polarity/actor smoke, 1454 ms |
| Dictate | English raw/polished wording smoke, 2022 ms |
| Document AI | Synthetic one-page parse smoke, 2499 ms |
| Token Factory Embeddings | Known, paraphrase and abstention smoke, 15545 ms |

These are recorded sample latencies, not average or percentile service guarantees. The reports distinguish software tests, stubbed requests, live smoke tests and human acceptance.
### Golden test scenarios
| Cases | Coverage |
|---|---|
| G01–G03 | Affirmation, negation, request wording |
| G04–G06 | Questions and numeric identifiers |
| G07–G09 | Names, contrast/negation, explicit acknowledgement |
| G10–G12 | Double negation, gratitude, name and room number |
| G13–G15 | Form submission and actor direction |
| G16–G18 | Ambiguity, contradiction and UNKNOWN |
| G19–G20 | Mixed negation, names and numbers |

Source: [golden_cases.json](data/metadata/golden_cases.json). Automated validation is not a fluent review of all sentences.
## Limitations
- Recognition is limited to the five pilot classes, not continuous sign-language conversation.
- The model was evaluated on sessions from one signer; unseen-signer generalization is unmeasured.
- Camera positioning, occlusion, lighting, hand variants, and background movement can affect results.
- Background false activation remains a known issue; the prototype deliberately supports correction and abstention.
- The public repository does not distribute classifier weights, real recordings or approved sign clips.
- Local linguistic checks are conservative and incomplete; fluent human review remains necessary.
- Optional live expansion evidence is a small set of smoke tests, not production acceptance.
- The campus FAQ is fictional example data and must not be used as real institutional policy.
- Document AI local deletion does not establish provider deletion.
- The Voice Agents and Cowork workflows are deferred; Content Studio has only audio-smoke acceptance.
- A hosted demo can be unavailable or have recognition disabled when a private bundle is not provisioned.
## Roadmap
| Priority | Next milestone |
|---|---|
| P0 | Independent signer and Deaf-user evaluation, more background trials |
| P0 | Full fluent review of all golden cases and browser speech flow |
| P0 | Actual hosted camera, microphone, keyboard and screen-reader acceptance |
| P0 | Rights-cleared sign clips with verified sign variants |
| P1 | Carefully expand the vocabulary to ten–fifteen, then fifteen–twenty |
| P1 | Improve calibrated confidence, candidate alternatives, rejection and latency |
| P1 | Institution-approved FAQ, multilingual calibration and optional-feature access control |
| P1 | Complete accessible onboarding footage, captions and translations |
| P2 | Consider temporal ML models and additional languages contingent on evaluation |
## Submission and documentation
- [Public source repository](https://github.com/AyushDas-30/sarvam-sign-lang)
- [Live application](https://signsetu-shannon.onrender.com/)
- [Implementation guide](guide.md)
- [Release and testing checklist](release.md)
- [Build log](docs/what_we_build.md)
- [Architecture decisions](docs/arch_graph.md)
- [Future features backlog](docs/futher_features.md)
- [Pilot model QA](docs/qa_0.7.1_both_hands_results.md)
- [Detailed Sarvam expansion evidence](docs/sarvam_expansion_status.md)
- [Standalone dashboard workflows](docs/standalone_sarvam_workflows.md)
- [Hackathon reference](SARVAM_HACKATHON_2026.md)
- [Sarvam API documentation](https://docs.sarvam.ai/)
- [Hackathon official FAQ](https://www.sarvam.ai/year-end-hackathon/faq)

**Demo video:** the team previously recorded a local file named `SignSetu-Demo.mp4`. A public video URL has not been supplied here; add the verified public link when available. Do not publish raw training recordings or private model assets as demo evidence.
### Final submission checks
- Verify public repository and application access.
- Verify the selected revision, dependency installation, and documented run steps.
- Demonstrate a real Sarvam integration and identify mock demonstrations honestly.
- Show one student-to-staff and staff-to-student conversation, including correction.
- Include an accessible captioned walkthrough and clearly state recognition limitations.
- Check all links and review the repository for credentials and private data.
- Follow the current organizer submission instructions and retain the receipt privately.
## Team shannon
| Member | Contribution |
|---|---|
| Ayush Das | Backend, Sarvam integrations, reliability, documentation and submission |
| Misbah | Model training, dataset preparation and evaluation |
| Raymous | Camera, browser integration and live testing |

**Developed by Team shannon for Sarvam Year-End Hackathon 2026 — Open Initiative.**

SignSetu aims to make everyday communication more accessible while keeping the person using the tool in control of what is said, heard and understood.
