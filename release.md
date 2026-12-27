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
- [ ] **Phase 0 · Live Sarvam smoke request & Indus balance check** — Pending `SARVAM_API_KEY` in local `.env`.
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
| T07 | Compare affirmative and negative requests, names and room numbers | Preserve meaning. Flag contradictions, allow correction and require confirmation. | [~] PARTIAL (mock/validator pass; live 105B pending) | `test_t07_preserves_meaning_flags_issues_requires_confirmation`: negation, names (`Aarav`), room `204`, `YES`+`NO` contradiction, missing-token/polarity warnings, gloss mismatch rejection, and `confirmed=false` block verified. Live Sarvam 105B review needs API key. |
| T08 | Switch Hindi, Odia and English, then try an unsupported voice | Only tested choices play. Text remains readable when speech is unavailable. | [~] PARTIAL (mock/UI pass; live Bulbul audio pending) | `test_t08_languages_and_unsupported_voice` + `App.test.tsx` `T06/T08` verify dynamic voice allowlist per language, readable text override, and **Show Text** modal. Live audio listening needs API key. |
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
