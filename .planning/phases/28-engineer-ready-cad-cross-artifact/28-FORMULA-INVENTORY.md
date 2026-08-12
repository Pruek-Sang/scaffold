# Phase 28 Formula And Value Ownership

| Shared value | Authority | Downstream consumers | Current proof |
|---|---|---|---|
| connected load/current | electrical calculator evidence | SLD, Load Schedule, DXF | exact circuit trace parity |
| breaker AT/poles/type/IC | breaker calculator + frozen profile | SLD, Load Schedule, DXF | exact value parity and tamper rejection |
| wire/ground/conduit | wire/conduit calculators + route basis | SLD, Load Schedule, BOQ, DXF | exact value parity and evidence manifest |
| demand factor/load | demand calculator + frozen profile | Load Schedule, summary, DXF metadata | independent recomputation |
| phase assignment/balance | electrical model | 3-phase schedule, SLD, DXF | 1P/3P variation matrix |
| voltage drop | voltage-drop calculator | schedule and calculation documents | calculator evidence; renderer derivation forbidden |
| WSFU/DFU | sanitary calculator + frozen fixture profile | pipe PDF, fixture/pump docs, DXF | fixture-by-fixture trace parity |
| pipe diameter/slope | sanitary profile/calculator evidence | pipe PDF, BOQ, DXF | route semantic parity and source refs |
| tank/septic/pump basis | sanitary calculator | PUMP-CALC, pipe documents, package proof | independent recomputation and anti-tamper |
| room geometry/areas | persisted geometry or deterministic preliminary layout | Canvas, floor PDF, DXF, quantities | DrawingSet source map/model hash |
| structural loads/footings | civil calculator + frozen structural profile | STR-CALC and structural DXF | evidence manifest plus reversible migration |
| package bytes/hashes | export/package service | downloaded ZIP and live verifier | archive-entry hash and root proof validation |

## Invariants

1. A renderer may format or round only as declared by the evidence manifest; it
   may not choose engineering values.
2. `SLD`, `LOAD-SCHEDULE` and electrical DXF must expose the same circuit IDs,
   phase, breaker AT, wire size and connected load.
3. `PIPE-LAYOUT` and sanitary DXF must expose the same fixture IDs, route IDs,
   diameters and slopes.
4. A reference image/chunk can define expected form or method but cannot become
   runtime product data.
5. Missing source is `NEEDS_DATA`/hard failure, not a fabricated value.
6. Package generation fails closed when required artifacts, hashes, source
   completeness or design-run lineage disagree.

## Remaining Formula Closure

- CI must rerun all independent formula and migration tests for the exact SHA.
- Live must prove a new Brief causes changed calculated values and changed
  downstream artifacts while the cross-artifact traces remain equal.
- Post-Phase 28 Load Schedule polish must preserve formula cells and exact
  calculator values for both 1-phase and 3-phase templates.
