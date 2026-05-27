# Phase 23.7 Codex Stale Matrix Handoff

Date: 2026-05-27
Owner: Codex / Artesia
Status: HANDOFF_TO_CIPHER

## Why This Exists

Cipher's latest matrix is stale for items 1-4. It still says these items are `NEEDS_IMPLEMENTATION`:

1. `mapping.floor_count`
2. `A6` Building Sections
3. `A7` Roof Plan
4. `X3` Site Plan

Codex has now implemented local product-path fixes for these items. Cipher must re-read the changed files and verify current behavior before continuing. Do not re-implement these from scratch unless verification proves the implementation is wrong.

## Current Status

| Item | Previous Cipher Status | Current Codex Status | Required Next Proof |
|---|---|---|---|
| `mapping.floor_count` | `NEEDS_IMPLEMENTATION` | Implemented locally | Live brief mapping proof |
| `A6` Building Sections | `NEEDS_IMPLEMENTATION` | Source rows + export geometry path implemented locally | Live A6 generate/download/parser proof |
| `A7` Roof Plan | `NEEDS_IMPLEMENTATION` | Source rows + export geometry path implemented locally | Live A7 generate/download/parser proof |
| `X3` Site Plan | `NEEDS_IMPLEMENTATION` | Source rows + export geometry path implemented locally | Live X3 generate/download/parser proof |
| `owner.zip` top-level `manifest.json` | `NEEDS_IMPLEMENTATION` | Not touched | Implement and verify package artifact |
| `owner.zip/cover.pdf` | `NEEDS_IMPLEMENTATION` | Not touched | Implement and verify package artifact |
| `engineer.zip` download | `NEEDS_IMPLEMENTATION` | Not touched | Seed/role/live download proof |
| `contractor.zip` download after sign-off | `NEEDS_IMPLEMENTATION` | Not touched | Seed/sign-off/live download proof |

## Changed Files To Re-Read

- `src/ai/rag/brief_contract.py`
- `src/ai/nlp/spec_compiler.py`
- `src/backend/app/services/brief_materialization.py`
- `src/backend/app/services/exports.py`
- `src/backend/tests/unit/test_rag_brief_contract.py`
- `src/backend/tests/unit/test_spec_compiler.py`
- `src/backend/tests/unit/test_export_geometry_payload.py`
- `src/backend/tests/services/test_brief_materialization.py`

## Implementation Summary

### `mapping.floor_count`

`brief_contract.py` now uses a wider parser path for common Thai/English brief variants:

- `two-story`, `two story`, `2 floor`, `3 bedrooms`, `2 bathrooms`
- canonical post-deploy brief: `two-story detached house, 3 bedrooms, 2 bathrooms, facing north, 50 square wah lot, 2.5 million THB budget, solar-ready roof, 4 occupants, 1 parking space`

It also emits source fields used by the live file-open evidence check:

- `mapping.roof.type / roof_type`
- `mapping.roof.slope / roof_slope`
- `mapping.roof.material / roof_material`
- `mapping.structure.wall_layers`
- `mapping.structure.wall_thickness`
- `mapping.structure.floor_thickness`
- `mapping.site.lot_area / area_sqwah`
- `mapping.site.lot_width / lot_depth`
- `mapping.site.setback_front / setback_side / setback_rear`

### `SpecCompiler`

`spec_compiler.py` now preserves these user-provided sections into `spec_json`:

- `engineering`
- `structure`
- `roof`

This prevents brief mapping from losing A6/A7/X3 source fields before materialization.

### A6/A7/X3 Source Data

`brief_materialization.py` now creates preliminary DB geometry rows:

- A6: `SectionLineORM` rows `A-A` and `B-B`
- A7: `RoofPlane` row `R1` plus `RoofPlaneBoundaryVertex` rows
- X3: `SiteBoundaryVertex` rows from lot dimensions or derived from `square wah`

These rows are intentionally `status="preliminary"` and `source="ai"`. Do not claim `verified` or LOD 300 from this path.

### Export Geometry Path

`exports.py` now maps loaded DB geometry rows into `GeometryData` through `_geometry_payload_from_loaded_rows(...)`.

Before this fix, `_build_generator_input(...)` detected DB geometry but called `load_geometry(spec_json)`, so A6/A7/X3 generators still saw empty geometry. That was the key pipeline break.

## Commands Already Run Locally

```powershell
py -3 -m py_compile src\ai\rag\brief_contract.py src\ai\nlp\spec_compiler.py src\backend\app\services\brief_materialization.py src\backend\app\services\exports.py src\backend\tests\unit\test_export_geometry_payload.py
```

Result: pass.

```powershell
py -3 -m pytest src\backend\tests\unit\test_rag_brief_contract.py src\backend\tests\unit\test_spec_compiler.py src\backend\tests\unit\test_export_geometry_payload.py src\backend\tests\unit\test_brief_fixes.py src\backend\tests\unit\test_nlp_pipeline.py -q
```

Result: `106 passed`.

```powershell
py -3 -m pytest src\backend\tests\test_export_service.py src\backend\tests\services\test_brief_materialization.py src\backend\tests\geometry\test_db_to_dataclass_mapping.py src\backend\tests\geometry\test_construction_grade_guards.py -q
```

Result: `36 passed`.

```powershell
py -3 -m pytest src\backend\tests\semantic\test_geometry_document_content.py src\backend\tests\semantic\test_phase_23_6_contracts.py -q
```

Result: `60 passed`.

```powershell
py -3 -m pytest scratch\test_live_file_open_artifacts.py -q
```

Result: not runnable locally without live env. It failed at env guard because `LIVE_API_URL` is not set. This is not product proof failure; it means live proof must run in post-deploy/CD with the required environment.

## Required Cipher Re-Read

Before editing anything else, Cipher must re-read:

1. `AGENTS.md`
2. `.planning/phases/23-7-visual-live-gate-acceptance-lod/23-7-SPEC.md`
3. `.planning/phases/23-7-visual-live-gate-acceptance-lod/23-7-PLAN.md`
4. `.planning/phases/23-7-visual-live-gate-acceptance-lod/23-7-CODEX_STALE_MATRIX_HANDOFF.md`
5. `src/docs/testing/LIVE_ACCEPTANCE_TEST_PROTOCOL.md`
6. `src/docs/governance/REVIEW_PACKET_CONTRACT.md`
7. The changed files listed above

## Required Cipher Action

1. Pull/rebase the current Codex changes.
2. Re-run the local commands above.
3. Run post-deploy live file-open proof with `LIVE_API_URL` and `SCAFFOLD_POST_TEST` set.
4. If A6/A7/X3 still produce `NEEDS_EVIDENCE`, inspect live lineage:
   - brief response mapping
   - generated `ProjectSpec.spec_json`
   - `materialize_brief_to_rooms(...)`
   - DB rows in `bim.section_lines`, `bim.roof_planes`, `bim.roof_plane_boundary_vertices`, `bim.site_boundary_vertices`
   - `_build_generator_input(...)` geometry data
   - generated PDF parse output
5. Only after that, continue with the untouched package/access items:
   - `owner.zip` top-level `manifest.json`
   - `owner.zip/cover.pdf`
   - `engineer.zip` seed/download proof
   - `contractor.zip` seed + sign-off + download proof

## Hard Rules

- No mock.
- No fake PASS.
- No accepted `NEEDS_EVIDENCE` removal until live artifact evidence exists.
- Do not mark A6/A7/X3 as LOD 300 from this derived brief path.
- Derived brief geometry is `preliminary`, not `verified`.
- Do not rewrite tests to match broken behavior.
