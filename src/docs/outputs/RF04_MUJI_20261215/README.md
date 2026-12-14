# RF04 • SC-1F-MUJI • 2026-12-15 ICT

**#130 remains open.** This is an opt-in preliminary design in the existing Brief → ProjectSpec → design run → Canvas Detail workflow. Selecting a gallery image alone does not generate geometry. The default is reference only. Consent applies to one turn. No release for construction.

## Reproduction

Use the catalog v1.0.1 MUJI reference, 16 × 22 m lot, 88 sq.wah, south frontage, one floor, two bedrooms, two bathrooms, four occupants, one car and preliminary mode. Accept measured preliminary area and select left or right parking. The test fixture specifies a THB 3 million budget. The supported pilot footprint is deliberately narrow. Bounds come from the trial layout and room spans, not a code minimum.

The source run for the following takeoff is `afae8679-d968-4ad7-a29b-672ef7828d74` from isolated local `scaffold_ci`. The initial net area screening ceiling of 93.75 m² is not a measured area. The catalog target of 105.0 m² exceeds the measured interior of 63.21 m² by 41.79 m². Gross measured footprint is 93.075 m². Categories in m² follow the persisted wall, room and opening polygons.

| Category | m² |
| --- | ---: |
| void | 0.0 |
| walls | 8.9475 |
| stairs | 0.0 |
| carport | 17.7975 |
| terrace | 0.0 |
| interior | 63.21 |
| courtyard | 0.0 |
| thresholds | 3.12 |

## Visual evidence

[Original hand](muji-left.png) and [mirrored cutaway](muji-right-cut.png) show the existing Viewer3D rendered offline from the corresponding test geometry. These component fixtures have distinct run IDs from the API takeoff. No live services were exercised. The circular glazing uses a square rough opening with infill. The images do not establish the detailed opening, roof drainage or structural design.

## Price coverage

The calculated run has 77 measured rows and 50 priced rows with a subtotal of THB 168,691.47. The subtotal excludes all rows below. Do not treat it as the whole-house price. These 27 pending rates belong only to this local price book. They have no relationship to the 40 construction checks.

| Discipline | Evidence ID | Catalog code | Quantity | Unit |
| --- | --- | --- | ---: | --- |
| electrical | `boq.electrical.branch_breaker.013` | `REQUIREMENT-C-01-1P-6A` | 1.0 | each |
| electrical | `boq.electrical.branch_breaker.014` | `REQUIREMENT-C-02-1P-6A` | 1.0 | each |
| electrical | `boq.electrical.branch_breaker.015` | `REQUIREMENT-C-03-1P-10A` | 1.0 | each |
| electrical | `boq.electrical.branch_breaker.016` | `REQUIREMENT-C-04-1P-10A` | 1.0 | each |
| electrical | `boq.electrical.branch_breaker.017` | `REQUIREMENT-C-05-1P-10A` | 1.0 | each |
| electrical | `boq.electrical.branch_breaker.018` | `REQUIREMENT-C-06-1P-10A` | 1.0 | each |
| electrical | `boq.electrical.branch_breaker.019` | `REQUIREMENT-C-07-1P-6A` | 1.0 | each |
| electrical | `boq.electrical.branch_breaker.020` | `REQUIREMENT-C-08-1P-16A` | 1.0 | each |
| electrical | `boq.electrical.branch_breaker.022` | `REQUIREMENT-C-09-1P-16A` | 1.0 | each |
| electrical | `boq.electrical.branch_breaker.024` | `REQUIREMENT-C-10-1P-6A` | 1.0 | each |
| electrical | `boq.electrical.air_conditioner.025` | `ELEC-AC-UNIT` | 1.0 | each |
| electrical | `boq.electrical.branch_breaker.026` | `REQUIREMENT-C-11-1P-6A` | 1.0 | each |
| electrical | `boq.electrical.air_conditioner.027` | `ELEC-AC-UNIT` | 1.0 | each |
| electrical | `boq.electrical.branch_breaker.028` | `REQUIREMENT-C-12-1P-6A` | 1.0 | each |
| electrical | `boq.electrical.pump.029` | `ELEC-WATER-PUMP` | 1.0 | each |
| door_window | `boq.door_window.door.037` | `REQUIREMENT-WET-DOOR-D03` | 2.0 | each |
| civil | `boq.civil_v2.concrete.footing` | `CIV-STRUCTURAL-CONCRETE-240-CYLINDER` | 5.851 | m3 |
| civil | `boq.civil_v2.concrete.column` | `CIV-STRUCTURAL-CONCRETE-240-CYLINDER` | 1.12 | m3 |
| civil | `boq.civil_v2.concrete.grade_beam` | `CIV-STRUCTURAL-CONCRETE-240-CYLINDER` | 5.0975 | m3 |
| civil | `boq.civil_v2.concrete.suspended_slab` | `CIV-STRUCTURAL-CONCRETE-240-CYLINDER` | 10.6076 | m3 |
| civil | `boq.civil_v2.concrete.slab_on_ground` | `CIV-STRUCTURAL-CONCRETE-240-CYLINDER` | 2.871 | m3 |
| civil | `boq.civil_v2.rebar.SD40.12` | `CIV-REBAR-SD40-DB12` | 1403.87 | kg |
| civil | `boq.civil_v2.rebar.SR24.9` | `CIV-REBAR-SR24-RB9` | 471.62 | kg |
| civil | `boq.civil_v2.rebar.SD40.16` | `CIV-REBAR-SD40-DB16` | 321.43 | kg |
| civil | `boq.civil_v2.rebar.SD40.20` | `CIV-REBAR-SD40-DB20` | 47.53 | kg |
| civil | `boq.civil_v2.rebar.SD40.25` | `CIV-REBAR-SD40-DB25` | 95.49 | kg |
| civil | `boq.civil_v2.formwork.grade_beam` | `CIV-GRADE-BEAM-FORM-FACE-AND-LABOR` | 50.975 | m2 |

## Verification and next checks

- The API tests cover both hands, verify geometry IDs and version on Canvas, compare quantity evidence with priced rows and pending rate counts, and recompute the price extensions and subtotal. The ORM tests exercise two successive flips and reject changes to confirmed geometry. Ten support and footing pairs retain identity.
- Local checks before this push included CAT/ARC/SITE/STRUCT/STEP and Brief (418 passed), Fast backend (272 passed), final paired API cases (2 passed), paired materialization cases with warnings as errors (2 passed), Vitest (243 passed), Chromium smoke (16 passed), Ruff, targeted MyPy, ESLint, Prettier, TypeScript and build. Suites overlap. Do not add their totals.
- The larger exploratory run `scratch/rf04-1215/arc9.xml` started on earlier sources and reported failures in its progress stream. Inspect its completed report separately. No full regression receipt or ticket closure is claimed.
- Keep HIP gated until the MUJI plan, drawing and section checks are complete. The HIP 192 m² target and 170.50 m² screening limit need a separate measured ledger. Review drainage, roof edges, four elevations, cross sections, final CAD exports and both CI workflows. Keep the original baseline failures visible.

## Follow-up • 00:55 ICT

- CircleCI on `ff8c09f6` failed the backend checks on both branches. Job 109 reported eight MyPy errors in the room updates and roof solver annotations. After the fix the repository CI commands passed locally (Ruff, MyPy on all 379 app sources), along with Fast 272/272 and the two mirror tests with warnings as errors.
- The test API returned complete circulation in both plans. The local DXF export check for `FLR-PLAN-DXF` failed on both hands. Sheet E-201 reported `CAD_TEXT_LAYOUT_OVERFLOW` after its 64 s search limit. The left case exhausted candidate conflict search and the right case path expansion. This is inconclusive placement. Do not bypass the drawing gate.
- A separate legacy roof geometry check failed on both current sources and the eight original backend modules read from `377c19e7`. At the test support the recorded roof surface was 3234.973 mm and column top 3200 mm. The analytical fixture requested 100 mm section depth and 50 mm clearance. Keep the clearance check intact. Fixture values are not site ratings.
- Keep HIP, all drawing acceptance and ticket closure gated. See the working-tree CHECKPOINT and STATE for the latest local test inventory.
