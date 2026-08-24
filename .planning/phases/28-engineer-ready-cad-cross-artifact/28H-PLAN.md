# Phase 28H - Live Artifact Truth Gate, Solar-Ready Baseline And BOQ/SLD Closure

Status: COMPLETE WITH EXACT-SHA LIVE EVIDENCE

## Objective

Close the false-green gaps in the Phase 28 artifact pipeline without creating
another worktree or a parallel calculation path:

```text
Brief -> Spec -> Design Run -> Calculators/Ledgers -> Models
      -> PDF/XLSX/DXF -> Preview/Download -> Oracles -> Native AutoCAD -> Live
```

Reference drawings and Obsidian notes define required features and composition.
They never provide runtime loads, prices, quantities, or project geometry.

## Locked Truth Contracts

### Solar

- `solar_intent`: `none | ready | installed`.
- `solar_system_type`: `on_grid | off_grid`.
- Missing Solar intent becomes `ready/on_grid` with assumption provenance.
- Explicit legacy `has_solar=true` becomes `installed/on_grid`.
- Explicit legacy `has_solar=false` remains `none`.
- Compatibility `has_solar` is true only for `installed`.
- `ready` reserves roof area, conduit path, panel space, and future capacity. It
  does not receive generation credit and does not add installed equipment cost.
- `off_grid` without critical loads, autonomy, and battery assumptions is
  `NEEDS_ENGINEER_INPUT` and cannot pass artifact generation.
- PV sizing uses actual selected AC circuits and EV daily energy:
  `PV_kWp = target_daily_kWh / (peak_sun_hours * derate)`.

### Appliance Inventory

Every derived or explicit load has one authoritative inventory row with room,
source, type, quantity, unit power, connected power, and demand lineage.
Explicit rows suppress equivalent derived rows. At minimum the inventory covers
lighting, receptacles, kitchen, room AC, one water heater per bathroom, sanitary
pump, and EV when requested.

### BOQ

- BOQ correctness is a 100% gate.
- Every row has discipline, catalog code/status, quantity source, unit, immutable
  price snapshot, and amount.
- Missing or unexplained zero price is a hard failure.
- `PROVISIONAL` is allowed only with source URL, captured date, region, VAT
  basis, and visible workbook status.
- Solar and EV may appear only in `BOQ-ELEC`; `BOQ-SAN` must contain sanitary
  rows. Other discipline documents reject electrical leakage.
- Workbook amount is `Quantity * Unit Price`; Grand Total sums the Amount column.

### SLD, Load Schedule And DXF

Calculation manifest, SLD, Load Schedule, and electrical DXF compare the same
circuit fields: ID, type, phase, poles, connected/demand VA, current, breaker
AT/IC, conductor/ground/conduit, route length, voltage drop, and RCD.
Renderers consume the shared electrical model and do no engineering calculation.
Topology, exact-field, symbol, and render oracles consume the same exported
bytes, export ID, and SHA-256 used by Preview and Download.

## Execution Waves

| Wave | Deliverable | Exit gate |
|---|---|---|
| 28H-0 | Current HEAD graph and owner map | Brief/calculator/ledger/model/renderer/export/oracle owners recorded |
| 28H-1 | Contract and RED tests | Previous artifact behavior fails the new tests |
| 28H-2 | Solar materialization | Missing and legacy values map with correct provenance |
| 28H-3 | Authoritative appliance inventory | No duplicate explicit/derived loads; bathroom/AC/pump/EV lineage complete |
| 28H-4 | Load-driven Solar calculator | Formula/profile IDs and target-load lineage present |
| 28H-5 | Solar state behavior | none/ready/installed/off-grid fail-closed semantics pass |
| 28H-6 | Traceable catalog profiles | Idempotent data migration; complete provisional source metadata |
| 28H-7 | Strict BOQ routing | Each BOQ document contains only allowed disciplines |
| 28H-8 | BOQ formula truth | Parser, independent recompute, and LibreOffice totals agree 100% |
| 28H-9 | Engineer-baseline SLD model | MDB bus, feeders, protection, N/G/earth, RCD, PV branch complete |
| 28H-10 | Renderer-neutral symbols | PDF/DXF symbol geometry and ports use one registry |
| 28H-11 | Same-export SLD oracles | All SLD oracles and UI bytes share export ID/hash |
| 28H-12 | Electrical/Solar DXF | Parser and native AutoCAD open/AUDIT/save/reopen pass |
| 28H-13 | Variation matrix | Scenarios A-G are deterministic and metamorphic changes are correct |
| 28H-14 | Exact-SHA live acceptance | A/B/C every CD; D/E/F before closure; scoped cleanup succeeds |
| 28H-15 | Refactor and handoff | Duplicate fallbacks removed after parity proof; review packet complete |

## No-Fake-Green Rule

No PASS may be based only on HTTP status, parser-open, metadata declarations,
screenshots, or independent exports. Phase 28H closes only when BOQ truth is
100%, shared fields are 100%, every required visual score is at least 80/100,
deployed bytes pass native AutoCAD, and the anti-forgery gate passes on the
exact deployed SHA.

## 2026-08-20 Execution Checkpoint

This historical checkpoint describes the dirty working tree before its Phase
28H commit. It was local evidence only; the exact-SHA closure below supersedes
its pending statuses.

| Wave | Current state | Evidence / remaining gate |
|---|---|---|
| 28H-0..12 | `LOCAL_PASS` | Solar, inventory, strict BOQ, shared SLD symbols, same-export oracles, electrical DXF semantics and native harness implemented |
| 28H-13 | `LOCAL_DB_API_PASS` | A-G matrix passed `1837/1837` assertions with scoped cleanup in `scratch/acceptance-runs/phase28h-local-rerun-auth-25690820-193027` |
| 28H-12 native | `NATIVE_LOCAL_PASS` | AutoCAD 2026 opened/AUDITed/saved/reopened 4 packages and 5 floors; `23/23` assertions in `scratch/acceptance-runs/phase28h-native-auth-25690820-195046/native-autocad-verdict.json` |
| Regression | `LOCAL_PASS` | backend `2057 passed`, frontend `109 passed`, frontend lint/build PASS; no Phase 28H test skipped |
| 28H-14 | `PENDING_EXACT_SHA` | commit/push/deploy, live A-G, shared Preview/Download bytes, native deployed bytes and anti-forgery gate |
| 28H-15 | `PENDING` | remove only proven duplicate paths, finalize review packet, merge exact verified SHA to main |

At that checkpoint, the repository had an online private self-hosted runner
named `SCAFFOLD-AutoCAD-2026` with labels `Windows`, `X64`, and `autocad`.
Runner availability alone was not native deployed-byte evidence; the closure
below records the later successful native CD job.

## 2026-08-25 Exact-SHA Closure

Phase 28H is closed for the automated preliminary engineer-handoff contract on
merge SHA `9ac8e7fa017af68bda2cbf96afd84041402ec56f`.

| Gate | Closure evidence | Verdict |
|---|---|---|
| CI | run `32761112599` on exact merge SHA | `PASS` |
| CD and deploy | run `32761730704`, attempt 4 | `PASS` |
| Live artifact verdict | `44/44` coverage rows, `0` fail, `0` needs-evidence | `PASS` |
| BOQ truth | `90/90` assertions across the five BOQ exports | `PASS` |
| SLD topology | `27/27` exact topology/field assertions | `PASS` |
| SLD render rubric | topology, symbols, labels, composition, and lineage all `100%` | `PASS` |
| Load Schedule | `32/32` source/formula/parity assertions | `PASS` |
| A-G variation | `1837/1837` assertions over six fresh projects with scoped cleanup | `PASS` |
| Native AutoCAD | four deployed packages, two canonical floors, `23/23` assertions using AutoCAD 2026 | `PASS` |
| Final anti-forgery | required files, SHA/run binding, freshness, oracle verdicts, and proof-index references | `PASS` |

The deployed artifact evidence is stored by GitHub Actions as
`post-test-evidence-32761730704` (artifact `9534737855`) and
`native-autocad-evidence-32761730704` (artifact `9535527807`). The final gate
job is `97565339181`; the native AutoCAD job is `97564743805`.

Cloud Run serves 100% traffic from gateway `00248-mqt`, web portal `00208-nr2`,
and RAG `00230-qrb`. The live portal title is
`SCAFFOLD | Residential BIM Workspace` and contains no `Mockup` marker.

The closure remains a preliminary engineer-handoff baseline, not construction
approval. The architectural DXF package scorecards are `92.86-100`, but the
package-internal DXF-to-floor-PDF dimension comparison remains explicitly
`NEEDS_EVIDENCE` because floor PDFs are separate exports rather than embedded
in the DXF ZIP. That residual does not override the Phase 28H Solar/BOQ/SLD/
electrical-DXF closure and must not be represented as architectural package
certification.
