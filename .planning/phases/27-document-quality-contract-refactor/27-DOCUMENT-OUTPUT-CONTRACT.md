# Phase 27 DOCUMENT OUTPUT CONTRACT

Status: DRAFT / companion to `27-PLAN.md`.

## Purpose

This file merges the Phase 27 minimal-impact refactor plan with the detailed
document-quality requirements. It is the implementation contract for "what good
means" per file family.

The contract is:

```text
openable
-> readable
-> inspectable
-> domain-correct
-> cross-document-consistent
-> live post-deploy proven
```

## Minimal-Impact Architecture

Do not start by rewriting the public export pipeline. Preserve the existing
surface while adding source-consistency layers.

Keep initially:

- `generate_all`
- current download/export APIs
- Documents UI flow
- existing `GeneratorInput` fields: `rooms`, `calc_results`, `boq_items`,
  `spec_json`, `geometry_data`, `dxf_composition`

Add backward-compatible layers:

- `DocumentQualityContract`: one registry for backend, frontend, tests, live
  gates, and review packets.
- `HouseSourceLedger`: service-layer source of truth assembled from existing
  DB/spec/runtime data.
- `HouseManifest`: package-level proof that every file belongs to the same
  project/spec/design_run/source ledger.

## DB Rule

Phase 27 is not DB-first.

Start with a service-layer ledger builder using existing data. Open a DB
migration only when the current tables cannot express a required source fact and
the worker has documented:

```text
DB_GAP_CONFIRMED
- missing source fact
- required document/oracle
- current tables checked
- fallback rejected
- proposed migration
- rollback plan
```

## Minimum Source Ledgers

| Ledger | Required minimum fields | Primary consumers |
|---|---|---|
| `ArchitectureLedger` | floor id, room id, room name/type, area, dimensions, walls, openings, door/window ids, source ids | `FLR-PLAN-PDF`, `FLR-PLAN-DXF`, `BOQ-ARCH`, `BOQ-DW`, `AUTOLISP`, manifest |
| `ElectricalLedger` | service type, meter, main breaker, panel id, circuit id, load description, VA/W, current, phase, breaker, wire, conduit, grounding/ELCB/VD where supported, source ids | `SLD`, `LOAD-SCHEDULE`, `BOQ-ELEC`, electrical CAD/LSP overlays |
| `SanitaryLedger` | fixture id/type/room/floor, supply/drain/vent route, diameter, slope, riser/main stack, cleanout, WSFU/DFU, pump/tank demand, source ids | `PIPE-LAYOUT`, `FIXTURE-SCHEDULE`, `PUMP-CALC`, `BOQ-SAN`, sanitary CAD/LSP overlays |
| `StructuralLedger` | grid/member/footing id, floor, dimensions, material/grade, load assumptions, rebar mark, dia, length, quantity, unit weight, actual weight, concrete volume, source ids | `STR-CALC`, `REBAR-SCHEDULE`, `BOQ-CONC`, structural reference layers |
| `BOQLedger` | item id, discipline, catalog/source item, source ids, quantity trace, unit, unit price, price source status, amount | all `BOQ-*`, manifest, X2/validation |
| `HouseManifest` | project id, spec id, design_run id, ledger version, doc code, export id, file hash, format, discipline, source status | package proof, preview, live acceptance |

## Shared Output Rules

All documents:

- must include project/spec/design_run lineage in metadata or visible audit area
- must expose source status: `verified`, `preliminary`, `needs_data`,
  `no_price_source`, or `needs_implementation`
- must not hide missing source data behind generic text
- must not pass with file size, HTTP 200, or parser-only evidence
- must have preview and download tied to the same `export_id`

PDF:

- white or print-safe background, black/dark readable text
- readable title block, sheet/doc code, revision, scale/north where drawing
- no microscopic labels, overflow, blank/placeholder page, or invisible text

XLSX:

- sheet names, headers, unit rows, formulas/totals where applicable
- metadata/source sheet
- no mojibake, empty tables, or inline placeholder rows passing as production

DXF:

- units, layers, entities, source ids where supported
- manifest/lineage when packaged
- CAD quality gate applies when claiming CAD/DXF quality

LSP:

- helper script only
- audit header, command/function definitions, canonical layer setup, source ids
- never claim AutoLISP is the one-house CAD deliverable

## Diagram And Schedule Model Contract

`SLD`, `PIPE-LAYOUT`, and `LOAD-SCHEDULE` are not allowed to render directly
from raw `calc_results` or ad hoc renderer logic.

Required pipeline:

```text
Brief/spec/design_run data
  -> HouseSourceLedger
  -> DiagramModel or ScheduleModel
  -> Renderer
  -> Preview/Download evidence
  -> Parser + vector/image/formula + cross-doc oracles
```

### Shared Model Rules

- Renderers must only display model data. They must not perform business
  calculations or invent missing objects.
- If a source fact exists in the ledger, the model must use it.
- If only enough source exists for deterministic preliminary derivation, the
  model may derive the missing route/layout fact only when the output is marked
  `derived_preliminary`.
- If the minimum source fact is absent, the document must fail or report
  `NEEDS_DATA` / `NEEDS_IMPLEMENTATION`; it must not render a placeholder.
- Every model summary must be exportable in metadata or manifest evidence:
  source ledger hash, model hash, object counts, ids, and source statuses.

### `SanitaryRouteModel`

Must include:

- fixtures: toilet, lavatory, shower, kitchen sink, floor drain, pump/tank/septic
  when present
- nodes: fixture point, trap point, branch junction, main stack, vent-to-roof,
  cleanout, tank/pump/septic
- segments: `supply`, `drain`, `soil`, `vent`
- annotations: diameter, slope/direction, fixture label, stack/riser label,
  cleanout label, source status

Minimum accepted behavior:

- one bathroom plus kitchen sink changes fixture nodes and routes
- two bathrooms produce more fixture/route evidence than one bathroom
- every wet fixture connects to drain/soil; fixtures that consume water connect
  to supply
- every wet fixture group has vent/stack coverage

### `ElectricalTopologyModel`

Must include:

- nodes: utility, meter, main breaker, panel/MDB, branch circuit, ground
- edges: utility -> meter -> main breaker -> panel -> branch circuit fan-out
- labels: circuit id, breaker, wire, load VA, phase, source refs
- optional branches such as solar/EV only when source data supports them

Minimum accepted behavior:

- every SLD branch circuit maps to a ledger circuit id
- SLD circuit ids must match `LOAD-SCHEDULE`
- missing circuit source fails the SLD contract instead of producing prose

### `PanelScheduleModel`

Must include:

- panel id, service type, voltage, bus/main breaker
- circuit rows with CKT, description, pole, breaker AT/type/IC, wire, conduit,
  connected load VA
- phase assignment for A/B/C when service is three-phase
- totals: connected load, demand load, phase totals, amps, demand amps
- load classifications and metadata/source sheet

Minimum accepted behavior:

- one-phase output has proper breaker/wire/conduit/load/totals columns
- three-phase output has A/B/C columns and phase totals
- totals reconcile with circuit rows
- changed input loads produce changed workbook totals

### Visual / Vector / Formula Oracle Rules

For line-heavy documents, parser text is not enough.

`SLD` must prove:

- PDF vector line/path/rect count is high enough for a diagram
- branch visual groups cover at least `max(4, ceil(circuit_count * 0.6))`
- rendered image is not blank, not left-column prose, and uses meaningful page
  area
- labels include panel/breaker/wire/phase/load evidence

`PIPE-LAYOUT` must prove:

- route strokes exceed fixture count
- at least three pipe-system classes are visible: supply, drain/soil, vent
- diameter labels >= 3, slope label >= 1, stack/riser label >= 1,
  cleanout label >= 1 for the standard baseline house
- rendered image has readable contrast, non-white drawing pixels, route color
  buckets, and drawing bbox covering at least 35% of the drawing area

`LOAD-SCHEDULE` must prove:

- workbook structure matches one-phase or three-phase service type
- numeric cells remain numeric
- formulas or calculated totals are inspectable
- connected, demand, phase, and classification totals reconcile

The review packet must include source/ledger oracle JSON, vector/image/formula
oracle JSON, preview screenshot evidence, download parser evidence, and
cross-document oracle evidence before any PASS claim for this focus slice.

## Per-Document Output Contract

| Doc code | Must contain | Source ledger | Cross-doc oracle | Fail if |
|---|---|---|---|---|
| `OWNER-SUMMARY` | executive report layout, project/status/program/budget/issues/risks/change orders/notes | architecture + BOQ + manifest summary | project/spec/design_run match manifest | raw unexplained calc dump, missing key sections |
| `FLR-PLAN-PDF` | readable floor sheets, room names/areas/dimensions, title block, scale, north | `ArchitectureLedger` | matches DXF and BOQ room/opening ids where supported | tiny labels, floating title text, unreadable preview |
| `FLR-PLAN-DXF` | CAD units/layers/entities/source ids | `ArchitectureLedger` plus overlays | matches PDF/BOQ/manifest | parser-only entity dump, missing units/layers/source |
| `BOQ-ARCH` | floor/room/category quantities, units, prices/status, trace | `ArchitectureLedger` + `BOQLedger` | matches floor plan areas/rooms | generic shallow rows, unexplained zero prices |
| `BOQ-ELEC` | breakers, wires, conduits, devices, units, prices/status, trace | `ElectricalLedger` + `BOQLedger` | matches SLD and load schedule circuit ids | missing circuit materials, wrong discipline rows |
| `BOQ-SAN` | fixtures, pipes, fittings, pump/tank items, units, prices/status, trace | `SanitaryLedger` + `BOQLedger` | matches pipe layout/fixture/pump docs | solar/electrical leakage, missing fixture trace |
| `BOQ-CONC` | concrete/rebar quantities by member/floor, units, prices/status, trace | `StructuralLedger` + `BOQLedger` | matches STR-CALC and REBAR-SCHEDULE | quantity drift or missing member/bar ids |
| `BOQ-DW` | door/window counts by type/floor/opening, units, prices/status, trace | `ArchitectureLedger` + `BOQLedger` | matches openings and floor plan | implausible counts for multi-floor house |
| `LOAD-SCHEDULE` | panel schedule; 1-phase or 3-phase A/B/C; breaker/wire/conduit/load/totals | `ElectricalLedger` | matches SLD and BOQ-ELEC | no A/B/C for 3-phase, bad totals, one-row placeholder |
| `FIXTURE-SCHEDULE` | fixture type/count/room/floor, WSFU/DFU where supported | `SanitaryLedger` | matches pipe layout and pump calc | count drift or no room association |
| `REBAR-SCHEDULE` | item, description, bar mark, unit qty, total qty, dia, length, shape, dimensions, weights | `StructuralLedger` | matches STR-CALC and BOQ-CONC | missing bar mark/dia/qty/weight |
| `STR-CALC` | compact structural assumptions, load/member/foundation headings, units | `StructuralLedger` | supports rebar and concrete BOQ | unsupported construction-grade claim |
| `PUMP-CALC` | demand, fixture count, tank volume, reserve, pump sizing, units | `SanitaryLedger` | matches fixture schedule and pipe layout | missing demand/tank/pump basis |
| `SLD` | single-line topology utility/meter/main breaker/panel/branches, symbols, labels | `ElectricalLedger` | matches load schedule and BOQ-ELEC | prose/table-only SLD, no topology |
| `PIPE-LAYOUT` | whole-house routing plus detail when needed; supply/drain/vent/diameter/slope/riser/cleanout | `SanitaryLedger` | matches fixture schedule, pump calc, BOQ-SAN | unreadable schematic or missing pipe semantics |
| `AUTOLISP` | audit header, helper commands/functions, layers, source ids | `ArchitectureLedger` plus overlay ids | matches DXF/manifest source ids | treated as DWG/one-house file or hardcoded stale rooms |

## No-Fake-Green Test Contract

A Phase 27 test may pass only when it proves the relevant layer.

Required proof types:

- format proof: parser opens real downloaded artifact
- readability proof: preview/extracted text/metadata summary is readable
- semantic proof: required headings/columns/units/terms exist
- domain proof: deterministic oracle validates engineering/document logic
- cross-doc proof: related docs share source ids and values
- live proof: deployed product generated the artifact through the real user path

Forbidden pass conditions:

- HTTP 200 alone
- file size alone
- mock/fixture-only artifact
- parser-only green
- hidden placeholder text
- `if_present`, broad `skip`, `xfail`, or downgraded assertions for current docs
