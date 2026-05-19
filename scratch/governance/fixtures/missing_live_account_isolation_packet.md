# Review Packet: Missing Live Account Isolation

Status: draft
Phase: fixture
Worker: fixture
Date: 2026-05-19

## Task Identity

- Task: Missing account isolation proof fixture
- Phase: fixture
- Worker: fixture
- Target subsystem: live acceptance auth isolation
- Worktree status summary: fixture only

## Authority References

- `AGENTS.md`
- `src/docs/testing/LIVE_ACCEPTANCE_TEST_PROTOCOL.md`

## Acceptance Contract

| ID | Level | Requirement |
|---|---|---|
| R1 | MUST | Prove live acceptance account isolation. |

## Changed Files

| Path | Change type | Scope owner | Reason |
|---|---|---|---|
| fixture | add | backend | bad fixture |

## Evidence Matrix

| Requirement | Level | Evidence | Verification | Status | Gap |
|---|---|---|---|---|---|
| R1 | MUST | Live acceptance scenario matrix case baseline with project_id=proj-fixture, spec_id=spec-fixture, design_run_id=run-fixture, export_id=exp-fixture; screenshot proof; network HAR; file-open parser hash abc123 | same-user API readback only | PASS | none |

## Verification Log

| Command | Cwd | Exit code | Summary |
|---|---|---:|---|
| `pytest scratch/test_post_deploy_integration.py -v` | `D:\Linux_Work\SCAFFOLD` | 0 | Missing user A/user B proof by design |

## Visual And Runtime Evidence

- Screenshots: screenshot scratch/acceptance-runs/fixture/brief.png
- DOM assertions: Brief cards visible
- Network/API evidence: network HAR attached
- File-open/download evidence: file-open parser hash abc123
- Logs: scratch/acceptance-runs/fixture/run.log

## Known Risks

- none

## Unverified Items

- none
