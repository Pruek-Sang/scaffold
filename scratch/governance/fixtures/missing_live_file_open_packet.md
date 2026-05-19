# Review Packet: Missing Live File Open

Status: draft
Phase: fixture
Worker: fixture
Date: 2026-05-19

## Task Identity

- Task: Missing file-open proof fixture
- Phase: fixture
- Worker: fixture
- Target subsystem: live acceptance documents export
- Worktree status summary: fixture only

## Authority References

- `AGENTS.md`
- `src/docs/testing/LIVE_ACCEPTANCE_TEST_PROTOCOL.md`

## Acceptance Contract

| ID | Level | Requirement |
|---|---|---|
| R1 | MUST | Prove live acceptance documents export. |

## Changed Files

| Path | Change type | Scope owner | Reason |
|---|---|---|---|
| fixture | add | documents | bad fixture |

## Evidence Matrix

| Requirement | Level | Evidence | Verification | Status | Gap |
|---|---|---|---|---|---|
| R1 | MUST | Live acceptance scenario matrix case baseline with project_id=proj-fixture, spec_id=spec-fixture, design_run_id=run-fixture, export_id=exp-fixture; screenshot proof; network HAR; user A/user B 403 forbidden | download 200 and content-type only | PASS | none |

## Verification Log

| Command | Cwd | Exit code | Summary |
|---|---|---:|---|
| `pytest scratch/test_live_artifact_smoke.py -v` | `D:\Linux_Work\SCAFFOLD` | 0 | Missing file-open proof by design |

## Visual And Runtime Evidence

- Screenshots: screenshot scratch/acceptance-runs/fixture/documents.png
- DOM assertions: document cards visible
- Network/API evidence: network HAR attached
- File-open/download evidence: download 200 with content-type only
- Logs: scratch/acceptance-runs/fixture/run.log

## Known Risks

- none

## Unverified Items

- none
