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
| SLD | exact circuit trace plus formal utility/meter/MCCB/panel/branch/load/ground symbols | `REFINEMENT_LOCAL_PASS` | exact-SHA deployed visual/oracle proof for refinement bytes |
| Load Schedule | 100% source completeness; 1P and mirrored 3P layouts render all actual rows | `REFINEMENT_LOCAL_PASS` | exact-SHA deployed XLSX formula/layout proof |
| Pipe Layout | fixtures/routes/diameters/slopes share exact trace with DXF | `LOCAL_DATA_PASS` | deployed PDF visual and DXF native review |
| Engineer package | all bytes/hashes/source IDs validated; re-hashed tampering rejected | `LOCAL_DB_PASS` | exact deployed package proof |
| Native AutoCAD | deployed floor DXFs audit/save/reopen with zero errors | `NATIVE_DEPLOYED_PASS` | repeat only when deployed DXF bytes change |
| Production live | baseline main `858b97a` passed CI/CD/live gates | `BASELINE_LIVE_PASS` | SLD/XLSX refinement needs its own exact-SHA closure |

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
of regenerated Excel-exported PDFs PASS. Production status for these new bytes
remains `NEEDS_EVIDENCE` until exact-SHA CI/CD/live completes.
