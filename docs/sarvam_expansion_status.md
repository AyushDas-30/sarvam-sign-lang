# Sarvam Product Expansion Status (Branch `sarvam-products-expansion`)

Built from `origin/main` commit `248d6c6` per the local `sarvam_products_expansion_plan.md` plan. All four new direct integrations are **feature-flagged OFF by default** (`ENABLE_PRISM`, `ENABLE_DICTATE`, `ENABLE_DOC_AI`, `ENABLE_FAQ_EMBEDDINGS`) and preserve existing `mock`, `offline_demo`, and `live` behavior, human confirmation invariants, camera gating, and `models/current/`.

## Direct Code Integrations (8 Total)

| Product | Status in this branch | Endpoint / SDK | Default flag | Live check status |
|---|---|---|---|---|
| **Sarvam 105B** | Existing (retained) | `sarvam-105b-conversations` | On (core) | Prior CLI smoke passed (`draft-v1.2` pending live retest) |
| **Saaras** | Existing (retained) | `saaras:v4` | On (core) | Prior CLI human-speech smoke passed |
| **Bulbul** | Existing (retained) | `bulbul:v4-flash` | On (core) | Odia/Hindi heard; English listening pending |
| **Mayura / Sarvam Translate** | Existing (retained) | `mayura:v1` / `sarvam-translate:v1` | On (core) | Prior Odia/Hindi smoke passed; fluent 20-case QA pending |
| **Prism** *(Phase 1)* | Implemented + mock/SDK-stub tested | `sarvam-prism` (`POST /v2/systemone`, `sdk.decisions.create`) | `ENABLE_PRISM=false` | **Live smoke PASS (3 cases, 29 Dec 2026)** |
| **Dictate** *(Phase 2)* | Implemented + mock/SDK-stub tested | `dictate-v1-2026-11-05` (`POST /v2/dictate`, `sdk.dictate.transcribe`) | `ENABLE_DICTATE=false` | **Live smoke PASS (English synthetic speech, 29 Dec 2026)** |
| **Document AI** *(Phase 3)* | Implemented + mock/SDK-stub tested | `POST /doc-ai/v1/job/parse`, status/results (`sdk.doc_ai.*`) | `ENABLE_DOC_AI=false` | **Live smoke PASS (synthetic PDF, 29 Dec 2026)** |
| **Token Factory Embeddings** *(Phase 4)* | Implemented + mock/HTTP-stub tested | `embeddinggemma-2` (`POST /v2/embeddings` via `httpx`) | `ENABLE_FAQ_EMBEDDINGS=false` | **Live smoke PASS (3 English queries, 29 Dec 2026)** |

## Standalone Companion Workflows (Phases 5–7)

Documented in [standalone_sarvam_workflows.md](standalone_sarvam_workflows.md) using synthetic [campus_faq.json](../data/metadata/campus_faq.json). **None embedded in app code; none executed in Sarvam dashboards yet; do not count toward code-backed leaderboard points without organizer confirmation.**

## Safety & Privacy Guardrails Verified

- Zero outbound calls when `MOCK_SARVAM=true` or `OFFLINE_DEMO_MODE=true`.
- Prism is strictly advisory: cannot remove deterministic warnings, clear camera confirmation, or auto-speak; timeouts/low confidence/malformed payloads yield `unavailable` or `needs_review`.
- Dictate keeps raw transcripts separate from polished text and never replaces visible raw captions without explicit staff choice.
- Document AI requires explicit external-processing consent, rejects non-PDFs, encrypted PDFs, oversized files (`> 2 MiB`), and `> 5` pages, enforces `session_id` isolation (`404` cross-session), supports local cancellation/cleanup (not guaranteed provider cancellation), and checks numeric/date preservation conservatively.
- FAQ retrieval cites approved synthetic entries, abstains cleanly below threshold, and uses extractive source fallback when generated explanations cannot be verified. Real relevance and translation quality remain pending.
- The legacy root model remains intact. A private 0.7.1-both-hands candidate was added locally; it is not active or camera-validated. .env and hosting config remain untouched.

- Expansion live routes are restricted to loopback smoke testing with a per-process budget; public authentication and distributed quotas remain pending. Keep flags off on public deployments.

## Remaining-work execution (29 Dec 2026)

- `scripts/smoke_expansion.py` runs one isolated flag at a time, with default-off companion flags, no recognition-model load, no automatic SDK retries, and sanitized JSON-line results. Mock checks passed for Prism (valid and reversed-polarity draft), Dictate (scripted raw/polished output), Document AI (one-page text-bearing synthetic PDF, facts, session isolation and local deletion), and FAQ (known cited answer and unrelated-query abstention). The PDF parser mock is deterministic; this does not prove actual OCR quality. Provider-side deletion is not verified. Live Dictate requires an explicitly consented scripted WAV.
- Live `/dictate` rejects missing or false external-processing consent before forwarding audio; the UI cancels or discards delayed recordings/uploads after consent withdrawal or processor change. Already submitted audio cannot be recalled.
- Local verification: **141 pytest passed**, **24 Vitest passed**, TypeScript and production build passed. Feature flags remain off by default.
- Live Prism verification passed in the user's local PowerShell terminal (screenshot evidence, 29 Dec 2026): valid actor/action score improved from 0.4447 to 0.9767 after clarification of the actor question; reversed polarity scored 0.0401 and reversed actor/action scored 0.0635. Threshold remained 0.65; total three-case elapsed time 1454 ms. This is a smoke check, not a population accuracy measurement. Other live products remain pending. The managed executor itself did not make paid calls.
- Token Factory live test reached retrieval and correctly matched the known question but failed unrelated-query abstention (`faq_unrelated_query_not_abstained`, 3098 ms). The English synthetic FAQ corpus now has approved topic/request term groups; both must match along with the similarity threshold. This is a conservative lexical guard, not proof of semantic relevance. Other-language and unsupported paraphrase recall may suffer. Regression with artificially identical vectors verifies unrelated queries produce no answers or explanations. Updated mock smoke passes known, paraphrase and unrelated cases; live retest pending.
- Subsequent live screenshot confirms FAQ retest **PASS**: known similarity 0.8433, short paraphrase 0.8263, unrelated 0.5168 but zero scope matches and abstained. Total elapsed 15545 ms (cold corpus plus three queries, not single-query latency). Document AI **PASS**: one-page synthetic PDF, expected facts, cross-session isolation and local cleanup all true; provider deletion verified false, elapsed 2499 ms. Dictate live smoke, multilingual FAQ calibration, document explanation/human review and production acceptance remain pending.
- Dictate live retest **PASS**, user terminal screenshot: initial generic HTTP 502 fixed by replacing invalid vocabulary `term` with SDK `word`; normalized allowed modes and safe HTTP diagnostics. The synthetic English WAV returned nonempty raw and polished text, preserved scripted numeric markers, and did not degrade. Total elapsed 2022 ms; human meaning/listening review pending. All four optional integrations now have a bounded live smoke PASS, not a comprehensive accuracy or deployment certification.
- Final post-fix local regression rerun: **144 pytest passed**, **24 Vitest passed**, all four mock smokes passed, TypeScript and production build passed. This supersedes the earlier automated counts.
