# Phase 23.5 Plan v2 — Document/Test Hardening (Merged Track A + Track B)

**Status:** IN EXECUTION
**Date:** 2026-05-23
**Depends on:** Track A research + Track B research complete

## Executive Summary

Merged plan from two parallel research tracks. Focus: fix TD-016 XLSX inlineStr blocker, upgrade semantic tests to LOD 300 depth, enrich generators within current data constraints, add negative controls, deploy until post-test gates pass.

## Scope Control

### IN SCOPE (current phase):
1. **TD-016 XLSX inlineStr fix** — all 7 XLSX generators
2. **E5 AutoLISP layer alignment** — replace legacy layers with canonical
3. **S1 Pipe Layout basic upgrades** — title block, north arrow, scale bar
4. **XLSX semantic test upgrades** — cell type validation, data integrity
5. **Negative controls** — corrupt bytes, mojibake, wrong lineage
6. **Deploy + post-test evidence**

### OUT OF SCOPE (FUTURE — marked @future with rationale):
- A2 Elevations — no generator, needs wall face model
- A3/A4 Door/Window Schedules — needs Opening model
- A6 Building Sections — needs assembly/cut-plane model
- A7 Roof Plan — needs roof model
- C1 member tables (beam/column/slab) — needs civil calculator enrichment
- C3 Load Combinations — needs 6-combo calculation
- C4 Foundation Plan — needs column grid geometry
- E3 Lighting RCP — needs ceiling grid model
- E4 Receptacle Plan — needs device placement model
- E2 phase split — needs 1φ/3φ determination logic
- X2 Validation Report — needs validation engine integration
- X3 Site Plan — needs lot/setback model

## Waves

### Wave 1: TD-016 XLSX inlineStr Fix (P0 BLOCKER)
**Files to edit:**
- `src/backend/app/services/generators/boq_generator.py` — ensure numeric cells use proper data_type
- `src/backend/app/services/generators/schedule_generator.py` — same fix

**Root cause:** openpyxl writes cells with `ws.cell(value=...)` which defaults to shared strings. The `read-excel-file` (npm) library may misinterpret certain openpyxl output as `inlineStr`. Fix: ensure all numeric cells explicitly set `number_format` AND verify cells are not written as inline strings.

**Fix approach:**
1. Add a shared helper `_write_numeric_cell(ws, row, col, value, fmt)` that:
   - Sets `cell.value = value` (int/float, not str)
   - Sets `cell.number_format = fmt`
   - Verifies `cell.data_type == 'n'`
2. Replace all `ws.cell(row, col, value=numeric)` calls in boq + schedule generators
3. For string cells, use `ws.cell(row, col, value=str_val)` with explicit `data_type='s'`

**Tests to add:**
- `test_xlsx_content.py`: add `test_boq_numeric_cells_are_number_type` — opens XLSX, iterates qty/price cells, asserts `cell.data_type == 'n'`
- `test_xlsx_content.py`: add `test_boq_no_inline_str_cells` — asserts no cell has `data_type == 'inlineStr'`

### Wave 2: E5 AutoLISP Layer Alignment
**Files to edit:**
- `src/backend/app/services/generators/autolisp_generator.py`

**Fix:**
- Replace 5 legacy layers with 14 canonical layers from `drawing_conventions.py`
- `A-ROOM-TEXT` → `A-ROOM-NAME` (color 7, CONTINUOUS)
- `X-GRID` → `A-GRID` (color 4, CENTER)
- `X-NORTH` → `A-NORTH` (color 7, CONTINUOUS)
- Add missing: `A-DOOR`, `A-WINDOW`, `A-OPENING`, `A-ROOM-AREA`, `A-TEXT`, `A-GRID-IDEN`, `A-TITLE`, `A-ANNO-NOTE`, `X-SCAL-BAR`

**Test update:**
- Existing `test_dxf_content.py::test_legacy_layers_are_not_used` — verify AUTOLISP also doesn't use legacy layers
- Add `test_autolisp_uses_canonical_layers` to generators test

### Wave 3: S1 Pipe Layout Basic Upgrades
**Files to edit:**
- `src/backend/app/services/generators/pipe_layout_generator.py`

**Fix (minimal, no routed geometry):**
- Add title block with audit tag
- Add north arrow
- Add scale bar
- Add pipe diameter labels from sanitary calc data
- Add "Supply" / "Drainage" / "Vent" section labels

### Wave 4: Semantic Test Upgrades + Negative Controls
**Tests to add/update:**
- `test_xlsx_content.py`: upgrade with cell-type checks, no-empty-numeric, no-inlineStr
- Add `test_xlsx_cell_type_integrity.py`: dedicated test for TD-016 regression
- `test_pdf_content.py`: add assertions for title block, north arrow, scale bar presence
- Add negative control tests: corrupt bytes rejection, mojibake in XLSX cells

### Wave 5: Deploy + Evidence
- Push all changes
- Monitor CI
- Monitor CD
- Run post-deploy smoke
- Collect evidence packet

## Verification Commands

```powershell
# Local verification
py -3 -m ruff check src/backend/app
py -3 -m py_compile src/backend/app/services/generators/boq_generator.py
py -3 -m py_compile src/backend/app/services/generators/schedule_generator.py
py -3 -m py_compile src/backend/app/services/generators/autolisp_generator.py
py -3 -m py_compile src/backend/app/services/generators/pipe_layout_generator.py
py -3 -m pytest src/backend/tests/semantic/test_xlsx_content.py -v --tb=short
py -3 -m pytest src/backend/tests/test_generators.py -v --tb=short
py -3 -m pytest src/backend/tests --collect-only -q
```

## No-Mock / No-Fake / No-Regression Checklist

- [ ] No mock responses for live acceptance
- [ ] No placeholder pass
- [ ] No weakened assertions
- [ ] No broad skips
- [ ] Existing 170 golden tests still pass
- [ ] Existing semantic tests still pass
- [ ] XLSX inlineStr bug fixed (TD-016)
- [ ] All numeric cells verified as type 'n'
- [ ] No regression in PDF/DXF/ZIP generation
