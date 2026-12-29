# SignSetu | Test and submission checklist

Use with [guide.md](guide.md). Leave boxes open until evidence exists. Record dates in IST. Keep registration email, receipts and participant consent records private.

## 1. Event checks

Rules snapshot from the 25 December 2026 review. Recheck the [official FAQ](https://www.sarvam.ai/year-end-hackathon/faq), [event page](https://www.sarvam.ai/year-end-hackathon) and [Discord](https://discord.com/invite/5rAsykttcs) for changes, particularly final form details, demo limits and third-party tool restrictions.

- [ ] Confirm every competitor registered on Luma. Solo or up to four people. Use the same team name throughout and complete the team form when released.
- [ ] Select **Open Initiative** as the single proposed track. Record the final roster, problem statement and project overview.
- [ ] Verify [Indus](https://indus.sarvam.ai/key-management) access and actual allocation. The FAQ mentions 1,000 event credits. Do not convert them to rupees by assumption.
- [ ] Make GitHub public and demonstrate at least one genuine Sarvam integration in code. Verify access in a signed-out browser.
- [ ] Send a [progress update](https://www.sarvam.ai/year-end-hackathon#update) with registered email, team name, public repo and products used. Repeat with working demo evidence. These updates earn leaderboard points only.
- [ ] Commit meaningful work each active day, 25–29 Dec. Submit updates early. Review typically takes about three hours with a midnight–08:00 IST pause.

### Optional points

Judges account for 90% and the leaderboard for 10%. The live FAQ reviewed on 25 Dec lists no overall point cap and breaks leaderboard ties by earliest first update or post. The supplied hackathon summary's fixed 100-point model conflicts with this. Avoid calculating a final score from raw points.

- [ ] Share genuine milestones such as the first Odia voice output, false activation fix, sign verification, full conversation or final demo. The reviewed FAQ allows up to five posts per day at four points each, resetting at midnight IST.
- [ ] Follow the current form instructions. The supplied reference requests `@SarvamAI`, `@SarvamForDevs` and `#SarvamYearEndHackathon`. Submit each URL separately and confirm attribution.
- [ ] Submit [one detailed product feedback report](https://tally.so/r/EqK2bo) with model, setup, minimal sanitized example, reproduction steps, expected behavior, observed behavior and suggested improvement. Use an actual observation.
- [ ] Verify approved points. Prioritize the working conversation over extra posts.

## 2. Acceptance tests

Run network-free tests first, then explicit live checks. Use synthetic inputs or consented samples. Capture the commit, model version, device and outcome for each failure.

### Phase 0 & Phase 1 test status (updated 25 Dec 2026 IST)

Environment: Windows 11, Python 3.13.5 (`.venv`), `sarvamai==0.1.52`, `fastapi==0.168.5`, `pytest==9.2.0`, `MOCK_SARVAM=true` (no `SARVAM_API_KEY` present). Command: `.\.venv\Scripts\python.exe -m pytest -v` → **25 passed, 1 warning in 1.87s**.

- [x] **Phase 0 · Single UI & repo structure** — Chosen React + TypeScript + local FastAPI (`127.0.0.1`); existing GitHub repo `https://github.com/AyushDas-30/sarvam-sign-lang.git` configured; `.gitignore`, `.env.example`, `requirements.txt`, `data/metadata/`, `assets/sign_cards/manifest.json`, `docs/{what_we_build,futher_features,arch_graph}.md` created and verified by `tests/test_phase0_config.py`.
- [x] **Phase 0 · Device & SDK check** — Camera (`HP True Vision FHD Camera`), mics, and speakers detected; `sarvamai==0.1.52` signatures verified; `mediapipe 1.5.0` confirmed available on Python 3.13.
- [x] **Phase 0 - Live Sarvam smoke request & starting Indus balance check** - 28 Dec: starting 1,100 credits; real uncached `sarvam-105b-conversations` call returned `I need help.` in 2430.26 ms, no warnings. End balance and full speech/translation tests pending.
- [x] **Phase 1 · Mock conversation end-to-end (offline, zero network)** — Verified via `scripts/smoke_conversation.py --mock --lang od-IN`, `--lang hi-IN`, and `--offline`.
- [x] **Phase 1 · Live SDK adapter signature & retry-policy unit tests** — Verified via `test_live_sdk_adapter_signatures_and_bounded_retries` (stubbed SDK client).
- [ ] **Phase 1 · Hear one real Sarvam audio response & see one real Saaras caption** — Pending `SARVAM_API_KEY` + live run (`scripts/smoke_conversation.py --live --audio reply.wav`).
- [x] **Phase 2 · React + TypeScript Interface (`frontend/`)** — Verified via `npm --prefix frontend run typecheck`, `npm --prefix frontend run test` (**13 passed**), and `npm --prefix frontend run build`. Includes manual chips, corrections, language/voice/pace/formal controls, consent-gated PCM WAV push-to-talk + upload conversion + typed reply fallback, persistent Odia/Devanagari/English captions, clip lookup with `show_caption_only`, offline examples, collapsed diagnostics, and `DELETE /session` teardown.
- [x] **Phase 2 · Server-side clip endpoint (`GET /sign-clips/{clip_id}`)** — Verified via `tests/test_phase2_sign_clips.py` (passed in the 26 Dec 2026 `42 passed` pytest run).
- [x] **Phase 3 · Shared `(30, 142)` feature contract, masks & MediaPipe Tasks wrapper** — Verified via `test_phase3_features.py` (10 tests), `scripts/replay_sample.py --synthetic-dry-run` (all 6 classes finite & mask-zeroed), and live `MediaPipeLandmarkExtractor` smoke test with `hand_landmarker.task` (7.46 MB) + `pose_landmarker_lite.task` (5.51 MB) (`backend: tasks`, `(142,)`, `finite: True`).
- [x] **Phase 3 · Signer-disjoint split pipeline & metadata safety** — Verified via `test_phase3_splits.py` (6 tests: PII/traversal rejection, consent gate, 1/2/3-signer splits, `.npz` roundtrip) and `scripts/prepare_dataset.py --synthetic-dry-run` (36 synthetic clips, 3 synthetic signers, zero leakage).
- [ ] **Phase 3 · Real consented pilot recordings (`I`, `NEED`, `HELP`, `YES`, `NO` + `BACKGROUND`) & ISL signer review** — Pending physical webcam capture (`scripts/record_pilot.py --consent-recorded`), camera backend/privacy shutter check (MSMF returned `-1072873822` on probe), and human sign/rights verification.
- [x] **Phase 4 · Baseline trainer, bundle safety & decision state machine** — Verified via `test_phase4_ml.py` (6 tests in 48-test suite) and `scripts/train_baseline.py --synthetic-dry-run` (saved `models/reports/phase4_synthetic_dryrun_report.json`; `models/current/` intentionally kept empty).
- [ ] **Phase 4 · Real human baseline model bundle & held-out accuracy report** — Pending real consented Phase 3 recordings (`scripts/train_baseline.py --metadata data/raw/recordings_index.json`; note `phase3-4-data-baseline` branch `7073352` holds the unmerged S01 pilot report).
- [x] **Phase 5 · Live vision runner, `WS /vision`, unified buffer & React camera controls** — Verified via `tests/test_phase5_integration.py` (4/4; **52/52 backend tests passed**), `frontend/src/test/vision_phase5.test.tsx` + full frontend `typecheck`/`vitest` (**14/14 passed**)/`vite build`, and local latency benchmark (`models/reports/phase5_latency_report.json`: warm median **59.546 ms**, p95 **121.652 ms**).
- [ ] **Phase 5 · Live human webcam demo + uncached Sarvam API turn** — Pending merge of real bundle into `models/current/`, physical webcam test, and `SARVAM_API_KEY` in `.env`.
- [x] **Phase 6 · Failure, security, language, accessibility & clean-checkout checks** — Verified via `scripts/audit_repo.py` (`security_checks_passed: true`), `pip check` (0 conflicts), `pytest` (**57 passed** across Phases 0–6 including 20/20 automated mock golden cases), frontend `typecheck`/`vitest` (**15/15 passed**)/`vite build`, and clean `git archive` smoke run (`od-IN` & `hi-IN`). Fixed `G10` negation mock, `WS /vision` stop-flush race, `"Review & Draft"` UX copy mismatch, stale `README.md`, and Vitest timeout.
- [ ] **Phase 6 · Fluent human review of 20 golden cases & live target-hardware rehearsal** — Pending `SARVAM_API_KEY` + fluent English/Hindi/Odia reviewers (`human_reviewed: 0/20`).

| ID | Action | Expected behavior | Status | Evidence (26 Dec 2026 IST) |
|---|---|---|---|---|
| T01 | Start with no API key in mock mode | UI and fixtures run without outbound requests. | [x] PASS (mock) | `test_t01_mock_mode_zero_outbound_network` blocked non-loopback `socket.connect` & DNS; full draft/speak/caption/concepts passed with zero outbound calls. |
| T02 | Deny camera permission or remove model | Manual selection works and the reason is visible. | [x] PASS (API + UI + camera loss) | `test_t02_missing_model_allows_manual_and_ws_reports_reason`, `test_capabilities_rejects_synthetic_and_corrupt_bundles`, `test_camera_loss_emits_manual_fallback_and_releases_device`, `App.test.tsx` `T02`, and `vision_phase5.test.tsx` verify honest fallback reason, synthetic/corrupt bundle rejection, and preserved tokens on camera loss. |
| T03 | Hold one supported sign for three seconds | One token appears. Release, then repeat to obtain two. | [~] PARTIAL (engine + live runner pass; real human webcam pending) | `test_t03_decision_hold_release_repeat` + `test_live_runner_hold_release_repeat_and_missing_hand_abstention` verify 1 token per hold, neutral release, 2nd distinct `event_id`, and `event_id` dedup over `WS /vision`. Physical webcam check awaits real bundle merge. |
| T04 | Scratch face, wave unrelated objects, move between signs | Ambiguous motion can be rejected. Count false tokens. No automatic speech. | [~] PARTIAL (engine + UI review gate pass; real human webcam pending) | `test_t04_decision_rejects_noise_and_never_auto_speaks` + `vision_phase5.test.tsx` verify noise/low-margin rejection and `suggest_review` never calls `/speak`. Live false-activation count awaits real webcam test. |
| T05 | Hide one hand, lose shoulder tracking, mirror preview | Missing data remains finite and marked. Predictions stay stable or abstain. | [~] PARTIAL (extractor + runner abstention pass; live webcam pending) | `test_phase3_features.py` + `test_live_runner_hold_release_repeat_and_missing_hand_abstention` verify finite masked tensors and abstention on empty/missing-hand windows. Physical webcam check awaits real bundle merge. |
| T06 | Edit a token during a slow draft request | Late text cannot replace the new draft or authorize speech. | [x] PASS (API + UI) | `test_t06_late_draft_rejected_after_edit` + `App.test.tsx` `T06` tests verify mid-flight edit aborts/ignores stale draft response and language switch locks **Confirm & Speak**. |
| T07 | Compare affirmative and negative requests, names and room numbers | Preserve meaning. Flag contradictions, allow correction and require confirmation. | [~] PARTIAL (mock/validator pass; one live 105B draft passed; full human review pending) | `test_t07_preserves_meaning_flags_issues_requires_confirmation`: negation, names (`Aarav`), room `204`, `YES`+`NO` contradiction, missing-token/polarity warnings, gloss mismatch rejection, and `confirmed=false` block verified. Live English draft smoke passed on 28 Dec (2430.26 ms); full live golden-case human review remains pending. |
| T08 | Switch Hindi, Odia and English, then try an unsupported voice | Only tested choices play. Text remains readable when speech is unavailable. | [~] PARTIAL (mock/UI pass; live Odia/Hindi Bulbul audio passed; English/other voices pending) | `test_t08_languages_and_unsupported_voice` + `App.test.tsx` `T06/T08` verify dynamic voice allowlist per language, readable text override, and **Show Text** modal. User confirmed Odia/Hindi audio; English and alternate voices still require live review. |
| T09 | Say “Your appointment has been rescheduled to Thursday afternoon.” | Full caption is preserved. Missing concepts remain visible. No invented signs. | [x] PASS (mock/filter/UI) | `test_t09_rescheduled_appointment_no_invented_signs` + `App.test.tsx` `T02` verify full caption preserved, unsupported spans highlighted, `show_caption_only=true`, 0 invented clips. |
| T10 | Use silence, deny mic permission or upload malformed audio | A clear recovery action appears. No invented caption. | [x] PASS (API + UI simulated) | `test_t10_silence_and_malformed_audio_rejected` + `App.test.tsx` `T10` tests verify silent audio error recovery and browser `NotAllowedError` mic denial recovery without invented captions. |
| T11 | Simulate authentication failure, rate limit, malformed JSON, timeout and TTS failure | No retry loop, no lost draft, no stale audio. | [x] PASS (fault injection) | `test_t11_fault_handling_no_retry_loop` (auth/credits/429/malformed JSON/timeout; 1 call each) + `test_t11_tts_and_concept_failure_preserve_text_and_caption` + bounded retry test (`429` max 2 attempts, `401` max 1 attempt). |
| T12 | Open two sessions, change voice and edit text | No cross-session playback or reused audio for changed text. | [x] PASS (API/cache) | `test_t12_session_isolation_and_audio_cache_keys`: cross-session `/speak` returns 404; identical session repeat hits cache; voice change, text override, and session `s2` all miss cache. |
| T13 | Disconnect network, then select a curated example | Explicit offline label. No claims of live recognition or synthesis for recorded stages. | [x] PASS (offline mode + UI) | `test_t13_offline_demo_mode_labels_and_blocks_live` + `App.test.tsx` `T13` verify `OFFLINE DEMO · Not live` banner, `live_recognition: false · live_synthesis: false`, and disabled live Draft button. |
| T14 | Navigate by keyboard with audio muted | Visible focus, captions, recording status, errors and correction controls remain usable. | [~] PARTIAL (automated a11y pass; manual screen-reader pending) | `App.test.tsx` + `accessibility_phase6.test.tsx` verify skip link, `main` landmark, `Alt+Z` Undo, accessible names on all buttons, `alt` text, Indic wrapping, Clear confirm, and `Esc` modal close. Manual screen-reader/browser pass remains open. |
| T15 | Close session and inspect local files and requests | Devices released, temporary files cleared and no camera frames sent off device. | [~] PARTIAL (API + UI + simulated capture release pass; real webcam pending) | `test_t15_session_teardown_and_safe_telemetry` + `test_ws_vision_end_to_end_dedup_correction_and_session_release` + `App.test.tsx` verify `DELETE /session` stops active camera, releases capture/extractor, clears temp dir/drafts/caches, and logs zero content. Physical webcam release check awaits real bundle merge. |
| T16 | Install from README in a clean directory | Model loads with the correct label order, example works and all links open. | [~] PARTIAL (clean archive smoke pass; real model bundle pending) | Extracted `git archive HEAD` to temp dir and ran `smoke_conversation.py --mock --lang od-IN` & `--lang hi-IN` (`exit: 0`). `audit_repo.py` confirmed all README/docs links resolve (1 pre-existing missing `review.md` link inside `guide.md`). Real model bundle check awaits Phase 3–4 merge. |

### Measurements to enter in the build log

Record actual sample counts. Use “unmeasured” for missing results. Keep validation and final test results separate.

| Measurement | How to report | Result |
|---|---|---|
| Coverage | Trained / live-tested / manual-only / verified clip counts | Unmeasured |
| Data | Clips by class, signers by split and unseen-signer status | Unmeasured |
| Classification | Macro-F1, per-class precision and recall, top-1 and top-3, confusion matrix | Unmeasured |
| Unknown rejection | Rejected unrelated trials / total unrelated trials | Unmeasured |
| False activations | Unintended accepted tokens / observed idle and transition minutes | Unmeasured |
| Phrase accuracy | Exact intended sequences before correction / attempted sequences | Unmeasured |
| Correction rate | Turns needing edits / attempted turns | Unmeasured |
| Meaning | Human review of 20 golden cases, including negation, numbers, ambiguity and unknowns | Unmeasured |
| Speed | FPS and median / p95 stage and end-to-end latency, sample size, hardware and cache state | Unmeasured |
| Credits | Live calls, measured balance change and cache hits by operation | Unmeasured |

Review each golden case for preserved intent, missing information and invented details. Use a fluent reviewer for each language where possible. Document unreviewed outputs. Word overlap alone cannot establish accuracy. A single successful rehearsal does not establish generalization.

## 3. Demo run sheet

1. **Introduce the setting.** A Deaf student needs help at a college office. Show the supported vocabulary and selected output language.
2. **Demonstrate the camera.** Perform a verified short request. Show detected chips and replace a deliberately incorrect selection. Keep the source of each input clear.
3. **Give control to the student.** Review the proposed sentence and Odia translation, then press Speak. Show one real uncached call with no credentials visible.
4. **Show the reply.** Record a consented Odia response. Display the complete caption immediately after transcription. Play a verified clip individually. Show what happens for an unsupported concept.
5. **Change languages.** Repeat a short turn in Hindi. Label cached examples and manual input. Include subtitles in the recording.
6. **Close with evidence.** Give tested vocabulary size, signer count, typical latency and one honest limitation. Mention the next improvement.

If a live service fails, keep the draft and show an explicitly labeled previous recording. Keep a local copy of the demo. Check any organizer duration or format restrictions before export.

## 4. Final handoff

- [ ] README includes problem, track, team, four product roles actually implemented, architecture, dependencies, install commands, key setup, model download, run commands, test example, expected outcome, privacy, licenses, limitations and links.
- [ ] Review Git history for secrets and private media. Verify redistribution rights for clips and weights. Check the released model on a clean checkout.
- [ ] Open the public repo and demo link signed out. Verify captions, playback and any optional hosted link. Clearly describe whether the hosted version has camera support.
- [ ] Check Discord for the **separate final submission**. Send the correct entry and verify receipt. Target **29 Dec at 18:00 IST**. Official deadline **30 Dec 2026 at 00:00 IST**.
- [ ] Keep the submitted commit, timestamp and receipt privately. If confirmation is missing, contact the organizers before the deadline.


## Post-pilot local evidence (27 Dec 2026)

- [x] Extracted and integrity-checked 161 real indexed MP4s; 107 passed the existing hand-evidence gate, 54 were rejected.
- [x] Trained and reloaded a private 200-tree Random Forest bundle (0.2.0-s01-local).
- [x] Split usable recordings into 52 train, 13 validation and 42 test. Session 2 was held out. Thresholds tuned on validation only (0.45 confidence, 0.15 margin).
- [x] Replayed 42 usable held-out feature tensors through the actual local model. 15 correctly accepted, 19 rejected, 8 wrongly accepted. With eight failed evidence gates included, correct acceptance is 15/50.
- [x] Verified model capabilities and mock English, Hindi and Odia exchanges through the local API; no actual speech or network inference claimed.
- [x] Final regression: 77 backend tests, 16 frontend tests, TypeScript/Vite production build, tracked-repository security and Markdown link audit passed.
- [x] Added stale speech/caption guards, bounded session storage/cache/telemetry, serialized edit sync, retry jitter and SDK retry disabling, bounded upload read, threaded caption processing, camera queue changes, truthful release reporting and UTF-8 CLI output.
- [ ] Physical webcam index 0 was unavailable on this machine; retest with demo hardware. Manual fallback, stop and WebSocket ping were verified.
- [ ] Live Sarvam API and microphone/audio review need an authorized key and physical rehearsal.
- [ ] Collect an independent signer and held-out background examples. Only one signer and no final background samples are currently available. Do not present this pilot as reliable ISL recognition.
- [ ] Sign clips and model publication remain blocked by missing redistribution clearances. Caption-only mode is intentional.

Reports: [extraction](models/reports/phase3_video_extraction_report.json), [baseline](models/reports/phase4_baseline_report.json), [integration](models/reports/post_pilot_integration_report.json).


**28 Dec live update:** Hindi/Odia live Mayura translations passed (732.84/765.63 ms); Bulbul requests failed with model-incompatible voice aliases. Adapter updated to use v4 persona IDs and retain v3 aliases for v3; 32 targeted tests passed. Live TTS retry, playback, STT, complete T07/T08 human evaluation and final Indus balance remain pending.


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

## 29 Dec | Final reliability hardening (commit `cf566fe`, uncommitted working tree)

- [x] Verified software fixes without modifying existing model artifacts or running paid API calls: valid-only interpolation and chain-rule velocity scaling in `augment_training_window` (`src/ml/train.py`); validation threshold warnings for small `BACKGROUND` splits and grid-floor selection; `draft-v1.2` prompt clarifications and expanded local semantic checks/advisories (`G07`, `G08`, `G10`, `G12`, `G15`, `G20`) with Odia anusvara fix (`src/sarvam/meaning.py`, `src/sarvam/client.py`, `src/pipeline/conversation.py`); strict timestamp window trimming, raw-frame validity flags, 3-frame missing-hand abstention, `LiveVisionRunner.reset()` wired to `WS /vision` `reset`, and `uncertain` borderline-accept warning (`src/vision/live.py`, `src/app/main.py`, `frontend/src/App.tsx`).
- [x] Automated verification (mock mode): **108/108 pytest** (`23.74s`), **19/19 Vitest**, TypeScript `typecheck`, Vite production build (`293.06 kB`), `scripts/audit_repo.py` (`security_checks_passed: true`, `all_links_resolved: true`), and `git diff --check` passed.
- [ ] `T03`, `T04`, `T05`, `T07`, `T08`, `T14`, `T15`, and `T16` remain open until Misbah's authorized model bundle handoff/optional retrain, fluent 20-case human review, and Raymous's physical camera/browser/accessibility/teardown retests complete. No unseen-signer generalization or live `draft-v1.2` accuracy improvement claimed. No commit or push performed.

### 29 Dec | Independent review follow-up

- Current-frame geometric validity now uses the feature extractor. Even a single frame with no valid hands cannot finish a pending acceptance; sustained absence clears buffered landmarks while preserving the accepted-hold release gate. Reset synchronizes inference, clears pending frames and rejects results from older reset generations.
- Borderline camera tokens and every camera YES/NO require explicit confirmation, replacement or removal in the browser before drafting/speaking. Confirmation remains distinct from meaning review; uncertain flags persist through reordering and language changes. This is a UI safeguard, not a new classifier or a restriction on manually supplied glosses.
- Local negation checks now catch multi-item conjunctions and polarity swaps for recognizable pilot-vocabulary items across separated clauses. These limited lexical checks cannot verify unknown translations or replace fluent human review. Augmented velocity is zero on clipped time-warp boundaries; existing trained bundles are unchanged.
- Regression evidence: reproduced and covered missing-hand acceptance, degenerate geometry, reset during extraction, clipped velocities, wrong-item negation, and persistent uncertainty with keyboard/button guards. Hardware and live API results remain pending; no model accuracy improvements claimed.

### 29 Dec | Second reliability review follow-up

- Negation scope checks now retain comma-separated conjunctions, recognize `neither`/`nor`, normalize Unicode words across punctuation and recognize additional Hindi item inflections. The rules remain conservative pilot-vocabulary checks, not comprehensive grammatical analysis.
- One or two missing-hand frames pause candidate stabilization without accepting invisible evidence; three consecutive missing frames clear the candidate/window. A gap longer than 350 ms restarts stabilization. Continuous neutral evidence can release an accepted hold across brief gaps, but a valid gesture resets the neutral timer. Missing frames have their own diagnostic count and gap notices are throttled.
- Supersedes the previous UI-only safeguard: unresolved camera event IDs (borderline and all YES/NO) now block server drafting and speaking until explicitly acknowledged via session edit. Manual glosses remain supported; the check is a session-level safety gate, not authentication or proof of signer intent. Existing drafts are invalidated by camera changes.
- Missing-hand windows no longer run feature extraction; raw validity uses a lightweight geometry check with parity regression coverage. Reset/stop queue draining and acknowledgements are serialized; accepted events queued before acknowledgement are retained.
- Verification: 117/117 pytest (45.60s), 20/20 Vitest, TypeScript and Vite build, tracked-file security/link audit and diff check passed. Six new Python regressions and an expanded frontend acknowledgement assertion.
- No live API calls, webcam tests, or model retraining in this review. Physical webcam verification and independent fluent review remain required.

## 29 Dec | Optional Sarvam product expansion (branch `sarvam-products-expansion`, uncommitted)

- [x] Implemented four default-OFF feature-flagged direct integrations on top of `origin/main` (`248d6c6`) without touching `models/current/`, `.env`, or hosting config: **Prism** advisory verifier (`ENABLE_PRISM`, `sarvam-prism`), **Dictate** raw-vs-polished reply review (`ENABLE_DICTATE`, `dictate-v1-2026-11-05`), **Document AI** consented PDF notice reader (`ENABLE_DOC_AI`, `/doc-ai/v1/job/parse` + session isolation + numeric/date preservation), and **Token Factory Embeddings** grounded campus FAQ (`ENABLE_FAQ_EMBEDDINGS`, `embeddinggemma-2`, `/v2/embeddings`, cosine abstention + optional cited 105B explanation).
- [x] Documented standalone companion workflow guides (Phases 5–7: **Voice Agents**, **Content Studio**, **Cowork**) in [docs/standalone_sarvam_workflows.md](docs/standalone_sarvam_workflows.md) using synthetic [data/metadata/campus_faq.json](data/metadata/campus_faq.json); status tracked in [docs/sarvam_expansion_status.md](docs/sarvam_expansion_status.md). None are embedded in app code or claimed as live-tested dashboard outputs.
- [x] Automated verification (mock & SDK/HTTP-stubbed, `MOCK_SARVAM=true`): **122/122 pytest** (`33.25s`), **22/22 Vitest** (`5` files), TypeScript `tsc --noEmit`, Vite production build (`829ms`, `306.65 kB`), `scripts/audit_repo.py` (`security_checks_passed: true`, `all_links_resolved: true`), and `git diff --check` passed.
- [x] Authorized isolated live API smoke checks for Prism, Dictate, Document AI, and Embeddings completed in the user's terminal (29 Dec, screenshots): see [docs/sarvam_expansion_status.md](docs/sarvam_expansion_status.md) for evidence and limitations. Live expansion remains local-only and default-OFF. No production-readiness or generalized accuracy claim.
- [x] Post-live-fix regression rerun: 144 pytest and 24 Vitest passed, four mock smoke checks, TypeScript and Vite production build passed.
- [ ] Dashboard execution of Voice Agents/Content Studio/Cowork, fluent review, physical camera acceptance, and public paid endpoint access/resource controls remain pending. Nothing committed or pushed.
