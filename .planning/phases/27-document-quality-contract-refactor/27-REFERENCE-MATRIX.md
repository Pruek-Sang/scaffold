# Phase 27 REFERENCE MATRIX - External Evidence To Output Contract

Status: DRAFT / companion to `27-PLAN.md` and `27-DOCUMENT-OUTPUT-CONTRACT.md`.

## Purpose

This file keeps external references, manual evidence, and source chunks tied to
the Phase 27 output contract. It prevents two failure modes:

- losing the user-provided layout/detail requirements when implementation starts
- treating reference files as source-of-truth data instead of layout/method
  examples

Phase 27 still uses SCAFFOLD model/spec/design-run data as product source of
truth. External references guide layout, depth, calculation method, and QA
oracles only.

## Reference Libraries

| Source | Path | Use | Boundary |
|---|---|---|---|
| Obsidian manual QA report | `C:\Users\Welcome\Documents\Obsidian Vault\Report  ความถูกต้อง.md` | Primary manual evidence for visual/detail defects | Do not move or delete original |
| Repo snapshot of Obsidian report | `scratch/obsidian_report_snapshot/OBS_REPORT_CONTEXT.md`, `scratch/obsidian_report_snapshot/contact_sheet.png` | Continuity snapshot for agents | Snapshot may become stale; original wins |
| Google Drive downloaded files | `google_drive_mcp_standalone/new_downloaded_files` | Layout and document-depth references | Exclude top folder `1. แบบก่อสร้าง (Cad File)` for this pass |
| Project/reference chunks | `google_drive_mcp_standalone/chunked_context_output.json` | BOQ/spec/structural calc/document method references | Filter useful sources; do not let `หน้าปก1.DOC` dominate retrieval |
| Electrical calculation chunks | `google_drive_mcp_standalone/electrical_chunked_output.json` | Cable size, voltage drop, breaker, panel, pump, earthing method references | Method/oracle only; not product data |
| SCAFFOLD canonical docs | `src/docs/testing/*`, `src/docs/reference/*`, `src/docs/BIM native Series/*` | Existing source of product contracts | Higher priority than external templates when they conflict |

## Per-Document Reference Map

| Doc code | Primary reference | Method/calculation reference | Output implication | Known reference gap |
|---|---|---|---|---|
| `OWNER-SUMMARY` | Obsidian executive-summary image | SCAFFOLD brief/spec/project metadata | Owner-facing report table layout: project, status, budget, issues, risks, change orders, notes | No matching Google chunk template |
| `FLR-PLAN-PDF` | Construction PDF visual references and Obsidian critique | SCAFFOLD architecture ledger and DXF spec | Readable room labels, dimensions, title block, scale, north arrow, white page/dark text | CAD folder excluded for now |
| `FLR-PLAN-DXF` | SCAFFOLD DXF composition/spec docs | CAD quality docs and geometry source contracts | CAD exchange drawing with units/layers/source ids; not just a preview | External CAD folder excluded until CAD-quality pass |
| `BOQ-ARCH` | `BOQ.House 1.xls`, `Blank Form BOQ.House 1.xls`, BOQ chunks | Architecture ledger and quantity trace | Room/floor/category quantities, unit, unit price, amount, source trace | Price catalog may be incomplete |
| `BOQ-ELEC` | BOQ references plus electrical calc chunks | Electrical ledger, circuit/device/material rows | Breakers, wires, conduits, fixtures/devices from the same ledger as SLD/load schedule | Price source may be incomplete |
| `BOQ-SAN` | BOQ references plus sanitary drawing examples | Sanitary ledger, fixture/pipe/pump rows | Fixtures, pipe, fittings, pump/tank items; no unrelated electrical/solar rows | Some fixture/unit price sources may be missing |
| `BOQ-CONC` | BOQ references plus structural calc/rebar examples | Structural ledger, concrete/rebar quantities | Member/floor concrete and rebar quantities with trace | Requires structural quantity assumptions |
| `BOQ-DW` | BOQ references and architecture/opening rules | Architecture ledger openings | Door/window quantities reconciled with floor plan/openings | Door/window source may be preliminary |
| `LOAD-SCHEDULE` | User-provided 1-phase/3-phase examples, electrical chunks | Panel/circuit calculation methods | Real panel schedule; 3-phase has A/B/C columns, one-phase has breaker/wire/load/totals | Needs service-type decision from ledger |
| `FIXTURE-SCHEDULE` | Sanitary layout examples | Sanitary ledger, WSFU/DFU logic | Fixture count/type/room/floor schedule that matches pipe layout | Weak direct template; derive from ledger |
| `REBAR-SCHEDULE` | User-provided bar-bending schedule image | Structural/rebar method refs | Bar mark, dia, unit qty, total qty, length, shape code, dimensions, weights | External detail may not match Thai residential assumptions exactly |
| `STR-CALC` | Structural calculation PDFs/chunks | Structural ledger and load/member assumptions | Compact but complete structural calculation headings and source assumptions | Certification-grade proof out of scope |
| `PUMP-CALC` | Pump/fire-pump calculation chunks | Sanitary ledger, fixture demand, tank/pump sizing | Demand, fixture count, tank volume, reserve, pump sizing, units | Compact page acceptable if complete |
| `SLD` | User-provided SLD reference and electrical drawing examples | Electrical ledger and panel/circuit methods | Real topology: utility/meter/main breaker/panel/branches with symbols and labels | Highest-risk current defect |
| `PIPE-LAYOUT` | User-provided sanitary examples and sanitary PDFs | Sanitary ledger, route/slope/riser/fixture data | Whole-house routing plus focused detail when needed; legible labels | Route source data may be partial |
| `AUTOLISP` | SCAFFOLD-only helper contract | Architecture/CAD payload, layer/source ids | Helper script with audit header, commands, layers, source ids; not DWG replacement | No external template |

## Reference Use Rules

- External examples define layout/detail expectations, not product facts.
- Product values must come from SCAFFOLD brief/spec/design-run/source ledgers.
- If a reference is unavailable, the document must use a SCAFFOLD-only contract
  and say so explicitly in `DocumentQualityContract`.
- If a document has no price/source/method evidence, mark it `NO_PRICE_SOURCE`,
  `NEEDS_DATA`, or `NEEDS_IMPLEMENTATION`; do not call it PASS.
- If an image is used as a visual reference, the output contract must translate
  it into deterministic checks: sections, columns, labels, source ids, preview
  readability, and cross-document oracle.

## Focus Slice 27F Reference Lock

Use these manual references for the source-driven pipe / SLD / load schedule
slice. They guide layout and detail level only. They are not numeric product
data.

| Focus output | Manual reference grouping | What to copy as contract | What must come from SCAFFOLD source |
|---|---|---|---|
| `PIPE-LAYOUT` | First sanitary image pair from the user and Obsidian report row 5 | whole-house + wet-room detail idea, fixture symbols, colored pipe classes, stack/riser, vent, cleanout, diameter/slope labels, readable white-sheet composition | fixture count/type/room/floor, pipe route or derivation basis, DN/diameter, slope, WSFU/DFU, pump/tank/septic basis |
| `SLD` | Middle SLD reference image from the user and Obsidian report row 3 | single-line topology sheet, utility/meter/main breaker/panel/branch fan-out, symbol/legend area, title block, readable diagram area | service type, meter, breaker, panel, circuit ids, load VA/current, wire/conduit, phase, grounding/ELCB/VD where available |
| `LOAD-SCHEDULE` one-phase | User-provided one-phase panel schedule image and electrical chunks | metadata block, CKT rows, breaker, wire, conduit, connected load, totals, print-safe table | circuit rows, load VA, breaker, pole, wire/conduit, connected/demand totals |
| `LOAD-SCHEDULE` three-phase | User-provided three-phase panelboard image and electrical chunks | A/B/C phase columns, odd/even circuit split where applicable, phase totals, demand amps, load classification | service type, phase assignment, circuit loads, demand factor, totals and classification |

Focus-specific reference boundaries:

- `PIPE-LAYOUT` may synthesize preliminary routes only from real room/fixture
  source and must mark them `derived_preliminary`.
- `SLD` must not add solar, EV, or special branches unless the ledger/source
  says they exist.
- `LOAD-SCHEDULE` must render different structures for one-phase and
  three-phase service. A single generic schedule cannot satisfy both.
- If a local chunk includes a calculation method but SCAFFOLD has no source
  value for the current house, the output must report `NEEDS_DATA` or
  `DB_GAP_CANDIDATE`; it must not copy example values.
