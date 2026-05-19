# Review Packet: <task name>

Status: draft
Phase: <phase id or none>
Worker: <agent/person>
Date: <YYYY-MM-DD>

## Task Identity

- Task:
- Phase:
- Worker:
- Target subsystem:
- Worktree status summary:

## Authority References

- `AGENTS.md`
- `src/docs/governance/REVIEW_PACKET_CONTRACT.md`
- `<acceptance contract path>`
- `<source docs read>`

## Acceptance Contract

| ID | Level | Requirement |
|---|---|---|
| R1 | MUST | <requirement> |
| R2 | MUST | <requirement> |

## Changed Files

| Path | Change type | Scope owner | Reason |
|---|---|---|---|
| `<path>` | add/modify/delete | frontend/backend/ai/db/docs/scratch | <why> |

## Evidence Matrix

| Requirement | Level | Evidence | Verification | Status | Gap |
|---|---|---|---|---|---|
| R1 | MUST | <file/function/route> | <command/log/screenshot/artifact> | PASS | none |
| R2 | MUST | <file/function/route> | <command/log/screenshot/artifact> | NEEDS_EVIDENCE | <missing proof> |

## Verification Log

| Command | Cwd | Exit code | Summary |
|---|---|---:|---|
| `<command>` | `<cwd>` | 0 | <key output> |

## Visual And Runtime Evidence

- Screenshots:
- DOM assertions:
- Network/API evidence:
- File-open/download evidence:
- Logs:

## Live Acceptance Evidence

Fill this section when the packet claims Brief, Canvas, Documents,
export/package, or auth/account-isolation pipeline acceptance. Otherwise write
`not applicable`.

| Scenario | project_id | spec_id | design_run_id | export_id | UI evidence | File-open evidence | Isolation evidence |
|---|---|---|---|---|---|---|---|
| `<case id>` | `<id/path>` | `<id/path>` | `<id/path>` | `<id/path>` | `<screenshot/network>` | `<parser/hash/download>` | `<user A/B proof>` |

## Known Risks

- <risk>

## Unverified Items

- <item or `none`>
