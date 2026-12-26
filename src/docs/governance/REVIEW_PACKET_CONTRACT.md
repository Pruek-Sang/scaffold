# Review Packet Contract

Status: active governance contract.
Owner: Cipher / Artesia.
Applies to: every code or configuration deliverable in SCAFFOLD.

This contract turns prose plans into evidence a reviewer can verify. It does not
replace GSD, AGENTS.md, the subsystem playbook, or phase-specific contracts. It
binds those sources into one packet before GPT, GLM, Claude, or Cipher can mark a
deliverable as accepted.

## Source Hierarchy

The review packet must reference the current authority chain:

1. `AGENTS.md`
2. `src/docs/governance/constitution.md`
3. `src/docs/governance/skill.md`
4. Active GSD phase artifacts in `.planning/phases/<phase>/`
5. Relevant LLM Wiki contracts in `src/docs/50_LLM_WIKI/`
6. Relevant product/domain docs, especially BIM Native docs when behavior touches BIM

When these sources conflict, the higher-ranking project governance source wins.

## Required Sections

Every `REVIEW_PACKET.md` must include these sections with this exact intent:

| Section | Required content |
|---|---|
| `Task Identity` | Task name, phase, worker, timestamp, target subsystem, and worktree status summary. |
| `Authority References` | Exact docs/plans/contracts read, including paths. |
| `Acceptance Contract` | Numbered requirements such as `R1`, `R2`, `R3`; each marked `MUST`, `SHOULD`, or `NON_GOAL`. |
| `Changed Files` | Path, change type, owner scope, and reason. |
| `Evidence Matrix` | Requirement id mapped to code evidence, test/runtime evidence, status, and remaining gap. |
| `Verification Log` | Commands run, cwd, exit code, and concise output summary. |
| `Visual And Runtime Evidence` | Screenshot, DOM, network, API, file-open, or runtime artifact evidence where relevant. |
| `Known Risks` | Regressions, scope boundaries, external dependency risks, and reviewer focus areas. |
| `Unverified Items` | Anything not proven. Reviewers must treat these as blockers for PASS when tied to a MUST. |

## Evidence Matrix Format

Use this table shape unless a phase contract requires a richer format:

| Requirement | Level | Evidence | Verification | Status | Gap |
|---|---|---|---|---|---|
| `R1` | `MUST` | File/function/route/doc path | Command, screenshot, log, API response, or artifact path | `PASS` | `none` |
| `R2` | `MUST` | File/function/route/doc path | Missing live proof | `NEEDS_EVIDENCE` | Need deployed smoke log |

Allowed status values:

- `PASS`
- `FAIL`
- `NEEDS_EVIDENCE`
- `NOT_APPLICABLE`

## PASS Rules

A reviewer may return `PASS` only when all are true:

- Every `MUST` requirement has code evidence and verification evidence.
- No `MUST` requirement is `FAIL`, `NEEDS_EVIDENCE`, or unlisted.
- No unverified item contradicts a `MUST`.
- No secrets or credentials are present in the packet, logs, or screenshots.
- The changed-file scope matches the assigned subsystem scope.

## Evidence Requirements By Work Type

| Work type | Minimum evidence before PASS |
|---|---|
| Frontend/UI | Component or E2E test plus screenshot, DOM assertion, or network trace for the visible user flow. |
| Backend/API | Targeted tests plus auth/ownership/validation proof for protected resources. |
| AI/RAG | Real retrieval or real governance log; no fake chunks, fake citations, or simulated vector results. |
| Database | Migration up/down or schema verification plus row-count/constraint proof where applicable. |
| Documents/Exports | Content type, disposition, magic bytes or file-open proof, and project/spec linkage evidence. |
| Deploy/CI | Build/deploy log, health check, and rollback or dry-run evidence. |
| Governance/docs-only | Link validation or static review evidence; no runtime proof needed unless the doc claims runtime behavior. |

## Reviewer Verdict Contract

All review adapters must ask reviewers to answer with:

```text
VERDICT: PASS | FAIL | NEEDS_EVIDENCE

REQUIREMENT TRACE
R1: PASS/FAIL/NEEDS_EVIDENCE - evidence used
R2: PASS/FAIL/NEEDS_EVIDENCE - evidence used

BLOCKERS
- ...

FALSE PASS RISKS
- ...

REQUIRED NEXT EVIDENCE
- ...

SUMMARY
- ...
```

`NEEDS_EVIDENCE` is not a soft pass. It means the implementation may be correct,
but acceptance is blocked until the missing proof is supplied.

## Phase-Specific Contracts

Phase-specific contracts such as `wave_2_3_contract.json` remain valid. The
review packet must map each phase-specific requirement into the generic evidence
matrix so every reviewer sees the same acceptance surface.

## Strict live evidence

For live acceptance, supply runner-evidence.json with a run ID and revision matching the report. Supply fingerprint.json with the same commit, lineage.json with project, spec, design and applicable export IDs, and verdict.json with the final verdict. Reference the nonempty screenshot or HAR in the report. Redact personal information and credentials before storage.

The builder records the IDs under Task Identity as `project_id=…`, `spec_id=…`, `design_run_id=…` and `export_id=…`. Strict live review requires each applicable assignment in the report to match its named field in lineage.json. Repeated assignments must agree. The verdict and fingerprint must identify the same scenario.

For live documents, file-open-evidence.json records an array of objects with `export_id` and boolean `opened`. Include the lineage export. For account isolation, isolation_proof/cross_access_attempts.json records the denied requests as an array with `route` and numeric `status`. Store protected-resource attempts separately from successful owner controls. Review the authenticated actor and the expected denial status per route.

CI exercises the validator with temporary, offline Scenario A fixtures. A fixture result supplies no live or engineering approval. The existing historical packet stays unchanged.
