# Review Packet: Live Brief Canvas Documents Acceptance

Status: draft
Phase: fixture
Worker: fixture
Date: 2026-05-19

## Task Identity

- Task: Live acceptance fixture for Brief/Canvas/Documents/export/auth
- Phase: fixture
- Worker: fixture
- Target subsystem: live acceptance
- Worktree status summary: fixture only

## Authority References

- `AGENTS.md`
- `src/docs/testing/LIVE_ACCEPTANCE_TEST_PROTOCOL.md`
- `src/docs/governance/REVIEW_PACKET_CONTRACT.md`

## Acceptance Contract

| ID | Level | Requirement |
|---|---|---|
| R1 | MUST | Prove live acceptance data lineage for Brief/Canvas/Documents. |
| R2 | MUST | Prove UI, file-open, and account isolation evidence. |

## Changed Files

| Path | Change type | Scope owner | Reason |
|---|---|---|---|
| fixture | add | governance | validator fixture |

## Evidence Matrix

| Requirement | Level | Evidence | Verification | Status | Gap |
|---|---|---|---|---|---|
| R1 | MUST | Live acceptance scenario matrix case baseline with project_id=proj-fixture, spec_id=spec-fixture, design_run_id=run-fixture, export_id=exp-fixture | API response and network HAR at scratch/acceptance-runs/fixture/network.har | PASS | none |
| R2 | MUST | Screenshot proof, file-open proof, and user A/user B isolation | screenshot scratch/acceptance-runs/fixture/brief.png; parser file-open PDF/XLSX/DXF opened successfully with hash abc123; user A/user B cross-user download blocked with 403 forbidden | PASS | none |

## Verification Log

| Command | Cwd | Exit code | Summary |
|---|---|---:|---|
| `pytest scratch/test_live_artifact_smoke.py -v` | `D:\Linux_Work\SCAFFOLD` | 0 | Live acceptance fixture command row; scenario matrix, network, file-open, and isolation evidence attached. |

## Visual And Runtime Evidence

- Screenshots: scratch/acceptance-runs/fixture/brief.png, scratch/acceptance-runs/fixture/canvas.png, scratch/acceptance-runs/fixture/documents.png
- DOM assertions: Brief chat cards visible for baseline scenario
- Network/API evidence: scratch/acceptance-runs/fixture/network.har includes `/api/v1/brief/projects/proj-fixture/turns`
- File-open/download evidence: file-open PDF/XLSX/DXF opened successfully; parser hash abc123
- Logs: scratch/acceptance-runs/fixture/run.log

## Live Acceptance Evidence

| Scenario | project_id | spec_id | design_run_id | export_id | UI evidence | File-open evidence | Isolation evidence |
|---|---|---|---|---|---|---|---|
| baseline | project_id=proj-fixture | spec_id=spec-fixture | design_run_id=run-fixture | export_id=exp-fixture | screenshot and network HAR | file-open parser hash abc123 | user A/user B 403 forbidden |

## Known Risks

- none

## Unverified Items

- none
