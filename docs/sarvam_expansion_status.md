# Sarvam Product Expansion Status (Branch `sarvam-products-expansion`)

Built from `origin/main` commit `248d6c6` (local commit `755544f`, uncommitted asset updates pending review). All four new direct integrations remain **feature-flagged OFF by default** (`ENABLE_PRISM`, `ENABLE_DICTATE`, `ENABLE_DOC_AI`, `ENABLE_FAQ_EMBEDDINGS`). Existing `models/current/`, `.env`, and teammates' hosting configs were not modified.

## 8 Direct Code Integrations — Live Smoke Evidence Summary

| # | Product | Role | Default flag | Recorded Live Smoke Evidence | Source / Caveats |
|---:|---|---|---|---|---|
| 1 | **Sarvam 105B** | Draft accessible sentences & simplify facts | On (core) | **PASS** (28 Dec): Odia `1756 ms`, Hindi `1189 ms`, English `998 ms` | `release.md`; `draft-v1.2` + `20/20` fluent review pending |
| 2 | **Saaras** | Faithful staff-reply transcript (`saaras:v4`) | On (core) | **PASS** (28 Dec, consented human WAV): Odia `820 ms`, Hindi `933 ms`, English `1031 ms` | `release.md`; Room `204` preserved; fluent wording review pending |
| 3 | **Bulbul** | Speak explicitly confirmed draft (`bulbul:v4-flash`) | On (core) | **PASS** (28 Dec): Odia `686 ms`, Hindi `631 ms`, English `487 ms` | `release.md`; Odia/Hindi heard; English listening check pending |
| 4 | **Mayura / Sarvam Translate** | Translate English/Hindi/Odia (`mayura:v1`) | On (core) | **PASS** (28 Dec): Odia `833 ms`, Hindi `736 ms`, English bypassed | `release.md`; fluent 20-case `T07` review pending |
| 5 | **Prism** *(Phase 1)* | Advisory meaning verifier (`sarvam-prism`, `POST /v2/systemone`) | `ENABLE_PRISM=false` | **PASS** (29 Dec, user terminal): valid `ok` (actor `0.9767`), reversed polarity `needs_review` (`0.0401`), reversed actor `needs_review` (`0.0635`); `1454 ms` | `sarvam_expansion_next_steps.md`; advisory only, never clears gates |
| 6 | **Dictate** *(Phase 2)* | Raw vs polished staff reply (`dictate-v1-2026-11-05`, `POST /v2/dictate`) | `ENABLE_DICTATE=false` | **PASS** (29 Dec, user terminal): scripted English WAV, nonempty raw & polished, `room 204` / `form 2` preserved, no degradation; `2022 ms` | `sarvam_expansion_next_steps.md`; human review & `or-IN` live check pending |
| 7 | **Document AI** *(Phase 3)* | Consented PDF notice reader (`POST /doc-ai/v1/job/parse`) | `ENABLE_DOC_AI=false` | **PASS** (29 Dec, user terminal): 1-page synthetic PDF, facts present, session isolation, local cleanup; `2499 ms` | `sarvam_expansion_next_steps.md`; provider-side deletion **not** verified |
| 8 | **Token Factory Embeddings** *(Phase 4)* | Grounded campus FAQ (`embeddinggemma-2`, `POST /v2/embeddings`) | `ENABLE_FAQ_EMBEDDINGS=false` | **PASS** (29 Dec, user terminal): known `0.8433`, paraphrase `0.8263`, unrelated `0.5168` (`0` scope matches, abstained); `15545 ms` | `sarvam_expansion_next_steps.md`; multilingual calibration & overlap eligibility pending |

*Note: All 4 new live smoke tests were executed from the user's normal PowerShell terminal (`sarvam_expansion_next_steps.md`), not re-run inside this sandboxed session. Do not enable paid flags publicly without authentication and rate limits.*

## 2 Additional Standalone Workflows (Phases 6–7)

> **Eligibility note:** Companion dashboard workflows are **not** embedded app code and must **not** be counted as code-backed product integrations without organizer confirmation.

| Phase | Product | Local Draft Assets | Local Validation | Sarvam Dashboard Execution |
|---:|---|---|---|---|
| **6** | **Content Studio** *(Multilingual Onboarding)* | [docs/content_studio/](content_studio/README.md): 70s mock/manual-entry English script and SRT (12 cues); earlier Hindi/Odia SRTs superseded | `scripts/validate_expansion_assets.py` (English structure only; footage and translations unverified) | **PASS — LIVE AUDIO SMOKE** ([dashboard log](content_studio/dashboard_verification_log.md); English TTS and Hindi/Odia WAV exports; full video, captions, fluent QA and share pending) |
| **7** | **Cowork** *(Draft-Only Staff Assistance)* | [docs/cowork/cowork_agent_spec.md](cowork/cowork_agent_spec.md), [cowork_test_cases.json](../data/metadata/cowork_test_cases.json), [dashboard_verification_log.md](cowork/dashboard_verification_log.md) | `scripts/test_cowork_workflow.py` (8/8 local fixture checks, including all 4 synthetic redaction tokens; no Cowork calls) | **LIVE TESTED / NOT ACCEPTED** (agent and FAQ attached; critical negation failure persisted on retest; no public share link) |

*(Optional Voice Agents remains documented in [standalone_sarvam_workflows.md](standalone_sarvam_workflows.md) as a secondary hearing-visitor option.)*

## Safety & Scope Guardrails

- Phase 6/7 local corrections did not modify model weights (`models/current/`), model training scripts, `.env`, or teammates' hosting configs.
- Draft workflow requirements: no automatic speech, invented sign clips, private connectors or real student data. The Cowork agent-level settings were checked; no deployment or external connections were authorized.

## Phase 6/7 local handoff follow-up (29 Dec 2026)

- Reworked the English tutorial and captions around camera-off manual input, a mock-mode draft and explicit confirmation, and a typed staff reply. Full video recording, caption retiming, full-video upload, and camera acceptance remain pending; audio smoke-test upload and dubbing passed. The earlier Hindi/Odia drafts are not translations of this revised script and must not be uploaded.
- Cowork test expectations now require review of every draft; FAQ version `0.2.0-synthetic` was uploaded for the synthetic dashboard experiment; Cowork remains deferred following failed negation acceptance. Local structural validation and eight local checks pass. These checks do not show that Cowork follows its prompt or protect real personal data.
- Keep the previously recorded CLI evidence above as limited smoke evidence only. The four expansion flags stay off by default; public authentication, quotas, fluent QA and camera/human acceptance remain pending. Provider deletion and production readiness are not verified.
- Fresh local regression: 144 pytest passed, 24 Vitest passed, TypeScript and production build passed. Both tracked-only and include-untracked repository pattern/link audits passed; these are not dashboard or camera acceptance checks.
- No files were deleted or staged. See [Phase 6/7 execution checklist](phase6_7_execution_checklist.md) for next actions and proposed commit scope.

## Cowork dashboard follow-up (29 Dec 2026)

- Actual signed-in Cowork Playground executed all eight scenarios in one batch, then four cases were retested in the same conversation. Agent-level Web Search removed, Slack disconnected, memory Off, synthetic FAQ attached. Review flags and core factual retrieval demonstrated, but critical CW-07 negation reversal persisted, and additional grounding/draft-only defects remained. Do not deploy or treat this as accepted; see [dashboard verification log](cowork/dashboard_verification_log.md). Content Studio audio smoke test passed separately; full video acceptance remains pending.
