# REVIEW PACKET — Phase 23.7 Live Gate Tightening + Live Smoke Fast #76

## Task Identity

- Task: Close three live-acceptance false-green gaps and RCA/fix Live Smoke Fast #76 infra failure.
- Phase: 23.7 — Visual Live Gate + Live Acceptance Fixes + LOD Compliance.
- Worker: Cipher orchestration + DeepSeek implementation revisions.
- Timestamp: 2026-05-27.
- Target subsystem: Playwright live tests, post-deploy file-open verdict schema, GitHub Actions live smoke workflow.
- Worktree status summary: changed tracked files are `.github/workflows/ci-cd.yml`, `.github/workflows/live-smoke-fast.yml`, `scratch/test_live_file_open_artifacts.py`, `src/frontend/e2e/live-integration.spec.ts`, `src/frontend/e2e/live-visual.spec.ts`; new scratch evidence/tests include this packet, RCA packets, Codex RCA outputs, and `scratch/test_accepted_needs_evidence_contract.py`.

## Authority References

- `AGENTS.md`
- `src/docs/testing/LIVE_ACCEPTANCE_TEST_PROTOCOL.md`
- `src/docs/governance/REVIEW_PACKET_CONTRACT.md`
- `.planning/phases/23-7-visual-live-gate-acceptance-lod/23-7-SPEC.md`
- `.planning/phases/23-7-visual-live-gate-acceptance-lod/23-7-PLAN.md`
- `scratch/rca_live_acceptance_tightening_20260527.codex.2.md`
- `scratch/rca_live_smoke_fast_76_20260527.codex.2.md`

## Acceptance Contract

- `R1` MUST: 401 console filtering suppresses only exact observed auth-probe endpoints `/api/v1/me` and `/api/v1/auth/refresh`; generic/unrelated 401s remain critical.
- `R2` MUST: Canvas new-project pass requires visible empty-state UI; blank workbench or no-state/no-content hard fails.
- `R3` MUST: Accepted `NEEDS_EVIDENCE` scope has exactly the current eight accepted gaps with owner/date/expiry/rationale/unblock metadata.
- `R4` MUST: `verdict.json` and CD final gate reject unaccepted, missing metadata, or invalid/expired accepted metadata.
- `R5` MUST: Live Smoke Fast #76 infra failure is fixed at runner/workflow layer without weakening live smoke assertions.
- `R6` MUST: Targeted tests/typechecks/review gate pass; remote workflow green is not claimed until workflow_dispatch runs after commit/push.

## Changed Files

| Path | Change type | Reason |
|---|---|---|
| `src/frontend/e2e/live-visual.spec.ts` | Modified | Exact auth-probe 401 filtering; strict Canvas empty-state/blank checks. |
| `src/frontend/e2e/live-integration.spec.ts` | Modified | Exact auth-probe 401 filtering for live integration console gate. |
| `scratch/test_live_file_open_artifacts.py` | Modified | Accepted `NEEDS_EVIDENCE` metadata schema and runtime validation. |
| `scratch/test_accepted_needs_evidence_contract.py` | Added | Static contract tests for accepted metadata invariants. |
| `.github/workflows/live-smoke-fast.yml` | Modified | Move from `ubuntu-latest` to stable self-hosted runner; first-step diagnostics. |
| `.github/workflows/ci-cd.yml` | Modified | Final verdict gate checks missing/invalid accepted metadata. |

## Evidence Matrix

| Requirement | Level | Evidence | Verification | Status | Gap |
|---|---|---|---|---|---|
| `R1` | MUST | `live-visual.spec.ts`, `live-integration.spec.ts` exact path extraction helpers | `npx tsc --noEmit --pretty false` | PASS | No helper unit test yet; reviewer recommends adding later. |
| `R2` | MUST | `assertCanvasState()` selector union and hard-fail branches | `npx tsc --noEmit --pretty false`; GPT reviewer PASS | PASS | Remote visual gate rerun pending commit/push. |
| `R3` | MUST | `_ACCEPTED_NEEDS_EVIDENCE_METADATA` eight-item map | `py -3 -m pytest scratch/test_accepted_needs_evidence_contract.py -q` = 9 passed | PASS | Expires 2026-06-10; owners must close/renew before then. |
| `R4` | MUST | `verdict.json` fields; `ci-cd.yml` final gate checks | Contract test + old artifact probe detected missing metadata list | PASS | Full CD rerun pending commit/push. |
| `R5` | MUST | `live-smoke-fast.yml` runner `[self-hosted, Linux, X64, stable-ci]`; diagnostics | Local real smoke script passed 8/8 with JSON_RESULT | PASS | Remote workflow_dispatch pending commit/push. |
| `R6` | MUST | ChatGPT final review gate | Final reviewer verdict PASS | PASS | GLM tool unavailable (`ProviderModelNotFoundError`), recorded as tooling gap. |

## Verification Log

| Command | CWD | Result | Summary |
|---|---|---|---|
| `py -3 -m pytest scratch/test_accepted_needs_evidence_contract.py -q` | repo root | 0 | 9 passed, 7 dependency warnings from `ezdxf`/`pyparsing`. |
| `py -3 -m py_compile scratch/test_live_file_open_artifacts.py scratch/test_accepted_needs_evidence_contract.py` | repo root | 0 | Python syntax OK. |
| `npx tsc --noEmit --pretty false` | `src/frontend` | 0 | TypeScript OK. |
| `git diff --check -- <changed files>` | repo root | 0 | No whitespace errors; CRLF warnings only. |
| `powershell -NoProfile -ExecutionPolicy Bypass -File scratch/live_smoke_fast.ps1 ...` | repo root | 0 | Real Cloud Run smoke passed 8/8; JSON_RESULT emitted. |
| ChatGPT reviewer final review | tool | PASS | No CRITICAL/WARNING defects. |

## Visual And Runtime Evidence

- Local real live smoke hit deployed Gateway/Frontend/RAG URLs and returned `Live smoke passed: 8 check(s)` with `JSON_RESULT_BEGIN` / `JSON_RESULT_END`.
- Remote Live Smoke Fast workflow evidence is not claimed yet; YAML change must be committed/pushed before `gh workflow run live-smoke-fast.yml --ref main` can verify the new self-hosted runner path.

## Known Risks

- The exact 401 filter intentionally under-suppresses generic 401 messages without endpoint path; this is safer than hiding unrelated auth failures.
- `pwsh` must exist on the stable self-hosted runner for `live_smoke_fast.ps1`; diagnostic step prints `pwsh_version` so missing tooling fails loudly.
- Accepted `NEEDS_EVIDENCE` entries expire on 2026-06-10 and will block if not closed or deliberately renewed.

## Unverified Items

- Remote `Live Smoke Fast` workflow_dispatch after commit/push.
- Full CD post-deploy rerun with new verdict metadata schema.
- Optional future helper unit tests for 401 exact path boundary cases.
