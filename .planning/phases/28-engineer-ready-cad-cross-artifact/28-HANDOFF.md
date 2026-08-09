# Phase 28 HANDOFF

## Current Execution Checkpoint

- Wave `28-0` canonical contract and baseline inventory are complete.
- Wave `28-1` electrical calculation-authority slice is locally complete:
  calculator-owned compatibility projection, frozen-run evidence manifest,
  independent formula oracle, and document-model consumption are implemented.
- Wave `28-1` remains open for quantity, sanitary, and structural authority.
- Known next defect: `design_runs.py` still creates electrical cable BOQ rows
  from a fixed `15 m` estimate instead of geometry-backed route length. It must
  be removed before Wave 28-1 can close.
- Current regression evidence for the electrical slice: `187 passed`; Ruff and
  `git diff --check` pass.
- Local source-model contract: `62 passed`.
- Local CAD generator/oracle contract: `46 passed`.
- DB-backed semantic DXF contract: `25` setup errors because local PostgreSQL
  was unavailable; these remain `NEEDS_EVIDENCE` and must execute in CI.
- Next code slice is Wave `28-1`: remove calculation ownership from
  `generators/electrical_models.py` without changing its semantic payload.
- Do not create another worktree. Continue in
  `D:\Linux_Work\SCAFFOLD_canvas_detail`.

Status: Wave 28-1 in progress.

## Context Receipt

```text
CONTEXT_RECEIPT
Phase: 28-engineer-ready-cad-cross-artifact
Worktree: D:\Linux_Work\SCAFFOLD_canvas_detail
Branch: codex/phase28-engineer-ready-cad
No new worktree: enforced
Primary guideline: Prototype/DRAFT   Guideline DXF for Autocad.md
No mock/skip/bypass/parser-only PASS: enforced
No DB migration without DB_GAP_CONFIRMED: enforced
Live test project isolation and exact-ID cleanup: enforced
```

## Resume Order

1. Read `28-SPEC.md`, `28-CONTEXT.md`, `28-PLAN.md`, and all inventories.
2. Confirm tracked tree is clean before each implementation slice.
3. Complete only one wave exit contract at a time.
4. Run targeted regression tests before broad tests.
5. Commit and push each accepted wave separately.
6. Inspect the exact CI/CD SHA and download evidence from deployed artifacts.
7. Do not mark Phase 28 complete until native AutoCAD and live gates pass.

## Current Code Slice

Continue Wave 28-1 with quantity authority. Replace the fixed cable quantity
path with traceable route-derived quantities, preserve explicit `NEEDS_DATA`
when geometry does not prove a route, and prevent duplicated architecture BOQ
rows. Then add sanitary and structural evidence before opening Wave 28-2.

## Required Review Packet Fields

- changed files and allowed scope
- source ownership before/after
- targeted test commands and outputs
- semantic hashes before/after where behavior must be preserved
- reference/runtime data separation proof
- live test identity/project IDs and cleanup evidence
- DXF parser, visual, native AutoCAD and cross-artifact evidence
- explicit `PASS`, `FAIL`, or `NEEDS_EVIDENCE` per gate
