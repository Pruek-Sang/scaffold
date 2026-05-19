# Acceptance Contract: <task name>

Status: draft
Phase: <phase id or none>
Owner: <Cipher / worker>
Date: <YYYY-MM-DD>

## Authority References

- `AGENTS.md`
- `src/docs/governance/constitution.md`
- `src/docs/governance/skill.md`
- `<phase SPEC/PLAN path>`
- `<domain/API/UI contract path>`

## Scope

Allowed folders:

- `<path>`

Forbidden folders:

- `<path>`

## Requirements

| ID | Level | Requirement | Evidence required |
|---|---|---|---|
| R1 | MUST | <required behavior> | <test/log/screenshot/API/file proof> |
| R2 | MUST | <required behavior> | <test/log/screenshot/API/file proof> |
| R3 | SHOULD | <preferred behavior> | <test/log/screenshot/API/file proof> |

## Non-Goals

- NG1: <explicitly out of scope>

## Reviewer Focus

- <risk or edge case reviewer must check>

## Live Acceptance (Optional)

Use this section when the task touches Brief, Canvas, Documents, export/package,
or auth/account-isolation pipeline acceptance. Otherwise write `not required`.

- Live Acceptance Required: `<yes/no and why>`
- Protocol: `src/docs/testing/LIVE_ACCEPTANCE_TEST_PROTOCOL.md`
- Scenario Matrix: `<scenario ids or not required>`
- Data Lineage Required: `<project_id/spec_id/design_run_id/export_id or not applicable>`
- Evidence Required: `<screenshots/network/file-open/account-isolation proof>`
- Regression Scope: `<previously passing scenarios to rerun>`
- Hard Fail Rules: `<mock/bypass/200-only/assertion weakening rules>`

## Acceptance

This task is not ready for reviewer PASS until every `MUST` requirement has a
matching row in the review packet evidence matrix.
