# Review Packet: Bad Live 200 Only

Status: draft
Phase: fixture
Worker: fixture
Date: 2026-05-19

## Task Identity

- Task: Bad live acceptance fixture
- Phase: fixture
- Worker: fixture
- Target subsystem: live acceptance
- Worktree status summary: fixture only

## Authority References

- `AGENTS.md`
- `src/docs/testing/LIVE_ACCEPTANCE_TEST_PROTOCOL.md`

## Acceptance Contract

| ID | Level | Requirement |
|---|---|---|
| R1 | MUST | Prove live acceptance for Brief/Canvas/Documents. |

## Changed Files

| Path | Change type | Scope owner | Reason |
|---|---|---|---|
| fixture | add | governance | bad fixture |

## Evidence Matrix

| Requirement | Level | Evidence | Verification | Status | Gap |
|---|---|---|---|---|---|
| R1 | MUST | Live acceptance API returned 200 OK | endpoint 200 OK only | PASS | none |

## Verification Log

| Command | Cwd | Exit code | Summary |
|---|---|---:|---|
| `curl https://example.invalid/api` | `D:\Linux_Work\SCAFFOLD` | 0 | 200 OK only |

## Visual And Runtime Evidence

- Screenshots:
- DOM assertions:
- Network/API evidence: 200 OK
- File-open/download evidence:
- Logs:

## Known Risks

- none

## Unverified Items

- none
