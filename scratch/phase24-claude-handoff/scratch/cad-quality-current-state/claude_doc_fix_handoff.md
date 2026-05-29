# Claude Doc-Fix Handoff - SCAFFOLD CAD Quality Gate

Use this handoff to lock the CAD Quality Gate specification before Cipher implements Phase 24 CAD quality. This is a docs-only task. Do not edit product code, tests, CI, generated graph/chunk files, or evidence snapshots.

If the task also includes document engineering quality, numeric correctness, formula proof, cross-document consistency, PDF layout quality, BOQ consistency, electrical load balance, voltage drop, structural quantities, or MEP/structure clash proof, use the expanded web-ready handoff instead:

`D:\Linux_Work\SCAFFOLD\scratch\cad-quality-current-state\claude_cad_and_document_quality_handoff.md`

## Objective

Lock the acceptance-quality details for one-house CAD/DXF proof so implementation cannot pass with shallow file-open evidence.

You must resolve and document:

1. Canonical layer names.
2. DIMSTYLE fixed-scale vs annotative decision.
3. `X-TBLK` title block schema.
4. Civil/Electrical/Sanitary layer table.
5. Exact parser-readable proof rules for one-house CAD artifacts.

## Required Reads

Read these first:

- `D:\Linux_Work\SCAFFOLD\AGENTS.md`
- `D:\Linux_Work\SCAFFOLD\src\docs\testing\SCAFFOLD_CAD_QUALITY_GATE.md`
- `D:\Linux_Work\SCAFFOLD\src\docs\testing\SCAFFOLD_DXF_TEST_AND_VERDICT_CONTRACT_v2.md`
- `D:\Linux_Work\SCAFFOLD\src\docs\BIM native Series\SCAFFOLD_DXF_COMPOSITION_SPEC_v2.md`
- `D:\Linux_Work\SCAFFOLD\src\docs\SCAFFOLD_DOCUMENT_DETAIL_SPECIFICATION.md`
- `D:\Linux_Work\SCAFFOLD\src\docs\SCAFFOLD_GENERATOR_IMPLEMENTATION_GUIDE.md`
- `D:\Linux_Work\SCAFFOLD\src\docs\reference\SCAFFOLD_BIM_GEOMETRY_AND_DRAWING_CONVENTION.md`

Use these evidence snapshots as current-state inputs, not as permanent truth:

- `D:\Linux_Work\SCAFFOLD\scratch\cad-quality-current-state\cad_quality_current_state_audit.md`
- `D:\Linux_Work\SCAFFOLD\scratch\cad-quality-current-state\cad_one_house_reality_probe.md`
- `D:\Linux_Work\SCAFFOLD\scratch\cad-quality-current-state\layer_naming_mismatch.md`
- `D:\Linux_Work\SCAFFOLD\scratch\cad-quality-current-state\artifacts\probe-flr-plan-dxf.zip` if present.

If you change any CAD quality doc significantly, note that graph/chunk regeneration must happen after your doc patch, not during this task.

## Current Evidence Summary

The current DXF generator can produce a per-floor ZIP with `manifest.json`, R2010 DXF, millimeter units, dimensions, a title block, and a scale bar. That is shallow proof only.

The current probe found these gaps:

- `DIMENSION` entities use DIMSTYLE `Standard`, not locked `SCAFFOLD-DIM-*`.
- `DIMENSION` entities have no `dim_id` XDATA.
- There is no `dim_source_map.json`.
- Layers have `lineweight=-3` and `$LWDISPLAY=0`; lineweights are not enforced.
- Title block is 6 text rows on `A-TITLE`, not 10 parser-readable fields and not `X-TBLK`.
- No paperspace viewport exists, so `scale viewport == label` is not provable.
- Site boundary, roof, and footing source data can be mapped/provided but are not emitted into the current FLR-PLAN-DXF.
- `E-LITE`, `E-POWR`, `S-PIPE-CW`, `S-PIPE-DR` are emitted by generator contributors but are missing from `drawing_conventions.py` and the current validator set.
- Current validators include older or different names such as `E-LIGHT`, `E-POWER`, `S-PIPE`, `X-SITE`, `X-ROOF`, and civil layers that are not consistently aligned with the generator/doc contract.

## Required Decisions To Lock

### 1. Canonical Layer Names

Produce a canonical layer decision table. It must explicitly say whether each name is canonical, legacy alias, forbidden, or migration-only:

- Architecture: `A-WALL`, `A-DOOR`, `A-WINDOW`, `A-OPENING`, `A-ROOM-AREA`, `A-ROOM-NAME`, `A-TEXT`, `A-DIMS`, `A-GRID`, `A-GRID-IDEN`, `A-NORTH`, `A-TITLE`, `A-ANNO-NOTE`, `A-ANNO`
- Electrical candidates: `E-LITE`, `E-POWR`, `E-CIRC`, `E-LITE-CIRC`, `E-LITE-SWIT`, `E-POWR-CIRC`, `E-LIGHT`, `E-POWER`, `E-PANEL`, `E-TEXT`, `E-DIMS`
- Sanitary candidates: `S-PIPE-CW`, `S-PIPE-DR`, `S-PIPE-VT`, `S-FIXT`, `S-PIPE`, `S-VENT`, `S-TEXT`, `S-DIMS`
- Civil/site/roof candidates: `C-COL`, `C-FOOT`, `C-BEAM`, `C-DIMS`, `C-TEXT`, `X-SITE`, `X-ROOF`, `X-ROAD`, `X-DIMS`, `X-TEXT`
- Sheet/meta: `X-TBLK`, `X-SCAL-BAR`, `DEFPOINTS`

For each canonical layer, specify:

```text
Layer | Discipline | Purpose | Color | Linetype | Lineweight | Required in which artifacts | Parser proof
```

The table must be specific enough for `drawing_conventions.py`, `format_validators.py`, `cad_quality.py`, and DXF generators to use the same names without interpretation.

### 2. DIMSTYLE Decision

Resolve the current ambiguity around fixed-scale vs annotative dimension styles.

Choose exactly one implementation model for Phase 24:

- Fixed-scale DIMSTYLE variants; or
- Annotative DIMSTYLEs.

For the chosen model, document:

```text
DIMSTYLE name | Used by | Allowed scales | DIMTXT | DIMASZ | DIMEXO | DIMEXE | DIMDEC | DIMBLK | DIMSCALE/annotation behavior | Parser assertion
```

You must state whether names are exactly `SCAFFOLD-DIM-PLAN`, `SCAFFOLD-DIM-ELEV`, `SCAFFOLD-DIM-DETAIL`, or whether scale-specific suffixes are required. Do not leave "OR use annotation-scale" ambiguity in the final acceptance text.

### 3. X-TBLK Title Block Schema

Define the parser-readable title block schema for one-house CAD sheets.

Required output:

```text
Field tag | Label | Source path | Required? | Example | Parser assertion
```

At minimum decide fields for:

- project_name
- project_code
- sheet_code
- sheet_title
- scale
- drawing_status
- source_status
- spec_version
- design_run_id
- export_id
- generated_at
- audit_tag

Decide whether the implementation must use `ATTRIB` inside an `X-TBLK` block, MTEXT with field tags, or both. The parser must not rely on human-only title text.

### 4. Civil/Electrical/Sanitary Layer Detail

The previous CAD quality doc is strong on core quality concepts but still too loose for a full one-house combined CAD proof.

Add or lock details for:

- Electrical fixture layer vs circuit/home-run layer.
- Circuit id, panel reference, home-run marker, wire size label, and line type proof.
- Sanitary cold water, drainage, vent, fixture connection, pipe diameter, and slope label proof.
- Civil/structural/site layers for columns, footings, beams, grids, site boundary, setbacks, road, and roof.
- Whether roof/site/footing must appear in FLR-PLAN-DXF, separate A7/X3/C4 DXF, or both.

Each row must say whether source data is required for PASS, or whether missing source data must produce `NEEDS_DATA`.

### 5. Exact Proof Rules For One-House CAD

Add an explicit "one-house CAD quality proof" section with parser-readable requirements:

```text
Artifact | Required files | Required layers | Required entity counts | Source data needed | Parser proof | Live proof artifact
```

It must cover at least:

- `FLR-PLAN-DXF` per-floor ZIP.
- `manifest.json`.
- `dim_source_map.json` per floor.
- A1 floor plan dimensions.
- Electrical symbols/circuits if source data exists.
- Sanitary pipes/fixtures if source data exists.
- Civil/site/roof artifacts and whether they belong to FLR-PLAN-DXF, A7, X3, C4, or package-level CAD.
- Cross-artifact BIM -> DXF -> PDF proof by `dim_id`.

Clarify the difference between:

- `PASS_WITH_EVIDENCE`
- `PASS_CURRENT_SHALLOW`
- `LOCAL_ONLY`
- `NEEDS_TEST_PROMOTION`
- `NEEDS_DATA`
- `NEEDS_IMPLEMENTATION`
- `FAIL_CONTRACT`

Do not allow "file opens", "200 OK", or "has a layer" to count as final CAD quality acceptance.

## Suggested Doc Files To Edit

Prefer minimal doc changes in these files:

- `src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md`
- `src/docs/testing/SCAFFOLD_DXF_TEST_AND_VERDICT_CONTRACT_v2.md`
- `src/docs/BIM native Series/SCAFFOLD_DXF_COMPOSITION_SPEC_v2.md`
- `src/docs/SCAFFOLD_DOCUMENT_DETAIL_SPECIFICATION.md`
- `src/docs/SCAFFOLD_GENERATOR_IMPLEMENTATION_GUIDE.md`
- `src/docs/reference/SCAFFOLD_BIM_GEOMETRY_AND_DRAWING_CONVENTION.md`

Do not edit:

- product code
- tests
- CI workflow
- scratch evidence snapshots except to add your own doc-review notes
- generated graph/chunk outputs

## Required Claude Output

Return:

1. `DOC_DECISION_TABLE`
   - Canonical layer decision.
   - DIMSTYLE decision.
   - X-TBLK schema decision.

2. `DOC_PATCH_PLAN`
   - File-by-file doc changes.
   - Which sections to add/replace.

3. `ACCEPTANCE_MATRIX_DELTA`
   - Existing row numbers affected.
   - New rows if needed.
   - Exact parser/live proof wording.

4. `OPEN_QUESTIONS`
   - Only questions that block implementation.
   - Each question must have 2-3 concrete options and a recommended option.

5. `FINAL_DOC_STATUS`
   - `DOC_READY_FOR_CIPHER`
   - `NEEDS_OWNER_DECISION`
   - `NEEDS_MORE_EVIDENCE`

Do not mark `DOC_READY_FOR_CIPHER` unless layer names, DIMSTYLE model, title block schema, E/S/C layer details, and one-house proof rules are all unambiguous.
