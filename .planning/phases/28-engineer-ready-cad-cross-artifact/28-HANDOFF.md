# Phase 28 HANDOFF

## Current Execution Checkpoint

- Wave `28-0` canonical contract and baseline inventory are complete.
- Wave `28-1` electrical calculation-authority slice is locally complete:
  calculator-owned compatibility projection, frozen-run evidence manifest,
  independent formula oracle, and document-model consumption are implemented.
- Wave `28-1` quantity authority is locally complete: cable quantities are
  route-derived, missing geometry remains `NEEDS_DATA`, and BOQ persistence no
  longer assigns arbitrary catalog/price sources.
- Wave `28-1` sanitary authority is locally complete: WSFU/DFU, pipe diameters,
  slopes, demand, tank, septic and pump values are calculator-owned; the route
  model performs topology/layout only. Legacy frozen profiles missing the
  riser field use a versioned, traceable compatibility projection.
- Wave `28-1` remains open only for structural authority and CI/DB evidence.
- Current sanitary regression evidence: `203 passed`; targeted Ruff and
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

Continue Wave 28-1 with structural authority. Move structural shared-value
ownership into the civil/structural calculator, attach a frozen evidence
manifest, add an independent oracle, and make reports/schedules consume the
resolved values without renderer defaults. Do not open Wave 28-2 until the
structural slice and DB-backed CI evidence close.

## Required Review Packet Fields

- changed files and allowed scope
- source ownership before/after
- targeted test commands and outputs
- semantic hashes before/after where behavior must be preserved
- reference/runtime data separation proof
- live test identity/project IDs and cleanup evidence
- DXF parser, visual, native AutoCAD and cross-artifact evidence
- explicit `PASS`, `FAIL`, or `NEEDS_EVIDENCE` per gate
