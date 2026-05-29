# Claude Web Handoff - SCAFFOLD CAD + Document Engineering Quality Gate

This handoff is designed for Claude Web sessions that do not have prior memory,
CLI context, or repo-local memories loaded. Paste this full prompt into Claude.

This is a docs-only task. Do not edit product code, tests, CI, generated
graph/chunk files, or evidence snapshots unless the user explicitly changes the
scope.

## Objective

Update and lock the SCAFFOLD acceptance-quality documentation so Phase 24 can
measure real quality, not shallow file-open success.

The current CAD handoff already focuses on CAD precision:

- exact scale ratio
- dimension correctness against source
- dimension count per drawing
- arrow/hash/DIMSTYLE proof
- layer lineweight
- title block schema
- `dim_source_map.json`
- `dim_id` XDATA
- BIM/PDF/DXF cross-artifact consistency

Extend that same fail-closed philosophy to document engineering quality:

- numeric correctness against source fields
- formula correctness in structural, electrical, plumbing, BOQ, and schedules
- cross-document consistency
- PDF layout quality that can be parsed or measured
- engineering validity checks, not keyword-only semantic checks
- clash and constructability checks where source data exists
- explicit `NEEDS_DATA` when the system lacks source data

## Why This Exists

Current live/file-open tests are useful but still mostly prove that artifacts
can be generated, opened, parsed, and contain expected domain words. That is not
enough for Phase 24 quality.

Examples of shallow success that must no longer be accepted as final quality:

- `LOAD-SCHEDULE` contains "phase" but does not prove load balance.
- PDF contains "voltage drop" but no route length exists, so no real VD can be
  computed.
- `STR-CALC` contains "beam" and "column" but does not prove concrete volume,
  rebar, tributary area, or load path.
- `BOQ` has totals but does not prove quantities match BIM/model source.
- `PIPE-LAYOUT` shows pipes but does not prove routing, slope, fixture
  connection, wet-area containment, or clash avoidance.
- DXF opens in ezdxf but does not prove scale, DIMSTYLE, lineweight, title
  block fields, or source-linked dimensions.

The documentation must force implementation and tests to prove quality from
source data through generated artifact and parser verdict.

## Non-Negotiable Rules

1. Do not weaken tests to pass.
2. Do not use mock data for live acceptance proof.
3. Do not add fake fields to satisfy a layout.
4. Do not add hidden text, invisible text, parser bait, or meaningless labels.
5. Do not claim LOD300, PASS, or PASS_WITH_EVIDENCE without source data,
   generator output, parser evidence, and live/post-deploy proof.
6. If source data is missing, status must be `NEEDS_DATA` with the exact missing
   source path, not PASS.
7. If the calculation can be derived from current source data, document the
   derivation and required parser proof.
8. If the calculation needs a missing model, document the missing model and
   keep it out of PASS scope.
9. `200 OK`, green CI, file-open parse, or keyword presence is not quality
   acceptance.
10. Fix source/model/generator logic when proof fails. Do not edit evidence
    files to create a pass.

## Required Reads

Read these before writing the doc patch:

- `D:\Linux_Work\SCAFFOLD\AGENTS.md`
- `D:\Linux_Work\SCAFFOLD\.planning\ROADMAP.md`
- `D:\Linux_Work\SCAFFOLD\.planning\STATE.md`
- `D:\Linux_Work\SCAFFOLD\src\docs\testing\SCAFFOLD_CAD_QUALITY_GATE.md`
- `D:\Linux_Work\SCAFFOLD\src\docs\testing\SCAFFOLD_DXF_TEST_AND_VERDICT_CONTRACT_v2.md`
- `D:\Linux_Work\SCAFFOLD\src\docs\BIM native Series\SCAFFOLD_DXF_COMPOSITION_SPEC_v2.md`
- `D:\Linux_Work\SCAFFOLD\src\docs\SCAFFOLD_DOCUMENT_DETAIL_SPECIFICATION.md`
- `D:\Linux_Work\SCAFFOLD\src\docs\SCAFFOLD_DOCUMENT_DETAIL_SPECIFICATION_PART2.md`
- `D:\Linux_Work\SCAFFOLD\src\docs\SCAFFOLD_GENERATOR_IMPLEMENTATION_GUIDE.md`
- `D:\Linux_Work\SCAFFOLD\src\docs\reference\SCAFFOLD_BIM_GEOMETRY_AND_DRAWING_CONVENTION.md`
- `D:\Linux_Work\SCAFFOLD\src\docs\reference\combined_edge_cases.md`
- `D:\Linux_Work\SCAFFOLD\src\docs\ARTIFACT_GOLDEN_TEST_STRATEGY.md`
- `D:\Linux_Work\SCAFFOLD\src\docs\ARTIFACT_GOLDEN_TEST_IMPLEMENTATION_REPORT.md`
- `D:\Linux_Work\SCAFFOLD\scratch\test_live_file_open_artifacts.py`
- `D:\Linux_Work\SCAFFOLD\src\backend\tests\helpers\document_semantic_expectations.py`

Use these current-state snapshots as evidence inputs, not permanent truth:

- `D:\Linux_Work\SCAFFOLD\scratch\cad-quality-current-state\cad_quality_current_state_audit.md`
- `D:\Linux_Work\SCAFFOLD\scratch\cad-quality-current-state\cad_one_house_reality_probe.md`
- `D:\Linux_Work\SCAFFOLD\scratch\cad-quality-current-state\test_coverage_gap_audit.md`
- `D:\Linux_Work\SCAFFOLD\scratch\cad-quality-current-state\layer_naming_mismatch.md`
- `D:\Linux_Work\SCAFFOLD\scratch\cad-quality-current-state\artifacts\probe-flr-plan-dxf.zip`

## Current Evidence Summary

The repo already has useful proof layers:

- live export/download/file-open harness for PDF, XLSX, DXF, LSP, and ZIP
- PDF text extraction and page-size checks
- XLSX workbook/header/metadata checks
- DXF parse checks for units/layers/text
- ZIP manifest and cover checks
- semantic expectation maps for many document codes
- generator guide that separates CURRENT, PRODUCT-FIX, and FUTURE/NEEDS_DATA
- golden artifact reports that mention formula and cross-artifact validation

But those are not yet enough for Phase 24 quality because many checks are still
semantic or shallow.

Known quality gaps to lock in docs:

| Area | Current status to document |
| --- | --- |
| numeric correctness against source fields | Partial. Need source-path -> output field -> expected value -> tolerance -> parser verdict. |
| formula correctness in STR/PUMP/BOQ/LOAD schedule | Needs dedicated proof by formula id, inputs, units, assumptions, result, and rounding. |
| cross-document consistency | Incomplete. Need BIM source -> PDF label -> XLSX value -> DXF entity -> ZIP manifest linkage. |
| PDF layout visual quality | Shallow. Need parser-readable layout proof such as table bbox, diagram entity count, page region, arrows, and overlap checks. |
| engineering validity | Partial. Need rule-based checks, not only words like footing/load/pump. |
| CAD exact quality | Weakest. Needs scale/DIMSTYLE/XDATA/lineweight/entity geometry as in CAD Quality Gate. |

## Required Doc Decisions To Lock

### 1. Document Quality Verdict Model

Define a common verdict schema for all generated artifacts:

```text
check_id
document_code
artifact_path
source_paths
expected
observed
tolerance
unit
parser
status
severity
evidence_artifact
needs_data_path
```

Allowed statuses:

- `PASS_WITH_EVIDENCE`
- `PASS_CURRENT_SHALLOW`
- `LOCAL_ONLY`
- `NEEDS_TEST_PROMOTION`
- `NEEDS_DATA`
- `NEEDS_IMPLEMENTATION`
- `FAIL_CONTRACT`

Rules:

- `PASS_WITH_EVIDENCE` requires source data, generated artifact, parser verdict,
  and live/post-deploy artifact proof.
- `PASS_CURRENT_SHALLOW` is allowed only for current descriptive checks such as
  "file opens" or "contains expected text"; it must not be confused with final
  quality.
- `NEEDS_DATA` must include the exact missing source model/path.
- `FAIL_CONTRACT` is required if the artifact claims a value that contradicts
  source data or standards.

### 2. Numeric Correctness Proof

For every document that contains numeric values, add a parser-readable proof
contract:

```text
Document | Output field | Source path | Formula id if any | Expected unit | Tolerance | Parser assertion | Live evidence
```

Minimum required scope:

- `OWNER-SUMMARY`: floor count, bedroom count, room count, usable area, lot
  area, budget.
- `FLR-PLAN-PDF`: room dimensions, overall dimensions, scale label.
- `FLR-PLAN-DXF`: dimension entities by `dim_id`, measured value, source map.
- `BOQ-*`: quantity, unit price, line total, section total, grand total.
- `LOAD-SCHEDULE`: connected load, demand load, current, breaker, wire size,
  phase assignment.
- `STR-CALC`: beam/column/slab/footing design values, loads, concrete volume,
  rebar quantities where source exists.
- `PUMP-CALC`: WSFU/DFU, tank volume, pump flow/head, pipe sizing where source
  exists.
- `PIPE-LAYOUT`: pipe diameter, slope, fixture connection count, route length
  only if route geometry exists.
- `A6/A7/C4/X3/X2`: section levels, roof slope, footing dimensions, setbacks,
  validation counts.

Do not allow "numeric-looking text exists" as proof.

### 3. Formula Correctness Proof

Document a formula trace schema:

```text
formula_id
standard_ref
input_terms[]
input_source_paths[]
assumptions[]
calculation_steps[]
rounding_policy
unit_policy
result
artifact_location
parser_assertion
```

The doc must require formula traces for:

- Electrical load schedule.
- Voltage drop only when route length/source geometry exists.
- Pump/tank/drainage calculation.
- Structural beam/column/slab/footing calculations.
- BOQ totals and quantity calculations.

If a formula depends on missing data, the generator must write
`NEEDS_DATA:<source_path>` or omit the claim according to the contract. It must
not invent values.

### 4. Electrical Quality Proof

Lock the exact rules for `LOAD-SCHEDULE`, SLD, electrical CAD, and related BOQ.

Required decisions:

```text
Rule | Required source data | Allowed derived defaults | Formula/proof | PASS condition | NEEDS_DATA condition
```

At minimum:

- service determination: 1ph vs 3ph from total demand threshold
- phase assignment: L1/L2/L3 only when service is 3ph
- phase balance: define max imbalance threshold, for example 10-15 percent
- connected load and demand load derivation
- current calculation with voltage and power factor assumptions
- breaker and wire-size selection from standard table
- conduit fill when wire bundle exists
- voltage drop:
  - PASS only with route length, voltage, current, conductor, conductor
    resistance, and allowed limit
  - `NEEDS_DATA` if route length is absent
- SLD consistency with load schedule circuit ids and panel ids
- electrical CAD consistency with circuit ids, fixture ids, panel refs, and
  home-run markers
- BOQ-ELEC quantity consistency with circuits, fixtures, devices, and panels

The doc must explicitly forbid fake VD values.

### 5. Structural / Civil Quality Proof

Lock proof rules for structural calculations, drawings, and BOQ.

At minimum:

- beam design rows must map to beam/member ids
- column design rows must map to column ids
- slab and footing rows must map to source geometry/member ids
- concrete volume formula must be traceable:
  - beam volume = width * depth * length
  - column volume = width * depth * height
  - slab volume = area * thickness
  - footing volume = plan area * depth
- rebar quantity must map to member design output where source exists
- C1/C2/C3/C4 must be consistent:
  - C1 member design ids
  - C2 rebar schedule ids
  - C3 load combinations
  - C4 footing/grid/member ids
- C4 footing count must match columns/footing source where applicable
- If member geometry or design data is missing, status is `NEEDS_DATA` or
  `NEEDS_IMPLEMENTATION`, not PASS.

### 6. Sanitary / Plumbing Quality Proof

Lock proof rules for sanitary drawings, schedules, pump calc, and BOQ.

At minimum:

- fixture count and fixture ids must match source rooms/fixtures.
- WSFU/DFU values must come from a table or documented assumption.
- pipe diameter and slope labels must be source-linked.
- drainage slope must be checked against configured rule/tolerance.
- pipe layout geometry must only be claimed if route segments exist.
- wet-area containment:
  - sanitary fixtures and drain points should be inside bathroom/wet-area rooms
    when room classification exists.
  - if room classification is absent, status is `NEEDS_DATA`.
- BOQ-SAN quantities must match fixture count and pipe route lengths where
  route geometry exists.

### 7. Clash / Constructability Proof

Create a separate "Constructability Quality Gate" section. It must be fail
closed and source-aware.

Required rule table:

```text
Rule id | Clash/coordination check | Required source data | Parser/geometric proof | PASS | NEEDS_DATA | FAIL_CONTRACT
```

Minimum checks:

- pipe/conduit route must not intersect column footprint unless sleeve/opening
  is explicitly modeled.
- pipe/conduit through beam requires sleeve/opening record and must satisfy the
  configured size/location rule.
- slab openings must maintain minimum distance from column face where slab and
  column geometry exists.
- electrical conduit and water/sanitary separation must be checked only when
  both route geometries exist.
- wet-area sanitary routes must be inside or connected to bathroom/wet-area
  zones where room classification exists.
- ceiling void/clear height must be checked only when floor-to-floor height,
  beam depth, ceiling void, and MEP route size exist.

If route geometry, member geometry, or room classification is missing, do not
fake the clash check. Emit `NEEDS_DATA` with exact missing path.

### 8. Cross-Document Consistency Proof

Define a cross-document join schema:

```text
entity_id
entity_type
source_path
source_value
pdf_document_code
pdf_location
xlsx_document_code
xlsx_cell
dxf_file
dxf_entity_handle
dxf_xdata_key
zip_manifest_path
status
```

Minimum joins:

- BIM room dimensions -> FLR-PLAN-PDF label -> FLR-PLAN-DXF dimension
  entity -> `dim_source_map.json`.
- BIM opening ids -> A1/A3/A4/DXF/BOQ-DW where opening source exists.
- electrical circuit ids -> LOAD-SCHEDULE -> SLD -> electrical CAD -> BOQ-ELEC.
- structural member ids -> STR-CALC -> REBAR-SCHEDULE -> C4/related CAD ->
  BOQ-CONC.
- plumbing fixture ids -> FIXTURE-SCHEDULE -> PIPE-LAYOUT -> PUMP-CALC ->
  BOQ-SAN.
- lot/site source -> X3 -> package manifest.
- validation rule ids -> X2 report -> review packet.

### 8A. Canonical Item Ledger And BOQ Downstream Rule

Add a first-class "Canonical Item Ledger" requirement. BOQ must not be a
separate estimate world. BOQ rows must be downstream from the same source
entities used by electrical, sanitary, civil/structural, CAD, schedules, and
equipment/device lists.

Required invariant:

```text
source model/equipment item -> discipline calculation/document -> CAD/PDF/XLSX
artifact -> BOQ item -> QuantityTrace -> ZIP/package manifest
```

Required ledger schema:

```text
item_id
item_type
discipline
source_table
source_id
source_path
equipment_catalog_id
room_id
floor_id
system_id
document_refs[]
cad_refs[]
boq_refs[]
quantity
unit
quantity_formula_id
source_status
```

Mandatory joins:

- Electrical:
  - circuit id, panel id, fixture/device id, wire/conduit item id.
  - `LOAD-SCHEDULE`, SLD, electrical CAD, equipment/device list, and
    `BOQ-ELEC` must reference the same ids.
  - BOQ wire/conduit quantity must come from route length when route geometry
    exists. If route length is missing, wire/conduit quantity must be
    `NEEDS_DATA` or clearly marked as an estimate according to the accepted
    contract; it must not be presented as verified.
- Sanitary:
  - fixture id, pipe segment id, valve/pump/tank id, system id.
  - `FIXTURE-SCHEDULE`, `PIPE-LAYOUT`, `PUMP-CALC`, sanitary CAD, and
    `BOQ-SAN` must reference the same ids.
  - Pipe quantity must come from route segments when available. Fixed DN labels
    or schematic zones are not enough for verified BOQ.
- Civil/Structural:
  - beam id, column id, slab id, footing id, rebar mark id, grid id.
  - `STR-CALC`, `REBAR-SCHEDULE`, C4/foundation drawing, structural CAD, and
    `BOQ-CONC` must reference the same ids.
  - Concrete and rebar BOQ quantities must be derived from member dimensions
    and member design outputs, not from unrelated heuristics.
- Architecture/openings:
  - room id, wall id, opening id, door/window type id.
  - A1/A3/A4/DXF/`BOQ-DW` must reference the same ids where opening source
    exists.
- Packages:
  - `manifest.json` must list document artifacts and, where applicable,
    ledger/verdict artifacts that prove the package was built from the same
    design run and item ledger.

Parser/live proof rules:

```text
Check | PASS condition | FAIL_CONTRACT | NEEDS_DATA
```

- BOQ row id exists in canonical ledger.
- BOQ quantity equals the source-derived quantity within tolerance.
- BOQ unit matches the source unit or documented unit conversion.
- BOQ discipline matches the source discipline.
- Every item shown in a discipline schedule/drawing that is billable appears in
  the corresponding BOQ, unless explicitly marked non-billable.
- Every BOQ item that claims verified quantity has at least one source artifact
  reference and one `QuantityTrace` reference.
- CAD item/device/member lists match BOQ item ids and schedule ids for the same
  design run.
- If a schedule/drawing contains an item but BOQ is missing it, status is
  `FAIL_CONTRACT`.
- If BOQ contains an item that has no source entity and no accepted assumption,
  status is `FAIL_CONTRACT`.
- If the source model required for a verified quantity does not exist, status is
  `NEEDS_DATA` with the exact missing source path.

Do not allow:

- fixed per-circuit wire lengths to count as verified BOQ unless the contract
  explicitly labels them as an estimate.
- BOQ quantities floored to `1` to hide missing or zero source quantities.
- CAD equipment/device symbols without matching schedule and BOQ ids.
- schedules/CAD/BOQ generated from separate logic with no shared item id.

### 9. PDF Layout Quality Proof

Do not rely only on extracted text. Add layout-level parser proof:

- page size and orientation
- title block/footer/header region
- table bounding boxes and minimum row count
- no overlapping text boxes for key tables
- diagram region has required vector/text elements, not only a paragraph
- arrows/leader lines where the document claims arrows
- scale bar or scale label where required
- font embedding and no mojibake
- critical text within page bounds

Use parser-readable proof where possible. If a visual-only rule cannot be
parsed reliably yet, mark it `NEEDS_TEST_PROMOTION` and specify the parser/tool
needed.

### 10. CAD Quality Must Stay Included

Keep all CAD Quality Gate decisions from the existing handoff:

- canonical layer names
- fixed-scale vs annotative DIMSTYLE decision
- `X-TBLK` title block schema
- E/S/C layer tables
- scale proof
- scale bar proof
- dimension count
- dimension value against `dim_source_map.json`
- `dim_id` XDATA
- DIMSTYLE lock
- arrow/hash marker proof
- lineweight
- cross-artifact BIM/PDF/DXF consistency
- post-deploy CAD quality verdict

Do not replace CAD quality with document quality. This task expands the quality
ceiling; it does not narrow it.

## Suggested Doc Files To Edit

Prefer a small number of explicit doc patches:

- `src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md`
- `src/docs/testing/SCAFFOLD_DOCUMENT_QUALITY_GATE.md` if a new doc is clearer
- `src/docs/SCAFFOLD_GENERATOR_IMPLEMENTATION_GUIDE.md`
- `src/docs/SCAFFOLD_DOCUMENT_DETAIL_SPECIFICATION.md`
- `src/docs/SCAFFOLD_DOCUMENT_DETAIL_SPECIFICATION_PART2.md`
- `src/docs/reference/SCAFFOLD_DEFINITION_OF_DONE_v1.1.md`
- `src/docs/reference/SCAFFOLD_BIM_GEOMETRY_AND_DRAWING_CONVENTION.md`

If you create a new doc, also add exact cross-reference text that must be added
to the older docs after approval.

Do not edit:

- product code
- tests
- CI workflow
- scratch current-state evidence snapshots
- generated graph/chunk outputs

## Required Claude Output

Return exactly these sections:

### 1. DOC_DECISION_TABLE

Include:

- CAD layer/DIMSTYLE/title-block decisions.
- Document Quality verdict schema.
- Numeric correctness proof schema.
- Formula trace schema.
- Cross-document join schema.
- Constructability/clash proof schema.

### 2. DOCUMENT_SCOPE_MATRIX

Use this table:

```text
Document | Quality claim | Source data required | Parser proof | Live/post-deploy proof | PASS condition | NEEDS_DATA condition
```

Cover at least:

- OWNER-SUMMARY
- FLR-PLAN-PDF
- FLR-PLAN-DXF
- STR-CALC
- PUMP-CALC
- SLD
- LOAD-SCHEDULE
- BOQ-ARCH
- BOQ-ELEC
- BOQ-SAN
- BOQ-CONC
- BOQ-DW
- PIPE-LAYOUT
- FIXTURE-SCHEDULE
- REBAR-SCHEDULE
- AUTOLISP
- A6
- A7
- C4
- X2
- X3
- owner.zip
- engineer.zip
- contractor.zip

### 3. DOC_PATCH_PLAN

File-by-file patch plan:

```text
File | Section to add/replace | Reason | Acceptance wording
```

### 4. ACCEPTANCE_MATRIX_DELTA

List:

- existing CAD rows affected
- new document-quality rows needed
- parser evidence required
- live/post-deploy artifact required
- final gate behavior

### 5. OPEN_QUESTIONS

Only include questions that block implementation. Each question must have 2-3
options and a recommended option.

Examples:

- Should Phase 24 use fixed-scale DIMSTYLE variants or annotative dimensions?
- What max phase imbalance should be accepted for residential 3ph load balance?
- Should voltage drop be `NEEDS_DATA` until route length exists, or should a
  documented route-length assumption be allowed? Recommended: `NEEDS_DATA`.
- Should route clash checking start with 2D plan intersection only, or require
  3D Z/elevation from day one?

### 6. FINAL_DOC_STATUS

Return one of:

- `DOC_READY_FOR_CIPHER`
- `NEEDS_OWNER_DECISION`
- `NEEDS_MORE_EVIDENCE`

Do not mark `DOC_READY_FOR_CIPHER` unless both CAD exact quality and document
engineering quality are unambiguous enough for Cipher to implement tests without
guessing.

## Reviewer Standard

Claude must treat this as a strict spec-lock task. The output should make it
impossible for Cipher to pass by:

- only opening files,
- only matching domain terms,
- only getting 200 OK,
- only generating pretty PDFs,
- only emitting CAD layers without source-linked geometry,
- or writing evidence after the fact.

The standard is:

```text
source exists -> generator uses it -> artifact exposes it -> parser verifies it -> live/post-deploy proof stores it
```

Anything less must be labeled shallow, local-only, or needs-data.
