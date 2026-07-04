# Phase 27 PLAN - Document Quality Contract Refactor

Status: DRAFT
Recommended execution style: incremental waves with CI/CD after each wave.

## Integrated Plan Set

Phase 27 is represented by a small canonical plan set. Do not treat the
minimal-impact refactor note and this wave plan as separate projects.

- `27-SPEC.md`: why Phase 27 exists and the required 16-document product set.
- `27-CONTEXT.md`: evidence, current code/test gaps, and external reference
  inventory.
- `27-REFERENCE-MATRIX.md`: maps each document to external references,
  calculation/method sources, and known gaps.
- `27-DOCUMENT-OUTPUT-CONTRACT.md`: per-document output contract, minimum
  source ledgers, DB rule, and no-fake-green test contract.
- `27-PLAN.md`: this file; execution sequence by wave.
- `27-HANDOFF.md`: resume/checklist file for Cipher, Codex, reviewers, and
  external coding helpers.

## Minimal-Impact Refactor Architecture

The implementation direction is:

```text
existing generate_all / export API / Documents UI
  -> DocumentQualityContract
  -> service-layer HouseSourceLedger
  -> backward-compatible GeneratorInput extensions
  -> discipline generators consume ledgers
  -> HouseManifest / one-house proof
  -> preview + download + parser + cross-doc + live proof
```

Preserve initially:

- `generate_all`
- existing download/export API surface
- Documents UI flow
- existing `GeneratorInput` fields such as `rooms`, `calc_results`,
  `boq_items`, `spec_json`, `geometry_data`, and `dxf_composition`

Add incrementally:

- `DocumentQualityContract`: one registry for backend, frontend, tests, live
  gates, and review packets.
- `HouseSourceLedger`: assembled from existing DB/spec/runtime data before any
  DB migration is considered.
- `HouseManifest`: maps every generated file to the same project/spec/design_run
  and ledger/source ids.

DB policy:

- Do not start Phase 27 with a DB migration.
- Build the first ledger service layer from current data.
- Open a migration only when the worker documents `DB_GAP_CONFIRMED` with the
  missing source fact, current tables checked, rejected fallback, proposed
  migration, and rollback plan.

## Preservation Map

The earlier minimal-impact plan is preserved in this wave plan as follows:

| Minimal plan item | Canonical home |
|---|---|
| Keep `generate_all`, export API, and Documents UI initially | Minimal-Impact Refactor Architecture |
| Add `DocumentQualityContract` registry | Wave 0 + `27-DOCUMENT-OUTPUT-CONTRACT.md` |
| Add backward-compatible `house_ledger` / `document_contract` to generator input | Wave 0 |
| Build discipline ledgers in service layer | Wave 0 then refined in Waves 2-5 |
| Electrical/Sanitary/Structural/Architecture ownership split | Waves 2-5 |
| Shared PDF/XLSX/DXF/LSP style contracts | Wave 1 + `27-DOCUMENT-OUTPUT-CONTRACT.md` |
| `HouseManifest` / one-house package proof | Wave 5 |
| Preview/download/parser/cross-doc/live proof | Waves 6-7 |

## Parallel Execution Model

Parallel work is allowed only after Wave 0 has produced the shared contracts.
Do not split workers directly into document generators before the common
registry, ledger shape, and manifest shape exist.

### Serial Bootstrap

Wave 0 must be owned by one integration owner because it defines shared
interfaces:

- `DocumentQualityContract`
- `HouseSourceLedger`
- backward-compatible `GeneratorInput` extensions
- `HouseManifest`
- the 16-document current registry
- test/golden guard rules for no-fake-green acceptance

No discipline lane may introduce a conflicting ledger shape or private document
registry. If a lane needs a field that Wave 0 did not define, it must propose a
ledger extension through the integration owner.

### Safe Parallel Lanes After Wave 0

| Lane | Wave | Allowed focus | Must not own |
|---|---:|---|---|
| PDF readability lane | Wave 1 | `OWNER-SUMMARY`, `FLR-PLAN-PDF`, shared PDF style/readability proof | global registry or DB migration |
| Electrical lane | Wave 2 | `ElectricalLedger`, `SLD`, `LOAD-SCHEDULE`, `BOQ-ELEC` | architecture/sanitary/structural ledgers |
| Sanitary lane | Wave 3 | `SanitaryLedger`, `PIPE-LAYOUT`, `FIXTURE-SCHEDULE`, `PUMP-CALC`, `BOQ-SAN` | electrical/service sizing rules |
| Structural lane | Wave 4 | `StructuralLedger`, `REBAR-SCHEDULE`, `STR-CALC`, `BOQ-CONC` | BOQ global price policy |
| Architecture/CAD lane | Wave 5 | `ArchitectureLedger`, `BOQ-ARCH`, `BOQ-DW`, `FLR-PLAN-DXF`, `AUTOLISP`, manifest wiring | electrical/sanitary/structural ownership |
| Preview/test lane | Waves 6-7 | preview inspector, live journey, parser/domain/cross-doc oracles | product source calculations |

### Parallel Merge Rules

- Shared files such as `GeneratorInput`, export registry, manifest builder,
  and live/golden guard files need one integration owner.
- Discipline workers may edit their own generator, ledger adapter, and tests
  only after the shared contract is merged locally.
- Every lane must run its targeted tests plus the shared registry/golden guard
  before handoff.
- A lane cannot mark PASS from local parser proof. The best local-only status is
  `LOCAL_ONLY` or `NEEDS_LIVE_PROOF`.
- If two lanes need the same source field, the field belongs in the shared
  ledger contract rather than duplicated generator logic.

## Guardrails

- Do not weaken existing tests.
- Do not bypass failed gates.
- Do not convert missing evidence into PASS.
- Do not claim construction-grade unless source data and parser proof exist.
- Do not introduce DWG scope.
- Do not add time-based export expiry unless explicitly approved.
- If a document cannot meet the contract, mark it as `NEEDS_IMPLEMENTATION` or fail the current gate. Do not hide it behind `if_present`.

## Wave 0 - Contract Registry And Baseline Audit

Goal: create the truth table before coding.

Deliverables:
- Read and apply `27-REFERENCE-MATRIX.md` plus
  `27-DOCUMENT-OUTPUT-CONTRACT.md`.
- Build a filtered external-reference map from:
  - `google_drive_mcp_standalone/new_downloaded_files` excluding top folder `1. แบบก่อสร้าง (Cad File)` for this pass.
  - `chunked_context_output.json` filtered by useful source: BOQ, spec docs, structural calc. Do not let `หน้าปก1.DOC` dominate retrieval.
  - `electrical_chunked_output.json` filtered by calculation topic: cable size, voltage drop, breaker/MCB, panel, pump, earthing.
- Keep the external-reference map in `27-REFERENCE-MATRIX.md` updated when
  references are accepted or rejected.
- Add or update a `DocumentQualityContract` registry with:
  - doc code
  - format
  - source tables/fields
  - required layout/content fields
  - related documents
  - oracle function
  - live proof requirement
  - current/future status
- Add the first service-layer `HouseSourceLedger` shape without breaking old
  generator inputs.
- Extend `GeneratorInput` only in a backward-compatible way. Do not remove old
  fields in Wave 0.
- Add a `HouseManifest` skeleton contract for one-house proof, even if package
  generation is completed later.
- Generate a baseline audit from current code and latest live artifacts.
- Produce a review packet saying which docs are `PASS`, `FAIL`, `NEEDS_IMPLEMENTATION`, or `NO_PRICE_SOURCE`.

Acceptance:
- Each current document must list one of:
  - layout reference available
  - formula/method reference available
  - no external reference available
  - SCAFFOLD-only contract required
- Registry matches current 16 exports exactly unless explicitly expanded.
- Every current doc has a required oracle or explicit reason why it is not current.
- No current doc can pass with parser-only proof.
- Any required source not expressible by current data is recorded as
  `DB_GAP_CANDIDATE`; it becomes `DB_GAP_CONFIRMED` only after table/model
  inspection and fallback analysis.

Suggested files:
- `src/backend/app/services/document_quality_contracts.py` or similar
- `src/backend/tests/golden/test_live_acceptance_test_contracts.py`
- `scratch/test_live_file_open_artifacts.py`
- `src/docs/testing/manual-test/` for a formal manual QA report if needed

## Wave 1 - Owner Summary And PDF Readability

Goal: fix high-visibility report/readability defects without changing domain logic yet.

Deliverables:
- Owner Summary layout modeled after the pasted executive summary reference.
- Floor Plan PDF label/title block font sizes and anchoring fixed.
- PDF style contract: white background, dark text, readable title block, no overflow.
- Add parser/readability tests for font size proxies, title-block text, and extracted text.

Acceptance:
- Owner Summary no longer dumps raw calc values without labels/units.
- Floor Plan PDF for 2 floors is readable in preview and extracted text.
- Live preview/download still works.

## Wave 2 - Electrical Documents

Goal: fix the worst defect group: SLD, Load Schedule, BOQ-ELEC.

Deliverables:
- A normalized electrical ledger:
  - service type
  - meter/main breaker/panel
  - circuit id
  - load description
  - VA/W
  - current
  - phase
  - breaker
  - wire/conduit
  - grounding/ELCB/VD where supported
- SLD renders real single-line topology.
- Load Schedule renders one-phase or three-phase panel schedule:
  - three-phase must have A/B/C columns
  - one-phase must still have proper breaker/wire/load/totals
- BOQ-ELEC rows generated from the same ledger/catalog/price snapshot.

Acceptance:
- SLD topology oracle passes.
- Load schedule formula/totals oracle passes.
- SLD circuit ids match Load Schedule.
- BOQ-ELEC contains every required breaker/wire/conduit/device item from the ledger.
- Zero price is not PASS unless row has controlled `NO_PRICE_SOURCE` status and release policy accepts it.

## Wave 3 - Sanitary Documents

Goal: fix pipe layout readability and sanitary cross-doc consistency.

Deliverables:
- A normalized sanitary ledger:
  - fixture id/type/room/floor
  - supply/drain/vent route
  - diameter
  - slope
  - riser/main stack
  - cleanout where supported
  - WSFU/DFU
- Pipe layout has whole-house and fixture-detail view if needed.
- Fixture Schedule and Pump Calc consume the same ledger.
- BOQ-SAN excludes electrical/solar items and includes sanitary items only.

Acceptance:
- PIPE-LAYOUT readable and labels pipe systems.
- Fixture count/type/room matches Fixture Schedule.
- Pump/tank calc matches fixture demand.
- BOQ-SAN has no Solar PV or unrelated discipline rows.

## Wave 4 - Structural / Concrete / Rebar

Goal: turn simplified structure outputs into traceable structural documents.

Deliverables:
- Structural ledger:
  - member id/type
  - floor
  - dimensions
  - material/grade
  - rebar bar mark
  - diameter
  - length
  - quantity
  - unit weight
  - actual weight
  - concrete volume
- Rebar Schedule upgraded to bar-bending-like detail.
- STR-CALC supports the schedule/BOQ rows.
- BOQ-CONC includes floors/rooms/members and price source status.

Acceptance:
- Rebar rows have Description, Bar Mark, Unit Qty, Total Qty, Dia, shape/dimensions, unit weight, actual weight.
- STR-CALC and REBAR-SCHEDULE share member/bar ids.
- BOQ-CONC includes all generated concrete/rebar quantities or fails.

## Wave 5 - Architecture BOQ, Door/Window, Floor Plan, DXF, AutoLISP

Goal: make architectural quantities and CAD/helper outputs describe the same house.

Deliverables:
- Room/opening/floor ledger:
  - floor id
  - room id
  - room area
  - wall/opening id
  - door/window schedule ids
  - dimensions
- BOQ-ARCH floor/room breakdown.
- BOQ-DW count reconciles with openings/floor plan.
- FLR-PLAN-PDF and FLR-PLAN-DXF share source ids where supported.
- AutoLISP generated from the same payload as DXF/PDF, not duplicated hardcoded room lists.
- One-house manifest that ties all docs/scripts/drawings to one `design_run_id`.

Acceptance:
- Door/window count is plausible for multi-floor house and reconciles with floor plan/openings.
- AutoLISP has commands/layers/source ids and is clearly helper script.
- One-house package/manifest answers which files belong to the house.

## Wave 6 - Document Preview Inspection UI

Goal: make the UI able to show what is correct or wrong.

Deliverables:
- Card hover/focus inspector:
  - doc code
  - format
  - export id
  - file size/hash
  - project/spec/design_run ids
  - source status
  - stale/preliminary flags
- Preview modal upgraded:
  - PDF: iframe plus extracted text/proof summary
  - XLSX: sheet tabs, headers, unit row, formula/status markers
  - DXF: manifest, units, layer summary, entity counts
  - LSP: command/function list, layer list, audit header
- Preview and download must reference the same export id.

Acceptance:
- User can inspect meaningful details without downloading externally.
- Preview is not blank/generic.
- If a required doc has no parsed summary, the UI shows FAIL/unsupported, not fake readiness.

## Wave 7 - Live End-To-End Acceptance

Goal: prove the whole user journey and all documents on deployed product.

Live test flow:

1. Login through UI.
2. Create project through UI.
3. Open Brief.
4. Submit canonical Thai brief.
5. Answer follow-up until state is complete.
6. Assert no chat loop/correction fake.
7. Run design model through UI.
8. Wait for design_run completed.
9. Open Documents.
10. Assert canonical document cards match registry.
11. Generate all through UI.
12. Preview every document and assert readable content/proof summary.
13. Download every document from the same export id used by preview.
14. Parse every artifact by format.
15. Run document-specific oracles.
16. Run cross-document oracles.
17. Attach evidence JSON, screenshots, hashes, and artifact summary.
18. Clean up only the test project/user data created by this test.

Acceptance:
- No skip.
- No `page.route`/network mock.
- No API fallback that bypasses UI if the UI flow is what is being tested.
- Any required artifact missing, shallow, unreadable, or inconsistent fails the run.

## Suggested Verification Commands

Local first:

```powershell
py -3 -m pytest src\backend\tests\golden\test_live_acceptance_test_contracts.py -q
py -3 -m pytest src\backend\tests\test_generators.py -q
cd src\frontend; npm run type-check; npm run lint; npm exec vitest -- run src/components/DocumentsPage.test.tsx
```

Post-deploy proof:

```powershell
py -3 -m pytest scratch\test_live_file_open_artifacts.py -v --tb=short
cd src\frontend; npx playwright test e2e/live-integration.spec.ts --project=chromium --workers=1
```

CI/CD proof:
- Full CI must pass.
- CD must pass.
- `post-deploy-live-file-open` must include document-specific oracles.
- `post-deploy-live-e2e` must include the full user journey and preview inspection.
- `post-deploy-live-gate` must reject parser-only green.
- Before any delivery claim, inspect the current GitHub Actions run state for
  the branch/commit being delivered. If any required CI, CD, post-deploy,
  live-file-open, live-e2e, live-visual, live-gate, or catalog guard job is red,
  cancelled, skipped unexpectedly, or still pending, do not claim PASS. Run the
  RCA gate first.
- A local test result is not a substitute for GitHub Actions evidence when the
  change affects Brief, Canvas, Documents, export/package, or acceptance gates.

## Stop Conditions

Stop and RCA before continuing if:

- A required current doc returns 404/400.
- A preview is blank/generic.
- BOQ has unexplained zero prices.
- Any discipline row appears in the wrong BOQ.
- Any cross-doc value drift is found.
- A test passes without downloading/parsing the same export id exposed in UI.
- The implementation changes the required doc set without updating the contract registry and tests.
