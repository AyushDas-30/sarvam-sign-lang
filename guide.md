# SignSetu | Implementation guide

**Sarvam Year-End Hackathon · 25–29 December 2026 · Open Initiative · 36 planned engineering hours**

Build one two-way exchange at a college help desk. A Deaf student signs a short request, checks the proposed message and plays it in Odia. The employee replies aloud. The student sees the full caption first, then any verified sign clips that help explain the reply. Repeat in Hindi.

**Start with manual sign selection and working audio in both directions.** Once that works, add the webcam as a second input to the same editable message. A failed classifier should never strand either person.

This is a proposed replacement plan for implementation. The original specification remains archived separately. On Windows, keep the original `Guide.md` outside this directory because case alone may not distinguish it from `guide.md`. See [architecture decisions](docs/arch_graph.md) for the design and [the release checklist](release.md) for test cases and submission steps. All targets and module names below are proposed. No model, benchmark, registration or API access is assumed verified.

## 1. Product scope

A **gloss** is a short label for a sign. Labels are useful for editing predictions. They omit spatial and facial information and cannot fully encode natural ISL. Describe the product as a limited-vocabulary communication assistant for deliberate, separated signs.

| Priority | Scope |
|---|---|
| P0 | Five-sign pilot, then 10–15 reliable signs. Local camera, unknown rejection, manual entry, corrections, confirmation, speech, complete captions, verified reference clips, English, Hindi and Odia. Public repo, README, recorded demo. |
| P1 | Reach 15–20 stable signs, then consider 25–40. More signers, top-three alternatives, extra languages, automatic draft completion, labeled offline examples, hosted manual demo. |
| Later | Continuous signing, richer facial and spatial features, avatars, local 4B translation, transformer comparisons, exhaustive function graphs. |

If fewer signs pass testing, publish the smaller measured set. Never count manual-only vocabulary as recognized signs. Keep emergency interpretation outside the demo. Seek feedback from a fluent ISL signer and Deaf users, with consent. State who actually reviewed the vocabulary.

### Vocabulary to investigate

Start with `I`, `NEED`, `HELP`, `YES`, `NO`. Candidate additions include `WATER`, `WHERE`, `OFFICE`, `FORM`, `PLEASE`, `THANK_YOU`, `NAME`, `YOU`, `FOOD` and `HELLO`. These English labels are placeholders. Verify each sign, regional variant and example phrase before training. Select distinct, reproducible signs that support the story. Keep a separate list of available clips.

## 2. Schedule and exit criteria

**Official cutoff is 00:00 IST on 30 December**, the midnight ending 29 December. Target submission by 18:00 IST on 29 December if the form is available. The 36 hours are a work budget across the event. Deduct time already spent. If starting late, cut stretch work and reduce vocabulary before cutting testing or submission time.

| Phase | Hours | Work in order | Evidence to move on |
|---|---:|---|---|
| 0 · Setup | 2 | Check team eligibility, choose one UI, initialize public repo, protect secrets, test devices, check Indus and run small live requests. | First public integration works. Log actual results, commit and send first update. |
| 1 · Conversation | 4 | Feed manual tokens into drafting, translation, confirmation and speech. Send a short recorded reply to Saaras. | Hear one real response, see a complete caption. Repeat with mocks offline. |
| 2 · Interface | 4 | Wire manual chips, corrections, language selection, microphone, captions and clip lookup. | Two people finish an exchange without a camera. Keyboard controls work. |
| 3 · Data | 6 | Verify signs and rights, record five classes plus background, extract features, prepare clips and split by signer. | Replay a sample per class, check masks, shapes and disjoint splits. |
| 4 · Recognition | 6 | Train baseline, measure held-out performance, inspect confusions, tune rejection on validation data. Try one temporal alternative only if needed. | Versioned model bundle and report. Freeze the best usable vocabulary. |
| 5 · Integration | 5 | Connect webcam events to manual buffer, add release detection, handle camera loss and measure live behavior. | Demonstrate hold, repeat, correction, rejection and an uncached conversation. |
| 6 · Reliability | 4 | Run failure tests, accessibility review, resource checks, language checks and a fresh install. | Record failures, remove broken options and repeat the demo on target hardware. |
| 7 · Release | 5 | Freeze features, publish permitted weights, finish README, record demo, check links, submit and verify receipt. | A reviewer can reproduce the demo. Keep receipt privately. |
| **Total** | **36** | | |

**Calendar checkpoints, IST**

- **25 Dec** — Publish the first genuine integration and update. Aim for manual speech. Commit meaningful work each day through 29 Dec.
- **26 Dec** — Finish the manual conversation, share a Building update and start the five-sign pilot. With multiple people, one can prepare signed clips while another builds the UI.
- **27 Dec** — Bring the baseline into the live UI. Add signs only after the five-sign test succeeds.
- **28 Dec** — Stop model experiments. Test unfamiliar signers if possible, prepare demo footage, feedback and README. Verify what the final form requests.
- **29 Dec** — Freeze scope, run regression tests and submit. Reserve six hours for contingencies. If the form is delayed, monitor Discord and contact organizers before the cutoff.

**Stop rules.** If the camera fails, continue through manual selection and disclose the limitation. If training stalls, use the best tested baseline. If clip rights are unclear, omit those clips. If the cloud fails, preserve typed messages and show labeled recorded examples. An offline replay cannot demonstrate a live integration.

## 3. Architecture and ownership of data

Default to **React + TypeScript and a local FastAPI service**. On a solo sprint with limited UI time, use local Streamlit with the same Python services. Pick one in Phase 0. Avoid maintaining two frontends.

```mermaid
flowchart TD
    subgraph Local["User device"]
        A[OpenCV camera] --> B[MediaPipe and classifier]
        B --> C[Editable tokens]
        D[Manual selection] --> C
        C --> E[Request draft]
        F[Review text and confirm]
        G[Play audio]
        H[Push to talk]
        I[Full caption]
        J[Verified local clips]
    end
    subgraph Cloud["Sarvam"]
        K[105B draft] --> L[Translate if needed]
        M[Bulbul]
        N[Saaras]
        O[105B concept mapping]
    end
    E --> K
    L --> F
    F --> M --> G
    H --> N --> I
    I --> O --> J
```

For English output, bypass translation. For empty or ambiguous input, stop for correction. Display captions even when clip mapping fails.

### Boundary between browser and Python

- Let local Python own the camera via OpenCV. Serve the local preview and predictions over loopback. Avoid a second browser camera capture. Release the camera when the user stops or disconnects.
- Bind the service to `127.0.0.1`, restrict allowed frontend origins and validate WebSocket origins. Keep the Sarvam key in the Python environment. A remotely hosted Python process cannot use the visitor's webcam locally through OpenCV.
- Use browser push-to-talk for audio. Check the actual MIME type, duration and size. Decode or convert to a tested mono WAV format if needed. Renaming a WebM file does not convert it. Explain that speech goes to Saaras and text goes to cloud services. Ask before recording.
- Keep frames, landmarks and classifier inference local. Disable persistent conversation history by default. Delete temporary audio after processing. Keep credential values, transcripts, recordings, landmark arrays and caches out of Git and routine logs.
- An optional hosted demo can support manual entry. For hosted camera recognition, move extraction and inference into the browser and retest privacy, latency and accuracy.

### Proposed service contracts

| Interface | Input | Result |
|---|---|---|
| `GET /capabilities` | Installed model and enabled providers | Recognizable labels, available clips, languages by operation, active mode |
| `WS /vision` | Start or stop with session ID | Timestamped candidate, accepted token or unknown event with event ID |
| `POST /draft` | Ordered labels, target language, request revision | Source sentence, translated text, warnings and draft ID |
| `POST /speak` | Confirmed draft ID, matching revision, voice and pace | Audio or a recoverable error with text retained |
| `POST /caption` | Short audio, source hint and selected mode | Transcript and detected language |
| `POST /concepts` | Caption and vocabulary version | Supported clip IDs and unsupported spans |
| `DELETE /session` | Current session | Release devices, clear drafts and delete temporary data |

Use one buffer for camera and manual events. Deduplicate event IDs. Invalidate the draft on every edit or language change. Ignore stale responses. Keep network requests off the camera loop and discard old frames if inference falls behind.

## 4. Models, dependencies and configuration

| Layer | Starting choice | Decision rule |
|---|---|---|
| Landmarks | MediaPipe hand and pose tracking, OpenCV, NumPy | Verify both hands and shoulder anchors on the demo machine. |
| Baseline | scikit-learn Random Forest | Use pooled and ordered temporal features. Retain if dependable. |
| Temporal alternative | Small PyTorch GRU **or** 1D temporal CNN | Try one if direction or sequence errors dominate. |
| Later optimization | BiLSTM, attention, ONNX Runtime | Compare with baseline only when a measured issue warrants it. Test output parity after export. |
| Draft and clip mapping | Sarvam 105B, candidate ID `sarvam-105b-conversations` | Verify access and response format with a small live test. |
| Translation | `mayura:v1` for initial languages | Use `sarvam-translate:v1` with formal mode for broader text coverage. |
| Speech | `bulbul:v4-flash` | Verify audio playback for each enabled voice and language. |
| Captions | `saaras:v4` | Default to `transcribe`. Offer English translation separately. |

Start with a clean Python virtual environment. Test compatibility of MediaPipe and the selected interpreter before installing optional ML packages. Add `sarvamai`, `python-dotenv`, `fastapi`, `uvicorn`, `python-multipart` and `pytest` for the local API path. Pin the versions that actually pass testing and commit the frontend lockfile. On a 4 GB machine, start at 640 × 480, measure sustained FPS and memory, close training processes before rehearsal and avoid simultaneous large models.

### Proposed environment template

```dotenv
SARVAM_API_KEY=
MOCK_SARVAM=true
OFFLINE_DEMO_MODE=false
PERSIST_AUDIO=false
MODEL_DIR=models/current
DEFAULT_TARGET_LANG=od-IN
```

Use a blank key in `.env.example`. Mock mode should work without credentials and fail a test if it attempts a network call. Enable live calls explicitly. Keep offline examples separate from mocked tests. Display the active mode visibly. Check actual balances in [Indus](https://indus.sarvam.ai/key-management) before and after a short smoke test. Log usage by service without logging message content.

### Cloud integration rules

1. Use `en-IN`, `hi-IN` and `od-IN` as the initial test matrix. Expose only verified combinations. Track text, input speech and output speech separately. Translation coverage exceeds Bulbul's 11 supported language codes.
2. For a forward draft, send the approved token list as data. Ask for one short English sentence, preserving names, numbers, negation, questions and speaker intent. Forbid invented details. Request ambiguity warnings and use a bounded output budget, initially 128 tokens for short drafts.
3. Validate the result against a schema. For example, the following draft still requires the person's explicit **Speak** action.

```json
{
  "sentence": "I need help.",
  "glosses": ["I", "NEED", "HELP"],
  "unsupported_concepts": [],
  "requires_confirmation": true
}
```

4. Verify that the echoed tokens match the input. Reject malformed output, unexpected labels and empty sentences. Highlight missing names, numbers or polarity changes. These checks cannot guarantee semantic accuracy. Show the original labels and both texts, allow editing and regenerate after changes. Never let a model authorize playback.
5. For reverse mapping, treat the transcript as data. Permit only IDs from a local clip manifest. Resolve IDs to local assets server-side. Highlight unsupported concepts. If missing negation or qualifiers would make a clip sequence misleading, show the full caption alone. Allow replay of individual clips.
6. Cap request duration. Retry transient failures at most once within that limit, respecting provider retry guidance. Avoid automatic replay of ambiguous paid requests. On invalid credentials or depleted credits, stop retries. Keep editable text and the original caption visible.
7. Use a session-scoped cache for non-sensitive turns only. Key drafts by ordered labels, context, target, prompt version and model settings. Key audio by exact confirmed text, language, TTS model, voice and pace. Use unique files or memory buffers. Clear them on session end. Allow persistent demo caching only for curated synthetic examples.

## 5. Gesture data and recognition

### Collect a pilot before expanding

For each sign, record the reference source, variant, reviewer, usage rights, clip ID, anonymous signer ID, session, orientation, lighting and frame rate. Keep private consent records separate. Obtain specific permission for training, public clips and redistribution of weights. Evaluate INCLUDE or ISL-CSLTR subsets only after checking permissions, annotation granularity and signer IDs. Never assign a whole sentence's label to individual frames.

Start with 15–20 isolated examples **per sign in total** across available signers as a pilot, plus idle, random movement, unrelated gestures, transitions and partial hands. Five signs require 75–100 positive clips. Forty would require 600–800. These are workload estimates, not evidence of data sufficiency. Inspect every pilot class before recording more.

Split by signer **before** generating windows or augmentations. Keep all derivatives of a recording together. Fit transformations only on training data. Use separate validation and test signers when available. With two signers, reserve one for final evaluation and tune on separate sessions of the training signer. With one signer, report a session holdout and mark unseen-signer performance unavailable. Report counts per signer and class.

### One proposed feature contract

Use the same extraction function for recording, training and live inference. For a first experiment, resample a timestamped one-second window to 30 steps. Adjust duration if observed signs are longer. Keep anatomical left and right slots stable even when mirroring the preview.

| Per-step feature | Dimensions |
|---|---:|
| Two sets of 21 wrist-relative XYZ hand points, normalized by palm scale | 126 |
| Left and right wrist XY relative to shoulder midpoint, scaled by shoulder width | 4 |
| Shoulder-relative elbow XY for each arm | 4 |
| Wrist XY velocities computed from timestamps | 4 |
| Inter-wrist distance in shoulder widths | 1 |
| Left hand, right hand and torso validity flags | 3 |
| **Total** | **142** |

The proposed tensor is `(30, 142)`. This is an engineering starting point. Use consistent image units for XY distances. Reject tiny scale denominators, mask missing slots, zero invalid features and reset velocity after a gap. Reject windows with insufficient valid evidence. Do not infer continuous absence from a single dropped frame. Test mirrored cameras, one-handed signs, missing pose, finite values and hand swaps.

For the forest, concatenate mean and standard deviation per feature with early, middle and late segment means. That gives `5 × 142 = 710` inputs per window. Compare against a small temporal model only if the errors justify it. Train with modest speed jitter and coordinate noise on training clips only. Avoid mirroring signs unless their meanings are verified unchanged.

Package weights with label order, feature version, window duration, preprocessing, validation thresholds, dependency versions and evaluation report. Refuse incompatible bundles. Include permitted weights in a versioned release or document a reproducible training path. Provide manual mode when the model is absent.

### Live decision logic

```mermaid
stateDiagram-v2
    [*] --> Idle
    Idle --> Candidate: Valid movement
    Candidate --> Idle: Unknown or unstable
    Candidate --> Accepted: Stable evidence
    Accepted --> Accepted: Same sign held
    Accepted --> Idle: Neutral release
    Accepted --> Review: Finish
    Idle --> Review: Finish with tokens
    Review --> Idle: Edit or resume
    Review --> Speaking: Confirm current draft
    Speaking --> Idle: Playback ends
```

Start by testing a 0.75 top score with roughly 250 ms of stable evidence. Tune thresholds and the gap between first and second scores on validation recordings. Model scores need calibration. Reject background and ambiguous windows. Emit one event per hold. Require a sustained neutral release before accepting a repeat. Provide a manual add button. An idle timeout may offer review, never automatic speech.

**Measure the entire turn.** A cold 30-frame window at 30 FPS, seven more matching frames, a 1.5 s pause and 1.5 s of cloud work can total about 4.23 s if sequential. Profile actual overlap. Track sign completion to accepted token, draft request to text, confirmation to first audible sound and microphone release to caption. Report warm and cold timings separately. Exclude human reading time from service latency.

## 6. Interaction design

- Show the live camera and framing hint alongside the editable message. Provide manual selection even when camera access is denied.
- Make Undo, Replace, Clear, Review, Speak and Replay accessible by keyboard. Use visible focus, readable type, high contrast and large controls. Confirm a full clear when a draft would be lost.
- Indicate recording, processing, playback and errors with text and icons. Never depend on sound or color alone. Keep captions on screen until the next turn or explicit clear.
- Use fonts that render Odia and Devanagari correctly. Test wrapping, long names, numbers, mixed scripts and narrow screens. Keep credit usage and timing in a collapsed developer panel.

## 7. Proposed repository layout

| Path | What belongs there |
|---|---|
| `README.md`, `.env.example`, `.gitignore` | Reproduction instructions, empty credentials and local exclusions |
| `docs/` | This guide, review, release checklist and concise project records |
| `frontend/src/` | React conversation view, accessible controls, microphone and API client |
| `src/app/` | Local service routes, session management and vision events |
| `src/vision/` | Camera ownership, recorder, MediaPipe extraction and shared features |
| `src/ml/` | Signer splits, training, evaluation, bundle loading and live decisions |
| `src/sarvam/` | Authenticated client, four adapters and network-free mocks |
| `src/pipeline/` | Draft, confirmation, caption, clip lookup and cache orchestration |
| `assets/sign_cards/` | Cleared clips, attributions and manifest keyed by verified IDs |
| `data/metadata/` | Public-safe label map, synthetic golden cases and feature specification |
| `models/reports/` | Aggregate confusion matrix, latency, sample counts and limitations |
| `tests/` | Feature, buffer, contract, failure and opt-in live tests |

Ignore `.env`, real recordings, private metadata, landmarks, local weights, caches and temporary audio. Publish only artifacts cleared for distribution.

For continuity with the original project, keep `what_we_build.md` for measured results and blockers, `futher_features.md` for changes beyond scope and `arch_graph.md` for major architectural decisions. Preserve the original spelling. Update these at phase boundaries. The lighter records and eight-phase schedule are proposed changes from the original bootstrap rules. Keep a single active specification in the implementation checkout.

## 8. What counts as finished

Run [the release checklist](release.md) from a clean checkout. Record actual metrics, then publish the supported vocabulary, tested languages, demonstrated modes and remaining limitations. A successful demo includes one real uncached exchange, one correction and one unsupported reply handled without losing its caption.

### References

- [Organizer FAQ](https://www.sarvam.ai/year-end-hackathon/faq) and [event, leaderboard and updates](https://www.sarvam.ai/year-end-hackathon)
- [Sarvam API documentation](https://docs.sarvam.ai/) and [Indus](https://indus.sarvam.ai/key-management)
- [Translation model parameters](https://docs.sarvam.ai/api/api-guides-tutorials/text-processing/translation), [Bulbul languages](https://docs.sarvam.ai/api/api-guides-tutorials/text-to-speech/how-to/set-the-language) and [Saaras modes](https://docs.sarvam.ai/api/api-guides-tutorials/speech-to-text/how-to/select-output-mode)
