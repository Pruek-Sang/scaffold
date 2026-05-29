CONTEXT_PACK
Query: Antigravity Track B post deploy post-test live acceptance DoD no fake no regression SCAFFOLD_TEST_IMPLEMENTATION_PLAN
Index: 239 files, 7146 chunks

Top Sources:
1. path: .planning/ROADMAP.md:693
   score: 50.129
   heading: Review Gate Log
   chunk_id: ctx_49bc4a93c6_0047
   excerpt: Production Recovery (Track A) | ✅ COMPLETE | Cloud Run web portal live, frontend smoke 3/3 | | **Post-18** | Confidence Gate (Track B1) | ✅ COMPLETE | Golden 170 pre-deploy gate | | **Post-18** | Confidence Gate (Track B2-B4) | ⏳ PENDING | Runtime budget, weekly regression, cloud tests | | **Phase 20** | C1: Secrets & IAM Inventory | ✅ COMPLETE | Inventory created, 10 findings, no secret leaks | | **Phase 21** | C3: Service-to-Service Auth | ⚡ IN EXECUTION | P0, 1-2d, deps: Phase 20 | | **Phase 22** | C2: Secret Manager Migration | 📋 PLANNED | P0, 1-2d,...

2. path: src/docs/testing/SCAFFOLD_HUMAN_ACCEPTANCE_TEST_DESIGN.md:1455
   score: 45.899
   heading: Revisions
   chunk_id: ctx_4826cc8b54_0052
   excerpt: y: critical / major / minor (§10.5) | | **Manual QA** | A human clicking through (Level 5) (§12) | | **CRITICAL item** | Checklist item that blocks release if failed (§12.2) | --- ## 15. Post-Test Hardening Packet The actionable post-test cases for this version live in: `src/docs/testing/post-test/PHASE_23_5_HUMAN_ACCEPTANCE_POST_TEST_CASES.md` That packet is the handoff target for implementation. It is intentionally stricter than the base human-journey design: 1. It treats CI/CD green as a prerequisite, not acceptance. 2. It requires no-mock/no-fake li...

3. path: .planning/phases/23-5-production-test-hardening/23-5-PLAN-v3.md:17
   score: 45.790
   heading: What Is OUT OF SCOPE / FUTURE (requires Migration 020 geometry runtime)
   chunk_id: ctx_a698454994_0001
   excerpt: ling) and Track B (test hardening and acceptance evidence) into **7 independently deployable waves**. Each wave includes both product changes AND their corresponding test coverage. ### What Is IN SCOPE (current codebase, no DB migration) - Enrichment of 8 existing generators (A1, A5, C1, C2, C3, E1, E2, S2, S3) with TIER 1-2 changes only - Missing generator builds for X2 (validation report), X3 (site plan), C4 foundation schedule, A2 massing-based elevation - Content-depth test upgrades from SHALLOW to LOD 300 for 16 existing documents - Negative contro...

4. path: src/docs/PHASE_23_5_TRADEOFF_REPORT.md:1
   score: 44.566
   heading: 1. Executive Summary
   chunk_id: ctx_b2cbd77d38_0000
   excerpt: # Phase 23.5 — Geometry Convention Trade-off Report > **Date:** 2026-05-22 > **Authors:** Cipher (orchestrator) + Artesia (geometry implementation) + Cipher (regression audit + fixes) > **Scope:** SCAFFOLD_BIM_GEOMETRY_AND_DRAWING_CONVENTION.md v1.0 — partial compliance implementation > **Convention document:** LOCKED v1.0 — no convention changes without proposal PR > > ⛔ **THIS IS NOT PHASE ACCEPTANCE EVIDENCE.** > This report covers geometry-generator implementation only. > Phase 23.5 acceptance requires SEPARATE post-test evidence: > `cd_run_id`, `ru...

5. path: src/docs/testing/post-test/PHASE_23_5_HUMAN_ACCEPTANCE_POST_TEST_CASES.md:57
   score: 42.553
   heading: 3. Non-Negotiable Post-Test Invariants
   chunk_id: ctx_92fdf3df34_0004
   excerpt: , PT-DOC-003, PT-DOC-004, PT-DOC-005, PT-DOC-006, PT-NEG-001 | `pytest.skip("missing in run")`, empty `pass`, or "if present then check" cannot satisfy a current requirement | --- ## 3. Non-Negotiable Post-Test Invariants | ID | Invariant | Blocking rule | |---|---|---| | PT-INV-01 | No mock live acceptance | No `page.route()` or fake API response in post-test live path | | PT-INV-02 | No fake evidence | Screenshots, network snippets, hashes, and parsed file text must come from the same run | | PT-INV-03 | No current skip | A `current` requirement missi...

6. path: src/docs/50_LLM_WIKI/CONTEXT_ROUTER.md:23
   score: 42.246
   heading: Route Matrix
   chunk_id: ctx_10b7268f57_0002
   excerpt: AN_ACCEPTANCE_TEST_DESIGN.md` | RAG service, brief API, corpus loaders | citation relevance, corpus boundary, mojibake tests | Do not fake citations or hide missing source paths. | | Frontend Brief -> Canvas -> Documents | `src/docs/BIM native Series/SCAFFOLD_FRONTEND_HANDOFF.md`, `src/docs/BIM native Series/SCAFFOLD_COMPONENT_LIBRARY.md`, `src/docs/testing/SCAFFOLD_HUMAN_ACCEPTANCE_TEST_DESIGN.md` | `src/frontend/src/`, API client, Playwright specs | live E2E screenshots, network evidence, canvas pixel proof | Do not use mocked `page.route` for live ac...

7. path: .planning/phases/23-5-production-test-hardening/23-5-PLAN-v3.md:785
   score: 41.590
   heading: Section 10: doc-to-code Coverage Matrix
   chunk_id: ctx_1c7b1581f6_0063
   excerpt: le rendering | Revert E2 changes only; keep C1 changes | | CI duration exceeds 10 minutes | Move heavy PDF content tests to nightly; keep fast regression tests in pre-deploy | --- ## Section 9: No-Mock / No-Fake / No-Regression Checklist - [x] No mock responses for live acceptance — all tests run against real generators - [x] No fake localStorage auth in live E2E — real JWT tokens - [x] No page.route mock in live E2E — real HTTP endpoints - [x] No bypass of rate limits or auth — no test skips auth checks - [x] No weakened assertions — content-depth test...

8. path: src/docs/reference/Refactor/2026-05-19_PHASE22_23_REFACTOR_COMPATIBILITY_GATE.md:163
   score: 40.385
   heading: 3.2 Tests That Prove Compatibility
   chunk_id: ctx_605e28fa1e_0009
   excerpt: changes traffic routing. 2. **Secret refs are revision-scoped** — rolling back to a previous revision preserves that revision's secret references. No secret rotation during deploy. 3. **Auth guard is route-level** — Wave 1 changes are in route handler code. Canary deploys the code; the guard runs at the same level regardless of traffic split. 4. **Phase 24 is non-invasive** — it adds files to `scratch/` and `src/docs/decisions/` only. No code, no infra, no CD changes. ### 3.2 Tests That Prove Compatibility | Test Category | Test Name | What It Proves |...

9. path: src/docs/BIM native Series/AI_DOCUMENT_TEST_HANDOFF/2026-05-20_PIPELINE_CODE_VS_BIM_NATIVE_HANDOFF.md:761
   score: 39.388
   heading: 15. Work Instructions For The Next AI
   chunk_id: ctx_66bc3be41e_0037
   excerpt: open file. - Document contradicts brief/spec. - User B can access User A data. - Test was weakened, skipped, or replaced with fake data. - Output has mojibake in user-visible copy. ## 14. Suggested Commands Backend semantic: ```powershell cd D:\Linux_Work\SCAFFOLD pytest src\backend\tests\semantic -q ``` Live brief: ```powershell cd D:\Linux_Work\SCAFFOLD $env:LIVE_API_URL="https://<gateway-or-api-url>" pytest scratch\test_post_deploy_brief.py -v ``` Live artifact: ```powershell cd D:\Linux_Work\SCAFFOLD $env:LIVE_API_URL="https://<gateway-or-api-url>"...

10. path: src/docs/antigravity/phase_23_5_crosscheck_report.md:112
   score: 39.115
   heading: 5. Conclusion & Recommendations
   chunk_id: ctx_4cd4ca91fd_0010
   excerpt: dings (like TIS-620) is classified as a **compatibility risk** for older CAD clients rather than a bug, and should only be refactored if backed by compatibility test evidence. --- ## 4. Neon Database / Local Test Environment Conflict Running `pytest` locally fails because the local test suite targets a PostgreSQL database named `scaffold_ci` (via default credentials in `conftest.py`). Since `scaffold_ci` is missing from the environment, all DB-dependent tests fail with: `asyncpg.exceptions.InvalidCatalogNameError: database "scaffold_ci" does not exist`...

11. path: .planning/phases/23-5-production-test-hardening/23-5-PLAN-v4.md:317
   score: 38.654
   heading: Run ALL tests to verify zero regression
   chunk_id: ctx_5dfb1032f4_0021
   excerpt: OT mock product code | | Mojibake detector may not be extracted as a public function | If `_has_mojibake()` is private, add a thin public wrapper in the test's helper module | --- ### Wave 4: Evidence Packet + Post-Deploy (0.5 day) **Objective:** CI green, CD deploy + post-deploy smoke, evidence packet creation, REVIEW_PACKET.md with verdict. **Product Changes:** | File | Type | Description | LOC Est. | |------|------|-------------|----------| | `tests/semantic/test_v1_1_catalog_guard.py` | MODIFY | **NO change to registry count** (remains at 16 — no ne...

12. path: src/docs/testing/LIVE_TESTING_PLAN.md:1
   score: 38.652
   heading: Critical Gaps (fix before anything else)
   chunk_id: ctx_7ad22dba33_0000
   excerpt: # SCAFFOLD Live Testing Plan > **Status**: Draft — 2026-05-14 > **Author**: Cipher (GLM 5.1) with Claude Opus + GPT-5.5 advisory > **Goal**: Catch 80% of production bugs before users hit them --- ## 1. Current State | What | Status | |------|--------| | CI unit tests | `pytest` (backend) + `vitest` (frontend) — running in CI | | AI tests | `ruff lint` only — no runtime tests | | Post-deploy smoke | `scratch/test_post_deploy_brief.py` — **BROKEN** (`@scaffold.test` reserved domain) | | Golden eval | `src/ai/rag/golden_eval.py` exists — loads YAML cases b...

13. path: src/docs/PHASE_23_5_TRADEOFF_REPORT.md:206
   score: 38.236
   heading: 10. v1.1 Cross-Reference — Deferred Items vs DoD Milestones
   chunk_id: ctx_f334d05716_0016
   excerpt: 0 | 0 | | DXF Acceptance (§14.1) | 8 of 12 | 8 | 4 | 0 | | PDF Acceptance (§14.2) | 6 of 8 | 5 | 1 (XMP) | 0 | | **TOTAL** | **42** | **33 (79%)** | **9 (21%)** | **0 (0%)** | --- ## 9. Acceptance Statement This implementation brings SCAFFOLD generators to **79% convention compliance** with **zero non-compliant items** — all gaps are explicitly deferred as `@future` with documented rationale and tracking. Six regressions were found in total (3 introduced by initial implementation + 3 caught by regression audit) and all were fixed before push. **This rep...

14. path: .planning/phases/23-5-production-test-hardening/23-5-TRACK-B-RESEARCH.md:102
   score: 38.020
   heading: 2.3 Cross-Cutting Requirements (multiple contract docs)
   chunk_id: ctx_0c2733b096_0007
   excerpt: re only | MISSING | | E2 | Circuit rows | ≥ 5 | No (inlineStr test only) | SHALLOW | | E2 | Wire sizes mm² | ≥ 3 | No | MISSING | | E2 | Phase column (if 3φ) | Yes | No | MISSING | | S1 | Supply + drain + vent | All 3 | No test at all | MISSING | | S1 | Riser diagram | Present | No test at all | MISSING | | S1 | Slope annotations | Present | No test at all | MISSING | | S2 | Fixture rows with WSFU/DFU | ≥ 3 | No test at all | MISSING | | S3 | Demand + tank + pump | All 3 | No test at all | MISSING | ### 2.3 Cross-Cutting Requirements (multiple contract...

15. path: .planning/phases/21-c3-service-to-service-auth-planned/21-01-PLAN.md:736
   score: 37.529
   heading: Task 3.3: Verify existing tests not broken
   chunk_id: ctx_5c8ef5d025_0029
   excerpt: <action>` - Run `py -3 -m pytest src/backend/tests/unit/test_rag_auth_config.py -v` - Run `py -3 -m pytest src/backend/tests/unit/test_rag_client.py -v` - Confirm both exit 0 ### Task 3.2: CD workflow integration test — local dry-run - `<read_first>` - `.github/workflows/ci-cd.yml` (full file) - `scratch/test_post_deploy_rag_auth.py` (from Task 2.3) - `<acceptance_criteria>` - Can run `py -3 scratch/test_post_deploy_rag_auth.py -v --dry-run` (syntax-check only — no live RAG URL needed) - Can run `ruff check scratch/test_post_deploy_rag_auth.py` — no err...

16. path: src/docs/reference/Refactor/03_LIVE_ACCEPTANCE_AND_ISOLATION.md:1566
   score: 37.470
   heading: 11. Common Pitfalls
   chunk_id: ctx_9d73a7fc6c_0044
   excerpt: L) \ pytest src/backend/tests/live/ -v cd src/frontend && \ PLAYWRIGHT_BASE_URL=$(PLAYWRIGHT_BASE_URL) \ npx playwright test e2e/live-brief-canvas-documents.spec.ts ``` --- ## 10. Acceptance Criteria ``` ☐ src/frontend/e2e/live-brief-canvas-documents.spec.ts implemented ☐ src/frontend/e2e/helpers/test_user.ts implemented ☐ src/frontend/e2e/helpers/cleanup.ts implemented ☐ src/frontend/e2e/helpers/evidence.ts implemented ☐ src/frontend/e2e/helpers/scenario_loader.ts implemented ☐ src/backend/tests/live/test_live_pipeline.py implemented ☐ src/backend/test...

Required Reads:
- .planning/ROADMAP.md
- src/docs/testing/SCAFFOLD_HUMAN_ACCEPTANCE_TEST_DESIGN.md
- .planning/phases/23-5-production-test-hardening/23-5-PLAN-v3.md
- src/docs/PHASE_23_5_TRADEOFF_REPORT.md
- src/docs/testing/post-test/PHASE_23_5_HUMAN_ACCEPTANCE_POST_TEST_CASES.md
- src/docs/50_LLM_WIKI/CONTEXT_ROUTER.md
- src/docs/reference/Refactor/2026-05-19_PHASE22_23_REFACTOR_COMPATIBILITY_GATE.md
- src/docs/BIM native Series/AI_DOCUMENT_TEST_HANDOFF/2026-05-20_PIPELINE_CODE_VS_BIM_NATIVE_HANDOFF.md
- src/docs/antigravity/phase_23_5_crosscheck_report.md
- .planning/phases/23-5-production-test-hardening/23-5-PLAN-v4.md
- src/docs/testing/LIVE_TESTING_PLAN.md
- .planning/phases/23-5-production-test-hardening/23-5-TRACK-B-RESEARCH.md
- .planning/phases/21-c3-service-to-service-auth-planned/21-01-PLAN.md
- src/docs/reference/Refactor/03_LIVE_ACCEPTANCE_AND_ISOLATION.md

Agent Instruction:
- Read the listed sources before planning or editing.
- Include these chunk_ids/source paths in CONTEXT_RECEIPT.
- If the task also changes code, run CodeGraph for impacted symbols.
