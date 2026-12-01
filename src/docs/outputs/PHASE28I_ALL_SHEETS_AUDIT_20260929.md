# Phase 28I: all-sheet audit, 2026-09-29

## Verdict and scope

**The inspected canonical A/E/P package is not accepted for engineer takeover.**
All 26 available canonical rendered sheets were visually inspected: A=9, E=7,
P=10. This is a complete visual inventory of this package, not a complete
independent engineering calculation audit, a fresh native GUI test, or live
acceptance. No product code was changed and no CI/CD or cloud run was started.
No percentage of similarity to references is assigned.

The review uses the existing local native-render evidence and source DXFs at:

`C:/Users/Welcome/AppData/Local/Temp/scaffold-p28i-pdf-parity-final-native-20260928`

| File under source-canonical | SHA-256 |
|---|---|
| A-ARCH.dxf | f60f2013a3c6c915ac0bfb4477d01b4a98ce1bfa847be5406f14e3ca81b29ddb |
| E-ELECTRICAL.dxf | b6bf5912597d7f25c5a9d86eb0afb10e8742692f489e8d3946551df86301c442 |
| P-SANITARY.dxf | dca71581481c05506cbf1b4775a7fbc96d0c820206161632750cafecab4a2442 |

Renders are in `canonical-a-arch-rendered-layouts`,
`canonical-e-electrical-rendered-layouts`, and
`canonical-p-sanitary-rendered-layouts`. A/E use `layout-1.png` numbering;
P uses `layout-01.png`. Tables below map every image to its sheet.
These files are existing evidence, not newly generated exports. Current source
inspection does not establish the exact historical renderer SHA of every image.

## Evidence boundaries

- This is a small synthetic local house, not proof of a complete live prompt-to-house journey.
- The test fixture has Living/Bathroom on F1 and Bedroom 2/Bathroom 2 on F2. It does not supply a kitchen or stairs. Absence here does not prove the product discarded those rooms from a user's real brief.
- Source architectural geometry contains windows but no doors. Declaring the door gap is correct; accepting this as a complete house is not.
- F1 exterior footprint is 10 x 5 m; named rooms cover only part of it. F2 is 10 x 4 m, also only partially named. Empty regions need explicit interpretation, not invented room assignments.
- The locally paired workbook is `canonical-FIXTURE-SCHEDULE.xlsx`, with `canonical-PIPE-LAYOUT.pdf`, in `scaffold-p28i-pdf-parity-final-20260928`. This is not evidence that every electrical/architectural/BOQ value in this CAD package was independently reconciled with Excel.
- Fixture run/spec/export IDs are synthetic and reused across scenarios. IDs alone cannot establish artifact identity; use hashes and scenario provenance.
- No new scale metrology, full load recalculation, standards compliance certification, or GUI entity-edit exercise was performed in this audit. Those remain separate gates.

## Priority findings

1. **High: P-702 callouts do not visually land on their displayed fixtures.** The floor-drain endpoint is above-left of the drain symbol; shower lands in empty space; other endpoints are also displaced. The view is rotated while the annotation endpoints do not track it correctly. A transform mismatch is a hypothesis, not a proven root cause in this audit. This fails label-to-object truth regardless of readability score.
2. **High: P-401 contains a cropped fixture table from outside its intended riser presentation.** P-601 also has stray clipped coordination text. This is content isolation/clipping failure, not a screenshot zoom issue. Shared layers/viewports are a debugging lead, not a confirmed fix.
3. **High: E-601 labels devices but does not make their symbols recognizable at sheet view.** Tiny marks and line stubs cannot substitute for a usable meter/breaker/CT/protection/PV symbol vocabulary. Superscript units also appear corrupted in the inspected electrical render.
4. **High: E-602 lacks the panel schedule's contextual and summary information.** Nine circuit rows are useful, but panel identity/basis, feeder, main bus/protection, phase totals, load category totals, and residual-current protection context are not communicated as in the reference. Field presence alone is insufficient.
5. **High: A-401 rear elevation has no visible upper-floor wall face below the roof.** It is not a complete four-elevation representation. Source/projection root cause is unproven; it must not be normalized as acceptable preliminary drawing.
6. **High: missing-detail and gap reporting are inconsistent.** A-000, E-000 and P-000 show a door gap in the body but `GAPS: NONE DECLARED` in the footer. A renderer or sheet contract cannot claim both.
7. **Medium: labels are more human-readable than the older screenshots, but routing remains excessive.** P overview/zone sheets use long leaders and inconsistent separation between annotation, grid and system lines. Four-sided allocation alone did not solve readability.

## Every architectural sheet

Here, FAIL means a visible defect or missing required presentation feature.
INCOMPLETE means useful preliminary content exists but the intended sheet purpose
is not fulfilled. Neither means the engineering values have passed validation.

| Image | Sheet | Observed content and difference from reference | Assessment / next proof |
|---|---|---|---|
| 1 | A-000 | Basis notes and door gap; no actual sheet index; footer says no gaps. | FAIL: make gap status internally consistent and show actual sheet inventory. |
| 2 | A-101 | Lot and setbacks, road/service labels, minimal building/service depiction. Water-meter mark crowds the lower dimension. Building representation needs reconciliation with exterior footprint. | INCOMPLETE: verify footprint and service anchors; show legible setback and service relationships, not text alone. |
| 3 | A-201 | Living and bathroom only; large unnamed remainder; no doors or stairs; schematic furniture. Sparse dimension labels. | INCOMPLETE source plus drafting: account for all footprint regions, dimension actual room/wall geometry; do not invent absent rooms. |
| 4 | A-202 | Bedroom 2 and Bathroom 2; unnamed remainder; no stairs/doors. | INCOMPLETE: same source limitations as F1; cannot prove whole-house circulation. |
| 5 | A-301 | Hip-roof rectangle with area/slope notes. Additional corner-to-center diagonals make ridge/hip interpretation ambiguous; notes cross roof lines. | FAIL drafting: distinguish ridges, hips, slope/drainage indicators; verify roof topology independently of area arithmetic. |
| 6 | A-401 | Front has two levels/windows; rear lacks upper wall face; side elevations are skeletal; no useful level/material dimensioning. | FAIL: reconcile every projected face/opening with source and declare unsupported detail. |
| 7 | A-501 | Two slab levels, wall lines, roof, window squares; cut versus projected opening is unclear; no stair/foundation/cut detail. | INCOMPLETE: require cut/projection distinction and level/dimension context; source gaps stay explicit. |
| 8 | A-502 | Similar skeletal section; one opening marked in projection. | INCOMPLETE: no independent proof of section intersection or meaningful construction-layer representation. |
| 9 | A-601 | Two window rows with dimensions and host wall; title promises schedule and details but no detail drawing. Door gap is declared. | INCOMPLETE: limited source schedule is useful; rename scope or add only source-backed type/detail views. |

Architectural comparison references: Obsidian `S__16539674_0.jpg` through
`S__16539678_0.jpg`: room/circulation coverage, openings, dimensions, roof line
hierarchy, site relationships, elevations and sections. These are feature
references, not permission to copy their dimensions, rooms or construction facts.

## Every electrical sheet

| Image | Sheet | Observed content and difference from reference | Assessment / next proof |
|---|---|---|---|
| 1 | E-000 | Legend/design-basis title, but text only and no symbol key. Thai standard title appears as question marks. Body/footer gap contradiction. | FAIL: actual symbol legend, font coverage and consistent gaps required. |
| 2 | E-101 | Two light symbols; zero switches/controlled lights, unspecified catalogs, ceiling verification note. Room-union view rather than complete exterior footprint. | INCOMPLETE: compare with source lighting/ceiling model; do not call it a complete lighting/control plan. |
| 3 | E-201 | Outlet/heater/AC/pump-like symbols with circuit labels but no explanatory legend on this sheet. C-09 appears at two symbols. | INCOMPLETE: verify C-09 device count against ledger before calling it a duplicate; add usable symbol identity, mounting/connection context when sourced. |
| 4 | E-102 | Two lights on F2; zero switch/control data and unspecified catalogs. Grid interferes with room-label area. | INCOMPLETE: same proof gaps as E-101 plus annotation clearance. |
| 5 | E-202 | Heater, AC and receptacle symbols; receptacle/grid crowds Bedroom 2 text. | FAIL readability: preserve room text clearance and explain device types; connection/placement truth unproven. |
| 6 | E-601 | Nine circuits, main, bus, metering and PV labels. Symbols visually tiny/stub-like; unit glyphs corrupt; crowded incoming/meter/bus area. | FAIL readability/symbol fidelity: actual device primitives, ports and plotted glyphs must be checked, not only names/XDATA. |
| 7 | E-602 | Nine-row load table with VA/current/breaker/wire/conduit/VD. Missing panel/feeder/main metadata and summary blocks; corrupted unit glyphs. | INCOMPLETE and glyph defect: must support an engineer reading the panel as a system, not only individual circuit rows. |

Electrical references: Obsidian Report image `20260606221846` is a one-phase
panel schedule; `20260606222024` is the three-phase comparison. Required feature
comparison includes panel basis, circuit protection, conductor/conduit types,
feeder and summary totals. Do not copy example ratings into this different house.
SLD references include clear metering/protection/indicator/earth symbols and
connections, rather than prose labels. Hybrid/battery functionality is not added
merely because it occurs in a reference.

RCP references `S__16539671_0.jpg` and `S__16539673_0.jpg` include luminaire type
tags, ceiling types/levels and schedules across a complete floor. Their absence
in the local model is a source capability gap, not an invitation to fabricate.

## Every sanitary sheet

| Image | Sheet | Observed content and difference from reference | Assessment / next proof |
|---|---|---|---|
| 01 | P-000 | Text-only sanitary legend/basis; no graphic pipe/fixture legend; body door gap contradicts footer. | FAIL: explicit system line/symbol key and consistent gap state. |
| 02 | P-201 | Full-floor overview, full fixture names plus IDs, bathroom and living names moved outside. Pipe distinctions and route mapping remain hard to read. | INCOMPLETE: names improved, but system identity and exact route-to-schedule lookup must be readable without guessing. |
| 03 | P-211 | Bathroom zone 1 at 1:50; distant labels on four sides; long leaders; large surrounding rectangle/context; small useful content. | INCOMPLETE: tighter context/crop and short independent leaders, with real route identities. |
| 04 | P-202 | F2 overview; full fixture names and room areas. Long exterior labels; much unnamed floor region. | INCOMPLETE: same system distinction/route lookup problem, plus source-space accounting. |
| 05 | P-212 | F2 zone at 1:50; long four-sided leaders; room leader close to north marker; thin system/annotation distinction. | INCOMPLETE: collision-free, unambiguous annotation and bounded context required. |
| 06 | P-401 | Three vertical risers between two floors; a large unrelated fixture-table fragment appears at right and is cut off. No readable fixture branch relationship. | FAIL: isolate intended view, then show source-backed branches/levels/terminations or explicit missing topology. |
| 07 | P-601 | Eight fixture rows, room names, diameter/DFU/WSFU/status fields. Stray clipped coordination text below table. | FAIL clipping; useful schedule content exists, but full independent sizing/quantity correctness is not established here. |
| 08 | P-602 | Two route tables with ID/system/floor/DN/slope/flow/material/status. No length column or clear endpoint pair. | INCOMPLETE: cannot use this sheet alone to check claimed pipe length against drawn path; retain distinctions for vertical/supply/vent slope applicability. |
| 09 | P-701 | Larger F1 wet-room detail; full names and ID secondary. Generic fixture boxes, no visible dimension/trap/cleanout/pipe-size detail on the view. | INCOMPLETE: readability improved but it is a fixture-location diagram, not a fully informative wet-room coordination detail. |
| 10 | P-702 | Rotated F2 detail; multiple leader endpoints visibly miss their intended fixtures, notably shower and floor drain. | FAIL truth: restore anchor-to-source projection before further cosmetic work; all transformed annotations need independent checks. |

Sanitary references in Report `20260606222334` and `20260606222514` show
fixture/system relationships, distinguishable pipe systems, trap/vent/stack and
dimension/diameter information. The old box-only Pipe Layout image is a defect
example, not the desired target. Current full labels are an improvement over old
codes alone, but that is not sufficient for acceptance.

## Why current tests do not prove the claimed quality

Code locations below are repository-relative to `D:/Linux_Work/SCAFFOLD_canvas_detail`.

| Test/gate location | What was inspected | What it does not establish |
|---|---|---|
| `src/backend/tests/services/test_phase28i_cad_truth_contracts.py:242` | `_drafting_fixture` creates DXF and separately creates a PNG using a rectangle and horizontal strokes around lines 283-294. | The PNG is not a native render of that DXF. Passing the unit fixture cannot establish actual drawing/image semantic parity. |
| Same file, line 318 | `_sld_drafting_fixture` uses one line for each utility/fuse block, then adds semantic/port XDATA. | Recognizable electrical symbols or fidelity to reference cannot be inferred from these fixtures. |
| Same file, line 774 | Positive rendered-gate test expects PASS on that fixture. | It tests gate mechanics, not the usability of real E-601/P-401/A-401 outputs. |
| `src/backend/app/services/generators/cad_rendered_drafting_gate.py:1524` | Composition measures ink/bbox/clipping; readability measures text/collisions; render integrity measures resolution/contrast. | These metrics cannot by themselves identify an incomplete elevation, missing panel summary or wrong device meaning. |
| Same file, line 1627 | Editability starts at 100; penalizes proxies and fewer than five editable entities. | It does not prove editing one component is coherent across views, or that Model Space duplicates are manageable. |
| `src/backend/tests/services/test_phase28_mep_dxf_mapper.py:178` | Small source fixture feeding the demonstrated canonical house. | It is not a representative whole-house acceptance fixture. This does not imply every test in the suite uses only this fixture. |
| Same file, SLD tests around line 2573 | Expected device/connection model uses production model-building logic. | Useful propagation checks, but correlated expectations can preserve a shared design mistake. |

Important qualification: the gate also has meaningful clipping, room-label,
rotation, leader and source-mismatch mutations. It is incorrect to dismiss the
entire suite as merely checking HTTP 200 or metadata. Those checks should remain.
The two-symbol/one-connection threshold in one scoring function is not the whole
electrical pipeline's acceptance contract. No new test run was performed here;
these are source-review findings, not a reproduced false-PASS on current HEAD.

## What is improved, and what remains unproven

- Improved in this inspected package: full fixture names with secondary IDs;
  external callouts; declared door-source gap on affected plans; room names in
  fixture schedule; more than the historical pump-only load schedule.
- Still visibly defective: wrong rotated callout anchors, leaked/clipped content,
  missing recognizable legends/symbols, corrupted glyphs, sparse/incomplete
  elevations/sections, conflicting gap statements.
- Unproven: exact production bytes, complete prompt-to-spec-to-calculation-to-all-
  documents parity, all formula/BOQ values, pipe length geometry reconciliation,
  true printed scale, and human component-edit workflow.
- Historical Report BOQ leakage/zero-price and other defects cannot be labelled
  fixed merely because this different local CAD package contains more rows.

## Minimal follow-up, without test or storage inflation

1. Keep this exact package as a failing visual audit reference, not a golden accepted image.
2. Add targeted assertions to existing tests for rotated fixture anchors, cross-sheet entity leakage, gap/body/footer contradiction, and required per-sheet features.
3. Use one exported package registry for parser, native plots and cross-artifact comparison. A render hash alone does not prove it depicts that DXF; bind the native rendering receipt and input hash.
4. Validate SLD symbol geometry by semantic type and real port locations; test a wrong primitive with correct XDATA as a negative control.
5. Add one realistic source-complete house for closure, including kitchen, stairs, doors, both floors and actual room geometry. Do not fabricate those in renderers when input is incomplete.
6. For length checks, independently sum routed geometric segments, with a declared horizontal/vertical/allowance basis, then compare ledger/PDF/XLSX/DXF. Room width versus pipe length alone is not a valid universal inequality.
7. Re-render only changed layouts during iteration, but review every mandatory layout before closure. Keep small reports, selected full-sheet/crop pairs and exact package hashes; no duplicate expensive export per oracle.
8. Defer product fixes to the user's resumed development session. Preserve Phase 28I as unaccepted; do not delete regression tests just because they have passed previously.

## Audit completion

Visual inventory: **26/26 inspected**. Source test/gate review: completed for the
identified paths, not a claim that every repository test was reviewed. References
were compared for feature coverage and readability, not pixel similarity.
Engineering truth/live/native editability closure: **NOT established**.
Product changes: none. Cloud/CI cost incurred by this audit: none.
