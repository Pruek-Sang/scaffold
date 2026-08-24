# Phase 28 Evidence Scorecard

Status values describe evidence, not a claim that a professional engineer has
approved construction documents.

| Surface | Current evidence | Verdict | Remaining closure |
|---|---|---|---|
| Floor Plan DXF F1/F2 | parser, semantic oracle, native AutoCAD open/save/reopen | `NATIVE_LOCAL_PASS` | deployed bytes, visual/manual sign-off |
| RCP F1/F2 | source-linked lights/switch/control/legend/material/dimensions; source-rich score >=80 | `LOCAL_PASS_WITH_SOURCE` | deployed source-rich scenario and native visual sign-off |
| Roof Plan | source-linked area, dimensions, gutter/downspout/drain flow; score >=80 when source exists | `LOCAL_PASS_WITH_SOURCE` | deployed roof-source scenario |
| Site Plan | lot/road/utility/access/drainage/dimensions; missing source fails visibly | `LOCAL_PASS_WITH_SOURCE` | deployed site-source scenario |
| Section/Elevations | section plus four elevations from shared geometry; editable/source-linked | `LOCAL_PASS_WITH_SOURCE` | deployed source scenario and visual sign-off |
| Canvas | persisted/calculated layout variants and deployed visual evidence | `BASELINE_LIVE_PASS` | continue variation coverage as product inputs expand |
| SLD | live 1P exact circuit trace plus formal utility/meter/MCCB/panel/branch/load/ground symbols | `LIVE_PASS_1P` | deploy a 3P live variation |
| Load Schedule | live 1P source completeness; local/CI mirrored 3P layout renders all actual rows | `LIVE_PASS_1P_LOCAL_CI_PASS_3P` | deploy a 3P live variation |
| Pipe Layout | deployed fixtures/routes/diameters/slopes share exact source lineage | `LIVE_PASS_PRELIMINARY` | engineer routing/coordination sign-off |
| Engineer package | deployed bytes/hashes/source IDs validated; re-hashed tampering rejected | `LIVE_PASS` | engineer approval remains external |
| Native AutoCAD | deployed floor DXFs audit/save/reopen with zero errors | `NATIVE_DEPLOYED_PASS` | repeat only when deployed DXF bytes change |
| Production live | main `0536838` passed CI/CD/file-open/E2E/visual/anti-forgery gates | `LIVE_PASS_WITH_EVIDENCE` | 3P live variation and engineer approval |

## Objective Local Rubric

The source-rich architectural scenario passes only when every generated
auxiliary sheet is at least `80/100` and every rubric category is at least 80%
of its category weight. Missing site services produce a hard failure rather
than invented geometry. The final scorecard remains `NEEDS_EVIDENCE` until
native and live evidence is attached.

The deterministic MEP variation matrix covers:

| Scenario | Floors | Bedrooms/Bathrooms | Service | Solar | Layout |
|---|---:|---:|---|---|---|
| A | 1 | 2/1 | 1-phase | no | `area_rows` |
| B | 1 | 3/2 | 1-phase | yes | `wet_core_left` |
| C | 2 | 3/2 | 3-phase | no | `wet_core_right` |
| D | 2 | 4/3 | 3-phase | yes | `area_rows` |

Each scenario must produce a distinct electrical, sanitary and DrawingSet hash,
100% shared-source completeness, and local sheet scorecards >=80. Identical
inputs remain deterministic.

## Current Focused Verification

```text
full backend mypy: 192 source files PASS
Phase 28 scoped Ruff: PASS
pure model/render/parity: 85 passed
package API/RBAC: 7 passed
DB semantic DXF/placements: 17 passed
structural migration round-trip: 1 passed
native AutoCAD: floor 1 and floor 2, DXF + reopened DWG, 0 errors
```

Pre-existing whole-test-tree Ruff debt is not counted as Phase 28 PASS or FAIL;
the Phase 28 changed/new files pass. CI remains authoritative for repository
policy.

## Electrical Refinement Checkpoint

The current refinement adds no reference-image values. It consumes calculator
and ledger values through `ElectricalTopologyModel` and `PanelScheduleModel`.
Local rendered evidence covers 11 actual 1-phase circuits and 22 actual 3-phase
circuits. The 3-phase main sheet exposes source-backed wire and conduit values
for both odd and even sides and keeps all panel rows on one readable page.

Local focused closure: `231 passed`, Ruff PASS, mypy PASS and visual inspection
of regenerated Excel-exported PDFs PASS. Exact-SHA production closure:

- merge `0536838e9d638a0700e7512b0f87e202b3d782f8`
- CI `31721056369`, CD `31721590904`, fast smoke `31724342520`
- live verdict `42/42` coverage rows, no failure or `NEEDS_EVIDENCE`
- SLD `22/22` circuits, `49` formal symbols, objective render score `100%`
- Load Schedule `22` actual rows with formula/VD/compliance evidence
- evidence artifacts `9190435926`, `9190513386`, `9190585624`

The deployed scenario is 1-phase. The 3-phase odd/even layout remains local/CI
proven and is not mislabeled as a 3-phase live PASS.

## Phase 28H Scorecard Override

The rows above remain historical evidence for their named SHAs. Phase 28H
changed Solar, BOQ, SLD, Load Schedule and electrical DXF behavior and is now
closed on exact deployed merge SHA
`9ac8e7fa017af68bda2cbf96afd84041402ec56f`.

| Surface | Phase 28H exact-SHA evidence | Current verdict |
|---|---|---|
| BOQ truth | live strict discipline/source/price/formula/tamper oracle, `90/90` | `LIVE_100_PERCENT_PASS` |
| SLD | same-export exact fields and objective rubric, `27/27` + `100/100` | `LIVE_RUBRIC_PASS` |
| Load Schedule | live source/formula/parity oracle, `32/32` | `LIVE_100_PERCENT_PARITY` |
| Electrical DXF | deployed blocks/ports/XDATA/source hashes plus native AutoCAD | `NATIVE_DEPLOYED_PASS` |
| Solar A-G | live none/ready/installed/off-grid/legacy/determinism, `1837/1837` | `LIVE_DB_API_PASS` |
| Native AutoCAD | 4 deployed packages, 2 canonical floors, `23/23` | `NATIVE_DEPLOYED_PASS` |
| Exact deployed SHA | CI `32761112599`, CD `32761730704`, anti-forgery job `97565339181` | `PASS_WITH_EVIDENCE` |

No percentage in this table is a professional engineering approval. Final
construction use still requires engineer review. Architectural sheet scores are
`92.86-100`; the DXF ZIP does not embed the separately exported floor PDFs, so
package-internal DXF-to-PDF dimension comparison remains `NEEDS_EVIDENCE` and
is not claimed as Phase 28 architectural certification.
