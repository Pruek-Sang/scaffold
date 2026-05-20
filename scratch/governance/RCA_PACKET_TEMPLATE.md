# SCAFFOLD RCA Packet

Use this packet before fixing CI/CD, Cloud Run, live acceptance, DB schema,
export/file, NLP/materialization, or Brief/Canvas/Documents runtime failures.

## Task Identity

- Task:
- Owner/Agent:
- Date:
- Workdir: `D:\Linux_Work\SCAFFOLD`
- Branch:
- Commit:
- Dirty tree summary:

## Trigger

- Trigger type: `CI_CD_FAIL | CD_SMOKE_FAIL | CLOUD_RUN_4XX_5XX | LIVE_ACCEPTANCE_FAIL | DB_SCHEMA_MISMATCH | EXPORT_FILE_FAIL | NLP_MATERIALIZATION_FAIL | FRONTEND_RUNTIME_FAIL | OTHER`
- Severity:
- Blocking gate:
- User-facing impact:

## Failure Evidence

- Run id / job id:
- Failing step:
- Failing command or request:
- Exact error snippet:

```text
paste exact log, stack trace, or response body here
```

## Environment Evidence

- Frontend URL:
- Gateway/RAG URL:
- Cloud Run revision:
- Database/migration head:
- Relevant env variable names only, no secret values:

## Suspect Path

- Suspect route/API:
- Suspect files/functions/migrations:
- Suspect data tables/columns:
- Suspect frontend pages/components:

## Hypotheses

| ID | Hypothesis | Evidence For | Evidence Against / Disproof Needed | Status |
|---|---|---|---|---|
| H1 |  |  |  | UNTESTED |
| H2 |  |  |  | UNTESTED |
| H3 |  |  |  | UNTESTED |

## Proposed Minimal Fix

- Proposed fix:
- Why this fixes the root cause, not only the symptom:
- Files expected to change:
- Files/systems to avoid touching:

## Regression Tests

- Targeted test command:
- Nearest backend regression:
- Nearest frontend/UI regression:
- Live acceptance command:
- CI/CD gate to watch:

## Evidence Gaps

- Missing logs:
- Missing DB/schema proof:
- Missing screenshot/network proof:
- Missing file-open proof:
- Missing auth/account isolation proof:

## Requested Codex RCA Output

Codex RCA must return only:

```text
VERDICT: ROOT_CAUSE_CONFIRMED | NEEDS_MORE_EVIDENCE | WRONG_HYPOTHESIS

PROVEN_ROOT_CAUSE:

DISPROVEN_HYPOTHESES:

EVIDENCE_USED:

FAIL_PATH:

MINIMAL_FIX:

REGRESSION_TESTS:

DO_NOT_TOUCH:

NEXT_COMMANDS:

CONFIDENCE:
```
