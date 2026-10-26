# Phase 28I Stair Surfaces, Reservations And Atomic Spec Revision

## Task Identity

Date: 2026-10-08. Worker/self-review: Artesia.
Workspace: `D:\Linux_Work\SCAFFOLD_canvas_detail` only.
Branch: `codex/phase28-engineer-ready-cad`.
Base HEAD: `299a94b6693ba2fc1a2620d8b5be5b0708818763`.
Status: LOCAL_PARTIAL / NEEDS_EVIDENCE. Original goal remains ACTIVE.
This is uncommitted working-tree source work, not an exact deployed SHA.
Inherited dirty changes outside the enumerated stair/transaction hunks are not
approved by this packet. No new phase/worktree or LOD350 implementation.

## Authority References

- `AGENTS.md`; `src/docs/governance/constitution.md`, `skill.md`,
  `REVIEW_PACKET_CONTRACT.md`.
- `.planning/ROADMAP.md`, `STATE.md`, and
  `.planning/phases/28-engineer-ready-cad-cross-artifact/28-SPEC.md`,
  `28-CONTEXT.md`.
- Approved attachment
  `C:\Users\Welcome\.codex\attachments\2d65a855-ac95-499a-bdf4-d13b45746d01\pasted-text-1.txt`;
  `PHASE28I_DETAIL_ACCURACY_CLOSURE_PLAN_20261001.md`.
- `src/docs/testing/LIVE_ACCEPTANCE_TEST_PROTOCOL.md`,
  `SCAFFOLD_CAD_QUALITY_GATE.md` section 12;
  `src/docs/BIM native Series/SCAFFOLD_DXF_COMPOSITION_SPEC_v2.md`;
  `src/docs/SCAFFOLD_BIM_NATIVE_SOURCE_OF_TRUTH.md`.
- Agent OS, DeepSeek role contract, Obsidian second-brain guide, repo
  integration plan and GPT reviewer operating contract were refreshed.
- Inspected [BMA compilation, PDF p.5, clause 23](https://webportal.bangkok.go.th/public/user_files_editor/95/ITA2566/O4/CI/ci-11.pdf).
  Residential stair clear width 800mm minimum, flight rise 3000mm maximum,
  riser 200mm maximum, net going 220mm minimum, access/landing dimensions at
  least clear width, headroom 1900mm minimum. This is an inspected authority
  basis, NOT full current local-permit/legal validation.

## Acceptance Contract

1. R1 MUST: deterministic preliminary U-stair surfaces connect actual adjacent
   persisted FFLs. No renderer-side engineering calculation.
2. R2 MUST: explicit source/profile/orientation wins; invalid or nonfitting
   values fail instead of squeezing or inventing dimensions.
3. R3 MUST: reserve source stair/access envelope on both served floors before
   preliminary packing; preserve room dimensions and protected ownership.
4. R4 MUST: editable StairShaft properties retain geometry/provenance and
   survive existing snapshot/export handoff without mutable aliases.
5. R5 MUST: revision failure cannot publish a newer latest Spec with older
   geometry; source conflicts return descriptive 409, not an incidental 500.
6. R6 MUST: retain unresolved headroom, guard assembly, structure/finish and
   access coordination. A solved surface is not engineer approval or BOQ.
7. R7 MUST: finish actual stair plan/section/Canvas drawing, paired artifact
   truth, exact scale and deployed/native/human gates before Phase closure.
8. R8 MUST: no cloud dispatch/upload before source readiness and cost preflight.
9. R9 NON_GOAL: LOD350 expansion, structural stair reinforcement design,
   changing PDF/XLSX calculation formulas or rewriting unrelated generators.

## Changed Files

| File | Type / scoped reason |
|---|---|
| `src/backend/app/services/calculators/stair_geometry.py` | New pure, versioned U-stair source solver; ordered actual world-coordinate surfaces and declared limitations |
| `src/backend/app/services/calculators/layout_engine.py` | Add validated reservations and optional hard bounds; legacy no-reservation packing retained |
| `src/backend/app/services/brief_materialization.py` | Plan/preflight before mutation; reserve before packing; check actual room boundaries/floor levels; reconcile editable stair sources |
| `src/backend/app/services/spec_service.py` | Defer internal revision commit until geometry succeeds; rollback on failure; creation/revision events after successful commit |
| `src/backend/app/api/brief.py`, `api/design_runs.py` | Typed stair conflict handling with rollback; existing project/auth dependencies unchanged |
| `src/backend/tests/calculators/test_architecture.py`, `test_layout_engine.py` | Actual rise/tread/normals/rotation checks, invalid inputs, no-overlap and unchanged room sizes |
| `src/backend/tests/services/test_brief_materialization.py` | Adapter/source ownership/provenance checks plus real-DB assertions awaiting execution |
| `src/backend/tests/test_architecture_snapshot.py` | Actual surface transport and detached snapshot/restore/export checks |
| `src/backend/tests/unit/test_spec_revise.py` | Actual create_spec service path with mocked session: flush/materialize/commit/event order and failure rollback |
| `src/backend/tests/api/test_design_runs.py` | Real ASGI request with mocked identity/session; both stair conflict codes |
| `src/backend/tests/api/test_spec_versioning.py`, `api/test_brief_state_contract.py` | Real DB/API rollback assertions collected, not executed locally |
| `src/docs/reference/BRIEF_MODE_DEFAULTS.md` | Correct false clause-14 stair attribution; distinguish design choices from inspected authority; no seed migration claim |
| `scratch/review_stair_geometry_checkpoint.py` | Exact-file/JUnit/source binding, independent local rectangle/rise measurements and selected current AST call references |

No migration, permission routing, production database, frontend or CAD
renderer was changed in this checkpoint. `create_spec` retains its normal
commit/event behavior; `_defer_commit` is the internal revise-only option.

## Evidence Matrix

| Requirement | Level | Evidence | Verification | Status | Gap |
|---|---|---|---|---|---|
| R1 | MUST | Versioned solver + actual Floor level reconciliation | Surface geometry tests and 3000mm measured sum | NEEDS_EVIDENCE | Actual DB level/source persistence and downstream drawing not yet proven |
| R2 | MUST | Cardinal rotation, explicit profile, range/fit checks | Invalid/overflow/bool input cases; Decimal rotation canonicalization | NEEDS_EVIDENCE | Full deployed explicit-input path not run |
| R3 | MUST | Reservations and actual persisted-boundary checker | Six local canonical-program packing probes, no rectangle collisions/size changes | NEEDS_EVIDENCE | Real DB protected rooms, circulation reachability, sourced floor envelope/site constraints |
| R4 | MUST | Existing StairShaft properties + snapshot/export adapters | Snapshot/restore and nested alias-mutation tests | NEEDS_EVIDENCE | Actual frozen run and real Files export |
| R5 | MUST | Deferred revision transaction and typed routes | 409 ASGI cases and successful/failing transaction-order tests | NEEDS_EVIDENCE | Real PostgreSQL rollback/API tests collected only |
| R6 | MUST | Source engineering_gaps and headroom needs_data | Actual source JSON measured_mm=null; no fabricated quantities | NEEDS_EVIDENCE | Missing overhead/guard/structure/finish/access source remains mandatory work |
| R7 | MUST | Existing quality/live/native contracts retained | Current scoped local regression only | NEEDS_EVIDENCE | Real stair drawing, paired artifacts, live/native/human acceptance |
| R8 | MUST | Zero dispatch/upload in this checkpoint | Local commands and cost ledger below | PASS | Not a statement about account-wide quota or billing |
| R9 | NON_GOAL | No LOD350 implementation | Scoped review | NOT_APPLICABLE | Original closure scope retained |

## Verification Log

CWD for commands: `D:\Linux_Work\SCAFFOLD_canvas_detail`.
Runtime: `scratch/tooling/phase28i-checks/Scripts/python.exe`;
`SCAFFOLD_SKIP_DB_SEED=1`. No production DB connection was used.

- Initial ASGI probe: 2 FAIL before dispatch because new FastAPI stores
  included routers as `_IncludedRouter` in app.routes. Inspected actual
  runtime; dependencies now read from the original APIRouter while the test
  still sends an actual HTTP request through the included application.
  Retained RED: `scratch/stair-asgi-conflict-first-20261008.xml`.
- Corrected ASGI probe: 2 PASS, 15 deselected. It mocks identity/session and
  failure source, so is not auth/isolation/live proof.
- Final ten-file regression: **640 PASS, 0 failures/errors/skips**, 35.34s,
  **15 real-DB materializer tests intentionally deselected**, 17 warnings
  (existing asyncio-marker and Starlette deprecations).
  Receipt: `scratch/stair-source-geometry-final-v2-20261008.xml`.
  SHA-256: `201f98851445bb9f4c403d10384400547192b7db28fa90fd7fcc85bbac4fbedd`.
  Tests cover snapshot, export adapter, DrawingSet, truth/live-test contracts,
  architecture/layout, materializer adapter, spec revision and design-run API.
  Static live-test contracts are not a deployed browser run.
- The first attempted combined command used a nonexistent truth-test path
  and exited 1 with no tests. Corrected by rg to the existing
  `test_phase28i_cad_truth_contracts.py`; no green claim for that failed command.
- `pytest --collect-only` selected 20 DB/API cases: 15 materializer cases,
  the real revision rollback case and four Brief conflict cases. Discovery
  proves neither execution nor pass. Three are new stair HTTP variants.
- Ruff six production files: exit 0. Scoped git diff --check: exit 0 with
  LF/CRLF conversion notices only. Python compilation and checkpoint readback
  are separate final checks, not full integration acceptance.

Exact current working-file hashes (including inherited consumer files tested)
and selected AST call references:
`scratch/stair-surface-source-checkpoint-20261008.json`.
SHA-256: `e009cbb48a50695b35d173ba139af66a6159667fd528d8f7596e4fd71e94bc10`.
Full-repo CodeGraph/Graphify index is dated October 4 and was NOT regenerated
or claimed current. The checkpoint extracts 10 current textual call references
from selected Python ASTs; dynamic dispatch is explicitly unresolved.

## Visual And Runtime Evidence

No fresh CAD image/native run or deployed browser was produced here.
Previous native receipts in `PHASE28I_STAIR_SOURCE_REVIEW_PACKET_20261008.md`
belong to earlier sparse TEST bytes and are not proof for these new sources.

Current source example: `scratch/stair-surface-source-example-20261008.json`
(27,386 bytes), SHA-256
`8edcd2cfc60a602ad8782c713f7462ad3544a2f610b5a2b24acbf72af912e9eb`.
Semantic geometry SHA-256:
`0db0ba2ff989010aceacc241cb8c82d9b4a97dabcc713cfa56ba725108ea34f1`.
It has 17 actual risers, 15 treads and 3 landings connecting 0/3000mm FFLs.
The nominal 175mm target is NOT falsely printed as each actual rise:
actual rise is 3000/17mm. Shaft/access envelope is 2200x4080mm.
This is a pure-source example, not a real Chat-originated project export.

Canonical 2F/3BR/2BA/1-car room-program packing probes retain every room's
dimensions/area and have no room/reservation rectangle collisions:

| Variant | F1 content bounds (m) | F2 content bounds (m) |
|---|---|---|
| area_rows | 12.00 x 8.58 | 10.00 x 12.08 |
| wet_core_left | 10.00 x 11.58 | 10.00 x 12.08 |
| wet_core_right | 10.00 x 9.50 | 10.00 x 12.08 |

These are measured preliminary packing bounds, NOT sourced building envelopes
or site/setback approval. Optional layout hard bounds are not yet wired to
Brief site constraints. A reserved rectangle does not prove an accessible
door/corridor connection. The gap remains visible and open.

## CAD Quality Matrix

All25 rows remain mandatory. Current checkpoint produces source JSON, not a
new native/DXF acceptance package. Prior evidence is not promoted as current.

| Requirement | Doc row | Code exists | Parser test/current evidence | Live/post-deploy | Status | Owner |
|---|---|---|---|---|---|---|
| AC1024/mm | 1 | Existing generator | No fresh native/output proof | None | PARTIAL_SHALLOW | Artesia |
| Canonical layers | 2 | Existing registry | Stair drawing not yet implemented | None | NEEDS_IMPLEMENTATION | Artesia |
| Audit XDATA per floor | 3 | Existing tags | Stair entity tags absent until drawing | None | NEEDS_IMPLEMENTATION | Artesia |
| Manifest lineage | 4 | Existing source map | Source/snapshot/adapter local tests | None | LOCAL_ONLY | Artesia |
| Building != run | 5 | Existing identity checks | Selected local regression | None | LOCAL_ONLY | Artesia |
| Contiguous floors | 6 | Source planner + floor reconciliation | Rounded FFL/range checks | None | LOCAL_ONLY | Artesia |
| Viewport == scale label | 7 | Existing policy | New stair output unmeasured | None | NEEDS_TEST_PROMOTION | Artesia |
| Scale bar | 8 | Existing scale bar | No fresh native metrology | None | NEEDS_TEST_PROMOTION | Artesia |
| Dimension count >=4 | 9 | Existing generator | Stair dimensions undrawn | None | NEEDS_IMPLEMENTATION | Artesia |
| Dimension tolerance | 10 | Source surfaces + existing map | Actual rise/tread source measurements only | None | PARTIAL_SHALLOW | Artesia |
| DIMSTYLE locked | 11 | Existing styles | No fresh row proof | None | NEEDS_TEST_PROMOTION | Artesia |
| Arrowheads | 12 | Existing styles | Stair UP/DN arrows not yet drawn | None | NEEDS_IMPLEMENTATION | Artesia |
| Lineweights | 13 | Existing registry | Stair layer recipe still open | None | NEEDS_IMPLEMENTATION | Artesia |
| Title block fields | 14 | Existing renderer | Source gaps still required | None | PARTIAL_SHALLOW | Artesia |
| Source status | 15 | Preliminary source + gaps | No headroom/guard approval inferred | None | LOCAL_ONLY | Artesia |
| PDF/DXF scale | 16 | Existing generators | New paired output absent | None | NEEDS_TEST_PROMOTION | Artesia |
| PDF/DXF dimensions | 17 | Existing truth gate | New paired output absent | None | NEEDS_TEST_PROMOTION | Artesia |
| PDF mojibake | 18 | Existing font paths | Fresh glyph proof absent | None | NEEDS_TEST_PROMOTION | Artesia |
| Combined no stacking | 19 | Existing view isolation | New multi-floor stair output absent | None | NEEDS_TEST_PROMOTION | Artesia |
| Fail-closed verdict | 20 | Existing source/truth gates | Local corruption tests retained | None | LOCAL_ONLY | Artesia |
| A6 sections | 21 | Actual surfaces now sourced | Cut/void/slab integration undrawn | None | NEEDS_IMPLEMENTATION | Artesia |
| A7 roof | 22 | Existing roof solver/renderer | Headroom/overhead connection unproven | None | NEEDS_DATA | Artesia |
| X3 setbacks | 23 | Existing site generator | Reservations not site-fit approval | None | NEEDS_IMPLEMENTATION | Artesia |
| DIMSCALE per layout | 24 | Existing styles | No fresh row proof | None | NEEDS_TEST_PROMOTION | Artesia |
| Visual live gate | 25 | Existing UI/live reader | Static contracts only | None | SEPARATE_GATE_NOT_CAD_QUALITY | Artesia |

## Cost Ledger

This checkpoint: zero Actions dispatches, zero Actions/GCS uploaded bytes,
zero native reruns. Two source/checkpoint JSON files total 50,037 bytes,
excluding JUnit diagnostics. No statement that account-wide storage quota is
resolved or monthly costs are zero. Required cloud/native proof remains open;
local checks are not used to bypass it.

## Known Risks

- Layout reserves the full shared shaft/access rectangle but does not yet
  prove corridor/door reachability, common building envelope or setback fit.
- Actual floor void/slab cuts and overhead obstructions are not solved;
  source headroom remains needs_data, not a default 1900mm PASS.
- Preliminary rail centreline is not baluster/guard assembly or structural
  detail. Finish/material quantities and timber texture have no approved source.
- Frozen source transports surfaces but the DrawingSet/renderer still report
  flights unvalidated/undrawn. Keep that blocker until independent surface
  validation, actual plan/section drawing and native verification exist.
- Deferred Spec revision changes a shared transaction boundary. Successful and
  failure ordering are tested locally, but real DB rollback and auth/isolation
  are mandatory before merge/deploy acceptance.
- Isolated local runtime added repo-declared FastAPI/python-jose dependencies
  (FastAPI 0.142.4, Starlette 1.7.0); lockfiles unchanged. Runtime equality with
  cloud was NOT established. Do not infer parity from local tests.
- Historical database seed stair citations are not migrated by a docs edit.
  The new versioned solver does not rely on those false catalog citations.

## Unverified Items And Next Action

1. Independently validate serialized stair surfaces/levels against selected
   source floors, then integrate common floor envelope/circulation/void source.
2. Draw actual A-201/A-202 plan and A-501/502 cut geometry from those surfaces,
   not illustrative stair recipes; connect selected-run Canvas to same source.
3. Run the collected real DB/API tests on isolated DB infrastructure. Retain
   failures; do not weaken old protected-room or site assertions to fit packing.
4. Generate paired same-run PDF/XLSX/DXF/BOQ; measure physical scale and actual
   text bounds. Native open/AUDIT/save DWG/reopen/AUDIT must use identical bytes.
5. Exact-SHA deployed UI/Files/download/hash/isolation/cleanup, full reference
   matrix and human editing gates remain required, subject to cost preflight.

GLM primary: NOT_RUN, user-directed self-review.
GPT secondary: Artesia self-review, not an external reviewer PASS.
Opus UX: NOT_RUN, no frontend edit.
Delivery: LOCAL_PARTIAL / NEEDS_EVIDENCE. Full Phase28I remains OPEN.
