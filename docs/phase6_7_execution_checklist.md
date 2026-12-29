# Phase 6/7 execution checklist - local handoff update

Date: 29 December 2026 | Branch: `sarvam-products-expansion` | Base local commit: `755544f`

## Done locally

- [x] Revised English onboarding script and SRT around manual input and a typed staff reply; no claims of verified camera recognition, privacy, deletion, or optional integrations.
- [x] Marked previous Hindi/Odia SRTs superseded, retained locally without deleting them. Fresh translation is optional and requires review.
- [x] Corrected CW-01 through CW-03 to require human review, consistent with every other case. Updated proposed FAQ to `0.2.0-synthetic`; upload and connector settings remain pending.
- [x] Improved optional local dry-run to check the fictional name, phone, email and roll ID, plus FAQ facts. This cannot protect real student data or test Cowork.
- [x] English caption structure and Cowork dataset validation passed (12 cues, 8 FAQ entries, 8 cases); local Cowork fixture dry-run passed 8/8 with zero network calls. No footage, translation, or dashboard execution is verified.
- [x] Reviewed the existing requirements and audit-script diffs separately: requirements remains UTF-16 with BOM and the only textual dependency change is `pypdf==6.5.0`, imported by Document AI; the audit script adds optional untracked-file coverage, BOM-aware decoding and link failures to its exit status. Keep both changes separate from Phase 6/7.

## Verification completed in this checkout

- Backend pytest: **144 passed**.
- Frontend Vitest: **24 passed**; TypeScript check and production build passed.
- Audit: tracked-only (124 files) and tracked + non-ignored untracked (143 files) both passed the existing secret/forbidden-path/metadata-email/link checks. This is a pattern-based check, not a comprehensive security or personal-data guarantee.
- `git diff --check`: passed. Untracked files still require manual review before staging.

## Next: record one working English demo

Use two PowerShell terminals from the repository root. In the backend terminal set process-only overrides (do not edit `.env`):

```powershell
$env:MOCK_SARVAM='true'
$env:OFFLINE_DEMO_MODE='false'
$env:PERSIST_AUDIO='false'
$env:ENABLE_PRISM='false'
$env:ENABLE_DICTATE='false'
$env:ENABLE_DOC_AI='false'
$env:ENABLE_FAQ_EMBEDDINGS='false'
.\.venv\Scripts\uvicorn.exe src.app.main:app --host 127.0.0.1 --port 8000
```

In the other terminal:

```powershell
npm --prefix frontend run dev
```

1. Open http://127.0.0.1:5173; verify mock mode, visible capabilities, camera off and optional tools inactive. If a different configuration is shown, stop and reconcile it before recording.
2. Use the [English shot list](content_studio/tutorial_script_en.md). Select English, manually enter I / NEED / HELP, review draft, resolve any warnings, confirm only when ready, and type the synthetic staff reply `Submit Form 2 at Room 204.` Show Caption. Keep real data and credentials off-screen.
3. Record the actual successful flow and retime [English captions](content_studio/signsetu_onboarding_en.srt) against the recording; change any cue that does not match. Watch muted from start to finish. Close the terminals when done.
4. In an authorized Content Studio dashboard, check supported features and private upload/sharing first. Upload only approved footage. Record errors or feature limitations honestly. If multilingual versions are useful, retranslate the finalized track and get fluent review before upload. Record evidence in the [tutorial README](content_studio/README.md).

## Content Studio dashboard smoke test: PASS (audio only; closed)

- [x] English stock-voice TTS generated and exported. Hindi and Odia dubbing completed and WAV files exported from the dashboard. See [dashboard verification log](content_studio/dashboard_verification_log.md).
- [ ] Listen and verify exact facts with fluent reviewers; record and retime the actual English walkthrough, then dub full footage and verify captions. No sharing or final acceptance yet.

## Cowork dashboard experiment: DEFERRED (failed critical acceptance)

1. DONE: Agent created in authorized Cowork Builder; synthetic FAQ attached, agent Web Search removed, Slack disconnected, memory Off. Not deployed.
2. DONE (batched smoke, not independent acceptance): Used [agent specification](cowork/cowork_agent_spec.md), upload only [synthetic FAQ](../data/metadata/campus_faq.json), and run [CW-01 through CW-08](../data/metadata/cowork_test_cases.json). No real student information. Follow the CW-08 synthetic email substitution instructions in the spec.
3. DONE: Recorded actual sanitized output excerpts and initial/retest results in the [dashboard log](cowork/dashboard_verification_log.md). Critical CW-07 failed twice. Next: run separate fresh-session regression tests and require source grounding, no-action wording and non-negated water. Do not deploy until critical failure is resolved.
4. If it adds little value or cannot be verified, leave it deferred. Check organizer eligibility separately before counting either dashboard workflow as product use.

## Proposed Phase 6/7 commit scope (not staged)

Review English tutorial, its SRT, Content Studio README, Cowork specification/log/cases, expansion status, and this checklist. The optional local validators may be included if the team agrees to maintain them and all required inputs remain present. Do not include older Hindi/Odia tracks, translation checklist, Voice Agent draft, requirements/audit changes, unrelated handoffs or smoke script automatically. The standalone workflow document contains a pre-existing Voice Agent hunk, so review its Phase 6/7 changes separately. No deletion, staging, commit, push or merge was performed by this handoff.

Run `git status -sb`, `git diff --stat`, `git diff --check`, and review untracked file contents separately before staging. Never add keys, private recordings, real student data, or model bundles. Keep public deployments' optional flags off until authentication and quotas are verified.

## Final closeout — 29 December 2026

- **Content Studio: PASS** for live English TTS, Hindi/Odia dubbing and WAV export; full video, captions and fluent review are separate unfinished deliverables.
- **Cowork: DEFERRED / NOT ACCEPTED** after live negation failure; local fixture checks passed 8/8, not a substitute for dashboard acceptance.
- Final fresh regression: backend 144/144; frontend 24/24; TypeScript typecheck and production build PASS. English SRT structure (12 cues) and Cowork dataset checks PASS.
- Existing eight code-backed Sarvam integrations retain previously recorded live smoke evidence; live paid API checks were not repeated during closeout. Optional flags remain off by default.
- No changes to app runtime code, credentials, model weights or deployment. Review and stage intended files explicitly before any team commit.
