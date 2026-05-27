# Phase 23.7 Discussion + Reviewer Gate

Status: REQUIRED BEFORE EXECUTION

This file locks the discussion gate for Phase 23.7. It exists to prevent the
large acceptance prompt from being reduced to only "add a visual job".

## Scope Lock

Phase 23.7 includes the full acceptance prompt:

| Prompt phase | Required output | Pass condition |
|---|---|---|
| Phase A - Self-audit | Contract matrix: required doc item, repo evidence, status, fix needed | Every row has evidence and status |
| Phase B - RCA | Job, symptom, exact log, root cause layer, source files, fix plan, verification | Current GitHub logs or explicit `NEEDS_EVIDENCE` |
| Phase C - Visual Live Gate | Playwright projects, live visual spec, JUnit no-skip guard, CI job, final gate enforcement | Blocking post-CD job succeeds with artifacts |
| Phase D - Live acceptance fixes | RAG citations preserved/fixed, e2e/file-open product failures fixed from real data | All post-deploy jobs green without weakened tests |
| Phase E - LOD/Brief compatibility | LOD audit matrix and sync/promotion proof | Every LOD claim has matrix -> source data -> code -> semantic/parser test -> live proof |
| Review packet | Evidence matrix and reviewer verdicts | No MUST row is `NEEDS_EVIDENCE`, `NEEDS_IMPLEMENTATION`, or `FAIL` before PASS |

## Reviewer Invocation Requirement

Cipher must run or explicitly block on these reviewers before delegating code to
DeepSeek:

```powershell
powershell -ExecutionPolicy Bypass -File scratch/invoke_gpt_reviewer.ps1 `
  -PromptFile .planning/phases/23-7-visual-live-gate-acceptance-lod/23-7-DISCUSSION_REVIEW_PROMPT.md `
  -WorkDir D:\Linux_Work\SCAFFOLD `
  -TimeoutSeconds 300

$phase237Prompt = Get-Content -Raw .planning/phases/23-7-visual-live-gate-acceptance-lod/23-7-DISCUSSION_REVIEW_PROMPT.md
powershell -ExecutionPolicy Bypass -File scratch/invoke_claude_opus_advisor.ps1 `
  -Prompt $phase237Prompt `
  -AllowTools `
  -FrontendReview `
  -TimeoutSeconds 300
```

If a reviewer wrapper, CLI, model account, or env var is unavailable, Cipher must
record:

| Reviewer | Command attempted | Result | Blocker | Decision |
|---|---|---|---|---|
| GPT Reviewer |  | `BLOCKED_WITH_REASON` |  | Do not claim R14/R19 complete |
| Claude Opus Advisor |  | `BLOCKED_WITH_REASON` |  | Do not claim R14/R19 complete |

## Required Discussion Output

Cipher must write a discussion result before code execution:

| Section | Required content |
|---|---|
| Reviewer inputs | Exact prompt file, docs read, current git commit/run ids |
| GPT verdict | PASS/FAIL/NEEDS_EVIDENCE plus blockers |
| Claude verdict | PASS/FAIL/NEEDS_EVIDENCE plus UX/visual/frontend risks |
| Cipher decision | What changes are accepted into implementation scope |
| Rejected suggestions | Suggestions rejected and why |
| Open blockers | Anything requiring user decision or live evidence |
| DeepSeek task | Exact allowed files, forbidden behavior, verification commands, output schema |

## Non-Negotiable Phase 24 Gate

Phase 24 cannot start unless:

- `post-deploy-smoke` is green with real RAG citation evidence.
- `post-deploy-catalog-guard` is green.
- `post-deploy-live-e2e` is green.
- `post-deploy-live-file-open` is green.
- `post-deploy-live-visual` exists, is blocking, and is green.
- The final `post-deploy-live-gate` enforces all of the above.
- The LOD audit has no current `PASS_WITH_EVIDENCE` row missing source data,
  code, semantic/parser test, or live proof.

Any missing item means final status is `NEEDS_EVIDENCE`,
`NEEDS_IMPLEMENTATION`, or `BLOCKED_WITH_REASON`, not PASS.
