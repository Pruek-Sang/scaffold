# Phase 23.7 — Discussion + Reviewer Gate Result

**Status:** COMPLETE (Wave -1)
**Date:** 2026-05-26
**Git commit:** 2c236e2 (HEAD of main)
**CD run evidence:** 26451426366

---

## Reviewer Inputs

| Item | Value |
|------|-------|
| Prompt file | `.planning/phases/23-7-visual-live-gate-acceptance-lod/23-7-DISCUSSION_REVIEW_PROMPT.md` |
| Docs read | AGENTS.md, PROJECT.md, ROADMAP.md, SCAFFOLD_VISUAL_LIVE_GATE.md, LIVE_ACCEPTANCE_TEST_PROTOCOL.md, REVIEW_PACKET_CONTRACT.md, SCAFFOLD_DOCUMENT_DETAIL_SPECIFICATION.md, SCAFFOLD_DOCUMENT_DETAIL_SPECIFICATION_PART2.md, SCAFFOLD_GENERATOR_IMPLEMENTATION_GUIDE.md, scaffold_docs_graph_index.md, SCAFFOLD_BIM_NATIVE_AI_COMMAND_GUIDE.md |
| Code inspected | ci-cd.yml, playwright.config.ts, live-integration.spec.ts, test_post_deploy_integration.py, test_live_file_open_artifacts.py, owner_summary_generator.py, pdf_fonts.py, base.py (is_preliminary), exports.py, brief.py, bim_core.py (ProjectSpec), cair_to_generator.py |
| Tools used | CodeGraph, gh run view, rg, Read |

---

## GPT Verdict

**VERDICT: FAIL**

Key findings:
1. [CRITICAL] Mojibake needs 3-layer RCA before any code change
2. [WARNING] Visual gate needs anti-flake controls before blocking
3. [WARNING] LOD scope too broad — audit-only, don't implement promotion
4. [WARNING] Domain terms risk false green — only from real data
5. [WARNING] Visual gate skeleton should land earlier for continuous validation
6. [INFO] brief.py:300 and cair_to_generator.py:774 confirm LOD drift

Recommended order: matrix → mojibake RCA → visual gate skeleton → LOD audit → domain terms → review packet

---

## Claude Opus Verdict

**VERDICT: FAIL (concur with GPT)**

Key findings:
1. **Gate machinery audit** before content fixes — mojibake regex may be detector bug
2. Visual gate: BLOCKING as steady-state target, but warn-only in 23.7 with anti-flake harness
3. LOD: audit-only, defer promotion to 23.8+
4. Domain terms: three-state classification (HAS_DATA_PASS / HAS_DATA_FAIL / NEEDS_DATA)
5. Phase 24 GO: conditionally realistic if NEEDS_DATA is bounded and decoupled
6. **Critical insight:** "Investigate the detector before the data" — mojibake regex on latin1 binary read is suspicious

---

## Cipher Decision

Accepted recommendations from both reviewers:

| Decision | Rationale |
|----------|-----------|
| Mojibake: 3-layer RCA first, no code change until layer identified | Both reviewers agree; most likely detector bug, not content bug |
| Visual gate: skeleton + warn-only in 23.7, blocking in 23.8 | SPEC R15 says blocking but both reviewers warn flake risk; practical compromise |
| LOD: audit-only in 23.7 | Both reviewers agree; no promotion implementation in acceptance phase |
| Domain terms: three-state classification | Prevents false green; NEEDS_DATA generators get carry-forward tickets |
| Reorder: add gate machinery audit after failure matrix | Claude Opus insight — check detector before content |
| Rollback criteria: document in review packet | Claude Opus addition — currently missing from plan |

---

## Rejected Suggestions

| Suggestion | Source | Why rejected |
|-----------|--------|-------------|
| Visual gate blocking in 23.7 | SPEC R15 / Artisan revision | Both reviewers warn this risks gate credibility; compromise: warn-only in 23.7, promote 23.8 |
| LOD promotion implementation in 23.7 | Original plan Wave 2 | Both reviewers flag scope expansion risk; audit-only preserves gate integrity |

---

## Open Blockers

| Blocker | Impact | Resolution path |
|---------|--------|----------------|
| Visual gate warn-only in 23.7 technically violates SPEC R15 | Phase 24 may be blocked on R15 | Discuss with นายท่าน; recommend SPEC amendment to R15 |
| 11 domain term failures; some may lack source data | NEEDS_DATA classification limits PASS count | Triage each generator; fix HAS_DATA_FAIL only in 23.7 |
| Mojibake may be detector bug | If true, test needs fix, not generator | Must quote contract line per R17 before test edit |

---

## Revised Execution Order

```
Step 1: Failure matrix (who fails, symptom, spec_json input)
Step 2: Gate machinery audit (detector correctness check)
Step 3: Mojibake 3-layer RCA + fix
Step 4: Visual gate skeleton (warn-only) + CD job + anti-flake harness
Step 5: LOD inventory + audit matrix + decision record
Step 6: Domain terms tri-state classification + HAS_DATA_FAIL fixes
Step 7: Review packet + rollback criteria
```

---

## DeepSeek Task Boundary

When implementation begins, DeepSeek may edit:
- `.github/workflows/ci-cd.yml` — add post-deploy-live-visual job
- `src/frontend/playwright.config.ts` — add visual projects
- `src/frontend/e2e/live-visual.spec.ts` — create visual gate spec
- `scratch/governance/assert_playwright_junit_no_skips.js` — create skip guard
- Backend generators — fix content for HAS_DATA_FAIL items only
- `src/backend/app/services/generators/pdf_fonts.py` — fix if mojibake is font/CMap issue
- Test files — ONLY with quoted contract line per R17

Forbidden:
- No mock, fake, bypass, skip, xfail, softened assertion
- No hardcoded domain terms without source data
- No LOD promotion implementation
- No visual gate blocking until anti-flake harness proven
