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
- Wave `28-1` structural authority is locally implemented: room gravity loads,
  load combinations, preliminary column/footing basis and material values are
  calculator-owned; `STR-CALC` is display-only and rejects tampered evidence.
- Migration `028_structural_calculation_profile` stores the original profile
  JSON before applying missing structural defaults and restores the exact JSON
  on downgrade. Its transaction-backed PostgreSQL round-trip remains a CI/DB
  gate until executed against the disposable test database.
- Wave `28-1` remains open for DB-backed migration evidence and CI proof.
- Current structural/calculator/generator regression evidence: `492 passed`;
  targeted Ruff, Alembic single-head and `git diff --check` pass.
- Local source-model contract: `62 passed`.
- Local CAD generator/oracle contract: `46 passed`.
- DB-backed semantic DXF contract: `25` setup errors because local PostgreSQL
  was unavailable; these remain `NEEDS_EVIDENCE` and must execute in CI.
- Next code slice after the structural commit is Wave `28-2`: define and
  validate the shared DrawingSet contracts consumed by Canvas, PDF and DXF.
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

Close Wave 28-1 by executing the structural profile migration round-trip on the
disposable PostgreSQL test database and by preserving its CI evidence. Then
open Wave 28-2 with DrawingSet validation; do not claim DB or live PASS from
local parser-only evidence.

## Required Review Packet Fields

- changed files and allowed scope
- source ownership before/after
- targeted test commands and outputs
- semantic hashes before/after where behavior must be preserved
- reference/runtime data separation proof
- live test identity/project IDs and cleanup evidence
- DXF parser, visual, native AutoCAD and cross-artifact evidence
- explicit `PASS`, `FAIL`, or `NEEDS_EVIDENCE` per gate
