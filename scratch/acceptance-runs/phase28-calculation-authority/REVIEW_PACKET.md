# Phase 28 Calculation Authority Review Packet

## Task Identity

- Phase: `28-engineer-ready-cad-cross-artifact`, Wave `28-1`
- Worker: Codex / Artesia
- Target: calculator authority and renderer consumption boundaries
- Worktree: `D:\Linux_Work\SCAFFOLD_canvas_detail`
- Branch: `codex/phase28-engineer-ready-cad`
- Status: electrical, quantity and sanitary locally verified; structural,
  DB-backed CI, native AutoCAD and live proof remain open

## Authority References

- `AGENTS.md`
- `.planning/phases/28-engineer-ready-cad-cross-artifact/28-SPEC.md`
- `.planning/phases/28-engineer-ready-cad-cross-artifact/28-PLAN.md`
- `src/docs/testing/LIVE_ACCEPTANCE_TEST_PROTOCOL.md`
- `src/docs/governance/REVIEW_PACKET_CONTRACT.md`
- `src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md`
- Obsidian `Prototype/DRAFT   Guideline DXF for Autocad.md`

## Acceptance Contract

- `R1 MUST`: document and drawing renderers do not own engineering formulas.
- `R2 MUST`: sanitary shared values come from calculator/profile inputs and a
  frozen calculation evidence manifest.
- `R3 MUST`: an independent oracle detects fixture, demand, pump, slope and
  legacy-riser tampering even when the manifest hash is recomputed.
- `R4 MUST`: legacy design runs missing the new riser field remain executable
  through an explicit versioned compatibility projection.
- `R5 MUST`: no reference image number or geometry becomes runtime data.
- `R6 MUST`: live tests use isolated throwaway projects and exact-ID cleanup;
  project `7eff304a-affb-4c7e-b2db-300335f36575` is regression-read-only.
- `R7 NON_GOAL`: this packet does not certify native AutoCAD or production live
  acceptance.

## Changed Files

| Path | Change | Owner scope | Reason |
|---|---|---|---|
| `src/backend/app/services/calculators/sanitary_document.py` | new | sanitary calculator | validate/freeze shared values and emit independently verifiable evidence |
| `src/backend/app/services/calculators/orchestrator.py` | modified | sanitary calculator | expose complete route constraints from the frozen design basis |
| `src/backend/app/services/design_runs.py` | modified | design-run materialization | attach and verify sanitary evidence before persistence |
| `src/backend/app/services/generators/sanitary_route_model.py` | refactored | sanitary drawing model | remove numeric defaults/recalculation; retain topology and deterministic geometry only |
| `src/backend/app/services/mep_design_basis.py` | modified | frozen MEP profile | add explicit residential riser supply field for new runs |
| `src/backend/tests/**` named in the commit | modified | regression evidence | test authority, variation, tampering and legacy compatibility |

## Source Ownership Before And After

- Before: `sanitary_route_model.py` contained fixture WSFU/DFU, pipe diameter,
  slope and riser defaults and could derive fixtures directly from room names.
- After: `sanitary_document.py` validates calculator/profile outputs and writes
  `scaffold.calculation_evidence_manifest/1`; route model input is fail-closed
  when calculator-owned fixtures or constraints are absent.
- Geometry synthesis remains explicitly `derived_preliminary`; it does not
  claim clash detection or construction-grade routing.

## Evidence Matrix

| Requirement | Level | Evidence | Verification | Status | Gap |
|---|---|---|---|---|---|
| `R1` | MUST | calculator module plus fail-closed route model | generator/MEP/route regression suite | PASS | none locally |
| `R2` | MUST | sanitary evidence manifest with frozen profile inputs | independent formula tests | PASS | DB/live pending |
| `R3` | MUST | manifest verifier recomputes values and route constraints | tamper tests with recomputed hash | PASS | none locally |
| `R4` | MUST | `riser-supply-compatibility/1` projection | legacy frozen-profile regression test | PASS | deployed old-project regression pending |
| `R5` | MUST | no reference values imported by runtime modules | source review and two-input variation tests | PASS | final cross-artifact scan pending |
| `R6` | MUST | Phase 28 spec and live protocol | no live run in this slice | NEEDS_EVIDENCE | execute after deploy with exact cleanup proof |

## Verification Log

- `py -3 -m pytest -q src/backend/tests/test_generators.py src/backend/tests/unit/test_phase27g_mep_contract.py src/backend/tests/services/test_phase28_calculation_evidence.py src/backend/tests/services/test_phase27_sanitary_route_model.py src/backend/tests/calculators/test_sanitary.py`
  - cwd: `D:\Linux_Work\SCAFFOLD_canvas_detail`
  - exit: `0`
  - result: `203 passed`
- Targeted Ruff over all sanitary runtime/tests: exit `0`, all checks passed.
- `git diff --check`: exit `0`.

## Visual And Runtime Evidence

- This wave verifies model/evidence authority, not visual quality.
- PDF/DXF rendering, native AutoCAD and deployed Preview/Download evidence are
  later hard gates and are not inferred from these unit tests.

## Known Risks

- Local PostgreSQL is unavailable, so DB-backed test bodies have not executed.
- Structural formula authority remains open and blocks Wave 28-1 completion.
- Preliminary sanitary route geometry does not prove cross-discipline clashes.
- New evidence must be exercised against a fresh deployed run and the existing
  project regression target without mutating user-owned data.

## Unverified Items

- CI PostgreSQL persistence and readback.
- Deployed old-project Run Design regression.
- Canvas/PDF/XLSX/DXF parity for the same design run/export.
- Native AutoCAD open/audit/save/reopen.

## Previously Closed Quantity Scope

- Runtime `civil` inputs survive Spec compilation and reach calculators.
- Persisted all-floor room inventories are not multiplied by floor count.
- Electrical conductor inventory uses three conductors for 1-phase branches
  and five for 3-phase branches, including protective earth.
- Cable quantities derive from persisted/derived route length, conductor count
  and the versioned waste factor. Missing routes remain `NEEDS_DATA`.
- Floor finish and slab quantities have calculator-owned evidence entries,
  source references, independent recomputation and anti-tamper hashes.
- BOQ persistence no longer assigns a sentinel room or fixed 15 m cable length.
- BOQ persistence no longer borrows or creates global catalog entries and no
  longer selects an arbitrary active price book.

## DB_GAP_CONFIRMED

`bim.boq_items.catalog_entry_id NOT NULL` could not represent a calculated
quantity awaiting exact product selection. Migration
`027_boq_catalog_selection_optional` relaxes only that constraint. It deletes
no rows, keeps the foreign key for selected products and makes downgrade fail
closed while unresolved rows exist.

Offline migration SQL:

```sql
ALTER TABLE bim.boq_items ALTER COLUMN catalog_entry_id DROP NOT NULL;
```

Alembic reports one head:
`027_boq_catalog_selection_optional`.

## Previous Quantity Verification

- Ruff on all changed Python and migration files: PASS.
- Python compilation on runtime, evidence and migration modules: PASS.
- Focused calculation/design-run tests: `24 passed`.
- Calculator + Phase 27G + design-run regression after exact-catalog
  hardening: `471 passed`.
- Catalog/price DB suite: `35 setup errors` because local PostgreSQL refused
  the connection (`WinError 1225`). No test body ran, so these are not claimed
  as PASS. CI must execute them against its real PostgreSQL service.
- Alembic offline upgrade from revision 026 to 027: PASS.
- `git diff --check`: PASS.

## Non-Claims

- This packet does not claim Phase 28 complete.
- This packet does not claim production/live PASS.
- This packet does not certify price completeness where no exact catalog code
  or price book was selected.
- Native AutoCAD, cross-artifact and deployed user-journey proof remain later
  hard gates.
