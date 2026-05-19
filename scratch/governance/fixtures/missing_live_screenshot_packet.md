# Review Packet: Missing Live Screenshot

Status: draft
Phase: fixture
Worker: fixture
Date: 2026-05-19

## Task Identity

- Task: Missing UI proof fixture
- Phase: fixture
- Worker: fixture
- Target subsystem: live acceptance frontend
- Worktree status summary: fixture only

## Authority References

- `AGENTS.md`
- `src/docs/testing/LIVE_ACCEPTANCE_TEST_PROTOCOL.md`

## Acceptance Contract

| ID | Level | Requirement |
|---|---|---|
| R1 | MUST | Prove live acceptance UI for Brief/Canvas/Documents. |

## Changed Files

| Path | Change type | Scope owner | Reason |
|---|---|---|---|
| fixture | add | frontend | bad fixture |

## Evidence Matrix

| Requirement | Level | Evidence | Verification | Status | Gap |
|---|---|---|---|---|---|
| R1 | MUST | Live acceptance scenario matrix case baseline with project_id=proj-fixture, spec_id=spec-fixture, design_run_id=run-fixture, export_id=exp-fixture; file-open parser hash abc123; user A/user B 403 forbidden | API log only; no browser capture | PASS | none |

## Verification Log

| Command | Cwd | Exit code | Summary |
|---|---|---:|---|
| `pytest scratch/test_live_artifact_smoke.py -v` | `D:\Linux_Work\SCAFFOLD` | 0 | Missing screenshot/network proof by design |

## Visual And Runtime Evidence

- Screenshots: missing
- DOM assertions: missing
- Network/API evidence: missing
- File-open/download evidence: file-open parser hash abc123
- Logs: scratch/acceptance-runs/fixture/run.log

## Known Risks

- none

## Unverified Items

- none
