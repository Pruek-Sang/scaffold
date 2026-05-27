# Prompt - Phase 23.7 Reviewer Discussion

Read `AGENTS.md` first. This is a read-only discussion/review task for
SCAFFOLD Phase 23.7 in `D:\Linux_Work\SCAFFOLD`.

Do not edit files. Review the plan and answer whether it is sufficient to
execute without violating no-mock, no-fake, no-regression, and no-lowered-test
constraints.

## Required Context

Read:

- `.planning/phases/23-7-visual-live-gate-acceptance-lod/23-7-SPEC.md`
- `.planning/phases/23-7-visual-live-gate-acceptance-lod/23-7-PLAN.md`
- `.planning/phases/23-7-visual-live-gate-acceptance-lod/23-7-DISCUSSION_REVIEW_GATE.md`
- `.planning/ROADMAP.md`
- `src/docs/testing/SCAFFOLD_VISUAL_LIVE_GATE.md`
- `src/docs/testing/LIVE_ACCEPTANCE_TEST_PROTOCOL.md`
- `src/docs/governance/REVIEW_PACKET_CONTRACT.md`
- `src/docs/testing/SCAFFOLD_TEST_IMPLEMENTATION_PLAN.md`
- `src/docs/testing/post-test/PHASE_23_5_HUMAN_ACCEPTANCE_POST_TEST_CASES.md`

Inspect current repo surfaces:

- `.github/workflows/ci-cd.yml`
- `src/frontend/playwright.config.ts`
- `src/frontend/e2e/live-integration.spec.ts`
- `scratch/test_post_deploy_integration.py`
- `scratch/test_live_file_open_artifacts.py`
- backend RAG/citation path used by `/brief/projects/{project_id}/turns`
- document generators for OWNER-SUMMARY, STR-CALC, PUMP-CALC, SLD,
  PIPE-LAYOUT, AUTOLISP, A6, A7, C4, X3, X2
- LOD/Brief paths listed in the Phase E prompt

## Questions To Answer

1. Does the plan fully cover Phase A-E from the user prompt, or does any major
   scope disappear?
2. Where could Cipher accidentally create a false green result?
3. Which checks must be local fast checks, and which require post-CD live proof?
4. Is Visual Live Gate correctly blocking in Phase 23.7?
5. Are the RAG citation and file-open fixes correctly assigned to product/data
   paths rather than test weakening?
6. Is the LOD 200/300 proof chain strict enough for Brief, Canvas, generators,
   exports, parser/live evidence, and review packet?
7. What exact blockers must prevent Phase 24 from starting?

## Required Verdict Format

```text
VERDICT: PASS | FAIL | NEEDS_EVIDENCE

SCOPE COVERAGE
- Phase A:
- Phase B:
- Phase C:
- Phase D:
- Phase E:

BLOCKERS
- [CRITICAL|WARNING|INFO] item - evidence/path - recommended action

FALSE PASS RISKS
- risk - how to detect - how to prevent

PHASE 24 GO/NO-GO
- GO only if:
- NO-GO if:

RECOMMENDED IMPLEMENTATION ORDER
1.
2.
3.

REVIEWER CONFIDENCE
High/Medium/Low with reason.
```
