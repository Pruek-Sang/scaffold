# Review Packet: Valid frontend fixture

Status: fixture
Phase: fixture
Worker: fixture
Date: 2026-05-18

## Task Identity

- Task: Brief UI smoke fixture
- Phase: fixture
- Worker: fixture
- Target subsystem: frontend
- Worktree status summary: fixture

## Authority References

- `AGENTS.md`
- `src/docs/governance/REVIEW_PACKET_CONTRACT.md`
- `.planning/templates/ACCEPTANCE_CONTRACT_TEMPLATE.md`

## Acceptance Contract

| ID | Level | Requirement |
|---|---|---|
| R1 | MUST | Brief page displays extracted mapping values. |

## Changed Files

| Path | Change type | Scope owner | Reason |
|---|---|---|---|
| `src/frontend/src/components/BriefMode/BriefChat.tsx` | modify | frontend | Render mapping cards. |

## Evidence Matrix

| Requirement | Level | Evidence | Verification | Status | Gap |
|---|---|---|---|---|---|
| R1 | MUST | `BriefChat.tsx` renders mapping cards | Playwright screenshot `scratch/brief-mode-smoke.png`; network trace shows `POST /api/v1/brief/turn` | PASS | none |

## Verification Log

| Command | Cwd | Exit code | Summary |
|---|---|---:|---|
| `npm run test -- BriefChat` | `D:\Linux_Work\SCAFFOLD\src\frontend` | 0 | Component test passed. |

## Visual And Runtime Evidence

- Screenshot: `scratch/brief-mode-smoke.png`
- DOM assertions: `2 floors`, `3 bedrooms`
- Network/API evidence: `POST /api/v1/brief/turn` 200

## Known Risks

- none

## Unverified Items

- none
