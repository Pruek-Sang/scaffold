# Phase 28I closure execution — 2026-09-09
## Human Decision - Mixed Internal/External Annotations (2026-10-13)

This additive authorization applies to the existing Goal and Phase28I, not a
new phase or permission to weaken acceptance. Internal, external or mixed
annotation placement is allowed. Readability and source truth take precedence
over forcing every label inside a room or using one placement style everywhere.

- Keep readable room names/areas inside. Move colliding or unreadable labels
  to the nearest suitable outside side with a clear path and measured space.
- Arrange external labels in ordered rows or stepped landings, referring to
  the approved review images and drafting references. Each required leader
  must identify its actual room/device; no ambiguous shared trunk or crossings.
- Place text along a readable landing; do not rotate it into an unreadable
  orientation. Retain plotted font minima and actual measured glyph clearance.
- Dimension lines and annotation leaders have separate roles. A dimension may
  have a proper text gap, but its value must come from actual source geometry.
  Do not invent a dimension or substitute a name leader for a dimension.
- Do not move source devices, resize the building, distort geometry, relabel
  scale, change quantities or engineering calculations to improve appearance.
- If the sheet remains dense after external placement, use the existing
  source-backed enlarged sheets. Do not hide required items or shrink text.
- Retain approved overview codes/legend/detail links and own-symbol-edge
  targets; this decision does NOT waive required leader/identity checks.
- Keep the approved pooled resource ceiling and economical evidence policy.
  No budget increase, relaxed collision check, skipped proof or fake PASS.
- First repair routing and the three export regressions, rerun the full
  regression suite, then verify actual output/native/live and same-run
  PDF/XLSX/DXF values and scale. Missing source data remains an explicit gap.

Update scope for this turn: requirements/docs only; no renderer edit, test run,
deployment or acceptance claim. Previous failures remain open. The Goal service
currently reports usageLimited; this document update does not resume or complete
the Goal. Historical ACTIVE entries below describe earlier snapshots.

2026-10-13 measured envelopes / approved pooled search REGRESSION_OPEN:
Human approved whole-sheet pooling without more overall work. Shared cap
3,800,000 states/64s includes static rails and joint routing; no source/font/
scale/clearance reductions. Measured glyph targeted21PASS plus caller50PASS.
Broad890=881PASS/9FAIL; five observer interface failures subsequently fixed,
final targeted28PASS. Full890 NOT rerun; retained36 and three export variation
budget regressions remain OPEN. Actual unchanged e012 source FAIL E201,
R-C-05-4,3,502,977 states/64s; no complete ZIP/current native/live/Ref80 proof.
No commit/push/deploy/upload. Original goal ACTIVE. Review/checkpoint:
PHASE28I_MEASURED_ENVELOPES_POOLED_BUDGET_REVIEW_20261013.md;
scratch/pooled-sheet-budget-checkpoint-20261013.json. Older entries historical.


Status: IN EXECUTION / NEEDS_EVIDENCE. Phase acceptance is not established.
The deployed failure below is a historical September checkpoint, not a fresh
production readback. This remains the existing execution/evidence index, not
a new phase or a claim of GSD execution. Latest local checkpoint: 2026-10-04.

## 2026-10-04 Pinned Catalog Joinery And Brief Revision Continuity

PARTIAL LOCAL IMPLEMENTATION / NEEDS_EVIDENCE. Continues task 30.4.c; the
full-house/R09 roof/window/soffit/corner/stair, exact scale, readability and
Cloud/live/manual closure requirements remain unchanged. Same base SHA and
dirty canonical checkout; no new worktree, migration, seed, commit or deploy.

- `catalog.opening_assemblies.<door|window>` may contain the existing inline
  face/section selection or `{catalog_code, catalog_sha256}`. The latter pins
  the canonical JSON of the selected `CatalogEntry.data`, not an unversioned
  lookup or a manufacturer name. A selected catalog row must be active,
  `kind=opening_assembly`, `discipline=architectural`, `unit=set`. Its data uses
  `scaffold.catalog_opening_assembly/1` with opening type/subtypes, version,
  source reference, face/physical section profiles and aperture ranges in mm.
- `brief_materialization.py::_resolve_opening_assembly_selections` reads
  referenced rows in one batch before room/geometry mutation; the resolved
  selection is reused for every floor. Missing entry, wrong classification,
  checksum drift, missing depth/source, incompatible subtype or out-of-range
  source aperture fail with the existing `OpeningAssemblyInputError` contract.
  Ranges validate the existing aperture: they never resize it to match a SKU.
  Floor replacement still filters protected rooms before physical fit/deletion.
- `Opening.catalog_ref`, copied `assembly_catalog_ref` and the existing Spec
  leaf reference preserve catalog identity/version/hash/source/ranges. Existing
  snapshot serialization now includes optional catalog code; legacy snapshots
  without it restore `None`. Face/depth/range data do not alias mutable catalog
  JSON. Renderer/DB access was not mixed, and no price/BOQ quantity was invented.
- `spec_compiler.py` preserves the prior selection on unrelated Brief revisions
  using a deep copy. Explicit replacement, empty selection and explicit null
  do not inherit the old selection. A legacy null catalog gains no profile.
  This closes a reproduced source-continuity defect, not all revision policy.
- Extended existing suites: ten catalog adapter cases, two malformed-reference
  preflight parameters, six compiler continuity/clear/legacy cases. Strengthened
  the existing snapshot check and existing real-DB freeze case rather than adding
  another full-house export suite. Final rejection cases require the intended
  reason, so indiscriminately rejecting every catalog request cannot pass.

| Evidence under `phase28i-detail-closure-20261001/` | Observed result |
|---|---|
| `opening-catalog-red.xml` | 3 failures / 15 passes: raw/wrapped references unsupported, snapshot catalog code lost. Initial rejection controls only proved generic unsupported-input rejection, not the final detailed reasons |
| `opening-catalog-green.xml` | 23 source/snapshot cases pass, including precise catalog rejection reasons; no failures/errors/skips |
| `opening-revision-red.xml` | 2 failures / 3 passes: unrelated Brief revisions discarded the prior selection; replace/clear already worked |
| `opening-catalog-source-v1.xml` | Intermediate 110 source/snapshot/layout/compiler/adapter cases pass |
| `opening-catalog-final-source-v2.xml` | Final source scope 113 pass, zero failures/errors/skips, 3.810 s |
| `opening-catalog-regression-v1.xml` | Affected source plus architectural DXF/truth scope 335 pass, zero failures/errors/skips, 235.112 s; collected before the last two test-only malformed-reference parameters, covered by final-source-v2 |
| `opening-catalog-db.xml` | One setup ERROR: localhost:55432 connection refused; no DB case body executed. NOT PASS, not skipped |

Final source JUnit SHA256:
`875ce5708b4ece07feaef4b4fa66f3453ec47b7cec9c709b0cf42987f53fe60f`.
Broader JUnit SHA256:
`16032e8d6586f2743992582cb700d3c7f2f6cc9c952cd768bba4ea7a92118b97`.
Commands ran from `src/backend` using the bundled Python dependencies, explicit
local test `DATABASE_URL`, `SCAFFOLD_SKIP_DB_SEED=1`, `--override-ini=addopts=`
and separate basetemp/JUnit paths. Ruff on all six touched files and scoped
`git diff --check` pass (existing CRLF notices only). Regression process exited 0.

| Current candidate file | SHA256 |
|---|---|
| `src/ai/nlp/spec_compiler.py` | `79f014fdb72f7026838f023339a4db3e8bf54b631bcdf0e4cc7d091227dd8e84` |
| `app/services/architecture_snapshot.py` | `267c0f327beadeedab183f9211e409ebd2712f58608bdf6e614cc2f2669b6b94` |
| `app/services/brief_materialization.py` | `3e3ac91d4157c44bfb55642c85a8b8003d6074b2b6cf74502cd281b6751f921a` |
| `tests/services/test_brief_materialization.py` | `0335dc8daa2d6bfa9a506fa95baafb0e9b65a7f81cacbd5971656fbc39750d5c` |
| `tests/test_architecture_snapshot.py` | `a88cdac6d34a64bf3a291fcf0d5696cb833bad13a33d5f4fc712c3be79c2f9a8` |
| `tests/unit/test_spec_compiler.py` | `ecb79de65d291fcdeb70085774940e9dd2556235a33f8797fc8866240f950aaa` |

Measured retained batch: seven JUnit reports total 117,372 bytes; the broader
regression's generated temporary artifact directory has 12 files/641,175 bytes.
Zero Actions/GCS uploads, external evidence downloads, paid reviewer calls or
native reruns. Test exports are controlled fixtures, not a catalog-selected
full-house DB/UI export, and inherit no old native verdict. Existing CI selects
these tests normally, but no Cloud execution/receipt equivalence is claimed.

Remaining source evidence: a trustworthy complete catalog profile/default must
still be selected through the normal Brief path before freeze. No catalog row
was populated from the test's 32/88/38/6 mm values, and no manufacturer
certification or source verification follows from a URI/checksum. Official
TOSTEM B2B PDF retrieval hit the tool size limit; ALUMIL S350 PDF returned 403.
Neither supplied usable complete section evidence in this batch. Do not activate
manufacturer dimensions from partial search snippets. The actual DB test now
covers legacy -> inline -> catalog, stale-pin rejection, repin and frozen-source
isolation, but remains unexecuted after setup. API rollback, real design-run
orchestration, all remaining minor details, BOQ/paired artifacts, exact deployed
bytes/native/Files/isolation/cleanup, cost controls and final human review remain
open. The goal is active; neither 80% reference detail nor Phase PASS is proven.

## 2026-10-03 Explicit Spec Joinery Selection And Protected Replacement

PARTIAL LOCAL IMPLEMENTATION / NEEDS_EVIDENCE. Continues task 30.4.c in the
same dirty canonical checkout/base SHA. This is the supplied-profile source
path, not automatic catalog selection or complete-house detail acceptance.

- `catalog.opening_assemblies` accepts raw or provenanced selections keyed by
  `door`/`window`, containing a required validated face contract and optional
  physical section contract. Existing units/type/checksum/provenance checks
  apply. Missing depth remains missing; no manufacturer dimensions, runtime
  defaults, prices, quantities or DB migration were introduced.
- `opening_layout.py::apply_opening_assembly_selections` is the single pure
  profile-application/fit owner. The Brief adapter derives topology first,
  filters protected replacement rooms, then applies selections. It validates
  aperture/host fit before changing floor-wall adjacency or deleting openings.
  A room protected by room/boundary/wall/opening ownership keeps its openings
  and wall metadata. Selection does not change aperture dimensions or location.
- Editable `Opening.properties` receives the selected profiles and
  `assembly_input_ref` with spec ID, actual Spec leaf field path and selection
  key. An independent test walks that reference for both raw and wrapped Spec
  values. The run snapshot already deep-copies properties; real DB persistence
  and source-revision isolation are specified in an existing-suite test but
  have NOT executed successfully in this environment.
- `OpeningAssemblyInputError` identifies expected invalid selection/fit input.
  The existing Brief API catch/rollback branch now maps it to HTTP409,
  `NEEDS_ENGINEER_INPUT`, field `catalog.opening_assemblies`. This is implemented
  and statically checked, not proven API behavior: its actual request test is
  blocked before the body by local database setup. No auth, orchestration,
  calculator formula, renderer or download contract was rewritten.
- Consolidated two raw/wrapped parsing cases into the stronger persistence/
  source-reference cases, retaining assertions. Final new adapter coverage is
  seven cheap cases plus one real DB case; the existing API rollback case has
  one additional joinery parameter. No old regression sentinel was removed.

| Evidence under `phase28i-detail-closure-20261001/` | Observed result |
|---|---|
| `opening-selection-red.xml` / `opening-selection-green.xml` | Seven interface-red failures, then 31 source tests pass; not artifact-level red proof |
| `opening-adapter-red.xml` | Three failures: two product defects plus one invalid positive fixture (88 mm frame plus 7 mm offset exceeded a 100 mm wall); fixed fixture to 120 mm, without weakening host fit |
| `opening-adapter-red-v2.xml` / `opening-adapter-green.xml` | Two remaining behavioral defects: malformed empty catalog reached DB; protected-room openings were fitted against replacement profiles. Repair passes 50 focused tests |
| `opening-selection-regression.xml` | Intermediate source/snapshot/layout/compiler/architecture/truth scope: 320 pass, zero failures/errors/skips, 178.463 s |
| `opening-input-error-red.xml` / `opening-input-error-green.xml` | Four error-contract failures retained, then 50 focused tests pass |
| `opening-selection-final-source-v2.xml` | Final source/snapshot/layout/compiler/adapter scope: 95 pass, zero failures/errors/skips, 2.690 s; redundant parsing cases consolidated, references independently resolved |
| `opening-selection-db.xml` | One setup ERROR: localhost:55432 refused connection; DB test body not run, NOT PASS |
| `opening-input-api.xml` | One setup ERROR for joinery rollback request; same local DB condition, request/body not run, NOT PASS |

Final JUnit SHA256: `d9ed28118596e65fc5a6060aa17f7a59b8ea7cb058c6814678eb1afba82b48e6`.
Ruff on all six touched source/test files passes; scoped `git diff --check`
passes with only existing CRLF notices. The intermediate 320-case package
regression is not relabelled as final API/DB proof. Its controlled CAD/PDF
exports are not a selected-profile full-Brief export and inherit no older
native verdict, regardless of matching geometry.

Docker readiness failed because the Linux-engine pipe was absent; the local
Docker service and vmcompute were stopped, and the attempted service start
could not open the service. No production DB was used. The normal CI database
is pgvector/pg16 and migration014 requires vector; a plain PostgreSQL alternative
cannot silently waive this prerequisite. No new DB package/service was installed.
Existing `backend-test-gate` selects these service/API tests through its normal
suite, but this batch ran no CI/CD/cloud job: selection is not execution proof.

Measured retained scope: the twelve listed JUnit reports total 135,972 bytes;
the intermediate regression temporary artifact directory is 12 files/641,130
bytes. These are local measurements, not the monthly bill or a complete CD
cost ledger. Zero GCS/Actions uploads, paid reviewer calls, commits or deployments.

| Final candidate file | SHA256 |
|---|---|
| `app/api/brief.py` | `8955d63869c2bff60fe54cc417bc86b73d1c4ecb39585456e24654c0a1afa09d` |
| `app/services/brief_materialization.py` | `c35b3b9641e1b18783e1b432d206b1b37e3dc7c3452cc0aa1cf21f1d881d95f3` |
| `app/services/calculators/opening_layout.py` | `e8d05b66a5b1318e17b220e4ad70c9f3487d23a44b909e45c167cfa78a4182d7` |
| `tests/api/test_brief_state_contract.py` | `71904a065d42cc35e4ab85369e9263b3f1302f64dcaa6b878bb11321e98bbf5d` |
| `tests/services/test_brief_materialization.py` | `11487650586e4f4dd0326d6874cec8defade2d78103c0191f9cbd5a6116689d0` |
| `tests/test_opening_layout.py` | `7dd9e949102c06f1a4961ad012c84adc9735abaafc92bfce9a27eaa7c0174c90` |

Remaining: trustworthy catalog/profile default selection, actual DB/API/run
freeze and full-house exports, sill/head/reveal/soffit/corner/stair assemblies,
BOQ/material quantities/prices, byte determinism, executed equivalent cloud
controls, deployed Files/UI/native proof and final human/engineer review. No
>=80 reference-detail or Phase28I PASS follows from this bounded source work.

## 2026-10-03 Fine-Detail Plan And Cloud Execution Receipt Refinement

DOCS-ONLY / NEEDS_EVIDENCE. Reread the preserved R09 image, A-401/A-501/A-502
comments and canonical plan sections 6.4.3/8.1. The existing plan now explicitly
lists roof courses/joints and perimeter returns, opening face/recess notation,
corner/storey/material edges and section continuation as per-instance mandatory
detail checks. Critical opening/column/roof dimensions remain frozen-source
facts, not reference-derived renderer choices. Apparent front/side widths are
compared by projection, not forced to be equal.

Recorded the existing live/native/render/final-aggregator owners and required
execution/mutation receipts. Workflow inspection found the no-skip step uses
collection output; that is not proof that every required check ran. Shared
module wiring or a current paired assertion count is likewise not final
local/cloud detail equivalence. Task 36.4 must bind executed required IDs,
versions, tolerances and baseline/corrupt-copy/native hashes, failing omitted,
skipped or weakened checks. Native/source/feature controls reuse baseline bytes
under the existing cost policy; unavailable required proof stays open.

No source/test/workflow changes, new export, native run, cloud upload, paid
service, commit or deployment in this refinement. Earlier local checkpoints
below are preserved and not promoted to full-Brief/live/reference-detail PASS.
The user's single final complete-set review and all inherited gates remain.

## 2026-10-03 Owned Section Joinery Depth And Actual Native Components

PARTIAL LOCAL IMPLEMENTATION / NEEDS_EVIDENCE. Continued task 30.4.c after
the host-cut checkpoint below, in the same dirty canonical worktree/base SHA.
No commit/deploy/DB write/cloud upload or paid reviewer. No engineering-load,
BOQ, API, orchestration or `dxf_architectural_views.py` rewrite.

### Contract, Geometry And Failure Detection

- Existing `opening_layout.py` adds immutable optional
  `OpeningSectionAssemblyProfile`, schema `scaffold.opening_section_assembly/1`.
  It owns frame/sash/infill depth, signed host-left-normal centre offset,
  provenance, millimetre units and canonical checksum. Supplied values must
  be finite/nonboolean, positive depths must nest, type/provenance must match,
  and the renderer rejects an assembly outside the physical host thickness
  before any section entities. Facade face widths and aperture dimensions are
  not reused as physical depths. No default depth profile or DB migration.
- Existing snapshot properties preserve/deep-copy the optional depth contract;
  old snapshots acquire neither invented depth nor a new guessed profile.
  Normal production materialization has not yet selected a catalog-backed
  physical depth assembly. The controlled native fixture explicitly supplies
  local-owned values; it is not full-Brief product-source acceptance.
- `opening_assembly_geometry.py::opening_section_detail` extrudes source face
  grammar into frame/mullion, sash and glass/opaque-infill prisms. It reuses
  the installed finite prism clipper extracted in
  `architectural_plan_geometry.py::section_prism_span`; no new calculation,
  price selection or DB/Brief access. `draw_section_views` preflights these
  profiles, draws closed editable native component contours and retains
  opening/host/floor/section/component/profile/recipe refs. Face/detail source
  remains unchanged. This is simple sourced extrusion, not manufactured
  sliding-track, threshold, fixing, seal or weatherproofing certification.
- Missing physical depth or face intent is one readable external section
  note, not fabricated joinery. Actual font bounds reserve its right extent.
  `ARCH_SECTION_OPENING_ASSEMBLY_SOURCE_GAP` blocks affected section sheets;
  legacy geometry/invalid-detail contracts use
  `ARCH_SECTION_DETAIL_SOURCE_GAP` rather than pretending a cut was proven.
- `cad_truth_gate.py::_verify_section_joinery` independently solves host-axis
  inequalities and expected material prisms from frozen inputs; it does not
  import the renderer/clipper/joinery helper. Actual vertices, component/depth,
  host/floor/profile identity, editable/planar state, visibility, viewport
  freeze/clipping and truthful gap text/inventory are checked. A truthful
  missing-source note can pass bounded geometry/lineage truth; it is not
  source readiness, feature completeness or final Phase PASS.
- Four raw orientations include perpendicular, reversed, oblique and
  collinear cuts. Eight actual-component controls each reject delete, move,
  depth change, wrong component, false profile checksum, hidden, duplicate and
  curved contour. Four missing-depth controls reject missing/hidden/false-ID/
  false-text notes. Seven real-ZIP component controls reuse one export and
  include viewport-layer freezing. Eleven profile validation and seven
  preflight cases plus existing snapshot/regression sentinels remain cheap.
  No old test was removed/skipped. Exact old gap assertions were strengthened
  with the new blocking gaps, not relaxed to ignore them.
- Existing CAD/source-truth and paired PDF/CAD live consumers now call the
  new predicate through `build_discipline_cad_truth_report`. This is source
  wiring, not executed Cloud equivalence. Mandatory Cloud component mutations,
  native metrology controls and complete-house/GUI proof remain open.

| Retained local evidence under `phase28i-detail-closure-20261001/` | Result |
|---|---|
| `section-joinery-red.xml` | Two behavioral failures against original product; no errors/skips |
| `section-joinery-green.xml` | Two initial cut/gap cases pass, 4.07 s |
| `section-joinery-controls.xml` | Eight failures: nonexistent local `_mapping` in new oracle; repaired, not hidden |
| `section-joinery-controls-v2.xml` | Eight failures: raw test DXF lacked registered layers; fixture repaired, visibility oracle retained |
| `section-joinery-controls-v3.xml` | Eight pass / one fail: mistaken all-sections pane count; source A-A crosses mullion, expected six frame pieces, B-B ten frame/sash/infill pieces |
| `section-joinery-regression-v1.xml` | Selection error, no tests ran; wrong A2 test-module path corrected |
| `section-joinery-regression-v2.xml` | 346 passed / three failed, 217.87 s; old exact assertions omitted newly required blocking gaps |
| `section-joinery-regression-v3.xml` | 356 passed, zero failures/errors/skips, 189.51 s |
| `section-joinery-regression-v4.xml` | Final recheck after note bounds/strict supplied-profile validation: 356 passed, zero failures/errors/skips, 194.830 s |

### Hash-Bound Native Evidence And Cost

`section-joinery-native-v1` consumes the actual test export registry. Native
AutoCAD opens/AUDITs/save-DWG/reopens/AUDITs and plots nine A layouts, zero
errors/fixes. A-501/A-502 actual native PNGs were internally inspected. The
A-401 image hash remains
`c15c969abe1c148dd84b36922d274972c9f4c7c35485e7b9ff641b8ca0cb0041`;
unchanged facade ink is a scoped regression sentinel, not whole-house parity.

- ZIP `48f7f91e119cb70e313b7a94e1ed88c1ef9b506f3e5f626ad1f37ad82bd3a9dc`.
- A member `9c45bcc3412ef9fe1ffa3537a96cafa16269340684f6b0f911dcd5a4294bb65e`.
- Native PDF `cc6308b6eb46de076e34ebdcfe4b09908aa4c8513aed482bced50c50bb600b2d`.
- Sixteen actual source components at 1:50: ten 100 mm frame/mullion depths
  measure 1.989672-2.010838 paper mm; four 60 mm sash depths measure 1.185328
  mm; two 35 mm opaque door infills measure 0.698515 mm. Physical paper
  tolerance is 0.03 mm. This cut passes a window mullion, not the glazing;
  4 mm glass is proven by the raw perpendicular/oblique/collinear geometry
  cases, not by falsely claiming this native window cut crosses glass.
- Metrology v1/v2 retain the same native bytes. V2 also erases actual native
  frame/sash/infill PDF contours in memory while keeping source DXF data;
  all three controls fail measurement. Existing four erased-FFL-glyph controls
  retain SHX metadata and still reject absent ink. The native utility is local
  proof, not yet a mandatory executed Cloud control.
- Native v1 plotting preceded final missing-source-note bounds/supplied-profile
  validation guards. Those changes affect unresolved/invalid inputs. The
  separately exported final fixture has different exact bytes: six DXF values
  differ, confined to TDCREATE, TDUPDATE, FINGERPRINTGUID, VERSIONGUID and two
  ezdxf timestamp strings. Byte determinism is therefore UNPROVEN/OPEN, not
  silently normalized into a hash PASS. Preserve G/repeated-input closure.
  The final ZIP is native-tested separately as v2 below, not assigned v1's
  native verdict via geometry similarity.
- Measured local native evidence: 54 files / 2,999,676 bytes. Zero Cloud
  uploads/external downloads in this batch. This is not measured monthly/CD
  storage/egress, and no billing reset or budget claim is made.

**Final-code `section-joinery-native-v2`:** the v4 test's actual final export
registry is copied unchanged into a fresh root. Nine layouts again pass native
open/AUDIT/save-DWG/reopen/AUDIT/plot with zero errors/fixes. All nine PNG hashes
match v1, including A-501/A-502; earlier internal inspection therefore refers
to identical plotted images, not an unrelated scenario. Final metrology again
measures sixteen physical components, catches all three component-erasure
controls and four retained-SHX/erased-ink controls on its own exact PDF.

- Final ZIP `141b88e7ba4db4862bd0bc911d6ae58e965d5967a9aed78fc849e2fe3d1d6914`.
- Final A member `a187ce8b270f391933ad76a83730bdebded4cc0ec82d936b76f53f474a59c99d`.
- Final native PDF `893aef8067d63e04b4e3972aa3b549ce37a63405408580c661523551468a9e41`.
- Final DWG `acb142856e865b1ab67c84bcd508814a63e010e641e92f19a46764a891d1ffd9`.
- v2 local evidence is 53 files / 2,979,499 bytes; both retained native roots
  total 5,979,175 bytes. No upload, paid reviewer, production billing operation
  or customer-artifact move. Hash identity, not pixel similarity, governs
  which native verdict belongs to each ZIP/member/PDF.

Final dirty source identities, not a deployed SHA:

| Owner | SHA-256 |
|---|---|
| `opening_layout.py` | `6bbc447fc9dc8498398837181dcbbb789798baa649e4e4b1254a2029572fd3e0` |
| `architectural_plan_geometry.py` | `0f36de0be7d0d3d351ec136b93f309aadf7ff140c8f82f219eb1f1141fd6c1f0` |
| `opening_assembly_geometry.py` | `969ff378eba4439e206ab4d1aa3a43294eb6d275d50f2f3b673a1b02df08fcd6` |
| `dxf_section_elevation_views.py` | `a0768258ae9f08af0aad51a4efa75da2146cce9b9105490f13402567b35d5b33` |
| `cad_package_contract.py` | `80c1ba09e10a8e195dbdcb75a6fdacbf0c3d5c1919d88e773003c79502a4e6b9` |
| `cad_truth_gate.py` | `1f149e5a27a986783f0f902b4578d315d2ab9c244bf044472b74e753239cc28b` |
| Architectural tests | `791e78cc7673df586e46ee37536c4f512867e052b07b6a8330102ef3bcdb1733` |
| Contract tests | `b18ddb7a05a84f42bca00b1efb367edd5de50e6f5e9a636e6be06efa3c8ba865` |
| Snapshot tests | `1ec6eb2e2f33d1c27d8202182508424d9896443129b168f7e338ad75a74ae8b7` |
| Opening profile tests | `918c1327183c8576c04c59f1adfb560bb34f398fd5d334067b19e3d39b23416e` |
| Native metrology utility | `7275765ea7a8fb822ef58f5812b4f862a57a0c348e885617bd87c1d3a8071d68` |

Ruff/scoped diff checks pass (CRLF warnings only). Artesia self-review only.
Source material assemblies/hatches, sill/head/reveal
construction, roof-wall/soffit/corner/stair continuation and depth visibility
remain open. No >=80 reference-detail claim. Full approved Brief source,
BOQ/PDF/XLSX/Canvas/Files, committed/deployed exact bytes, Cloud/UI/account
cleanup and GUI/engineer approval remain mandatory. User comments are not
marked resolved. The active full-house goal remains IN EXECUTION.

## 2026-10-03 Source Wall/Opening Prism Cuts And External FFL Notes

PARTIAL LOCAL IMPLEMENTATION / NEEDS_EVIDENCE. Continued task 30.4.c in the
canonical dirty worktree, base `299a94b6693ba2fc1a2620d8b5be5b0708818763`.
Previous goal turn was progress: slab geometry/oracle/native proof identified
the next source-host repair. No commit/deploy/DB write/cloud upload or paid
reviewer. No calculator, BOQ, API or `dxf_architectural_views.py` change.

### Source Geometry And Independent Truth

- Existing `architectural_plan_geometry.py::section_wall_projection` now clips
  finite cuts through physical wall and opening prisms with installed ezdxf
  clipping. It validates source coordinates, thickness, height, opening START,
  full host span and vertical limits before any section entities are emitted.
  An 80 mm wall is no longer promoted to 100 mm. Reverse, oblique and collinear
  cuts are source-owned; wall material is partitioned around actual cut voids.
- `draw_section_views` consumes immutable cut profiles, retaining wall/floor/
  section/opening lineage on editable native contours. A perpendicular window
  cut shows wall depth, not a fabricated front-facing window width. Projected
  openings use source endpoint projection; degenerate edge-on projections are
  omitted, not expanded to nominal width. The legacy nearest eligible
  projection policy remains limited; visibility/occlusion across room depth
  and complete projection composition are not closed.
- FFL notes are right-aligned in a reserved left bay, outside the finite cut
  envelope. The optional projection note moves below the model envelope. The
  old unused centreline-intersection function was removed after parity proof;
  no second generation pipeline or DB access was introduced.
- `cad_truth_gate.py::_verify_section_host_projection` independently solves
  host-axis inequalities, not the clipper/projection helper. It measures
  actual material coverage, voids, START/height/cut bounds, host/floor/section
  inventory and plotted visibility. The existing slab visibility check shares
  one measurement helper. Existing live CAD/source-truth consumers invoke
  these predicates, but executed cloud/native mutation equivalence is open.

| Retained evidence in `phase28i-detail-closure-20261001/` | Result |
|---|---|
| `section-host-red.xml` | 13 failed, zero errors/skips, 3.746 s against original product code |
| `section-host-green.xml` | Intermediate 7 failed / 15 passed, 3.441 s: unsupported Vec2 cross-method usage; repaired, not hidden |
| `section-host-green-v2.xml` | 22 passed, 2.116 s, including existing roof/slab cut sentinels |
| `section-host-truth.xml` | 23 passed, 67.996 s; independent geometry controls plus actual ZIP/PDF source integration |
| `section-host-regression-v1.xml` | 311 passed, 169.886 s; before final added integration controls/dead-function cleanup |
| `section-host-controls-v2.xml` | 6 passed, 80.332 s; seven additional actual-package host controls, raw cut/FFL controls and nearest-projection sentinel |
| `section-host-regression-v2.xml` | Final 311 passed, zero failures/errors/skips, 292.986 s; complete affected architectural/truth/A2/golden scope |

Six raw-cut mutations run on each of four orientations: fill void, displace
material, move opening, hide opening, forge host, duplicate. Seven real-package
mutations reuse one export: fill void, displace material, move opening, forge
floor, delete material, hide opening and freeze its viewport layer. They must
fail the intended host predicate, not only hash/inventory checks. Existing
roof/elevation/storey/slab mutations remain; no tests removed or skipped.
Final scope is local only, DB seed disabled; 311 is not full-system/live PASS.

### Actual Native Plot, Scale And SHX Controls

`section-host-native-v1` opens/AUDITs/save/reopens/AUDITs and plots all nine A
layouts, zero errors/fixes. Actual A-501/A-502 PNGs were internally inspected;
A-401 native image hash is unchanged from the prior controlled fixture. This
is still the two-storey controlled source house, not the complete user Brief.

- ZIP `d722f1b92d571661da48b213bc35d568b7ac152cfac8ad6d808ee9be01f77e7b`.
- A member `2e5133fc5bae17522d4f2ea8ac129e56cc07ff510eac5f3ce762903bb8fc8994`.
- Native PDF `e1ef63427024261eb49de65b4f4ca5fd5ecc79ca7092d4c40fba76e9ca674f8c`.
- Source slabs retain correct 6 m/8 m section spans and 150 mm thickness at
  1:50. Four cut openings measure about 3.00565-3.00567 paper mm for 150 mm
  wall depth; 1200/2100 mm aperture heights measure 24.003/41.995-42.016 mm.
  These are cut dimensions, not changes to scheduled front-facing widths.
- Four actual native FFL words have 48/58 plotted glyph segments, physical
  glyph height 2.9845-3.0057 mm and 6.002 mm clearance to the cut envelope.
  The first extraction-only attempt failed because SHX becomes plotted vector
  glyphs, not searchable text. SHX annotation identifies each source word;
  actual native strokes and physical bounds are also mandatory, not metadata
  alone. The metrology v2 report erases actual PDF glyphs in memory while
  retaining SHX annotations: all four negative controls are caught.
- Metrology v1/v2 reports retain the same native bytes; v2 adds controls rather
  than duplicating native exports/plots. The utility allows a fresh report
  basename, refuses overwrite and still validates all package/member/PDF hashes.
  Native output preceded unused-function cleanup and final oracle finite-point
  validation. Final oracle rechecked these exact bytes: host inventory and both
  source cuts PASS with four expected walls/two openings each. It is not proof
  that a newer export was native-opened or a deployed SHA was tested.
- Measured native evidence: 54 files / 2,935,320 bytes, zero cloud/external
  downloads. This is local retained size, not a CD/monthly cost measurement.

Final dirty-source SHA-256, not deployed source identity:

| Owner | SHA-256 |
|---|---|
| `architectural_plan_geometry.py` | `098aa6079ff88b9eaa9c67f598f84970f391975c1cd047492a790a9df05ab93c` |
| `dxf_section_elevation_views.py` | `e74f36ea0abd33f4759498d909dde9b9e1df792a1f55d16edae01d0b962d6176` |
| `cad_truth_gate.py` | `e66047341ffe9c38720ad4db765e010b6bcb632999e4769b8c798d6aa34fb78c` |
| `test_phase28_architectural_dxf_views.py` | `e51eb283b228f00ad1fbfda3fec6b873a569c867a871657bcc3b945b77a0bc39` |
| Native metrology utility | `adcd6e5f5cc99f41919a80b110360567d30f6303a3d4b6990a305c7964d37750` |

Ruff/scoped diff checks pass. Artesia self-review only; no external review
result asserted. Section cut frame/joinery depth, material boundaries/hatches,
soffit/roof-wall/corner/stair assembly, full-house/BOQ/source readiness and
UI/cloud/GUI sign-off remain open. Native FFL glyph controls are local utility
proof, not yet a mandatory executed cloud predicate. No >=80 reference-detail
claim or Phase/goal completion follows from these geometry improvements.

## 2026-10-03 Finite Section Slab Cuts And Plotted Visibility

PARTIAL LOCAL IMPLEMENTATION / NEEDS_EVIDENCE. Existing task 30.4.c continued
into A-501/A-502, without refactoring `dxf_architectural_views.py` or changing
calculators, source values, BOQ, DB or export APIs. No commit/deploy/cloud upload
or external reviewer. Prior turn was progress: source/storey code and retained
local/native evidence changed the next safe action.

Reproduced defects: a section slab occupied the entire cut-line length rather
than its footprint intersection, including outside the building and across a
concave recess; section walls still received a 2800 mm missing-height fallback.
The existing geometry helper now clips a finite cut against each source floor
using the installed ezdxf concave-polygon clipper. Separate intervals remain
separate native editable slab contours; reversed/partial/outside cuts are
covered. Source wall heights are strictly preflighted before any section
entities. Missing/zero slab thickness yields a visible source gap; invalid
thickness fails, never becoming a fabricated slab.

`cad_truth_gate.py` uses independent boundary intersections and midpoint
classification, not that clipper/renderer helper, to verify section IDs,
floor/span inventory, actual slab endpoints/FFL/thickness, editable planar
contours and visible gap notes. A later red-proven visibility repair checks
entity/layer plot state and the actual sheet viewport, including frozen layers
and clipped bounds. Existing drafting measurement helpers are reused; no
parallel renderer or generation pipeline was added. Raw model-space unit
fixtures have no package layout; delivered package entities must be visible
in their declared native viewport.

| Evidence under the existing `phase28i-detail-closure-20261001/` root | Actual result |
|---|---|
| `section-source-red.xml` | 12 failed, zero errors/skips, 4.853 s; original source/geometry defects |
| `section-source-green.xml` | 16 passed, 2.255 s; source cuts and existing frozen roof-cut sentinels |
| `section-truth-v1.xml` | 14 passed, 59.265 s; intermediate integration before new mutation/visibility coverage |
| `section-truth-v2.xml` | 29 passed, 86.760 s; seven new actual CAD slab mutations, independent concave/recess cut checks and gap-note omission controls |
| `section-regression-v1.xml` | 460 passed, zero failures/errors/skips, 432.873 s; expanded scope as the previous storey run, before the final visibility guard |
| `section-visible-red.xml` | Five failed / one passed, 3.160 s; hiding actual slabs retained source metadata yet incorrectly passed. The outside cut legitimately had no slab to hide |
| `section-visible-regression-v1.xml` | 298 passed, zero failures/errors/skips, 172.999 s on final guard; complete architecture/truth-contract/A2/golden affected scope, including hidden and viewport-frozen mutations |

Nine section mutations reuse one actual baseline export: delete, extend span,
change thickness, duplicate, wrong section, wrong floor, curved edge, hidden
entity and viewport-frozen layer. Each must fail the intended section predicate,
not just its changed file hash. No tests were removed or skipped. The final
298-case run does not turn the earlier 460-case run into final-guard evidence.
DB seed is disabled; neither run proves DB/API/UI/production acceptance.

The existing live CAD consumer and paired `cad_source_truth` invoke this same
section oracle. Required paired assertion inventory remains 59; local consumer
wiring is not an executed Cloud/CI/live verdict or mutation parity proof.

### Native Bytes, Scale And Remaining Visual Defects

`section-native-v1` opens/AUDITs/save/reopens/AUDITs with zero errors/fixes and
plots all nine A layouts. A-501/A-502 actual PNGs were internally inspected;
human editability/reference approval remains NEEDS_EVIDENCE.

- ZIP: `8bed5e580eb80bb31ebbdf8d07006ac870cf1663b4bc4d22392eefc09808b587`.
- A member: `446118eedbec3d6ffc1d3bd05f8aaea564e82f5a25a5d54d678e1f5ef659d068`.
- Native PDF: `26d6587e9c743e95cc003ee9d6cf5ce2c4729bca12303858b3809d50229c28a2`.
- Actual native metrology: at 1:50 the source 6 m/8 m section spans measure
  119.993828/159.998826 paper mm; 150 mm slabs measure 3.005663-3.005674 mm.
  Relative floor levels and alignment are checked too, within locked 0.25 mm
  paper tolerance. A-401 source-opening/roof/fascia/slab checks remain measured.
- This native run preceded the visibility-only oracle amendment. Renderer and
  geometry helper checksums are unchanged since that run. The final oracle was
  executed again against this exact retained ZIP: both source cuts report two
  measured slabs, no slab source gaps/issues, and PASS. No native identity was
  reassigned to the newer test export; duplicate plots were avoided.
- Measured native folder: 53 files / 2,918,469 bytes; zero cloud uploads or
  external downloads. This is local retained evidence, not a CD/monthly bill.
- Native visual defects remain: FFL text lies close to/over the wall envelope;
  A-502's `OPENING IN PROJECTION` note intersects the wall outline. Cut openings
  are still plain rectangles without proper source-host void/frame clipping.
  Section code still handles opening START positions as centres and clamps
  thickness to a minimum 100 mm; those source accuracy issues are not waived.
  Roof-wall/soffit/trim/stair/corner assembly and full-house detail remain open.

Obsidian A-501/A-502 comments were reread: both explicitly inherit A-401 detail
requirements. Their unchanged `Not reviewed` label is not approval, and the
controlled opening fixture is not the full requested Brief.

Final dirty-source SHA-256 (not a deployed commit):

| File | SHA-256 |
|---|---|
| `src/backend/app/services/generators/architectural_plan_geometry.py` | `e23c7e559627005b285add224ed9b70dbee9bdf88c7957b29dd70095ef2cb0fa` |
| `src/backend/app/services/generators/dxf_section_elevation_views.py` | `194bcfa8281640b089a36ba10ffea85424c1da53538df9cab60087abfc0688ef` |
| `src/backend/app/services/generators/cad_truth_gate.py` | `0168c2f0d0deb54b62bb9059884d3d22137018089d691fb08ca6f48cfaa9f015` |
| `src/backend/tests/services/test_phase28_architectural_dxf_views.py` | `419894260e3366b6d6bd55fa610ecbc9d711f7ecdf635b9d996c83f45074ca3b` |
| Native metrology utility in this evidence root | `0cefb2b2662021ceacfbb9d52420ca577520bbc0f2229c3e2fb62a7fb59e460f` |

Artesia self-review only; no GLM/GPT/Opus external result is asserted. Delivery,
all mandatory reference details, full-house consistency and the active goal
remain NEEDS_EVIDENCE. The next section repair must freeze host opening spans,
physical wall cut/void geometry and external FFL/projection notes before adding
material/trim detail; green slab tests cannot establish that broader readiness.

## 2026-10-03 Source Slab/Storey Projection And Fail-Closed Readiness

PARTIAL LOCAL IMPLEMENTATION / NEEDS_EVIDENCE. This checkpoint implements the
bounded prerequisite in task 30.4.c; it does not close roof-wall/soffit/corner
assemblies, the full-house objective or local/cloud equivalence. Same dirty
base HEAD `299a94b6693ba2fc1a2620d8b5be5b0708818763`, canonical workspace only.
No commit, deployment, DB write, cloud upload, paid reviewer or subagent.

### Source And Renderer Contract

- `architectural_plan_geometry.py` preflights every source wall height/level,
  including walls without openings. Missing, boolean, nonfinite or nonpositive
  heights fail before CAD elevation entities are emitted; the elevation renderer
  no longer supplies a 2800 mm fallback. Section rendering is not rewritten.
- The frozen export adapter defines floor level as slab top/FFL. Source slab
  bottom is therefore `FFL - thickness`. CAD/A2 now draw the sourced outer slab
  edges using each floor's own projected footprint, not the whole building's
  width. Missing/zero thickness or absent outline is omitted with a visible
  gap; invalid thickness is rejected. No beam, column or wall extension is made.
- Only overlapping source walls on the same world facade plane are compared
  for an unresolved wall-top/upper-slab-underside junction. Recessed facades are
  not falsely treated as same-plane joins merely because a 2D projection
  overlaps. This outer-edge baseline is not a solved slab/beam assembly.
- `cad_package_contract.py` carries blocking junction/source gaps to elevation
  and section contracts and the existing assumptions report. Incomplete legacy
  contract payloads receive `ARCH_STOREY_SOURCE_GAP`, not invented identities,
  geometry or PASS. Renderers still reject invalid geometry independently.
- `cad_truth_gate.py` independently recomputes source slab corners and gaps,
  then inspects actual closed planar CAD contours, floor/view identity, FFL,
  thickness and visible gap notes. It does not call the rendering projection
  helper. The paired A2 oracle measures registered PDF slab vectors too.
- Accurate projection of an incomplete source is not engineer readiness:
  `storey_source_readiness` fails the paired gate whenever source junction/slab
  gaps remain. A gapful existing fixture now explicitly proves this distinction.
  Renderers do not change calculators, source dimensions, quantities or prices.

Upstream follow-up remains open: `brief_materialization.py` still materializes
some wall heights as `Decimal("2.80")`; floor levels/slabs have separate source
owners. A difference between wall top and slab underside can require a beam or
assembly explanation, not automatic wall-height retuning. No materializer or
calculator repair is claimed by this batch. Missing structural facts stay gaps.

### Retained Red, Regression And Mutation Evidence

Evidence root: `scratch/acceptance-runs/phase28i-detail-closure-20261001/`.
Tests extend existing architecture/truth/golden modules; no tests are removed
or skipped. DB seeding is disabled, so these are not DB/API/live proofs.

| Retained evidence | Result and limitation |
|---|---|
| `storey-red.xml` | Ten failed / zero errors/skips, 3.556 s against original product behavior: omitted slab contours and accepted invalid/missing wall heights |
| `storey-green.xml` | Ten passed, 2.193 s; intermediate narrow renderer proof |
| `storey-integration.xml` | Fourteen passed, 71.886 s; intermediate source/CAD/A2 integration |
| `storey-oracle-v2.xml` | Twenty-nine passed, 84.977 s; actual-entity/vector mutation and live consumer/aggregator mechanics |
| `storey-regression-v1.xml` | 425 passed / 17 failed, 411.728 s: sixteen incomplete legacy-contract adapter failures and one obsolete review-only expectation |
| `storey-contract-v2.xml` | 75 passed / one failed, 9.410 s; remaining old exact gap-set expectation |
| `storey-contract-v3.xml` | 76 passed, 9.799 s; incomplete-source contracts remain blocking and gapful actual A2/CAD readiness fails |
| `storey-regression-v2.xml` | 442 passed, zero failures/errors/skips, 403.451 s on final code; expanded MEP, architectural, truth, materialization, snapshot, openings, room-program, A2 and golden integration scope |

One joined-storey export is reused for nine new corrupt copies: CAD slab
deletion, thickness change, displacement, wrong floor identity, duplication
and curved edge; actual PDF slab deletion, displacement and thickness change.
Each fails its specific independent storey predicate. Existing roof/frame/
fascia and other mutation controls remain. Recessed/joined/gapful cases and
source immutability are separately checked, not inferred from entity counts.

The existing live consumer invokes the same paired oracle on downloaded bytes.
The final evidence validator now requires **59 assertions**, including global
`storey_source_readiness` and four `A2:<direction>:storey_geometry` predicates.
Missing predicates are rejected by golden negative controls. This supersedes
the historical 54-assertion inventory, but is local wiring/mechanics evidence
only: no deployed/cloud execution, native mutation run or final anti-forgery
PASS is claimed. Normal CD must not omit these required checks to meet budget.

### Final-Code Native Pilot And Cost Boundary

`storey-native-v2` uses the joined-source input exported by final regression,
not a reassigned earlier package. AutoCAD Core Console opens DXF, AUDITs,
saves DWG, reopens and AUDITs with zero found/fixed errors at both stages.
All nine A layouts plot. A-401's actual native PNG was internally inspected;
this is not GUI editability, final user approval or reference-detail >=80.

- ZIP: `600b8ad76894e0b178ab78ed8f82b9c569bdb9add3fe7c776edc15379595cb8d`.
- A member: `8a6e7bf51b267b310a865c8604a3a3c5c998db8f112a6f143c25e0cae5aafc68`.
- Native PDF: `ca3f2a4973948de0a65d64c694394338eafabd68a6c6f835b0ea5da47e7bc24e`.
- `output/elevation-opening-native-metrology.json` verifies actual ZIP/member/
  PDF hashes and independently registers eight source slab contours. At 1:100,
  source thickness 150 mm expects 1.5 paper mm and measures 1.481671-1.502837 mm;
  8 m/6 m spans measure 80.0100/60.0075 mm within the locked 0.25 paper-mm
  tolerance. Source opening/frame/glazing, 370 roof pattern segments and four
  source fascia faces are also measured. This utility is explicitly a controlled
  local fixture, not a general approved-house or live oracle.
- The fixture has four sourced openings on only two facades. Blank other
  facades do not prove that the full requested house has no openings there.
  Soffit/corner/section trim and full source assembly details remain open.
- Final native folder: 53 files / 2,915,206 bytes, including local input,
  expanded package, logs and native plots. Zero uploads/external downloads;
  not a measured CD/monthly bill. Intermediate `storey-native-v1` is retained
  under its own hashes and is not substituted for final-code native evidence.

Final tested dirty-source SHA-256 identities (not a deployed commit):

| File | SHA-256 |
|---|---|
| `src/backend/app/services/generators/architectural_plan_geometry.py` | `61ffca460a57947ee0f3655c896851ab25bfac0362a3eafcff998a80cd9d2f4c` |
| `src/backend/app/services/generators/cad_package_contract.py` | `341a47d38f5e31f199b83c75e8a4d2ac9de0db5d2d476b0cce0a1ce788c4f911` |
| `src/backend/app/services/generators/dxf_section_elevation_views.py` | `7fd3829debcf63dd6bd93b7807bf0a2357bb6a0c141c3a5e64f76b044724b21d` |
| `src/backend/app/services/generators/elevation_generator.py` | `ef5aa0cf2a33514d7191af95767b605cdd2b6d84a2bba958879e361d6094f8e1` |
| `src/backend/app/services/generators/cad_truth_gate.py` | `206dd35780352e1c449a6931605ea8530aedb4ffd12aa8c660376b37557d8196` |
| `scratch/governance/assert_live_acceptance_evidence.py` | `3398d5353b1d30d5ff7b7bede3488a4b52aa1e323e844a57310cd7f11934f388` |
| `src/backend/tests/services/test_phase28_architectural_dxf_views.py` | `33593636c9a34a19a1f13d9569517f3836893f4047a7d4f10abbc13ecda0000d` |
| `src/backend/tests/services/test_phase28i_cad_truth_contracts.py` | `958a2113b48d5aaf1e39aefd2840bb5c27c20bda0c5ee188e58876d21d95899f` |
| `src/backend/tests/golden/test_live_acceptance_test_contracts.py` | `909416e17fdd4966a252fc9386d9bf7cdfdf5929a91f73be6109681934376e85` |

Retained open work: full-house Prompt/Brief/API/Files parity, all reference
details including soffit/corners/stairs, section source fallback, Canvas,
BOQ/ledger truth, committed-SHA live/cloud execution, GCS cost/IAM proof and
final human/engineer review. This checkpoint does not approve unrelated dirty
files, establish engineering safety or complete the active goal.

Final scoped Ruff check passes for the nine changed source/test/gate files and
native metrology utility; tracked `git diff --check` passes (only CRLF conversion
warnings). Artesia self-review is scoped to this checkpoint. No external
GLM/GPT/Opus reviewer result is asserted; final Delivery remains NEEDS_EVIDENCE.

## 2026-10-03 Architectural Detail Checklist Refinement

Documentation-only refinement of existing tasks 25.3/30.4/36.4 in the canonical
closure plan, section 6.4.3. Required detail is tracked per sheet/facade/floor/
source instance, including window/reveal tone, roof pattern, eaves and building
corners/storey joins. Missing source cannot be classified as not applicable.
Critical opening dimensions and column axes remain source-owned; graphic tone
cannot supply them. Section 8.1 remains the shared local/cloud acceptance rule.
Final user review is of the complete set, not an interim pilot. This plan update
claims no additional implementation, test execution, deployment or cloud PASS.

## 2026-10-03 RCP Readable Room Labels And Independent Truth

PARTIAL LOCAL IMPLEMENTATION / NEEDS_EVIDENCE. This later checkpoint supersedes
the six-red-case current-state wording in the retained fascia checkpoint below;
it does not supersede the full-house objective, missing source or final gates.
Same dirty base HEAD `299a94b6693ba2fc1a2620d8b5be5b0708818763`, canonical
workspace only. No deployment, DB write, cloud upload, paid reviewer or subagent.

### Bounded Implementation And Verification Contract

- `cad_package_contract.py` reserves RCP side rails before physical viewport
  fitting. Top notes and bottom legend remain separate reserved bands.
- `discipline_dxf_package.py` places source-room text before provisional device
  text, while retaining real symbols/control geometry as obstacles. A typed
  internal-fit failure defers both full room name and ceiling note to editable
  paper-space labels with an actual room-boundary anchor. No room is removed,
  font compressed or model coordinate rescaled. Ordinary source/geometry errors
  are not caught as text-fit failures; labels that exceed available rails still
  fail rather than silently truncate. Long-name continuation coverage is open.
- `dxf_architectural_views.py` preserves the original unwrapped room fields in
  source tags for that projection; no new ceiling value is inferred. Numeric
  ceiling-height parity remains unproven because DrawingSet has no frozen
  first-class ceiling-height field. `CLG VERIFY` is still a visible source gap.
- `cad_truth_gate.py` independently inspects source room names, closed WCS
  outlines, exact name/ceiling inventory, actual leader/dot targets, plotted
  text bounds and name/ceiling/device clearance. It uses source polygons and
  native viewport transform, never the renderer's annotation-placement solver.
- `cad_rendered_drafting_gate.py` now inspects RCP paper labels/notes for viewport
  intrusion and paper-text collisions. Different callouts retain 2 mm clearance;
  the name and ceiling within one RCP callout require an actual 0.5 mm gap and
  cannot overlap. This is not a waiver based on shared source ID.
- Existing live file-open verification calls `verify_cad_package_truth` on
  downloaded bytes, which invokes the same new room oracle. That is local
  wiring evidence, not proof of executed deployed/cloud checks or final
  anti-forgery required-check inventory closure.

Evidence root remains `scratch/acceptance-runs/phase28i-detail-closure-20261001/`.
The existing MEP test module is extended, not replaced with a fixture-only gate.
DB seed is disabled for these local tests; this is not DB/API/live acceptance.

| Retained evidence | Result and limitation |
|---|---|
| `rcp-priority-red.xml` | The early provisional-text unit case passed even before its renderer patch; it is not a red proof. Retained v3's six failures and `rcp-priority-v1.xml` are actual product-red evidence |
| `rcp-priority-v1.xml` | Three failed / two passed; provisional text ordering alone did not fix dense/rotated or narrow-room generation |
| `rcp-rail-v1.xml` | Seven passed: the six original regression variants plus controlled one-light PDF/DXF/schedule integration |
| `rcp-oracle-v1.xml` | Test harness failed on untagged paper entities during mutation selection; baseline source oracle had passed. Not a geometry failure or acceptance result |
| `rcp-oracle-v2.xml` | Two passed; source baseline plus eight actual-entity mutations and controlled lighting integration |
| `rcp-oracle-v3.xml` | Three passed; source baseline, nine mutations, controlled lighting integration and existing house variation matrix |
| `rcp-clearance-v1.xml` | One passed after the measured within-callout gap correction; actual overlapping name/ceiling remains rejected by both truth and drafting |
| `rcp-regression-v1.xml` | 428 passed, 389.15 s; broad scope includes the original six cases. Started before the final gap/oracle guard amendments, so this is intermediate evidence |
| `rcp-regression-v2.xml` | 428 passed, 392.23 s; 428 collected, zero failures/errors/skips on final current code. Includes the original six package-generation cases, actual mutation checks and the existing variation matrix |

Mutations reuse one exported baseline: wrong name, deleted ceiling, deleted
leader, displaced leader anchor, displaced dot, tiny font, label over viewport,
displaced source room outline and overlapping name/ceiling. Each must fail its
specific independent rule, not just any incidental package error. The fixture
has ten source rooms on two floors, with east orientation; it is synthetic
local input, not a fresh production Brief or persisted export.

### Native Pilot And Cost Boundary

`rcp-native-v1/output-B/local-native-report.json`: E-ELECTRICAL opens, AUDITs,
saves DWG, reopens and AUDITs with zero found/fixed errors at both stages.
Twelve actual E layouts, including panel continuations, plot to native PDF.
E-101/E-102 images were internally inspected; this is not GUI editability or
the user's final human sign-off. Switch/control inventory is zero in this
fixture and visibly needs source input; no switch completeness is claimed.

- ZIP: `402b038b346218bee60fad5cab724ccaf42b9acc5e1b3ac621b5173aff5203d1`.
- E member: `4e87f3738e1470d6ae5f17e9c2b1b1ca744ed64e78d1f250cf90b9cacd3b1735`.
- Native PDF: `ae4daf91c9123a66abaedd15018523349d8b0d258b47f034d8efba605d097247`.
- `rcp-native-metrology.json` independently registers all ten frozen room
  outlines against actual PDF vectors. At 1:75, a 5 m source span expects
  66.6667 paper mm and measures 66.675 mm; all required shapes fit 0.25 mm paper
  tolerance. Every full source room name is found once on its floor's native
  page. Extracted PDF text-box height is not a physical glyph cap-height proof.
- First metrology invocation failed on an incorrect manifest lookup. The
  corrected script reads `proofs/cad_package_contract.json`; the successful
  report checks ZIP/DXF/PDF hashes and refuses to overwrite existing evidence.
- Measured v1 folder: 59 files / 9,155,436 bytes including local input, expanded
  package and native logs/plots. Zero cloud uploads/external-download bytes;
  not a measured normal CD/monthly billing estimate.

Final-code native repeat: `rcp-native-v2/output-B/local-native-report.json` and
`rcp-native-metrology.json`. Twelve native E pages, zero open/reopen AUDIT
errors/fixes; all ten room shapes/names measured again. Same source case,
fresh actual exported bytes from the final regression test; no reuse of v1
identity. E-101/E-102 PNG hashes equal the internally inspected v1 plots,
while vectors/metrology are recomputed against the v2 PDF.

- ZIP: `f44db6c94411c831f6411053e23d049291b769cdd5a0ddc036b666f560bd9794`.
- E member: `6cf45e939b81c14cdb5993b19a0544050fad72f8bd1d54e7f18044e706a77b11`.
- Native PDF: `62b9af91f51caed7113faaf16756c615c96db9b870bc83945c66d43dbe78b523`.
- Local folder: 59 files / 9,155,359 bytes; no uploads/external downloads.

Final tested dirty-source file SHA-256 identities (not a deployed commit):

| File under `src/backend/` | SHA-256 |
|---|---|
| `app/services/generators/cad_package_contract.py` | `d416c067dc4a86d88e1eaeb16793944a3db70df8641b08dfc6bfa9a384553b53` |
| `app/services/generators/discipline_dxf_package.py` | `f1f47db258ecad59f272e2be47313aa31761a965c597a5d36cce887e495019aa` |
| `app/services/generators/dxf_architectural_views.py` | `a10289681ccfa8fb91b67401a7ac4b13adfc1e6ef93af37e907a26c6f50e9705` |
| `app/services/generators/cad_truth_gate.py` | `89d320e4c29ce772bae4cc77f685de7ca3ae548d0fbe2cf3dd31fad627612cad` |
| `app/services/generators/cad_rendered_drafting_gate.py` | `9b576e3802f7e1fa4511699bc0149c222eaa3a76f9bf7302fd5f612e58019a03` |
| `tests/services/test_phase28_mep_dxf_mapper.py` | `456cde498cc17c7b74907a9db824759f091b9603d33aa5fa43cf1a23950ec119` |

Ruff passes on changed source/test/metrology files; scoped `git diff --check`
passes. No test was skipped, xfailed, removed or weakened to restore fake
architectural geometry. Retained strict source-gap/legacy aggregate failures
remain intentionally separate from valid RCP/MEP lineage assertions.
Legacy unsolved elevation roofs continue to produce aggregate package FAIL;
green RCP source checks do not make those missing architectural facts correct.
Next bounded work remains source-owned roof-wall/soffit/corner/storey assembly,
then section/plan/A601 coverage, priced
BOQ, complete production Brief/Files/Canvas and GUI/live/cloud closure remain
open. Phase 28I and the full-house goal are not complete.

## 2026-10-03 Source Fascia And Frozen Ancillary Isolation

PARTIAL LOCAL IMPLEMENTATION / NEEDS_EVIDENCE, existing 28I-25.3/30.4/36.4.
Same canonical workspace/base and active full-house objective. Artesia self-review;
no subagent, worktree, commit, deployment, DB write, cloud upload or paid reviewer.

| Requirement | Evidence / owner | Current status |
|---|---|---|
| Resolve physical fascia before freezing, without renderer defaults | `roof_geometry.build_roof_edge_trim`; Brief materialization records `roof.fascia_drop_mm`, provenance, versioned vertical-fascia profile and roof checksum | Local preliminary; default drop 200 mm is a proposed profile, not engineer/manufacturer approval |
| Keep supplied dimensions and reject invalid input before aggregate mutation | Existing protected-plane/vertex guards; explicit 180/320 mm cases; invalid negative input preserves plane/boundary/flush state | In-memory adapter checked; real DB/API transaction unproven |
| Freeze and hydrate without nested source mutation or adapter data loss | Ancillary hydration now deep-copies nested values; geometry-loader carries independent `edge_trim` in parsed and DB adapters | Pure snapshot/parse tests checked; DB adapter execution still unproven |
| Retain editable source-size fascia in four CAD/PDF facades | Closed `A-ROOF-EDGE` polylines and A2 vector contours from validated source faces; gable/hip/mono x tile/metal cases | Local checked; no guessed board thickness, soffit or fixings |
| Reject wrong delivered geometry despite intact metadata | Independent source-edge/drop projection in CAD truth; PDF vector inventory; delete/drop/displacement/plane and erased-PDF mutations | Local checked; existing cloud consumer now requires all four `fascia_geometry` assertions (54 paired assertions total) |
| Do not hide incomplete assemblies or claim complete BOQ | Package contracts collect nested trim gaps into sheets and assumptions; native title reads three gaps rather than NONE DECLARED | Net takeoff exists, but material/catalog/price/ledger/BOQ integration remains open |

Net fascia length is the sum of real 3D outer-edge lengths in metres. Net face
area is horizontal edge length times the specified vertical drop in square
metres, including sloping verges; no waste factor or price is inferred.
Formula: `FASCIA-OUTER-EDGE-LENGTH-AND-VERTICAL-FACE/1`. Physical quantities are
source evidence only until authoritative ledger/BOQ routing is proven.

### Red Tests And Verification

Evidence root: `scratch/acceptance-runs/phase28i-detail-closure-20261001/`.

- `fascia-source-red.xml`: eight missing-interface cases and one real shallow
  ancillary-hydration mutation failure. Import errors are interface red, not
  evidence of a faulty geometry formula.
- `fascia-source-v1.xml`: 76 calculator/snapshot tests passed.
- `fascia-materialization-red.xml`: four real missing-persistence/invalid-input
  failures; `fascia-render-red.xml`: six missing editable-fascia failures.
- `fascia-render-v1.xml`: 17 selected adapter/render cases passed.
- `fascia-oracle-red.xml`: paired contour inventory caught new PDF fascia not
  yet classified by the old verifier; this was not an erased-fascia oracle red.
- `fascia-oracle-v2.xml`: 14 selected actual-artifact/gate-mechanics tests passed;
  four CAD mutations and erased actual PDF contour were rejected.
- `fascia-gap-v1.xml`: seven snapshot/actual-artifact cases passed after nested
  gap propagation and parsed-adapter changes.
- `fascia-regression-v1.xml`: 375 passed before the final gap/adapter amendment.
  This scoped intermediate green is not the final candidate verdict.
- `fascia-regression-v2.xml`: 418 passed / eight failed, 366.25 seconds. Full
  MEP coverage exposed the failures below; they are not waived by the earlier
  architecture result.
- `rcp-multiline-red.xml`: real two-line room-name/ceiling overlap before the
  bounded spacing fix. `rcp-multiline-v1.xml`: three selected tests passed,
  including actual measured ink clearance without shrinking either font.
- `fascia-regression-v3.xml`: **421 passed / six failed**, 638.70 seconds;
  427 collected, zero errors/skips. Same expanded scope as v2 plus the one
  measured multi-line test. This is a failed candidate, not a final green.

### Expanded Regression Findings And Bounded Follow-Up

| Finding | Source-backed diagnosis | Disposition / owner |
|---|---|---|
| Floor-PDF/DXF bounds and MEP-XDATA tests expected an aggregate PASS or no errors | `_input_from_spec` supplies a legacy roof without `solved_geometry`; independently paired floor bounds and circuit/fixture/route assertions still pass, while missing elevation roof must fail the package | Tests now require scoped parity and the exact aggregate FAIL. No geometry, score threshold, quality-gate error or source-gap requirement removed |
| Four SLD-state exports, live-B sanitary export and oversized sanitary export fail before their target assertions | Whole discipline-package generation enters `_reflow_room_annotations` for RCP; actual dense/rotated room text cannot clear source geometry and other labels at the selected scale | Current candidate defect; preserve those six regression cases. Do not claim they are pre-existing or fascia-caused without a historical comparison |
| Wrapped RCP room name intersects the following ceiling label | `_place_room_label_group` formerly used a one-line height even for multi-line MText; actual test name bottom 3611.33 mm and ceiling top 4135.50 mm overlap | Bounded renderer correction measures actual zero-origin font bounds and places the next row below the complete preceding text plus required clearance. Strict collision rejection retained |

`fascia-rcp-diagnosis.json` captures the first failed placement without changing
generation behavior: source bedroom bounds `(3400,5000)-(7100,8800)` mm, name
525 mm / ceiling 375 mm model-text heights, actual occupied text/symbol bounds
and options. It is diagnosis only, not a generated CAD acceptance artifact.
No room/device position, source quantity, load, price or calculation was changed.
The script rejects overwriting retained diagnosis evidence on a repeated run.

Next bounded RCP task: fit source-room labels and device callouts at the actual
selected paper scale, adding source-backed detail/continuation when the room
cannot carry the required text. Keep complete floor overview and all source IDs;
do not lower the 3.5 mm room-name/2.5 mm body minima, hide a room, skip the RCP,
or catch the error and return an incomplete package as PASS. Validate rotations,
dense rooms and siblings with independent plotted bounds before deployment.
The multi-line spacing repair alone does not establish that this larger task
is closed. Final expanded v3 leaves exactly these product cases red:

- `test_dxf_sld_uses_the_same_topology_symbols_and_connections`: four variants
  (none/direct meter, none/CT, ready, installed), failing RCP room placement.
- `test_live_scenario_b_room_program_fits_readable_sanitary_scales`: failing
  initial RCP placement for the rotated full room program.
- `test_oversized_sanitary_plan_emits_source_backed_enlarged_zones_at_1_50`:
  Bathroom word needs 2119.8 mm at 350 mm model-text height, while its available
  horizontal room width is 1960.0 mm. It still fails rather than shrinking text.

All other expanded cases, including the existing controlled RCP/native-note
integration assertions, passed. This does not establish whole-program zero
regression, source DB persistence or deployed/native coverage for those six
scenarios. Observed full-run time increased from v2's 366.25 s to 638.70 s;
do not attribute that difference exclusively to one code change without a
controlled profile. Include bounded placement-search profiling in the RCP
follow-up; do not buy repeated cloud runs while the local candidate is red.
Ruff and scoped diff checks pass. No tests were skipped, xfailed or removed.

### Native And Visual Evidence

Retained scoped local pilot: `fascia-native-v2/output/local-native-report.json` and
`elevation-opening-native-metrology.json`. Nine A layouts plotted; DXF open,
AUDIT, save DWG, reopen and AUDIT found/fixed zero errors at both stages.
Source fixture IDs are stable synthetic unit identifiers, not production
stored-export records. Each pilot has its own hash-bound registry; different
pilot bytes must not be represented as one immutable production export.
The subsequent v3 integration run generated different ZIP/PDF/member hashes;
the native verdict below applies only to the v2 registry, not to those fresh
bytes or a claimed deployable v3 package. No additional native/cloud pilot was
run after the expanded candidate remained red.

- ZIP: `80915a0f56ab4811246cafebc03b062fd32a404d3b6e16d7ef25688aa2520ccf`
- DXF: `fafd27005364f4200b741023d05edf9f32e539464b0a41d9d24e3d2a6e6b69a6`
- Native PDF: `ff7690ced93b5419ff8b8f38d2ab8cada9cb6ebba6b3d075ba5a0f089a825c33`
- A2 PDF: `4139cc99969d0c78cd566860ce8b6500f06f00385775db384204f0379a47e1fa`

At A401 1:100, source fascia drop 220 mm measures 2.20133-2.20135 mm on native
paper, against expected 2.2 mm, within 0.25 mm paper tolerance. Sixteen fascia
segments match; existing 370 roof-pattern segments and opening/frame/tone
metrology remain matched. A2 individual facades retain physical 1:50; different
sheet compositions are not forced to have identical apparent screenshot size.
Native A401 and all four actual A2 renders were internally inspected. The
storeys still have unresolved assembly gaps: this is not >=80 reference-detail
approval or the approved complete-house scenario.

Final pilot folder measured 3,052,555 bytes including four A2 PNGs; no upload.
This is local folder size, not measured CD retention, egress or monthly billing.
Ruff, compileall and scoped diff whitespace checks passed before documentation.

### Next Required Work

Resolve roof-wall/soffit/corner/storey assemblies and actual section cuts from
source, then propagate proven physical takeoff into ledgers/BOQ with sourced
prices. Preserve pending stairs/whole-house/Canvas/Files/live/human work. Neither
local tests nor Core Console close the full goal; no score threshold was reduced.

## 2026-10-02 Visible Roof Covering And Paired Native Proof

### Task Identity And Acceptance Contract

PARTIAL LOCAL IMPLEMENTATION / NEEDS_EVIDENCE, existing 28I-25.3/30.4/36.4.
Same workspace/base HEAD and authorities as the source-joinery checkpoint below.
No new worktree, commit, deployment, DB write, cloud upload or paid reviewer.
The active goal and final user/engineer review remain open.

| Requirement | Level | Evidence | Status / gap |
|---|---|---|---|
| R1 Cover only observer-facing solved roof surfaces; retain physical silhouette | MUST | roof_material_presentation orthographic projection; CAD/A2 source faces; gable/hip/mono x tile/metal direct tests | Local checked; not arbitrary complex roof support |
| R2 Material courses/joints clipped to actual face, stable origin and paper spacing | MUST | Editable native HATCH plus PDF vectors; independent cad_truth_gate projects source without recipe helper | Local checked, including erased/overflow/wrong material/axis/density/plane/tone/outline controls |
| R3 Missing roof or covering profile cannot trigger plausible invented geometry | MUST | Elevation legacy triangle removed; visible gap TEXT; unsupported material retains outline and explicit warning | Local checked; section legacy fallback and sourced fascia/soffit still open |
| R4 A2 and A401 roof values/patterns agree from one export registry | MUST | Actual vector/edge inventory and clipped hatch refit; four roof_geometry and four roof_covering assertions | Existing cloud consumer now requires 50 paired assertions; cloud execution/checksum parity not proven |
| R5 Real native output retains hatch, frame/tone and physical size | MUST | Core Console DXF/AUDIT/DWG/reopen/AUDIT/9-layout plot; independent native vector registration/metrology | Controlled local fixture only; no GUI/human/live verdict |

### Changed Files And Verification Log

Scoped owners: `roof_material_presentation.py` (projected material axes),
`dxf_section_elevation_views.py` (editable covering/gaps), `elevation_generator.py`
(actual vectors, excluding zero-length hatch points), `cad_truth_gate.py`
(source geometry/material/physical-pattern and PDF checks), existing cloud
consumer, existing architectural/golden tests and controlled native metrology.
No calculator quantity, roof area, price, load, route or database schema changes.
`dxf_architectural_views.py` was not refactored in this checkpoint.

Evidence root: `scratch/acceptance-runs/phase28i-detail-closure-20261001/`.

- `elevation-roof-covering-red.xml`: six actual missing-covering failures.
- `roof-oracle-red.xml`: invalid test fixture lacked required slope, not a
  product oracle red. Corrected fixture retained in the existing integration test.
- `roof-oracle-red-v2.xml`: actual erased HATCH was not caught by the old oracle.
- `roof-oracle-v2.xml`: paired PDF check caught one zero-length boundary point;
  generator now excludes degenerate points without suppressing visible lines.
- `roof-oracle-v3.xml`: 5 selected tests passed, 130.39 s; real paired artifact
  mutations included. Golden fixtures are gate-mechanics proof, not live evidence.
- `roof-regression-v1.xml`: 291 passed / 4 failed. Four old tests relied on
  fabricated legacy elevation roof markers for semantic PASS. Their source
  lacks solved roof geometry. Expectations now require visible gaps, absence of
  invented roof profiles, failed roof-profile predicates and aggregate FAIL;
  unaffected sheet/category >=80 assertions are retained. No score threshold
  was lowered and no gap was relabelled as a roof profile.
- `roof-legacy-gate-v2.xml`: 3 passed / 1 failed on the stale pending-human
  expectation; a local semantic failure already short-circuits that verdict to
  FAIL. Corrected expectation separately passed before the final regression.
- Final selected regression: `roof-regression-v2.xml`, 295 passed in 193.53 s,
  selected zero skips. Includes opening/layout/snapshot, architecture/source
  truth, A2 semantic, consumer anti-forgery and existing MEP variation/lighting
  sentinels. This is not DB, full backend or live acceptance.
- Root-config Ruff passed for scoped generator/oracle/test/native-script paths.
- Scoped compileall and tracked diff whitespace check exited 0; CRLF warnings
  reflect existing Windows checkout behavior, not changed acceptance policy.

### Visual And Runtime Evidence

`roof-native-v1/output/local-native-report.json`: 9/9 A layouts plotted,
zero AUDIT errors found/fixed at both stages. Exact source identity:

- ZIP: `484a111c17bdba86826f6e498ab6592ed171f184034830d3b242c298eefdbbd6`
- A-ARCH DXF: `6f8a4c9937e77fdf631a3c8a3984da09aab68b18d0355d34c90af3adcb2f1b0e`
- Native PDF: `8f2904262e26d43e57570391f697acca0817255146a952549cbd5d2b02ac8fb6`
- A2 PDF: `aad60c33e9d232dd47169ca82d811d529f2d16666b84ec2e680cf728adb38147`
- A401 PNG: `7e49c81b93b55f235227e4fd0735f327a8061cdb5afb42d7886097d15ec8e376`

Controlled run/export: `f7722586-5588-54f4-a010-691881030275` /
`215cc7a8-1695-5154-b19e-1015da1b68a3`; not a fresh full-house UI scenario.
Extended `elevation-opening-native-metrology.json` measures 370 native pattern
segments (SOUTH/NORTH 110 each, WEST/EAST 75 each), matched to actual delivered
HATCH geometry. Native plot tolerance remains 0.25 paper mm, not the <=1 model
mm source predicate. A401 actual overview scale 1:100; A2 views 1:50. Neither
file is forced to fake identical apparent scale; physical geometry is preserved.
Actual native A401 and all four A2 pages were internally inspected.

Local native evidence folder measured 2,946,542 bytes at this checkpoint;
source ZIP 171,634 bytes. This is not a CD/GCS monthly bill or complete-run cost.

### Known Risks And Unverified Items

Texture now renders, but the controlled facade is still sparse: storeys remain
visually detached where source wall height and FFL differ. Fascia/soffit,
roof-wall/slab/corner junctions, true reveal/sill/head assemblies, sections,
A601/Canvas detail and complete-house inventory remain open. The pilot does not
establish reference-detail >=80. Missing critical source is not an aesthetic
license to invent columns, roof thickness or junction assemblies.
The 50-check consumer is wired locally, not executed in cloud. Deployment,
actual Files/Preview/Download, DB lineage, isolation/cleanup, cost reservation,
GUI editability and user/engineer sign-offs remain NEEDS_EVIDENCE.

## 2026-10-02 Source Joinery, Bounded Tone And Native Pilot

### Task Identity

PARTIAL LOCAL IMPLEMENTATION / NEEDS_EVIDENCE; continuation of existing
28I-25.3/28.1/30.4/36.4, not a new phase. Artesia implemented/self-reviewed
in `D:/Linux_Work/SCAFFOLD_canvas_detail`. Base HEAD remains
`299a94b6693ba2fc1a2620d8b5be5b0708818763`; unrelated dirty work preserved.
No commit, deployment, cloud upload, database write or external reviewer.
The full goal remains active. The user's final review has not occurred.

### Authority References

AGENTS; active goal attachment; October detail plan 6.4.3/8.1 and tasks
25.3/28.1/30.4/36.4; Phase 28 contract; Agent OS; CAD quality skill and
25-row quality contract; PDF skill; Live Acceptance and Review Packet contracts.
Existing graph navigation is advisory; actual source was used to verify owners.
Earlier Obsidian defect concerns are retained, not treated as approval.

### Acceptance Contract

| Requirement | Level | Evidence | Status / remaining gap |
|---|---|---|---|
| J1 Source selects the assembly before freeze; no renderer-selected dimensions | MUST | OpeningAssemblyProfile in opening_layout; AI-owned materialization stores properties; validator checks schema/type/mm/provenance/checksum | Local source tests pass; real DB/API materialization not run |
| J2 Nested profile changes cannot mutate an older snapshot or its input payload | MUST | Deep copies at opening serialization/deserialization; regression changed 60 to 500 mm after freeze and found the original shallow-copy defect | Local red reproduced, repaired and retested |
| J3 CAD and A2 share frame/leaf/pane/glazing/tone contours without resizing apertures | MUST | opening_assembly_geometry consumes frozen profile and aperture only; separate A-OPEN-FRAME/GLAZ/TONE layers; actual LWPOLYLINE/LINE/HATCH | Local real bytes and native plot tested; other drawing families still open |
| J4 Erasure, displacement, crossed pane, off-plane frame, overflow or black tone must fail independently | MUST | cad_truth_gate recomputes from source, not the drawing helper; real DXF/PDF mutation controls | Selected local tests pass; deployed controls not run |
| J5 Cloud consumer cannot omit A2 joinery notation predicates | MUST | Same paired oracle in existing live producer; aggregator requires all four joinery_notation checks; missing-check negative control | Consumer wiring locally tested; no cloud execution or recipe-checksum parity claim |
| J6 Native plot preserves frame, pane count and declared gray notation | MUST | Controlled native A401 metrology, actual PDF vectors and internal image inspection | Controlled local pilot only; full >=80 detail/human/live remain NEEDS_EVIDENCE |

### Changed Files

- `calculators/opening_layout.py`: frozen versioned preliminary joinery profiles,
  checksum validation and source-side selection for newly derived openings.
- `brief_materialization.py`: persists profile in existing Opening.properties;
  existing protected user/engineer geometry branches remain in place.
- `architecture_snapshot.py`: deep-copy nested opening properties on both sides
  of the frozen-run boundary. No schema or DB migration.
- `generators/opening_assembly_geometry.py`: shared pure contour recipe; no
  Brief/DB access, engineering formulas, manufacturer values or price selection.
- `drawing_conventions.py`: source joinery, glazing and tone layer registry.
- `dxf_section_elevation_views.py` / `elevation_generator.py`: actual source
  assembly contours and visible missing-profile gaps. No generator-wide rewrite.
- `cad_truth_gate.py`: independent contour/line/hatch geometry, source profile,
  intensity and PDF-vector parity checks, including missing/duplicate details.
- `scratch/governance/assert_live_acceptance_evidence.py`: four required paired
  notation checks added to the existing canonical report consumer.
- Existing opening/snapshot/architectural/golden tests extended; materialization
  DB test assertions added but not executed this checkpoint.
- Existing controlled native metrology script extended, not a new native suite.

### Verification Log

Evidence root: `scratch/acceptance-runs/phase28i-detail-closure-20261001/`.

| Evidence | Actual result / classification |
|---|---|
| opening-assembly-source-red.xml | 7 failed: required source assembly interface absent; contract red, not artifact proof |
| opening-assembly-source-green.xml | 27 passed across opening/room-program/snapshot tests |
| joinery-red.xml | Actual generated DXF had zero inner-frame contours; artifact-detail red |
| joinery-green-v1.xml | 19 passed, 1 failed: nested source mutation leaked into snapshot; real snapshot defect |
| joinery-regression-v1.xml | 278 passed, selected zero skips |
| joinery-regression-v2.xml | 288 passed in 169.38 s, selected zero skips; extended DXF/PDF mutations, consumer controls and MEP sentinels included |
| Ruff / scoped git diff --check | Passed; normal LF/CRLF warnings are not test failures |
| joinery-native-v1/output/local-native-report.json | All 9 A layouts plotted; DXF open/AUDIT/save DWG/reopen/AUDIT, zero errors found/fixed |
| joinery-native-v1/output/elevation-opening-native-metrology.json | Controlled 4-opening measurement and frame/leaf/pane/tone/glazing inventory PASS; reference detail NEEDS_EVIDENCE |

Final selected command (cwd `src/backend`; pinned local deps in PYTHONPATH,
`SCAFFOLD_SKIP_DB_SEED=1`, normal addopts overridden for this local selection):

```powershell
py -3 -m pytest tests/test_opening_layout.py tests/test_room_program.py tests/test_architecture_snapshot.py tests/services/test_phase28_architectural_dxf_views.py tests/services/test_phase28i_cad_truth_contracts.py tests/semantic/test_phase_23_6_contracts.py::TestA2Elevation tests/golden/test_live_acceptance_test_contracts.py tests/services/test_phase28_mep_dxf_mapper.py::test_phase28_house_variation_matrix_is_source_driven tests/services/test_phase28_mep_dxf_mapper.py::test_one_light_inventory_reaches_real_pdf_dxf_and_schedule_geometry -q --tb=short --override-ini='addopts=' --basetemp=D:/Linux_Work/SCAFFOLD_canvas_detail/scratch/acceptance-runs/phase28i-detail-closure-20261001/joinery-regression-v2 --junitxml=D:/Linux_Work/SCAFFOLD_canvas_detail/scratch/acceptance-runs/phase28i-detail-closure-20261001/joinery-regression-v2.xml
```

This is selected local verification, not the full app suite, DB acceptance or CD.
Mutations share generated baseline bytes: 10 DXF details (erased frame/pane/
glazing/tone, displaced frame/glazing, crossed pane, overflow tone, black tone,
wrong-plane frame) and 4 PDF details (erased frame/tone/glazing and black tone).
The inherited aperture/source/scale controls remain. No weakened predicates.

### Visual And Runtime Evidence

Native pilot reuses the exact v1 regression ZIP, not a regenerated export:

- ZIP SHA-256: `366e109ea3f83d7c2b21608ebb50aa5450c049cc982ff87c9cfbd98e0253b29b`
- A-ARCH DXF: `2be2b06f037bd18aa9d0e999e6b56c07bac81a8a4ee2ee062d135ad132f7d5f4`
- Native PDF: `86b991cdc69b6ada8b796e559dc1abe4c8086c3a0dae39bf541973d47f173365`
- Native A401 PNG: `b1472cd37a36967f450db31c57cbbcebf3dbbab8c135569cf275f19e42ac8f84`
- Same controlled run/export IDs as the earlier architectural fixture;
  this is not the agreed full-house Brief scenario.

Actual native A401 PNG inspected internally. Grayscale PDF vectors preserve
8 bounded tone bands at approx 0.74902 gray and 8 glazing strokes at approx
0.85098 gray. Every controlled window has one inner frame/two panes/four
glazing strokes; every opaque door has one inner frame/one leaf/no glazing.
Two tone bands per opening. Aperture START/width/sill remain source-derived.
Native paper tolerance 0.25 mm is separate from the independent DXF/source
1 mm tolerance; it does not certify all native entity coordinates.

Actual A2 pages 1/4 inspected from generated PDF vectors at physical 1:50;
all four pages are checked by the paired oracle. Frame separation is clearer
than the native four-facade overview at 1:150. No final reference-detail score
is assigned. The overview remains too sparse for the full amended contract.

### Known Risks And Unverified Items

- Selected preliminary joinery faces (window frame 40 mm/sash 25 mm, door
  frame 50 mm/sash 30 mm) are versioned design assumptions, not manufacturer,
  safety or material certification. Aperture size remains independent. Real
  reveal depth/fixings/material/cost still need sourced input.
- Old/protected openings without profiles are not silently retrofitted.
  Their missing-profile notes are visible; detail readiness stays blocked.
- Plan/section/A601/Canvas assembly propagation is not yet closed. Roof
  covering/eave/fascia/soffit, corners/storey junctions and occlusion remain open.
- The native fixture still uses historical legacy roof profiles and separated
  storey rectangles. Its successful AUDIT/plot does not validate those roof/
  junction details. A2 explicitly reports unresolved roof source instead.
- TrueColor tone survived the local native style, but this is not a GUI
  editability sign-off or proof that every production plot device behaves alike.
- Actual DB materialization/protected-record retention, full Chat/Brief/API,
  Files/Canvas/download/isolation/cleanup and deployed native/cloud controls
  remain unverified. Final recipe/rule checksum equivalence remains open.
- Cloud runs/uploads this checkpoint: 0. No current bill/quota measurement or
  budget hard-cap claim. Evidence was reused locally; required proof not deleted.
- Delivery remains PARTIAL / NEEDS_EVIDENCE. No >=80/full-phase PASS.

## 2026-10-02 Source-Projected A2 PDF And Required Paired Truth

### Task Identity

PARTIAL LOCAL IMPLEMENTATION / NEEDS_EVIDENCE, continuing 28I-30.4/36.4.
Artesia implements and self-reviews in `D:/Linux_Work/SCAFFOLD_canvas_detail`.
Base HEAD remains `299a94b6693ba2fc1a2620d8b5be5b0708818763`; existing dirty
work is preserved. No commit, deployment, cloud upload, database write or
external reviewer this checkpoint. The approximate sibling-PDF defect in the
historical checkpoint below is locally repaired, not a current accepted live
result. Full Phase 28I and the amended goal remain open.

### Authority References

AGENTS; mandatory goal attachment; canonical October detail plan 6.4.3/8.1
and 25.3/30.4/36.4; Phase 28 SPEC/CONTEXT/28I-PLAN; ROADMAP/STATE (historical
September status, not current runtime proof); Agent OS and relevant operating
contracts; BIM DXF composition/convention; CAD quality, Graphify and PDF skills;
Live Acceptance Protocol and Review Packet Contract. No GSD execution claimed.

### Acceptance Contract

- R1 MUST: PDF and CAD select actual directed wall hosts/floors and project
  source START/end, wall height and FFL without resizing/recentering source.
- R2 MUST: missing frozen facade/roof/host source stays explicitly gapped;
  flat legacy openings cannot invent facade ownership or guessed roof profiles.
- R3 MUST: inspect actual PDF vectors, all four facade inventories, physical
  scale/5 m bar, plotted text size and geometry clearance against independently
  source-checked CAD. Metadata declaration is not geometric proof.
- R4 MUST: corrupt real wall/aperture/PDF geometry while retaining source IDs;
  every negative control fails its relevant predicate on one shared export.
- R5 MUST: live producer, proof index and final consumer require the same
  paired report and full predicate inventory; bind both exports to run/hash/
  size and the CAD package used by native proof. Skipped/missing proof blocks.
- R6 MUST: native open/AUDIT/save/reopen proof is local controlled-fixture
  evidence only, not >=80 reference-detail, full-Brief, GUI or live acceptance.

### Changed Files

| Path / owner | Bounded change and purpose |
|---|---|
| `generators/architectural_plan_geometry.py` | Shared pure `ElevationFacade`, host/floor span preflight and building-wide projection origin; source ownership without renderer-generated facts |
| `generators/dxf_section_elevation_views.py` | Extract only the duplicate elevation projection/selection; consume shared source geometry; section/roof recipes not rewritten |
| `generators/elevation_generator.py` | Replace approximate PDF path with frozen composition; actual source-only walls/openings/validated roof edges, preferred 1:50 uniform scale, reserved text bands and explicit gaps |
| `generators/cad_truth_gate.py` | Source-check actual wall contours as well as apertures; add actual PDF/CAD vector and physical-scale verifier; detail status remains NEEDS_EVIDENCE |
| `tests/services/test_phase28_architectural_dxf_views.py` | Extend existing integration with two levels/four directed faces/north-east headings, actual vector mutations and local invocation of the live parser/report consumer |
| `scratch/test_live_file_open_artifacts.py` | Generate A2 once in shared registry; same bytes for parser and paired oracle; canonical `elevation-pdf-cad-truth-oracle.json`, accumulator and proof index |
| `scratch/governance/assert_live_acceptance_evidence.py` | Require paired report, all four faces' predicates and exact native/artifact-index lineage; no new exports or weaker fallback |
| `tests/golden/test_live_acceptance_test_contracts.py` | Ten gate-mechanics cases including nine omissions/tampering controls; synthetic envelopes never count as artifact/live proof |
| `scratch/acceptance-runs/phase28i-detail-closure-20261001/verify-local-native.ps1` | Force outer array to prevent PS5 single-row unrolling; preserve exact native registry bytes |

Generator paths are under `src/backend/app/services`, tests under `src/backend`.
No calculator formula, DB, BOQ, auth endpoint or frontend change in this batch.

### Evidence Matrix

All paths below are relative to
`scratch/acceptance-runs/phase28i-detail-closure-20261001/`.

| Requirement | Level | Evidence and verification | Status | Gap |
|---|---|---|---|---|
| R1/R2 | MUST | `elevation-pdf-source-red.xml`: two failures on old empty/approximate source path; four-face/two-floor actual PDF vector assertions then pass; no unrelated-facade opening replication | PASS locally | Full real Brief/DB/source assembly proof remains open |
| R3/R4 | MUST | `elevation-wall-oracle-red.xml`: wall reduced 250 mm was incorrectly accepted before fix. `elevation-pdf-final-v4.xml`: 168 selected tests pass; six real PDF mutants, ten actual DXF mutants and six invalid tolerance controls fail | PASS for tested scope | Frame/mullion/recess/covering/occlusion and all-sheet reference features not accepted |
| R5 | MUST | `elevation-pair-aggregator-red.xml`: missing required report fails ten cases. `elevation-pair-aggregator-green.xml`: 12 pass. `elevation-consumer-v3.xml`: real local generator bytes pass existing live format/semantic/report writer plus final binding validator | PASS for local wiring | No deployed API/UI/Cloud execution. Local report intentionally has unknown CI binding and cannot be submitted as live PASS |
| R6 | MUST | `elevation-pdf-native-v1/output/local-native-report.json`: nine A layouts; open/reopen AUDIT zero found/fixed. `elevation-opening-native-metrology.json`: physical ratio verified on actual native PDF | PASS controlled fixture only | Native GUI editability, final preferred composition, full-house and production bytes absent |
| Full amended goal | MUST | Requirements and unresolved source/detail tasks retained in canonical plan | NEEDS_EVIDENCE | Roof/window/eave/corner detail, whole-house parity, BOQ, Canvas/Files, live/cleanup and final human/engineer review remain mandatory |

### Verification Log

Backend cwd; bundled local dependencies in PYTHONPATH;
`SCAFFOLD_SKIP_DB_SEED=1`; pytest `--override-ini='addopts='`. No DB proof.
Selected architecture/truth/A2/house-variation/one-light sentinels:
`elevation-pdf-final-v4.xml`: 168 passed / 138.41 s, no selected skips.
Gate-mechanics suite: 12 passed / 1.47 s. Local real-byte live-consumer
integration: one passed / 30.33 s, reusing the same CAD/PDF exports for all
mutations; no network/API call. Pinned Ruff with root config passed for all
changed Python. Final combined `elevation-pdf-final-v6.xml`: 258 passed in
150.41 s, no selected skips. It includes the preceding architecture/truth/A2/
house/one-light suite plus the complete existing live-contract guard suite.
Ruff and compileall passed after the final edits; scoped diff whitespace check
passed. This is selected local regression, not the full backend/DB/live suite.

Final command, backend cwd:

```text
py -3 -m pytest
tests/services/test_phase28_architectural_dxf_views.py
tests/services/test_phase28i_cad_truth_contracts.py
tests/semantic/test_phase_23_6_contracts.py::TestA2Elevation
tests/golden/test_live_acceptance_test_contracts.py
tests/services/test_phase28_mep_dxf_mapper.py::test_phase28_house_variation_matrix_is_source_driven
tests/services/test_phase28_mep_dxf_mapper.py::test_one_light_inventory_reaches_real_pdf_dxf_and_schedule_geometry
-q --tb=short --override-ini='addopts='
--basetemp=<evidence root>/elevation-pdf-final-v6
--junitxml=<evidence root>/elevation-pdf-final-v6.xml
```

The first consumer diagnostic failed because its test calculated the repo
root one directory too high; that harness path was repaired. The next failed
the unchanged A2 semantic contract because its visible wall-unit description
was missing; the PDF now says `Wall/opening dimensions: mm; floor levels: m`.
Expected values and format/semantic assertions were not relaxed.
The combined v5 run (257 pass / one fail) also exposed a stale source-text
guard expecting the old numeric-row Load Schedule parser. Existing E2E code
already checks nonempty unique circuit IDs and exact main/detail/calculation
inventory, visibility and 100% print scale. Only that guard was updated to
require these stronger existing conditions; no live E2E/product assertion was
removed or changed. This is a local source-contract repair, not proof that the
updated deployed workbook has passed the browser journey.

### Visual And Runtime Evidence

Native candidate is the v4 controlled package copied unchanged into
`elevation-pdf-native-v1/input`, not a fresh Brief house or live export.
Initial PS5 native invocation failed its one-package array selection before
AutoCAD ran. That is a harness failure; it remains recorded separately.
Fresh-output rerun with identical registered bytes completed successfully.

- ZIP SHA-256: `b539704c15ed2250b07bd1e8c9449d19da8a2530f2657a7c17619fdbf70543e0`.
- A DXF SHA-256: `d612b84d80441f4aa0729285b6480715e9aa3b8ce71c75a390d9b4e0ab805932`.
- Native PDF SHA-256: `6f4120de82c82f55563991173c8c9869483cd039b23aea0323ef8e5c58eeb979`.
- Run `f7722586-5588-54f4-a010-691881030275`, CAD export
  `215cc7a8-1695-5154-b19e-1015da1b68a3`.
- Native A401 is 1:150: 1200 mm window -> 8.000997 mm, 900 mm door ->
  6.011326 mm, 2400 mm offset -> 16.002006/15.980851 mm. Controlled native
  paper diagnostic tolerance 0.25 mm is separate from source tolerance 1 mm.
- Eight actual final-v6 source-PDF pages were rendered and all eight inspected
  internally (four faces for each north/east case). They are source/scale
  pilots, visibly sparse, not accepted
  facade detail. Native A401 PNG is unchanged from the prior sparse fixture.
  No per-sheet >=80 reference-detail or native text-legibility claim.
- Runs/uploads to Cloud or Actions this batch: zero. No quota/bill repair
  inferred. ZIP timestamps differ between runs; deterministic semantic geometry
  does not establish deterministic ZIP hashes.

Final consumer evidence is under
`elevation-pdf-final-v6/test_delivered_elevation_truth0/consumer-evidence/`.
Sibling PDF and CAD have different export IDs but the same design run. The
gate-mechanics synthetic native envelope used in that unit integration must
not be confused with the actual `elevation-pdf-native-v1` AutoCAD proof above;
native v1 remains bound to its own recorded ZIP hash.

### Known Risks And Unverified Items

Opening frame/pane/reveal physical profiles still require source-owned
materialization. Roof covering, eaves/soffit/fascia, corner/storey junctions,
source columns, hidden-edge/occlusion and full-house details remain open.
PDF notes exceeding the reserved band and geometry beyond supported scales
currently fail explicitly rather than producing continuation sheets; close
bounded pagination before full export acceptance. Dense datum labels need
collision proof. The PDF/CAD oracle currently covers primitive wall/aperture
rectangles: later frame/hatch recipes must extend typed actual-entity checks,
not weaken them to arbitrary extra geometry. Required check inventory is
enforced, but recipe/rule checksum parity and deployed mutations are not yet
proven. No full backend, DB, UI, isolation, cleanup, live, engineer approval or
safe construction-design claim. Final delivery verdict: NEEDS_EVIDENCE.

## 2026-10-02 Elevation Opening Projection And Delivered-Byte Oracle

### Task Identity And Authority References

Status: PARTIAL LOCAL IMPLEMENTATION / NEEDS_EVIDENCE. Existing tasks
28I-30.4/36.4, not a narrowed replacement for the full goal. Worker and
self-reviewer: Artesia; workspace `D:/Linux_Work/SCAFFOLD_canvas_detail`.
Verified base HEAD `299a94b6693ba2fc1a2620d8b5be5b0708818763` plus preserved
dirty work. No new worktree, external reviewer, commit, deployment or cloud run.

Authority: AGENTS; mandatory October 1 goal attachment and revised canonical
detail plan sections 6.4.3/8.1; active Phase 28 SPEC/CONTEXT/28I plan and
ROADMAP/STATE; Agent OS; CAD quality skill/contracts; Live Acceptance Protocol
and Review Packet Contract. Existing 25-row matrix below remains local-only
or incomplete; this checkpoint does not upgrade its rows to live PASS.

### Acceptance Contract And Changed Files

- R1 MUST: project opening START/end along its actual directed host wall and
  level; retain <=1 mm delivered model tolerance and unchanged source inputs.
- R2 MUST: reject invalid spans/nonfinite dimensions and wrong-floor ownership
  before emitting any partial facade.
- R3 MUST: independently inspect delivered aperture corners, straight edge
  topology, plane, ID/host/floor/view inventory. Metadata or bbox alone is not
  sufficient. Reject relaxed/invalid declared coordinate tolerance.
- R4 MUST: prove physical native plotting on the same local candidate bytes,
  without treating native open success as reference-detail acceptance.
- R5 MUST: normal and variation live paths recheck actual ZIP members with the
  same oracle, not trust the producer's saved PASS. Actual deployment remains
  required before live acceptance.
- R6 MUST: preserve full facade/detail/PDF/BOQ/Canvas/Files/native/human goal;
  no formula/catalog/source geometry changes merely to pass this checkpoint.

| Changed file | Owner scope / reason |
|---|---|
| `generators/architectural_plan_geometry.py` | Source geometry: new validated `opening_endpoints`, preserving START semantics without clipping width/offset |
| `generators/dxf_section_elevation_views.py` | Elevation only: preflight host/floor/dimensions, project both endpoints instead of interpreting START as centre; preserve source IDs |
| `generators/cad_truth_gate.py` | Independent delivered-byte aperture/plane/edge/inventory checks and public `verify_cad_package_truth`; <=1 mm policy cannot be relaxed by manifest |
| `tests/services/test_phase28_architectural_dxf_views.py` | Extend existing tests; two noncentral spans on four directed walls/two levels, invalid inputs, one generated package reused for all mutations |
| `scratch/test_live_file_open_artifacts.py` | Existing PT-DOC-002 and extended scenarios independently recompute delivered truth, save report and block FAIL; no new export/API/project per oracle |
| `scratch/acceptance-runs/phase28i-detail-closure-20261001/verify_elevation_opening_native.py` | Controlled-fixture native PDF vector metrology, explicitly not a general full-house or visual-detail oracle |

Generator paths above are under `src/backend/app/services`; test paths under
`src/backend`. No sibling elevation PDF renderer was changed in this batch.

### Evidence Matrix And Verification Log

Evidence root: `scratch/acceptance-runs/phase28i-detail-closure-20261001/`.
Commands use backend cwd, local bundled dependencies in PYTHONPATH,
`SCAFFOLD_SKIP_DB_SEED=1` and `--override-ini='addopts='`. This is not DB proof.

| Requirement | Level | Evidence / verification | Status | Remaining gap |
|---|---|---|---|---|
| R1/R2 | MUST | `elevation-opening-red-v1.xml`: 11 failures on old renderer, including actual half-width shift; `elevation-opening-green-v1.xml`: 80 architectural tests pass | PASS for tested local scope | Full real Brief/source/DB path not established |
| R3 | MUST | `elevation-oracle-red-v1.xml`: no delivered facade checks; `elevation-contour-oracle-red-v1.xml`: crossed edges incorrectly accepted; final integration rejects nine geometry controls and six invalid tolerances while good baseline passes | PASS for tested local scope | Wider source/assembly/occlusion coverage open |
| R1-R3 regression | MUST | Final `elevation-opening-regression-v4.xml`: 158 passed in 132.23s; architecture + truth contracts + existing house variation + one-light PDF/DXF/schedule sentinel | PASS for selected local scope | Not full backend/DB/Cloud or full Phase closure matrix |
| R4 | MUST | v3 candidate native DXF AUDIT/save DWG/reopen AUDIT: zero errors; 9 layouts plotted; actual vector opening metrology passes | PASS for controlled local fixture | Native GUI editability/human and production bytes absent |
| R5 | MUST | Same public oracle used by local byte tests and live consumers. CI backend job runs `pytest tests/`; CD runs existing live file-open script. Ruff/compile pass | NEEDS_EVIDENCE | Code wired, cloud jobs not executed; no deployed-SHA claim |
| R6 | MUST | Source unchanged assertions; protected unrelated files retained; no calculator/DB/frontend edit in this batch | NEEDS_EVIDENCE for full goal | Fine details, sibling PDF and full live/human gates not closed |

Selected final command: `py -3 -m pytest
tests/services/test_phase28_architectural_dxf_views.py
tests/services/test_phase28i_cad_truth_contracts.py
tests/services/test_phase28_mep_dxf_mapper.py::test_phase28_house_variation_matrix_is_source_driven
tests/services/test_phase28_mep_dxf_mapper.py::test_one_light_inventory_reaches_real_pdf_dxf_and_schedule_geometry
-q --tb=short --override-ini='addopts=' --junitxml=<evidence root>/elevation-opening-regression-v4.xml`.
Exit 0; no skipped selected tests. Scoped pinned Ruff 0.15.22 with root
`pyproject.toml`, compileall and scoped `git diff --check`: exit 0.

### Visual And Runtime Evidence

Candidate root: `elevation-opening-source-v3/test_delivered_elevation_truth0/`.
It is the normal DXFGenerator export of a controlled two-storey fixture, not
the full Chat/Brief house. Native report: `output/local-native-report.json`;
physical measurements: `output/elevation-opening-native-metrology.json`;
visually inspected A401: `output/local-a-arch-rendered-layouts/layout-6.png`.

- ZIP SHA-256: `b9f5b04de802ec67e38d84c10d596767633ef8671fe8724217d2d86793d9c98a`.
- A DXF SHA-256: `19c1dae6d4c8a20f68860acb11cf454f917415ab75c7c7b4def04abaf0188309`.
- Native PDF SHA-256: `a14d4fa82f692124bc75ae2b7e17e03319c14f92a6f6a4f5704143f453747e63`.
- Actual A401 scale is 1:150. Window 1200 mm -> 8.000997 mm on paper;
  door 900 mm -> 6.011326 mm; offset 2400 mm -> 16.002006 mm (window) /
  15.980851 mm (door). Sill 900 mm -> approximately 5.99017 mm. Four source
  openings measured, paper diagnostic tolerance 0.25 mm; model tolerance stays
  1 mm. This proves physical ratio on this fixture, not preferred-scale/detail
  composition for the final set.
- Rechecked the same candidate with the final delivered-byte oracle after
  contour hardening: all four facade projection checks pass.
- Native PDF text is SHX/vector geometry, not extractable text spans; no
  native font-size or human legibility PASS is inferred from PDF text extraction.
- Retained v3 candidate: 53 files / 2,665,280 bytes. Cloud uploads/runs = 0.
  Local evidence size is not a measured Actions/GCS bill or quota-reset claim.

### Known Risks And Unverified Items

Sibling `elevation_generator.py` still uses approximate opening placement
without source host/floor identity. Frame/mullion/reveal assembly profiles are
not found in the inspected source owners; do not invent physical dimensions
in a renderer. Continue from frozen composition to repair PDF parity and
materialize versioned source profiles before accepting frame/glazing/tone.
Roof/eave/corner detail, facade occlusion, reference >=80, preferred sheet
composition, complete house source, BOQ/Canvas/Files and deployed/native GUI
sign-off remain open. The A401 native picture remains sparse and is not
accepted as the user's requested reference detail. Goal remains active;
delivery/final Phase verdict NEEDS_EVIDENCE. No intermediate user review requested.

## 2026-10-02 User Amendment: Facade Detail And Cloud Parity

PLAN UPDATED; implementation and acceptance of this amendment remain open.
Canonical `PHASE28I_DETAIL_ACCURACY_CLOSURE_PLAN_20261001.md` now includes
section 6.4.3 (roof courses/joints, window/reveal tone, eaves/fascia, corners,
cross-view opening/column/source truth), section 8.1 (local/cloud equivalent
checks and negative controls), and tasks 25.3/30.4/36.4. R09 is the user's
four-elevation image, preserved under `phase28i-reference/` with SHA-256
`0129e97f82ce805b927fca56adfbf108eb8887e923789699fe46c9debd9b830d`.

The existing goal attachment at
`C:/Users/Welcome/.codex/attachments/2d65a855-ac95-499a-bdf4-d13b45746d01/pasted-text-1.txt`
now points to the revised canonical plan and states precedence; its original
snapshot is retained. User review occurs once on the complete final set.
Internal native pilots and self-review still gate propagation; they do not
require intermediate user approval. Final user/engineer sign-offs remain open.

This amendment edits plans/tracking and preserves a reference image only.
No new renderer behavior, cloud checks, test PASS, deployment or quota repair
is claimed. Image hash and amendment links/anchors were checked locally;
cloud runs/uploads = 0. Existing partial evidence below retains its scope.

### Projection Prerequisite Added To The Same Amendment

Code inspection found two unclosed truth defects: the plan opening span uses
START offset but the DXF elevation uses CENTER offset; the sibling elevation
PDF approximates horizontal placement and loops all openings across wall groups
without source host/floor membership. The canonical plan's section 6.4.3 and
task 30.4 now require independent endpoint/host/floor red controls before
accepting facade embellishment. Four directed walls, two levels, half-width
shift and unrelated-facade mutations are included in the shared local/cloud
policy. This is code-backed diagnosis and a plan change only: no product fix,
red-test result, native plot or cloud parity execution is claimed here.

## 2026-10-02 RCP CAD Source Identity And Native Scale Follow-Up

### Task Identity And Authority

Status: PARTIAL LOCAL IMPLEMENTATION / NEEDS_EVIDENCE. Artesia implemented
and self-reviewed in `D:/Linux_Work/SCAFFOLD_canvas_detail`, base `299a94b`
plus preserved uncommitted work. No external reviewer, commit, deployment,
cloud run or upload. The approved 28I-21 through 38 plan and original
Reference Detail closure scope remain authoritative; this is not full-phase
acceptance. This entry supersedes the preceding RCP naming/coordinate-only
items below only within the tested scope.

Authority reread: AGENTS, Phase 28 SPEC/CONTEXT/28I PLAN, ROADMAP/STATE,
Agent OS and operating contracts, CAD quality and BIM composition contracts,
Live Acceptance Protocol, Review Packet Contract, approved October 1 plan
and mandatory goal attachment. E-101 and E-602 Obsidian comments reread;
no comment/reference or engineer review status changed. Stale CodeGraph
and Graphify remain navigation aids, not proof.

### Acceptance Contract, Changed Files And Evidence Matrix

| Requirement | Level | Implementation / Actual Evidence | Status / Remaining Gap |
|---|---|---|---|
| R1: Switches cannot become extra luminaires | MUST | `electrical_symbol_registry.py::lighting_plan_device_kind` checks switch classification before light/lamp/ceiling. CAD and PDF use it; actual PDF fill paths verify `light_switch` is one switch, not a second light | Local source/sibling tests pass; this is not a complete manufacturer/type catalogue |
| R2: CAD devices belong to their source room/floor | MUST | `dxf_architectural_views.py::_rcp_devices_for_floor` selects by room ID, validates explicit floor, duplicate ID, finite anchor/room containment with 1 mm edge tolerance and control target/type/floor before drawing. Same-XY floors without device floor fields retain unique source membership | Local direct-renderer two-floor and seven rejection cases pass; wall/door hosting and global orphan-room validation remain open |
| R3: Visible labels are full names plus source codes | MUST | Existing native editable MText, `Lighting fixture` / `Switch` plus escaped code on the second line. The existing sibling integration inspects actual TEXT/MTEXT strings and wrong-code mutation; source model is not mutated | Native E-101 primary names and codes measure 3.0013 mm cap height; full four-sided external leaders and room-sensitive routing remain open |
| R4: Coordinate oracle must inspect switches as well as lights | MUST | `cad_truth_gate.py::_verify_device_coordinates` recognizes both RCP_LIGHT and RCP_SWITCH circles, preserves circuit checks, adds expected/actual device-ID binding with the existing 1 mm model tolerance | Previously failing real architecture package passes. Positive baseline precedes controls for switch move/delete and swapped IDs on the same circuit; all are rejected. Rows without device IDs retain legacy circuit-only checks |
| R5: Physical native scale needs actual vector measurement | MUST | Existing local `audit-panel-face-checkpoint.py` binds source ZIP, member DXF and plotted PDF. For the controlled north-up rectangular source only, measures room rectangle spans and relative paper registration against frozen source and scale; actual PDF content rescale control | 5 m plots as 100.0125 / 100.0337 mm; 3 m as 59.9863 / 60.0075 mm at 1:50. Actual 80% content rescale is rejected after baseline passes. This 0.25 mm paper diagnostic tolerance is not a change to the 1 mm DXF/source tolerance or proof for arbitrary geometry/rotation |
| R6: Business values and unrelated paths remain unchanged | MUST | No new calculation, route, breaker/wire sizing, price/BOQ, API/auth, persistence/schema or Canvas changes in this follow-up | 183 local regression cases pass without skips. Not a DB, full-house, live Files/Preview/Download or GUI acceptance run |

Changed existing tests: `test_phase28_architectural_dxf_views.py`,
`test_lighting_rcp_source_parity.py`, `test_phase28_mep_dxf_mapper.py` and
`test_phase28i_cad_truth_contracts.py`. Direct standalone circle tests are
oracle-mechanics controls, not product/native acceptance fixtures. Reused
real sibling-export integration and artifact registry; no generation API or
parallel acceptance harness added.

### Verification Log

Evidence root: `scratch/acceptance-runs/phase28i-detail-closure-20261001/`.
Backend tests use `py -3`, existing dependency PYTHONPATH and
`SCAFFOLD_SKIP_DB_SEED=1`; DB execution/persistence is NOT_TESTED.

| Report / Command | Exit / Result | Interpretation |
|---|---|---|
| `lighting-cad-lineage-red.xml` | 1; 8 failed | Genuine pre-fix source-floor/control/device failures |
| `lighting-cad-names-switch-red.xml` | 1; 2 failed | Actual PDF duplicated light_switch and actual CAD missing full primary names |
| `lighting-cad-lineage-v1.xml` | 0; 8 passed | Targeted CAD cases only; global `-k` deselected PDF tests, not PDF proof |
| `lighting-cad-names-v2.xml` | 0; 26 passed / 62.51 s | PDF source suite, real sibling integration and house variation |
| `lighting-cad-lineage-regression-v3.xml` | 1; 178 passed / 1 failed | Real coordinate gate falsely omitted switch-circle geometry; retained diagnostic failure |
| `lighting-switch-coordinate-oracle-red.xml` | 1; 1 failed / 3 passed | Old baseline rejected before tampering; the three negative results are not direct mutation-catching proof |
| `lighting-switch-coordinate-oracle-v4.xml` | 0; 4 passed | Positive baseline first, followed by actual switch move/delete and device-ID swap controls |
| `lighting-cad-lineage-parity-v5.xml` | 0; 3 passed / 66.73 s | Failing architecture package repaired, source variations and sibling parity rerun; current v22 native candidate |
| `lighting-cad-lineage-regression-v6.xml` | 0; 183 passed / 204.25 s, no skips | Final placement/PDF/E3/architecture/CAD truth/variation/sibling regression, overlapping earlier cases rather than additive acceptance counts |
| `verify-local-native.ps1 -EvidenceRoot <v22 candidate>` | 0 | DXF open/AUDIT/save DWG/reopen/AUDIT: zero found/fixed errors; six layouts plotted by AutoCAD Core Console 2026 |
| `audit-panel-face-checkpoint.py <v22 candidate> --output lighting-panel-native-checkpoint-v8.json` | 0 | Native E-101 font/vector checks plus 1P E-602 source/grid checks; final NEEDS_EVIDENCE |
| Pinned Ruff 0.15.22 `check --config pyproject.toml <eight changed files>` / scoped `git diff --check` | 0 / 0 | CI-pinned default rules and whitespace checks pass; not a claim of strict all-rule lint cleanliness |

The initial new diagnostic failed with `KeyError: coordinate_system` because
it read the manifest's summary instead of `proofs/cad_package_contract.json`.
The successful rerun reads that proof from the same ZIP; no artifact or
expected engineering value was edited. System Ruff 0.16.1 with inherited
local rules reports 73 findings across these dirty files; forcing all E/F
rules additionally reports E501 debt. Neither failed lint invocation is
called PASS; unrelated formatting/lint debt was not rewritten. Native PDF
reader warns about duplicated `/PageMode`; content parsing succeeds but this
warning is not proof of general PDF conformance.

### Visual And Runtime Evidence

Current controlled candidate:
`lighting-cad-lineage-source-v22/test_one_light_inventory_reach0/`.
Source is one 5 x 5 m bedroom and one 3 x 3 m bathroom, two lights,
36 W / 42.35 VA, not the accepted full-house Chat/Brief scenario.
Diagnostic run/export UUIDs are not stored production export IDs.

- ZIP SHA-256: `b78768d81d8139edd402b690017335912e95b14f02042834ad418d041bca693f`.
- E DXF SHA-256: `60e515b29bcd70dd8ebb9939f06f7fb68046c17e7d3b81d2ce6f5e5e3380b7f5`.
- Native PDF SHA-256: `a6398e3a65b09ec13ee942f9b429526fb35d43c8c8dd97e17412508c86643be8`.
- Native E-101 image inspected: `output/local-e-electrical-rendered-layouts/layout-2.png`,
  SHA-256 `be08910d994033c8a34339b8687182bfed2b129c270b3670fcbab1e287e45143`.
- Native logs, DWG and remaining image hashes: `output/local-native-report.json`.
- Native measured minimum cap height 2.5005 mm, room name 3.5015 mm;
  zero checked text collisions and clipping. Room-near label placement may
  still cross a shared room wall; human-readable four-side placement is open.
- Same candidate's 1P E-602/E-602-D01 source parity retains table width
  397.9968 mm and minimum cap height 2.5007 mm. This is not new 3P proof.

### Known Risks And Delivery

Explicit room/floor conflict and full-English RCP names are now checked
locally, not accepted globally. CAD orphan devices with an unknown room and
missing floor may still escape per-floor validation; invalid polygons and
complete PDF input conflict/containment validation need further audit.
No photometry/catalog/ceiling-grid, wall/door-aware placement, full-house
stairs/openings, four-sided CAD leaders, Canvas parity, BOQ closure, exact-SHA
live Preview/Download, account isolation/cleanup or AutoCAD GUI sign-off.
No reference >=80, engineer-ready or Phase 28I PASS is claimed.

Measured current native candidate: 52 files / 4,111,462 bytes. Earlier
candidates and new reports are additional retained local evidence, not
silently deleted or included in this measurement. Cloud upload bytes = 0;
this neither fixes Actions quota nor proves a monthly GCS cost ceiling.
External GLM/GPT/Opus review: NOT_RUN per approved self-review mode;
Artesia self-review: partial local proof; delivery/final phase: NEEDS_EVIDENCE.

## 2026-10-02 RCP Floor Lineage And Unique Device Codes Follow-Up

### Task Identity And Authority

Status: PARTIAL LOCAL IMPLEMENTATION / NEEDS_EVIDENCE. Worker/self-reviewer:
Artesia; canonical worktree `D:/Linux_Work/SCAFFOLD_canvas_detail`, base
`299a94b` plus preserved uncommitted changes. This is a continuation of the
approved 28I-21 through 38 plan, not a new phase. The 170 green local tests
below do not establish full-house, reference-detail, live or human acceptance.

Authority: existing Phase 28 SPEC/CONTEXT/28I PLAN, ROADMAP/STATE, approved
`PHASE28I_DETAIL_ACCURACY_CLOSURE_PLAN_20261001.md`, mandatory October 1 goal
attachment, CAD quality/verdict and BIM composition contracts, Live Acceptance
Test Protocol and Review Packet Contract. E-101/E-102/E-201/E-601/E-602 Obsidian
notes and the floor-lighting reference were reread. The latter requires floor
separation and source-derived devices; its quantities/ratings were not copied.
CodeGraph/Graphify are still stale navigation aids, not refreshed runtime proof.
No Obsidian comment, source reference or engineer approval was altered.

### Acceptance Contract, Changed Files And Evidence Matrix

| Requirement | Level | Code / Drawing Recipe | Verification / Status | Remaining Gap |
|---|---|---|---|---|
| R1: Human codes distinguish source devices across rooms | MUST | `electrical_placement_model.py`: reserve circuit-wide ordinals from sorted explicit room inventory; retain UUID5 identity/local index; keep ordinal suffix and hash-disambiguated circuit key within the existing 50-character limit | Real duplicate/order/long-code red controls; final placement regression passes. Native plot has distinct L-C-01-1/2 and SW-C-01-1/2 | CAD full-English primary device names remain open; legacy fallback inventory without explicit room counts is not order-invariance proof |
| R2: Each source floor has a real RCP PDF page | MUST | `lighting_rcp_generator.py`: pure floor-view partition, source room/floor/device/control validation, frozen mm-to-m geometry parity within 1 mm, per-floor measured scale and level/page title; no DB/Brief access or source mutation | Same-XY two-floor source produces two pages; exact per-page room/device inclusion, actual vectors, counts and page/order mutations checked. Local scope passes | Source is two controlled rooms, not the agreed full-house live Brief |
| R3: Never silently render contradictory floor lineage | MUST | Fail closed for missing floor/room lineage, conflicting room/device floor, geometry drift, duplicate device IDs and unsupported cross-floor switch control | Seven controlled source mutations pass rejection tests; original invalid old E3 fixture now explicitly rejected | This is not a comprehensive source validator; duplicate input room rows, polygon validity/device containment and general cross-floor controls need further audit |
| R4: Values/code parity must use drawn bytes | MUST | Existing sibling-export integration checks actual RCP TEXT/MTEXT codes against source placements, not declared generator metadata; PDF code inventory exact-once | 170-test regression plus changed integration rerun; duplicate/wrong DXF visible code and real deleted circle/paper-note mutations rejected. No test total inflated to 171 | Native four-code inventory is visible and independently font-measured; actual label-coordinate/source binding across every multi-floor CAD sheet remains open |
| R5: Readable native output and source-bound evidence | MUST | Unchanged 1:50 local CAD candidate; editable room name/ceiling fields and notes; reuse source ZIP/member bytes for native round-trip/plot | AutoCAD Core Console open/AUDIT/save/reopen/AUDIT has zero errors; six layouts plotted. E-101 measured room cap 3.5015 mm/body 2.5005 mm, zero checked collisions/clipping | No GUI engineer editability, deployed font, native multi-floor or reference >=80 approval |
| R6: Existing business and sibling-output behavior retained | MUST | No calculator, route, circuit sizing, price, BOQ, API/auth or schema changes in this follow-up | Architectural/CAD-contract/house-variation plus real PDF/DXF/XLSX/SLD regression remains green locally | DB persistence, actual Chat/Brief/Files/Canvas and BOQ acceptance not tested here |

Tests extended in existing `test_electrical_placement_model.py`,
`test_lighting_rcp_source_parity.py`, `test_phase28_mep_dxf_mapper.py` and E3
section of `test_phase_23_6_contracts.py`; no parallel generation API/test suite.
The old E3 fixture had orphan floor references and an unsourced Kitchen polygon.
Its positive E3 smoke checks now explicitly use only its actual Living Room
polygon, while a negative control rejects the untouched invalid original.
The old phrase-based "fixture symbols" test was replaced by an actual PDF
geometry check proving that missing placements do not invent luminaires.
Other shared fixture data and unrelated semantic generator tests are unchanged.

### Verification Log

Evidence root: `scratch/acceptance-runs/phase28i-detail-closure-20261001/`.
Backend cwd; `py -3`, existing dependency PYTHONPATH,
`SCAFFOLD_SKIP_DB_SEED=1`. DB execution/persistence is NOT_TESTED.

| Report / Command | Exit / Result | Interpretation |
|---|---|---|
| `lighting-floor-numbering-red.xml` | 1; 14 failed / 14 passed | Real pre-fix duplicate/order/code and merged-floor/source-validation failures; some page-tamper cases fail on the invalid baseline before tampering, not direct tamper-red proof |
| `lighting-floor-numbering-v1/v2.xml` | 1; old E3 fixture fails new lineage checks | Retained diagnostic failures expose invalid fixture floor/Kitchen sources; not relabeled product PASS |
| `lighting-floor-numbering-v3.xml` | 1; 33 passed / 1 failed | Remaining error was test whitespace normalization after PDF warning wrapping, not product red proof |
| `lighting-floor-regression-v4.xml` | 0; 170 passed / 204.15 s, no skips | Placement, actual PDF, E3, architecture, CAD contracts, house variations and real sibling-artifact parity; before final visible-code assertion addition |
| `lighting-device-codes-v5.xml` | 0; 1 passed / 12.38 s | Final changed integration rerun with actual DXF/PDF visible code assertions and wrong-code mutation; overlaps the 170 tests, not an additional acceptance case |
| `verify-local-native.ps1 -EvidenceRoot <lighting-floor-source-v18/test_one_light_inventory_reach0>` | 0 | Native six-layout round-trip/plot on that exact local candidate; no GUI/live proof |
| `audit-panel-face-checkpoint.py <v18 candidate> --output lighting-panel-native-checkpoint-v6.json` | 0 | Independent source/ZIP/member/native-PDF binding and font/geometry diagnostics; final NEEDS_EVIDENCE |
| Ruff / scoped `git diff --check` | 0 | Five final product/unit/integration files lint clean; six code/test diffs whitespace clean. Semantic file has 21 pre-existing F541 outside edited E3 scope, not silently fixed |

The diagnostic initially ran twice with an incomplete module search path
(`ModuleNotFoundError: app`); the successful invocation explicitly included
both the backend root and dependency directory in PYTHONPATH. Those tool
setup errors are not product failures or successful evidence runs.

### Bound Visual And Runtime Evidence

Native candidate: `lighting-floor-source-v18/test_one_light_inventory_reach0/`.
It is the existing one-floor 5 x 5 m bedroom plus 3 x 3 m bathroom source,
two lights, 36 W / 42.35 VA. Photometry and ceiling sources remain unresolved.
Diagnostic run/export UUIDs are not persisted production export IDs.

- ZIP SHA-256: `dff8c62333797de0888ab2b470b1c4c5e8420513340dd2798261c59e26edf33e`.
- E DXF SHA-256: `f7c902074b88eccf9e46f139bb09035bed0a86f986833ea9f135be6b93b3b97a`.
- Native PDF SHA-256: `0cbecc5a1016f516007c484acf3324facefaa7fae6c57a1448fd1429557004ec`.
- Native report/logs/member/DWG/page hashes: `output/local-native-report.json`.
- Native E-101 actual image inspected: `output/local-e-electrical-rendered-layouts/layout-2.png`.
- Two-floor product PDF: `lighting-floor-source-v18/test_rcp_overlapping_floor_coo0/source-floor-rcp.pdf`;
  both `rcp-page-1.png` and `rcp-page-2.png` inspected. These are actual generator
  PDF renders of a controlled two-room source, not full-house acceptance images.
- Independent native panel diagnostics retain 1P E-602/E-602-D01 source parity,
  397.9968 mm table width and 2.5007 mm minimum cap height with no checked grid
  overflow. This candidate is not a new 3P panel validation.

### Known Risks, Unverified Items And Cost

Circuit-wide duplicate codes and source-separated RCP PDF pages supersede
those two open items in the previous checkpoint below, only in the tested
scope. Full CAD English names, explicit room/floor rather than coordinate-only
CAD device hosting, wall/door-aware switches, manufacturer photometry,
ceiling/grid sources, full-house stairs/openings/detail, cross-Canvas proof and
all inherited live/native/human/BOQ closure gates remain open. Cross-floor
controls currently fail closed pending an off-sheet drawing contract.
No >=80 reference score, formula closure or Phase 28I PASS is claimed.

Retained v18 native candidate measured 52 files / 4,102,024 bytes. Reports,
two-floor PDF renders, earlier candidates and the final targeted v19 rerun
are additional local evidence, not silently deleted or counted as this size.
Zero cloud runs/uploads, Actions artifact uploads, commits or deployments.
This proves neither a quota fix nor a monthly billing cap. Final delivery
remains NEEDS_EVIDENCE; no external reviewers were invoked.

## 2026-10-02 RCP Readability And Reserved Paper Bands Follow-Up

Status: PARTIAL LOCAL IMPLEMENTATION / NEEDS_EVIDENCE. This follow-up corrects
the specific old L6 switch/name and product-PDF typography/watermark defects
below; it does not approve reference detail, a whole house, or Phase 28I.
Artesia implemented and self-reviewed in the existing canonical worktree,
base `299a94b` plus uncommitted changes. No external reviewer was invoked and
no Obsidian comment/reference was edited. The current candidate still has
one 5 x 5 m bedroom and one 3 x 3 m bathroom, not the accepted Chat scenario.

### Observable Reference, Source And Drawing Contract

| Feature / Requirement | Source And Concrete Recipe | Evidence / Verdict |
|---|---|---|
| E-101/E-102 room identity, not text over a device | Source room ID/name/boundary; editable Arial MText, room name at least 3.5 mm on paper, separate ceiling field at least 2.5 mm; measure/wrap after WCS transform and fit with 1 mm device clearance | Eight bearing cases plus four source-driven house variations; exact names/field inventory, room bounds, native text cap height and actual device-clearance checks. Local tested scope passes |
| Source ceiling height or visible unresolved state | Retain the actual source height when supplied, otherwise `CLG VERIFY`; no ceiling grid inferred from room geometry | Both source fields retained as separate editable entities; controlled native plot shows two `CLG VERIFY` labels and explicit finish/grid gap. Ceiling completeness still NEEDS_ENGINEER_INPUT |
| Notes must not force a deceptively small plan scale | RCP source notes/legend copied with their XDATA into editable Paper Space MText; reserve top 16 mm and bottom 32 mm before scale selection; measured wrapping, no hidden/truncated row | New actual-artifact test was red on the old Model Space layout. All seven controlled source rows survive outside the viewport; moving a real paper note into the plan is rejected. Overflow remains fail-closed, not a smaller font |
| RCP geometry and paper scale remain source-driven | Source room/device/control coordinates remain unchanged; fitting ignores detached notes and places north relative to geometry, not old note extents | Controlled DXF viewport is 1:50; sibling PDF vectors retain 5 m = 100 mm and 3 m = 60 mm. Notes no longer dictate 1:150 for the failing variation |
| Readable product RCP PDF | Actual embedded-font cap metrics: room names 3.5 mm, device/body text 2.5 mm; deterministic measured placements and orthogonal leaders with distinct target dots; horizontal warning outside the plan instead of diagonal watermark | Actual PDF overlap/font/rotation/leader tests and PDF tamper controls pass; controlled product PDF and native E-101 images inspected by Artesia, not human engineer approval |
| Do not equate native open or 153 green tests with reference closure | Existing calculation/placement/real PDF-DXF-XLSX-SLD parity assertions retained; missing photometry/hosting data remains visible | Local truth/readability regression only. CAD still has repeated short light/switch labels, no proven wall/door hosting, and no full-house/live/human verdict |

### Changed Files And Scope

- `lighting_rcp_generator.py`: measured paper-font hierarchy, deterministic
  collision-aware labels/leaders, reserved PDF zones and horizontal warning.
- `dxf_architectural_views.py`: RCP room name/ceiling are separate native MText
  fields, with field-specific XDATA; source height/name/geometry are retained.
- `cad_package_contract.py`: RCP Paper Space band reservation and preferred
  1:50 fit. No business quantity, protection, price or unit formula changed.
- `discipline_dxf_package.py`: RCP-specific Arial presentation, measured
  post-rotation wrapping/strict placement, source-note detachment and bounded
  Paper Space rendering. No generator-wide or unrelated discipline rewrite.
- Existing `test_lighting_rcp_source_parity.py` and
  `test_phase28_mep_dxf_mapper.py`: actual PDF geometry/font/overlap and DXF
  room/field/band/clearance assertions; reuse the same exports for mutations.
- Existing local `audit-panel-face-checkpoint.py` diagnostic now also measures
  the controlled single-floor E-101 native PDF using embedded font descriptors.
  It still binds source ZIP, member DXF and native PDF hashes and returns final
  NEEDS_EVIDENCE. This is not a second generation API or a live substitute.

### Retained Verification

Evidence root: `scratch/acceptance-runs/phase28i-detail-closure-20261001/`.
Pytest uses the existing local dependency PYTHONPATH and
`SCAFFOLD_SKIP_DB_SEED=1`; DB persistence is explicitly not tested.

| Report / Command | Exit / Result | Interpretation |
|---|---|---|
| `lighting-cad-label-clearance-red.xml` | 1; real room/switch clearance fails | Genuine geometry/readability red control before the MText/obstacle changes |
| `lighting-rcp-paper-notes-red.xml` | 1; actual paper source-row inventory fails | Notes were still in Model Space; no fake PNG or metadata-only control |
| `lighting-readable-regression-v18.xml` | 1; 3 failed / 149 passed | Earlier patch regressed WCS text columns and dense-room export; retained rather than relabeled PASS |
| `lighting-rcp-rotation-regression-v20.xml` | 1; 1 failed / 8 passed | Bearings repaired but full-house variation still could not fit the room name |
| `lighting-rcp-paper-notes-v21/v22/v23.xml` | 1; diagnostic failures retained | v21 includes invalid MTEXT test-attribute access, which is a test defect, not product red proof; v22/v23 expose true font/ceiling-block fit failures |
| `lighting-rcp-paper-notes-v24.xml` | 0; 2 passed / 42.09 s | Four source-driven variations and controlled real sibling artifacts after split-field/Arial/paper-band correction |
| `lighting-readable-regression-v25.xml` | 0; 153 passed / 113.99 s | Final scoped PDF/placement/E3/architectural/CAD-contract/variation/real-artifact regression; no earlier overlapping totals added |
| `verify-local-native.ps1 -EvidenceRoot <lighting-readable-source-v15/test_one_light_inventory_reach0>` | 0; six E layouts plotted, open/reopen AUDIT zero errors | Same local ZIP/member bytes; not deployed or AutoCAD GUI editability proof |
| `audit-panel-face-checkpoint.py <v15 candidate> --output lighting-panel-native-checkpoint-v5.json` | 0; E-101 room cap 3.5015 mm, minimum body cap 2.5005 mm, zero checked collision/clipping metrics | Independent actual native-font measurement; 1P E-602/E-602-D01 also retain visible source parity, 397.9968 mm table width, 2.5007 mm minimum cap and no measured table overflow |
| Ruff / scoped `git diff --check` | 0 | Six product/test files checked; existing LF/CRLF notices are not formatting failures |

### Bound Visual Evidence

Candidate: `lighting-readable-source-v15/test_one_light_inventory_reach0/`.
`input/frozen-lighting-source.json` retains Spec/rooms/count/VA/placement IDs
and the actual sibling-artifact parity result. Diagnostic run/export UUIDs
are not production/stored-export IDs. The frozen counts remain two luminaires,
36 W and 42.35 VA; no lumen, lux or ceiling grid was invented.

- ZIP SHA-256: `c34b613209b7e62f9bc5196e0c2f353eee3e93b024aca23386e56e6e98181e09`.
- E DXF SHA-256: `b0f5788a4787d315107f37e06cbd50dd739a258749248fc46424c3c1c38615ef`.
- Native PDF SHA-256: `dec3daf72652d3b9e8313da9733d976f96ed44a76944652c4591379f6b81fbae`.
- Native E-101: `output/local-e-electrical-rendered-layouts/layout-2.png`.
- Product RCP PDF render: `input/local-rcp-readability.png`.
- Native round-trip/plot/report: `output/local-native-report.json`; six layout
  image hashes and source/log/DWG hashes are retained there.

### Open Risks And Next Work

Repeated short human device codes/full CAD device names, wall/door-aware
switch placement, manufacturer photometry, typed ceiling sources, dense or
concave-room annotation fallback, and floor/page separation in the RCP PDF
remain open. A note inventory that exceeds the reserved bands is rejected;
general readable continuation composition still needs implementation/proof.
Arial was measured in this installed AutoCAD environment; font availability
and metrics on the deployed generator remain unproven. The PDF/canvas/north
and full-house stair/wall/opening/detail contracts are not closed here.

No real Chat/Brief/DB/API/Canvas/BOQ or historical-run output, deployed
Preview/Download same-byte/auth/cleanup proof, GUI engineer edit approval,
>=80 reference-detail verdict or final Phase PASS is claimed. Earlier E-602
1P/3P checkpoint evidence remains separate; this native candidate is 1P only.

Cost: the final local candidate has 53 files / 4,179,746 bytes after the product
PDF image was rendered; reports outside that directory and earlier candidates
are additional local data, not silently deleted. Zero cloud runs/uploads,
Actions storage uploads, commits or deployments. This does not prove a cloud
quota fix or a monthly hard billing cap. Goal/Phase remains IN EXECUTION.

## 2026-10-02 Lighting Inventory, RCP Source And Physical PDF Scale Checkpoint

### Task Identity

Phase 28I, existing tasks 28.1/32.1/35.1/36.1; worker/self-reviewer Artesia.
Status: PARTIAL LOCAL IMPLEMENTATION / NEEDS_EVIDENCE, not sheet approval.
Workspace remains `D:/Linux_Work/SCAFFOLD_canvas_detail`, base `299a94b` plus
uncommitted changes. Existing unrelated changes were preserved. This candidate
is one floor with a 5 x 5 m bedroom and a 3 x 3 m bathroom, not the approved
full-house Chat/Brief scenario or a deployed export. No user note was modified.

### Authority References

- `AGENTS.md`; Phase 28 SPEC/CONTEXT/28I PLAN; ROADMAP/STATE, whose September
  checkpoints remain historical, not a fresh acceptance verdict.
- `src/docs/outputs/PHASE28I_DETAIL_ACCURACY_CLOSURE_PLAN_20261001.md`, sections
  1, 6.2-6.6 and 8; mandatory goal attachment `pasted-text-1.txt` dated October 1.
- Obsidian `CAD Design Review - Phase 28I/E - Electrical/E-101 - Lighting Plan -
  Level 1.md`, E-102, E-601 and E-602 comments. E-101 requires watts consistent
  with luminaire specs; E-102 inherits this and complete schedule detail.
  The two E-602 reference images were reread. Blank comments/Not reviewed
  are not approval, and reference ratings/counts are not product data.
- `src/docs/governance/REVIEW_PACKET_CONTRACT.md`,
  `src/docs/testing/LIVE_ACCEPTANCE_TEST_PROTOCOL.md`, CAD quality/verdict
  contracts, BIM composition/drawing conventions and agent operating contracts.
  CodeGraph/Graphify snapshots remain stale owner-navigation aids, not proof.

### Acceptance Contract And Evidence Matrix

| Requirement | Level | Code / Verification | Status | Remaining Gap |
|---|---|---|---|---|
| L1: one derived luminaire per bedroom/bathroom, explicit input preserved | MUST | Versioned inventory policy; room/circuit lineage; calculator regression and actual 2-light export | PASS | Local controlled inputs only; partial explicit inventory suppression remains to audit |
| L2: no invented lumen/photometry verification | MUST | Circuit review status plus visible CAD/XLSX protective detail warning | PASS | Catalog lumen/optics/mounting/illumination not resolved; adequacy is NEEDS_ENGINEER_INPUT |
| L3: no ceiling grid without source; visible and contracted gap | MUST | Actual DXF/PDF have no invented 600 mm grid; native note and E-101 package gap agree | PASS | No typed ceiling-finish/grid model yet; plain ceiling is not claimed confirmed |
| L4: printed scale equals actual PDF geometry; title stays in frame | MUST | Actual PDF vectors: 5 m = 100 mm at 1:50; separate 24 x 16 m case selects 1:150; long title wraps | PASS | PDF numeric tolerance 0.0001 mm is export serialization precision, not source tolerance relaxation |
| L5: lighting inventory/VA shared across actual artifacts | MUST | Calculation -> placement -> production mapper -> actual PDF/DXF/XLSX/SLD; original passes before deleting a real DXF light circle | PASS | In-memory row-equivalent adapter, not DB/API or full-house completeness proof |
| L6: changed sheets meet reference detail/readability | MUST | Actual native E-101 and product RCP PDF visually inspected | FAIL | Bathroom label collides with unhosted switch; PDF small body labels and diagonal watermark remain unacceptable |
| L7: native open/save/reopen and same production bytes/live/human | MUST | Six local E layouts plotted; open/reopen AUDIT zero errors | NEEDS_EVIDENCE | No deployed UI/Preview/Download/auth/cleanup, DB persistence or GUI editing approval |
| L8: no broad formula, price, auth or unrelated renderer rewrite | NON_GOAL | Scope/diff review; existing calculators and export endpoints retained | NOT_APPLICABLE | Remaining full Phase work is not waived |

### Changed Files

Paths below are under `src/backend/`; they describe this checkpoint, not every
earlier change in the dirty worktree.

| File | Change / Reason |
|---|---|
| `app/services/mep_design_basis.py` | Versioned room lighting-count policy in the existing frozen design profile |
| `app/services/calculators/orchestrator.py` | Authoritative count/room lineage; preserve explicit counts/W; fail-closed photometry status and warning, without retuning PF/VA/protection/price formulas |
| `app/services/generators/electrical_panel_presentation.py` | Shared CAD/XLSX detail visibly exposes missing lumen/optics/mounting/illumination evidence |
| `app/services/generators/dxf_architectural_views.py` | Remove unsourced grid only; retain actual room/device/control geometry and editable gap note |
| `app/services/generators/cad_package_contract.py` | Blocking CEILING_FINISH_SOURCE_GAP on electrical legend/RCP sheets, consistent with visible notes |
| `app/services/generators/lighting_rcp_generator.py` | Remove invented grid; uniform physical m-to-paper transform and existing standard-scale selection; wrapped, bounded title rows with human-readable trace |
| `tests/calculators/test_orchestrator.py` | Count locks, explicit/profile overrides, validation and split-room lineage cases |
| `tests/services/test_phase28_mep_dxf_mapper.py` | Extend existing actual-artifact test with count/VA/gap/vector-scale/title checks and real circle-deletion negative control |
| `tests/test_generators.py` | Replace the invalid >=10 ceiling-entity quota with exact source-room geometry, no fake grid and visible gap; unrelated existing tests retained |
| `tests/unit/test_lighting_rcp_source_parity.py` | Extend existing PDF tests with actual vector metrology, standard-scale fallback and long-name/title bounds |

### Verification Log

Evidence root: `scratch/acceptance-runs/phase28i-detail-closure-20261001/`.
Local pytest commands use `py -3 -m pytest`, cwd `src/backend`, dependency
PYTHONPATH `scratch/local-tools/phase28i-python-deps` and the existing
`SCAFFOLD_SKIP_DB_SEED=1`; the latter explicitly means no DB proof.

| Retained Report / Command | Exit / Observed Result | Interpretation |
|---|---|---|
| `lighting-unsourced-ceiling-red.xml` | 1; actual-artifact assertion failed | DXF and PDF invented a ceiling grid before correction |
| `lighting-ceiling-contract-red-v2.xml` | 1; actual package assertion failed | Visible note existed but required package gap was missing |
| `lighting-pdf-physical-scale-red.xml` | 1; actual PDF vector assertion failed | 5 m measured 106.25 mm despite printed 1:50 |
| `lighting-pdf-title-clipping-red.xml` | 1; actual text bbox assertion failed | Status/audit rows fell outside the 10 mm frame |
| `lighting-calculation-contract-regression-v10.xml` | 0; 209 passed / 22.33 s | Calculator, electrical model, evidence, CAD contracts and legacy architectural class after ceiling gap; before the final PDF-only corrections |
| `lighting-pdf-title-clipping-green-v12.xml` | 0; 1 passed / 6.736 s | Final actual-artifact test after count/grid/gap/scale/title corrections; 50 unrelated cases deselected, not accepted here |
| `lighting-pdf-source-regression-v13.xml` | 0; 13 passed / 1.038 s | Existing E3/placement/PDF source suites after final PDF correction; no whole-suite or full-house claim |
| `verify-local-native.ps1 -EvidenceRoot <lighting-native-source-v6/test_one_light_inventory_reach0>` | 0; six native pages, AUDIT open/reopen zero errors | Local ZIP-bound native evidence only |
| `py -3 audit-panel-face-checkpoint.py <v6 candidate> --output <lighting-panel-native-checkpoint-v3.json>` | 0; visible source parity, 397.9968 mm table width, 2.5007 mm minimum cap height, no measured table collision/clipping | E-602/E-602-D01 local 1P details only; physical-way map needs data |
| `py -3 -m ruff check` on the nine scoped product/test files above, excluding `tests/test_generators.py` | 0; all checks passed | The large legacy test file has an existing unrelated F841 at line 1058; no whole-file lint PASS is claimed |
| `git diff --check -- <ten scoped backend files> src/docs/outputs/PHASE28I_CLOSURE_EXECUTION_20260909.md`, cwd repository | 0; no whitespace errors | Existing LF/CRLF notices retained; no global formatting rewrite |

Earlier overlapping runs are not added to these counts. Wrong-key harness and
exact-float comparison failures are retained as diagnostic mistakes, not
product red controls. The old >=10 entity test was demonstrably wrong: its
input provided two room polygons and no grid source. It was replaced with
source geometry checks, not relaxed to accept missing sourced detail.

### Visual And Runtime Evidence

Final candidate: `lighting-native-source-v6/test_one_light_inventory_reach0/`.
`input/frozen-lighting-source.json` retains the controlled Spec, room/device
lineage, calculation values and real sibling artifact registry. Diagnostic
run/export UUIDs are not production IDs; native helper IDs are not evidence
of stored-export service execution. ZIP/member hashes bind the actual files.

- Derived lights: exactly 2, one in each room. Explicit test input 18 W each
  gives 36 W / 42.35 VA; no lumen or lux value is invented. Defaults remain
  preliminary, not validated product selection.
- ZIP SHA-256: `15b776256b7d4de64d8afdbaa1a84d713865097ef096fb65b4447549e4c24544`.
- E DXF SHA-256: `0b9e9a3aad82aa0297d2cbe0d2b64c0259b8d59008067423317314fed54f7bf2`.
- Native PDF SHA-256: `9109c79a4eb8024fe38b5be6fd9152fe97217c0f9bf6380dbb3989b985b23495`.
- `output/local-native-report.json`: native E-000/E-101/E-201/E-601/E-602/
  E-602-D01 inventory, logs, DXF/DWG/PDF hashes and image hashes.
- Actual final `output/local-e-electrical-rendered-layouts/layout-2.png`,
  `layout-6.png` and `input/local-rcp-rendered.png` visually inspected.
  These are native/product renders, not generated reference images. E-101
  is still a readability FAIL despite native AUDIT and count/VA parity.
- The 5 m PDF room measures 99.999968 x 100.000001 mm; the 3 m room measures
  60.000020 x 60.000009 mm. This verifies product PDF geometry, not native
  E-101 dimension/text/photometry completeness or all floor registration.

### Known Risks And Unverified Items

Missing manufacturer photometry, switch wall/door hosting, complete ceiling
model, control-label collision routing, readable full-house RCP/PDF typography
and floor/page separation remain open. Partial explicit lighting may suppress
other derived rooms through the existing path; ID-less duplicate behavior
also needs focused audit. Do not change confirmed input to fill these gaps.
The diagonal PDF watermark still crosses actual content. Native table metrics
do not approve every other layout or establish source-complete 3P panel ways.

Local PG is unavailable; no real Chat/Brief, persistence/API/Canvas/BOQ,
historical-run/semantic determinism, live same-export bytes, account isolation,
cleanup or user/engineer GUI approval was proven. No >=80 reference-detail or
final Phase PASS. Self-review only, not fabricated external reviewer approval.

Cost/retention: final v6 candidate is 53 files / 4,141,545 bytes. Earlier local
v2-v5 candidates measure 4,094,529 / 4,067,706 / 4,076,906 / 4,136,954 bytes;
small XML/audit reports outside those directories are additional. No cloud
run, Actions/GCS upload, commit or deployment in this checkpoint. These are
local byte measurements, not a monthly budget/transport or quota-fix proof.

## 2026-10-02 A-401 Facade Truth And Final-Font Collision Checkpoint

Status: PARTIAL LOCAL IMPLEMENTATION / NEEDS_EVIDENCE, not reference-detail
acceptance. Reread the user's A-401 note and R02 image; neither was modified.
The input remains a synthetic two-floor diagnostic, not Chat/full-Brief proof.

| A-401 Observable Feature | Source / Drawing Recipe | Proof / Current Status |
|---|---|---|
| Recessed upper wall on all four facades | Select each storey's actual exterior envelope, retaining the building-wide projection origin and actual wall height | Four original red cases include a dropped upper storey; source and delivered entity coordinates now agree within 1 mm in the local fixture |
| Front/rear/left/right plus bearing | Canonical local +Y frontage, rotated by the normalized Spec bearing; compatibility layout/direction IDs retained | All eight bearings checked against literal expected titles; unresolved bearing rejected before drawing, not silently called north |
| Visible FFL labels/datum | Actual floor ID/number/level; metres displayed to three decimals, not survey height. Native TEXT and editable triangle, 2 mm square on paper; label at least 2.5 mm high, in the external band | Eight source-derived labels and datum targets; native image visually inspected by Artesia, not engineer sign-off |
| Text separated from adjacent facade | Reserve measured final-font bounds; rigidly arrange four view groups with 10 mm paper gutters after scale normalization | v11 actually overlaps despite four green source tests. New bbox test was red, then fixed; v12 native plot no longer has that collision. Physical coordinates/widths are not resized |
| Roof covering / facade assemblies / frames / dimensions | Require frozen faces and source-backed assembly/opening/grid/dimension profiles | NOT CLOSED: A-301 hatch success does not prove A-401 covering, fascia, frame/sill/lintel or source-mapped elevation dimensions |

Evidence root: `scratch/acceptance-runs/phase28i-detail-closure-20261001/`.

- `elevation-source-red.xml`: four failed assertions before product correction.
  `elevation-label-overlap-red.xml`: actual packaged text/wall collision caught
  after source corrections; v11 image is retained as negative evidence.
- `elevation-source-regression-v12.xml`: **199 passed / 73.71 s** in the focused
  calculator/snapshot/CAD-truth/architectural suites. Earlier 187/191 and
  targeted five-test runs overlap; do not add their counts.
- `roof-native-hip_roof-v12/output/local-native-report.json`: actual
  hash-bound A DXF opens/AUDITs/saves DWG/reopens/AUDITs with zero errors;
  nine pages plotted, only changed A-401 visually inspected in this checkpoint.
- `elevation-native-metrology-v12.json`: 32 source wall corners matched to
  native vector output, maximum paper error **0.021952 mm**. Actual A-401 scale
  is **1:150**, not a promised 1:50; 5 m bar measures **33.316332 mm** against
  33.333333 mm expected, within the separate 0.04 mm plotting tolerance.
  This paper tolerance is not a relaxation of the DXF source <=1 mm gate.
- Original positive input passes before four in-memory mutations: delete upper
  wall, change wall coordinates, corrupt FFL text, corrupt title; all rejected.
  Native SHX text is vector-only here: native text identity/human approval
  remains NEEDS_EVIDENCE rather than a fabricated text-extraction PASS.
- v12 A member SHA-256:
  `e04db526dd8ccc4de367a280bcfa0b70275d6710aea488a5ca8cfe64b443a15e`;
  native PDF `2cc29301c0722f4a1cf010eb15253d078ff6e281e79d3b5637e991076fc6a368`.
- All eight unchanged A plot-image hashes match v11. E and preliminary S
  layout/model entity TagCollector sequences match v11 exactly. P-SANITARY
  is NOT_GENERATED in this architecture fixture, so no native P proof is claimed.
  Raw E/S bytes differ in timestamps/GUIDs/ezdxf object metadata. Correction:
  section 4 of the approved 2026-10-01 plan permits allowlisted volatile audit
  fields across separate exports; raw byte differences alone are not a defect.
  Stable semantic/content hashing still needs proof. Preview/Download/native
  consumers of one stored export must continue to use exactly identical bytes.
- An attempted broader MEP run hit local DB seed setup errors and was stopped
  before useful assertions. Pure MEP mechanics are run separately with the
  existing `SCAFFOLD_SKIP_DB_SEED=1` switch: **121 passed / 5 deselected / 196.93 s**
  in `elevation-shared-package-mep-pure-regression-v12.xml`. The five deselections
  are the existing full variation/oversized/live-B/layout-variant cases, not
  waived acceptance gates; they still require closure execution. This does not
  establish DB/API proof or prove native P in the architecture-only candidate.
- Scoped Ruff and diff whitespace checks pass. No commit, deployment, paid
  review or Actions/GCS upload. v11/v12 diagnostic directories measure
  **2,850,604 / 2,849,474 bytes**, 55 files each; small XML/metrology files
  outside those directories are additional, not a monthly billing ledger.

Full remaining work includes actual facade detail, full-house source/stairs,
E/P reference review, BOQ/Canvas parity, DB/API, deterministic exports,
same-production-byte native/live/UI/account-isolation/cleanup and human GUI
approval. No >=80 detail or final Phase 28I PASS is granted.

## 2026-10-02 Roof Covering Recipe And Native Phase-Drift Checkpoint

Status: PARTIAL LOCAL IMPLEMENTATION / NEEDS_EVIDENCE. The full approved
reference-detail/house/truth objective remains active, not replaced by A-301.
Reread the authoritative Obsidian A-301/A-401/E-602 notes and actual reference
images; their comments and review statuses were not modified.

- `roof_material_presentation.py` implements versioned editable native HATCH
  notation: metal seams at 3 mm on paper; tile courses at 2 mm with staggered
  4 mm joints. Directions and boundaries come from frozen roof faces. These
  are explicitly graphic notation, not manufactured modules or BOQ quantities.
  Unknown material emits a visible profile gap rather than borrowing a hatch.
- PDF A7 and CAD A-301 use the same pure recipe. The PDF adapter emits actual
  clipped vector strokes, with deterministic hatch-origin handling, not a
  raster or metadata-only material declaration. Thin BYLAYER roof-hatch
  notation is separate from the physical roof-edge layer.
- An actual ZIP-scale test reproduced a false 1:75 fit caused by measuring
  long unwrapped notes before reserving their band. The scoped frozen-roof
  fitter now sizes from primary geometry, fits measured external notes and
  validates the full final extents. It does not globally force 1:50 or alter
  physical coordinates; genuinely larger content must still fit or fail.
- The independent native oracle then rejected v8 despite clean AUDIT: ezdxf
  moved HATCH boundaries but did not translate pattern origins. The real
  packaged regression failed with 32,547.598399 mm origin drift. A narrow
  roof-only transform now moves boundary and pattern through the same rigid
  XY frame. Other hatch/discipline behavior was not changed; the oracle was
  not weakened to accept equivalent-looking but shifted graphic phase.

| Evidence Under `phase28i-detail-closure-20261001` | Result | Limit |
|---|---|---|
| `roof-material-red.xml` | Three missing hatch/note regressions retained | Before implementation, not live proof |
| `roof-material-package-scale-red-valid-input.xml` | Valid full ZIP reproduced 1:75 instead of 1:50 | Earlier invalid fixture errors are not counted as product red controls |
| `roof-material-transform-red.xml` | Packaged origin drift caught; four new helper imports absent before implementation | Only the real package assertion establishes the product defect |
| `roof-material-transform-v9.xml` | 10 passed / 39 deselected | Local material/transform/fitting mechanics |
| `roof-source-cross-renderer-regression-v9.xml` | 187 passed in 39.44 s | Focused calculator/snapshot/CAD-truth/architectural suites; overlapping earlier runs not added |
| `roof-native-*-v9/output/local-native-report.json` | Three actual ZIP-bound A files open/AUDIT/DWG/reopen/AUDIT, zero errors; 27 pages plotted | Local fixtures, not 27 visually accepted sheets or GUI edits |
| `roof-native-metrology-v9.json` | All three A-301 layouts 1:50; 5 m bar 99.991334 mm; 385 material seams matched, maximum paper error 0.031941 mm | Independent expected clipping/lattice and actual native vector output; 0.04 mm paper tolerance, source coordinate tolerance <=1 mm |
| `roof-material-negative-controls-v9.json` | Positive original first passes; missing hatch, wrong boundary/direction/spacing/origin all rejected | Actual member entities mutated in memory; old v8 controls are not positive acceptance |
| `roof-native-mono_pitch-v10/output/local-native-report.json` | Concrete-tile candidate native round-trip has zero AUDIT errors; A-301 plot visually inspected | Tile native lattice metrology not implemented; dense hatch reduces fall-arrow contrast and is not visually approved |
| v4 versus v9 source JSON | Byte-identical for all three families | Presentation fixes did not alter roof geometry, area or levels |

Current v9 A member SHA-256:

- Gable: `d40bf3a2bcbf198953c2922052ca7c6c7b5c5d667422d2f5791f5865503cbc31`.
- Hip: `5a5b576e5e8c51e7965b5734ee46da86c1042e987035334dcec1eae436329994`.
- Mono-pitch: `6ba0e9e3688931f20e52fe9f20bb9e5f8cd241a230356dc9edf1fefa9a16e0f1`.

Remaining: covering annotation/opening exclusion, tile fall-arrow readability,
fascia/material assemblies, sourced facade frames/sills/levels/grids, stairs,
roof drainage/structure, full-house source and BOQ/Canvas integration. A-401
still lacks the requested detail. No >=80 detail, engineer-ready, DB/API,
deployment or live truth claim is made.

Ruff checks and `git diff --check` pass; no cloud run, Actions/GCS upload,
paid reviewer or production data/config change. All retained roof diagnostic
directories v1-v10 currently measure **56,397,083 bytes / 1,115 files**
(53.784 MiB); small XML/audit files outside those directories are additional.
This is measured local retention, not a projected bill, monthly budget ledger
or a quota fix. Earlier roof checkpoints below remain historical evidence.

## 2026-10-02 Frozen Roof Geometry And Cross-View Checkpoint

Status: PARTIAL LOCAL IMPLEMENTATION / NEEDS_EVIDENCE, not Phase closure.
The active objective remains the complete approved house/detail/truth plan;
this roof checkpoint does not replace it or close the pilot approval gate.
Scoped review packet: `PHASE28I_ROOF_REVIEW_PACKET_20261002.md` in this directory.
User Obsidian comments and `Not reviewed` statuses remain untouched.

- Reread A-301, A-401 and E-602 comments, Phase SPEC/CONTEXT/28I PLAN and
  current detail plan. A-301 explicitly requires varied source-derived roof
  forms; A-401 rejects four stacked generic boxes. This implementation fixes
  roof geometry consistency, not all facade/reference detail.
- `calculators/roof_geometry.py` resolves rectangular gable/hip/mono-pitch
  planar faces, true ridge/hip/eave/verge edges, fall directions, levels and
  unrounded 3D face areas. `SCAFFOLD-RECTANGULAR-ROOF/1` and
  `ROOF-PLANAR-FACE-CROSS-PRODUCT/1` identify the analytic calculation; neither
  identifier is structural, drainage or permit approval. Unsupported/nonfinite
  geometry and invalid inputs fail before generating an invented roof.
- Brief materialization stores the frozen model/provenance in existing JSON,
  preserves protected plane/boundary inputs, retains explicit zero overhang,
  and checks rounded database numeric limits before mutation. An inferred
  envelope remains `ROOF_FOOTPRINT_ENVELOPE_NEEDS_ENGINEER_INPUT`. No migration
  or silent replacement of confirmed inputs was introduced.
- The existing Brief API rolls back and returns structured HTTP 409 only for
  the typed roof input error. That DB-backed endpoint test is implemented but
  not executed successfully: local PostgreSQL is unavailable. Do not promote
  the in-memory adapter tests to database or API proof.
- Geometry loader/export DTOs preserve the immutable roof model. PDF A7 and
  DXF A-301 project its actual faces/edges/areas rather than guessing from a
  bounding box. The binding validator checks schema/checksum/units/boundary;
  it is explicitly not an independent engineering oracle.
- A-401 roof edge projections and A-501/502 actual vertical face intersections
  now use that same frozen model. Legacy roofs without frozen data retain their
  existing compatibility path; corrupt/mixed frozen models do not fall back
  to a generic triangle. Cut lines outside the roof emit no fabricated cut.
  These are roof edge projections, not a complete hidden-line/facade model.
- Native printing found defects unit tests missed: package reflow moved an
  area note into the roof, PDF dimensions inherited white fill, and mono-pitch
  notes ran past the available width. Retained red controls precede the fixes.
  Frozen note rows now have measured font/layout extents, 3 mm paper text,
  bounded MText wrapping, separate dimensions and explicit structure/drainage
  warnings. Unsupported note volume fails for continuation instead of hiding
  text. Plot review confirms no roof-note clipping in the three v4 candidates.

Evidence root: `scratch/acceptance-runs/phase28i-detail-closure-20261001/`.
The generator bridge uses an explicit synthetic fixture, not a new UI project
or production export. Its reusable diagnostic IDs are not a live shared export
registry. The authoritative identity here is each saved ZIP/member hash.

| Evidence | Observed Result | Scope / Limit |
|---|---|---|
| `roof-renderer-red.xml`, `roof-pdf-red.xml`, `roof-plot-readability-red.xml` | Frozen renderer/PDF failures and actual package/white-text regressions retained | Not skipped or relabeled green |
| `roof-storage-red.xml`, `roof-note-wrap-red.xml`, `roof-projection-red.xml` | Rounded numeric-limit, wrapping/gap and legacy projection failures reproduced | Local controls, not production execution |
| `roof-materialization-unit.xml` | 8 passed, 14 deselected | In-memory async adapter; not DB proof |
| `roof-materialization-db.xml` | 18 setup errors; localhost DB connection refused | No service assertions executed; API/DB acceptance open |
| `roof-source-cross-renderer-regression-v4.xml` | 177 passed in 43.05 s | Focused calculation/snapshot/CAD-truth/architectural suites; earlier overlapping runs are not added to the count |
| `roof-native-*-v4/output/local-native-report.json` | Three A DXFs open/AUDIT/save DWG/reopen/AUDIT with zero errors; 9 layouts each plotted | 27 output pages, not 27 accepted visual/detail sheets; no GUI/human sign-off |
| `roof-native-metrology-v4.json` | A-301 scale 1:50; native 5 m bar 99.991334 mm versus 100 mm; 26 face vertices matched, max native-paper deviation 0.028558 mm | DXF source coordinates separately checked within 1 mm; PDF paper tolerance 0.04 mm, not pixel similarity |
| Same metrology report | Actual four-direction projected roof edges and two section cuts match frozen source geometry for all three families | Does not prove facade walls/openings/stair details or native PDF metrology for those other sheets |
| `roof-projection-negative-controls.json` | All three v3 generic triangular projections rejected by actual source-edge comparison | Native AUDIT had passed those old files; marker presence is insufficient |
| v3 versus v4 `frozen-roof-source.json` | Byte-identical source JSON in each family | Drawing correction did not alter roof calculations/inputs |

Current A member SHA-256 values:

- Gable: `cf900c86e719be04f94cc68dc4bab9a94c046003b4e884b90fb19bd73b51c684`.
- Hip: `b30c3a976ffb4a171f66208b2d97ecb24a911221762f4973673e46081151dd63`.
- Mono-pitch: `8aefdf576a0f10f057ac804421567186fb1b0fc9d668cb0b6101715e18ef5513`.

Artesia visually inspected the three changed A-301 native plots, all three
A-401 roof candidates and mono A-501/502, plus corrected product roof PDF.
Roof-covering hatch, fascia, material assemblies, complete facade/opening
details, staircase and full-house source remain open. A-401 still visibly lacks
the requested reference detail; no >=80% detail or engineer-ready verdict.
Source roof levels can leave wall/roof closure gaps: do not fill those using
invented structural members. Projection occlusion, malformed gap-list inputs,
long-note continuation and rotated/complex multi-roof coverage need further
focused review before closure.

Cost: all retained roof v1-v4 diagnostic directories measure 30,217,966 bytes /
600 files, plus small XML/audit reports. No cloud/CD execution or evidence
upload was triggered; no Actions/GCS/billing policy or production data changed.
Base remains `299a94b` plus uncommitted work, not an exact deployed SHA.
Artesia self-review only; no fabricated GLM/GPT/Opus approval. Live same-export
Preview/Download, full-house DB/API, GUI editability and user/engineer approval
remain mandatory. Continue the approved detail plan, not a roof-only closure.

## 2026-10-01 Sanitary Contour And Native Anchor Checkpoint

Status: LOCAL CAD CANDIDATE / NEEDS_EVIDENCE. Not Phase closure, not a
construction/safety verdict and not a full-house Chat/Brief acceptance.
Reread the Obsidian P-000 request for distinguishable WC/basin/shower contours;
P-701/P-702 blank comments remain unreviewed, not approval. User notes/images
and review statuses were not overwritten.

### Scoped Implementation

- `sanitary_fixture_presentation.py` resolves versioned 1:1-mm footprints
  before rendering and draws editable native contours: WC bowl/inner seat/
  separate cistern; basin rim/bowl/tap; shower tray/head/arm; FD grating.
  `SCAFFOLD-SAN-PRELIM-FOOTPRINT/1` retains the former envelopes as declared
  preliminary selections, not manufacturer dimensions. Explicit dimensions
  and orientation take priority; malformed/partial/unsupported input fails.
- `base.py`, the existing export adapter, route model and MEP mapper carry
  the footprint/profile provenance. Confirmed dimensions survive projection
  without mutating the calculator/ledger. No endpoint, catalog price, load,
  slope, diameter, fixture quantity or engineering formula was changed.
  Physical outlet and wall-host placement remain `needs_engineer_input`.
- Native printing found a real defect the old tests missed: P-702 leaders
  targeted wrong fixtures. DXF VIEWPORT group 51 was incorrectly written as
  radians, and group 12 was not the rotated DCS centre. Corrected the native
  degree/DCS transform; paper callouts consume the native viewport matrix.
  Independent truth/drafting checks use their own degree-based projection,
  not the placement function. See [Autodesk VIEWPORT reference](https://help.autodesk.com/cloudhelp/2020/ENU/AutoCAD-DXF/files/GUID-2602B0FB-02E4-4B9A-B03C-B1D904753D34.htm)
  and [ezdxf Viewport](https://ezdxf.readthedocs.io/en/stable/dxfentities/viewport.html).
- The independent shape oracle inspects actual curves, nesting, cistern,
  tap/head/grating and footprint extents, not contour-role declarations.
  The leader oracle reads actual paper vertices, native model anchors and
  viewport fields. Source-coordinate/identity checks remain separate.

Evidence root: `scratch/acceptance-runs/phase28i-detail-closure-20261001/`.
All native outputs below derive from product-generated local diagnostic ZIPs,
not reference images, deployed exports or new UI-created projects. The
canonical diagnostic still has only four rooms/two ACs/no EV/installed PV;
it does not satisfy the plan's full-house H0 scenario.

| Evidence | Observed Result | Limit |
|---|---|---|
| `sanitary-shape-red.xml`, `viewport-dcs-red.xml` | Four shape tests and one degree/DCS test failed before their respective fixes | Intentionally retained red evidence, not skipped tests |
| `sanitary-contour-regression-final.xml` | 133 passed, 402.11 s | Focused local CAD contracts/mapper/route suite, not all product tests |
| `sanitary-confirmed-source.xml` | 1 passed, 13 deselected, 2.28 s; confirmed 650 x 420 mm / 90-degree footprint retained | Separate cheap source-preservation sentinel |
| `sanitary-contour-native-v2/output-canonical/local-native-report.json` | P DXF open/AUDIT/save DWG/reopen/AUDIT: zero errors; 10/10 layouts plotted | No GUI editability/human approval |
| `sanitary-contour-native-v2/output-B/local-native-report.json` | Same round-trip and 10/10 layouts on east-facing/right wet-core variation | Not deployed/live evidence |
| `sanitary-native-checkpoint.json` | Rechecked exact current ZIP/member bytes: local truth checks pass; 5 native detail pages measure 5 m at 1:25 as 199.9827 mm versus 200 mm target | Native PDF metrology, not a visual detail score |
| Native vector comparison | 192 actual contour vertices matched across those 5 pages; maximum paper deviation 0.02012 mm after translation-only plot registration | No scale fitting; 0.04 mm paper tolerance at 1:25; not manufacturer-port validation |
| Old-byte negative controls | All 24 old rectangle/dot fixture views rejected; 4 wrong P-702 leaders rejected even though native AUDIT succeeded | Demonstrates why old green checks did not establish drawing truth |
| Saved pre-contour comparison | Calculation truth audit, electrical topology and panel model bytes identical; entire composition unchanged except footprint/provenance; 8 fixtures / 26 routes unchanged | Does not independently close BOQ or sibling PDF/Canvas detail gates |

The rejected `sanitary-contour-native-v1` plots are preserved; do not use them
as accepted previews. Corrected canonical member SHA-256:
`e4169bd147fc10325fea2d45bff571510207f7932cf3462a9baf22f7ce63fa75`.
Corrected B member SHA-256:
`8bbf4c3e4f21a9dfe26667467d4551e39665fb03612d197be69c983c2e1f61a0`.
Each native report binds source ZIP, member DXF, DWG, logs, PDF and PNG hashes.
The base remains `299a94b` plus uncommitted work; this is not an exact deployed
SHA claim. Later source-input validation changes do not alter these default
diagnostic presentations, but final production evidence must be regenerated
and bound to the final committed SHA.

Self-review: native canonical P-701/P-702 and B changed detail plots were
visually inspected. No claim of >=80 reference detail, full-sheet/category
PASS or engineer approval is made. Remaining: visible physical-host/outlet
gap disclosure and proven host placement; catalog-backed footprints;
P-000 graphic legend, P-401 branch/level detail; full A/E detail; paired
PDF/Canvas recipes; full-house live Files/Preview/Download; GUI editability
and human approval. Prior test green results did not waive these requirements.

Cost: the retained v1/v2 native directories contain 17,509,083 local bytes /
165 files (plus small external audit/XML reports). Zero cloud/CD runs or
evidence uploads; no Actions/GCS/billing policy was changed. Subagent/provider
reviews were not invoked; this is Artesia self-review, not fabricated
GLM/GPT/Opus external approval. Required final gates remain open.

## 2026-10-01 E602 CAD presentation checkpoint

### Paired Workbook Follow-Up (2026-10-01)

Status: LOCAL PANEL CANDIDATE / NEEDS_EVIDENCE, not Phase closure.
Reread the Obsidian A/E/P review comments and Prototype guidance; visually
reopened the two E602 1P/3P references. This follow-up implements the workbook
counterpart of the existing CAD presentation, not all architectural/plumbing
detail work and not a new full-house/live acceptance.

- `electrical_panel_workbook.py` consumes the same pure `PanelPresentation`
  and frozen panel source as CAD. The first sheet remains `LOAD-SCHEDULE`;
  indexed E602 detail/continuation worksheets follow the CAD sheet IDs.
  No generation/download endpoint or business formula was replaced.
- A3 landscape, 100% print, no fit-to-page or font shrinking, actual Arial
  metrics, editable cells and 1 mm inset text tracks. The worksheet adapter
  has an explicit `XLSX-ARIAL10-CALC26-A3/1` profile. The 0.25 mm edge guard
  and character-width conversion are presentation choices, not a change to
  building coordinates or an architectural scale. Microsoft Excel print
  behavior and portable/Thai font coverage still require their own proof.
- Connected/demand totals reference the original PER-ROOM-LOAD columns E/G.
  Main numeric fields retain source precision. Independent comparison found
  **all cells, data types and formulas unchanged** in PER-ROOM-LOAD, DEMAND-CALC,
  VD-DETAIL and COMPLIANCE versus the saved panel-source-native-v4 workbook.
  These supporting sheets still use their legacy print/font profile; they
  are not granted the new panel readability verdict.
- `electrical_model_proof.py` reads actual workbook cells and SUM targets,
  not the layout builder's expected strings. It checks circuit inventory,
  source values, headers/capacity/bus, detail cables/protection, classification,
  phase footer, physical print settings and unindexed visible content.
  Cached results are separately read after real LibreOffice recalculation.
- The existing generator semantics and live file-open consumer now read the
  new 1P/3P headers and actual visible detail pages instead of assuming row 7
  and numeric circuit numbers. Nonempty unique circuits, required supporting
  sheets/formulas, lineage and hidden/missing detail failures remain enforced.
  Running this embedded parser locally is **not** deployed UI acceptance.

Evidence root: `scratch/acceptance-runs/phase28i-detail-closure-20261001/panel-workbook-face-v4/`.

| Evidence | Actual result | Limit |
|---|---|---|
| `../panel-workbook-regression-v4.xml` | 217 passed / 47 deselected; 88.07 s | Local focused model/calculation/CAD/selected generator tests, not the full product matrix |
| `workbook-checkpoint.json` | Both actual generated workbooks match their ZIP panel model; old generic workbooks rejected; supporting calculation cells/formulas unchanged | Historical diagnostic fixtures, not fresh Chat/Brief projects |
| Recalculated native workbook PDFs | Seven indexed panel/detail pages; no horizontal overflow pages; A3 420 x 297 mm; grid width 397.31-397.96 mm (398 mm target, <1 mm deviation); embedded actual H-glyph cap height >=2.5267 mm | Not a reference-detail percentage or human sign-off; supporting sheets remain separate/legacy |
| Extracted live XLSX parser | Executes successfully on both real local files; actual circuit counts 9 and 11; each workbook retains 24 formulas | Parser-only check, not Files/Preview/Download UI |
| `output-canonical/local-native-report.json` | Exact current 3P DXF: open/AUDIT/save DWG/reopen/AUDIT, zero errors; 9/9 E layouts plotted | Physical way map remains missing, explicitly disclosed; no complete 3P Ref verdict |
| `output-A/local-native-report.json` | Exact current 1P DXF: same native round-trip, zero errors; 8/8 E layouts plotted | No AutoCAD GUI editing/human approval |

The rejected v1/v3 print candidates are preserved: an incorrect character-width
conversion and later track-rounding overflow produced extra horizontal pages.
They were corrected from actual native prints, not declared PASS from settings.
Mutation controls catch changed wires/breakers/bus, wrong total formula column,
wrong classification/phase total, removed/hidden detail, shrunken print and
unindexed fake content. No tests were deleted to make acceptance green.

Cost: 13,747,040 local bytes / 261 files at native checkpoint; zero cloud runs
or evidence uploads. No Actions quota, GCS bucket, WIF or billing configuration
changed. The final parser rerun/report can add a small amount of local evidence.

Still open: complete source-backed panel/feeder/wire/RCD inputs; native mapped
3P multipole pilot; all A/P and lighting/power detail contracts; supporting
workbook print quality; portable/Thai fonts; full-house Chat-to-Files live
flow, selected-run/Preview/Download byte binding, budgeted evidence storage and
required human approval. Existing duplicate private writers are not invoked
by the new LOAD-SCHEDULE path; remove them only after final parity/live proof.

Status: CAD TEMPLATE CANDIDATE / NEEDS_EVIDENCE. This supersedes the old
generic CAD face described below, not the open workbook/reference/live gates.
Same workspace, branch and base HEAD `299a94b` plus uncommitted edits; no
deployment, commit, PR, cloud run or evidence upload. User Obsidian notes and
their review statuses remain untouched.

### Implemented And Checked

- `electrical_panel_presentation.py` composes source-only paper-mm cells:
  A3 body 398 x 207 mm, 1P grouped CB/wire/conduit columns, 3P odd/even and
  A/B/C lanes, source header, classification/per-phase/totals footer and
  mandatory `E-602-Dxx` protective details. This module has no Brief/DB or
  calculator access. Display uses two decimal places; exact values remain
  in the hash-bound panel proof. Display rounding is not source recalculation.
- Explicit multi-pole devices receive vertically merged description/rating/
  pole cells, source phase/slot rows and one displayed rating. Pagination
  keeps connected multi-pole row groups together, rather than treating the
  entire panel as one unbreakable group. Missing physical ways are disclosed;
  actual circuits remain visible in details. No fabricated SPACE/SPARE rows.
- `cad_package_contract.py` indexes every continuation and carries existing
  required features plus header/source/page features; source gaps also reach
  detail sheets. `dxf_generator.py` and `discipline_dxf_package.py` use the
  existing export/package path, editable MTEXT/polylines and controlled layers.
  Only NTS panel schematic bays use the paper-to-model transform; building
  geometry and architectural scales are not enlarged. Raw Mode 2 is excluded
  from this presentation path to preserve its separate existing contract.
- `electrical_model_proof.py` now compares actual exported cell text against
  the frozen panel source. Wrong circuit ID inventory, capacities, bus/IC,
  totals, circuit fields, phase/poles, wire/conduit and physical way/phase
  cells fail. `cad_quality.py` consumes this check; an old generic E602 with
  a valid JSON proof is no longer enough. The prior v4 source artifact is
  rejected with `Panel reference template cells are missing`.
- The first native candidate genuinely overflowed the last detail line into
  the next row. It was rejected, not accepted from model tests. Row spacing
  was corrected; the drafting oracle measures new MTEXT via ezdxf's layout
  engine, independently from the generator's wrap/row sizing. Regression and
  entity-tamper controls preserve this failure. Legacy unrelated text policies
  were not rewritten.

### Local Evidence

Root: `scratch/acceptance-runs/phase28i-detail-closure-20261001/`.

| Evidence | Result | Limits |
|---|---|---|
| `panel-face-final-regression-v5.xml` | 205 passed / 47 deselected, 65.66 s | Final post-oracle local services/calculation/selected mapper and generator cases, not DB/API/live. |
| `panel-face-native-v3/output/local-native-report.json` | Historical 3P fixture: native open/AUDIT/save/reopen/AUDIT 0 errors; 9/9 E layouts plotted | Physical way map missing, main face visibly NEEDS INPUT. Actual 9 circuits are in two details. Not full-house UI proof. |
| `panel-face-1p-native-v3/output/local-native-report.json` | Historical 1P fixture: 0 errors on open/reopen; 8/8 layouts plotted | 11 actual circuits, three details; source gaps and human approval still open. |
| `panel-face-native-final-checkpoint-v4.json` | Seven changed panel/detail sheets: actual native grid width 397.9968 mm; minimum Arial cap height 2.5007 mm; zero source-field errors, measured text overflow/collision/clipping or native text outside grid | Not reference-detail score or engineer-ready verdict. Exact native PDF/DXF/ZIP hashes are bound in this report. |
| Actual 3P source-map / 48-way stress mechanics | Source way assignment not circuit ID parity; phase values and one rating per multi-pole group; pagination preserves whole devices | Parser/entity mechanics only. Manufacturer module footprint and native mapped 3P pilot remain required. |

Native 3P E601 PNG remains byte-identical to the prior symbol checkpoint
(`fa14207d35f49f0194f74b87292538ec9676d2d074f8eed04358ac97f7a30127`).
Final native evidence roots total 10,906,286 local bytes. Upload bytes and
cloud runs for this checkpoint: zero. Older red/native probes were preserved,
not erased or included as cloud retention requirements.

### Remaining Work And Self-Review

1. Adapt the actual XLSX main face and printed detail continuations to this
   presentation; prior workbook scalar/parity fixes do not close its layout,
   clipping or font-substitution failures. Paired printed CAD/XLSX proof is
   still required before E602 closure.
   Feeder selection, cable type and RCD type/sensitivity are not yet carried
   as complete source fields in PanelScheduleModel; the candidate explicitly
   shows these gaps. Audit any richer calculator/ledger inputs before calling
   these genuinely absent, and preserve known values instead of discarding
   them during the next source-carrier expansion.
2. Native pilot with source-backed 3P physical ways and 2P/4P merged cells,
   manufacturer footprint/profile approval and human review. The diagnostic
   fixture's empty physical face is truthful, not acceptable completed design.
3. Font availability/glyph coverage in the deployment container versus local
   Windows Arial must be proven before deploy; no silent substitution claim.
   Extremely long unbroken field words currently fail closed and need a
   supported readable wrap policy before broad input acceptance.
4. Complete reference contracts/recipes and all outstanding A/P/E details,
   fresh full-house UI/Files/export parity, production native bytes, account
   isolation/cleanup and cost-controlled evidence storage. CAD candidate
   readability does not waive any formula, BOQ, reference or live requirement.
5. No GUI/manual engineer editability sign-off, no >=80% reference-detail
   assertion, no deployed-SHA assertion and no Phase 28I PASS in this checkpoint.
   The final verdict remains NEEDS_EVIDENCE.

## 2026-10-01 panel source and workbook truth checkpoint

Status: PARTIAL SOURCE CORRECTION / E602 REFERENCE TEMPLATE FAIL / NEEDS_EVIDENCE.
Existing tasks 21/24/35/36/37 remain in execution. This checkpoint does not
close E602, the native pilot, or Phase 28I. No new worktree, deployment,
commit, PR, Actions run or cloud evidence upload was made.

### Task Identity And Authority

Artesia, `D:\Linux_Work\SCAFFOLD_canvas_detail`, branch
`codex/phase28-engineer-ready-cad`, base HEAD `299a94b` plus uncommitted edits.
Approved attachment `2d65a855-ac95-499a-bdf4-d13b45746d01/pasted-text-1.txt`,
detail-closure plan section 6.5, current Obsidian E602 comment and its 1P/3P
images, Phase 28 state/roadmap, CAD quality skill, live and review contracts.
Other dirty files and all prior evidence/user notes were preserved.

### Acceptance Contract

- P1 MUST: panel bus rating is independent of main breaker AT; capacity,
  upstream/location/mounting/main IC each retain their own source/status.
  Missing values stay missing; reference numbers never become product input.
- P2 MUST: physical panel ways come from a complete source map, not circuit
  number parity or a minimum 10/12-circuit floor. Source-known multi-pole
  groups occupy adjacent same-side ways with the correct live phases.
- P3 MUST: 2P/4P source counts survive calculation/model/export projection.
  A neutral way does not increase connected/demand/current or add an A/B/C
  load. Contradictory/invalid pole inputs fail closed.
- P4 MUST: no invented SPARE rows, fixed MCCB identity, bus=main AT or
  ELCB 30mA feeder claim. Unknown physical layout is visibly not approved.
- P5 MUST: ZIP panel proof is byte/hash/count validated and its shared
  fields equal the topology proof; paired workbook metadata uses that model.
  Independently recalculated visible rows/totals must reconcile as well.
- P6 MUST: main printed worksheet is actually A3, with numeric conduit size
  and source-derived material rather than `mm PVC` in the type column.
- P7 OPEN: locked reference composition, full E602-D01 details, readable
  fonts/minimum plotted height/overflow and human approval remain mandatory.
  Hash integrity, openability or correct totals cannot waive these failures.

### Changed Files

| Owner | Scoped change |
|---|---|
| `electrical_models.py` | Additive per-field `panel_basis` and source physical `panel_layout` on both models. Validate duplicate/unknown ways, positions, phases, pole occupancy and provenance. No fabricated capacity/bus/way layout. |
| `calculators/electrical_document.py` | Preserve optional neutral pole counts while retaining existing one-/three-phase current and conductor formulas; reject contradictory inputs. `L3` is a single phase alias, not evidence of a three-phase branch. Evidence oracle independently rejects wrong current and Boolean poles. |
| `schedule_generator.py` | Remove phantom spare/capacity/bus/main/feeder assumptions; expose model source gaps; preserve source map in metadata; A3 print setup; numeric conduit size and material-only type. Compatibility 3P register no longer mispairs circuit-number parity as physical ways. |
| `cad_package_contract.py` | Missing/unproven panel basis/ways become blocking E000/E602 gaps, not apparent readiness. |
| `dxf_generator.py` | Preserve full shared PanelScheduleModel in `proofs/panel_schedule_model.json` and manifest hash/count registry. Does not yet replace the generic E602 face. |
| `electrical_model_proof.py`, `cad_quality.py` | Verify actual proof bytes, semantic hash, inventory and shared topology values; explicit historical compatibility path does not excuse missing proof for new models. |
| Existing model/calculation/mapper/generator tests | Source/capacity/way/pole/price-independent field controls, paired actual DXF/XLSX exports and rehashed mutations. Existing tests expecting fabricated spare rows were corrected, not weakened. No new expensive scenario-per-oracle pipeline. |

### Evidence And Verification

Root: `scratch/acceptance-runs/phase28i-detail-closure-20261001/`.

| Requirement | Evidence | Result | Remaining gap |
|---|---|---|---|
| P1/P2 | `panel-basis-red.xml`, `panel-workbook-red.xml`, model/mapper tests | Old model/header/phantom spare behavior rejected; field precedence and source ways verified locally | Real UI materialization / equipment profile approval |
| P3 | `panel-neutral-paper-red.xml`, calculation-evidence controls | 2P/4P counts, neutral allocation and unchanged sizing; Boolean/fraction/phase contradiction and rehashed wrong current rejected | Source-backed manufacturer footprint/native multi-pole pilot |
| P4/P5 | `panel-source-final-regression-v4.xml` | 192 passed / 47 deselected in 57.95 s; actual reused exports verify panel proof and workbook parity | Visible reference/detail completeness; API/DB/live path |
| P5/P6 | `panel-source-native-v4/panel-source-checkpoint.json`, source/recalculated workbooks and printed PDFs | Two historical diagnostic scenarios, 3P/9 circuits and 1P/11 circuits; cached totals/rows independently checked | Not the approved full-house scenario; no GUI/owner sign-off |
| Native baseline | `panel-source-native-v4/output/local-native-report.json` | Canonical E DXF open/AUDIT/save/reopen/AUDIT found/fixed 0/0; 7/7 E layouts plotted | No current native 1P or deployed download/GUI proof |
| P7 | Actual native E602 face and LibreOffice main-sheet images | FAIL: generic CAD register, missing reference composition/detail; workbook main device header clipped; font substitution | Must implement the shared 1P/3P presentation and print/detail continuations |

Tests are local service/calculation cases with `--confcutdir=tests/services`,
not API/DB/live acceptance. The final run selects all model/calculation/truth
cases, four actual SLD mapper variants and existing relevant generator cases.
Earlier overlapping results are not additive coverage points. The oracle
first exposed a test input using an unsupported service key; that test was
corrected to the real `phases` input, not made to bypass phase validation.

### Actual Artifact Scope

The diagnostic canonical remains the historical four-room, two-AC/no-EV
mock, not the approved two-floor/three-bedroom complete Brief. Scenario `A`
here is also the historical harness scenario, not an approved live scenario.
Fixed diagnostic run/export IDs must not be presented as fresh production IDs.

Final canonical ZIP SHA:
`9eb9d97e8d8c68e0558122f53dd418c2401a80855f07c48e773f93242549d42d`.
Native source E DXF SHA:
`ce329b0375093fcaad9aa0965981dfbfd416427ad382ef53ba1dee0fdf69fe27`.
Native plotted PDF SHA:
`5a92e4a046e0cd8ede9e9a71b31f928f61a41b9bf6093c9068d086dd668f91de`.
E601/E602 rendered images stayed byte-identical across the panel source
checkpoint; this confirms the source change did not alter those diagnostic
faces, not that E602 has gained the requested reference detail. Panel proof
bytes are identical before/after the conduit display-only correction.
Repeated full ZIP/DXF bytes still vary. The approved plan allows audit IDs and
timestamps to differ across exports; semantic payload equality alone does not
establish the required allowlisted semantic/content hash or same-export byte
binding. It is not a requirement that raw ZIPs from distinct exports be equal.

### Known Risks And Unverified Items

The physical way layout currently supports only declared
`odd_even_per_pole`; unsupported manufacturer layouts fail closed, and
module capacity does not certify a product's physical footprint. Missing
manufacturer map is not a reason to fabricate spare/space/future positions.
The temporary 3P compatibility register intentionally leaves the even side
empty and prints `NOT PANEL SLOT POSITIONS`; it is not the final template.
COMPLIANCE remains `NEEDS_DATA` for this unfinished physical presentation.

Both actual main worksheets print at 420 x 297 mm after the A3 correction.
This does not prove 2.5 mm cap height: local LibreOffice substituted missing
system Sarabun with ArialUnicodeMS-Bold / ArtifaktElement-Black. Embedded
subset font metrics do not establish cap height, so the audit records
`NEEDS_EVIDENCE`, not PASS. Actual main breaker header clipping remains FAIL.
The old 1P writer still assumes IEC01 (THW) wire type; structured cable/type
and feeder source closure is required before truth/engineer readiness.

A/P reference features, real full-house source model, complete engineering
field authority, BOQ, PDF/Canvas, Files selected-run inventory, live cleanup/
account isolation, GUI editing and human/native pilot approval stay open.
No >=80% reference-detail or final phase PASS is claimed.

### Cost And Delivery

Actions runs/uploads and GCS uploads this checkpoint: zero. Local native/
recalc evidence is retained under the one scratch index; no paid runtime,
customer file move or evidence-bucket configuration change was made.
The audit measures the selected run's bytes excluding the local LibreOffice
profile; it does not recycle an unmeasured 4 GB/CD estimate. Required cloud
transport/cost reservation remains an inherited closure task.
Self-review: source/formula tests, paired export proof, native logs and
actual workbook/native images inspected. GLM/GPT/Opus external reviews:
NOT_RUN per the approved no-subagent instruction. Delivery: PARTIAL;
E602 implementation and all final mandatory gates remain in execution.

## 2026-10-01 SLD paper-symbol and caption checkpoint

Status: LOCAL PRODUCT PROGRESS / PARTIAL REFERENCE DETAIL / NEEDS_EVIDENCE.
This extends existing tasks 27/33/36. No phase, worktree, commit, deployment,
cloud run or final approval was created. Previous checkpoint evidence is kept.

### Task Identity

Artesia, `SCAFFOLD_canvas_detail`, uncommitted work on
`codex/phase28-engineer-ready-cad`; base HEAD remains `299a94b`.
The historical four-room canonical diagnostic fixture is not the approved
full-house Chat/Brief acceptance scenario. Other dirty source edits were preserved.

### Authority References

Approved attachment `2d65a855-ac95-499a-bdf4-d13b45746d01/pasted-text-1.txt`,
active Phase 28 SPEC/CONTEXT/28I plan, CAD quality skill, live acceptance and
review-packet contracts; Obsidian E601/E602 notes and their referenced images.
The existing detail-closure plan owns the per-sheet contracts and pilot gates.
The [Autodesk DXF reference](https://help.autodesk.com/cloudhelp/2023/ENU/AutoCAD-DXF/files/GUID-D939EA11-0CEC-4636-91A8-756640A031D3.htm)
supports editable BLOCK/INSERT structure, not engineering device certification.
IEC library retrieval returned HTTP 403; these presentation recipes are not
claimed to be certified IEC symbols or approved protection designs.

### Acceptance Contract

- R1 MUST: meter ring 8 mm on paper, tolerance 0.05 mm; do not scale house coordinates.
- R2 MUST: apply one INSERT transform to glyphs and connected ports; no disconnected endpoints.
- R3 MUST: meter terminal stubs, breaker contacts/blade/trip mark and fuse cartridge remain editable geometry.
- R4 MUST: minimum SLD caption cap height 2.5 mm, no caption/symbol/wire overlap; source text is wrapped, never truncated by this adapter.
- R5 MUST: engineering topology/circuit source proof unchanged across this presentation change.
- R6 MUST: native round-trip and plot use exact generated DXF bytes, with hash-linked evidence.
- R7 NON_GOAL for this checkpoint only: E602 1P/3P templates, A/P details, complete PDF typography, full-house/live/GUI approval. These remain mandatory for the full objective.

### Changed Files

| Owner | Change |
|---|---|
| `electrical_symbol_registry.py` | Versioned SLD-only paper-unit profile; visible meter stubs, contacts/trip marks, cartridge, residual glyph, PV terminals and earth connection. Plan-icon recipes unchanged. |
| `electrical_sld_presentation.py` | Narrow adapter for paper-size INSERTs, existing wire endpoints and font-metric caption wrapping. No DB/Brief/calculator access. |
| `discipline_dxf_package.py` | Apply adapter inside existing viewport-fit convergence; no generation/download endpoint or model-space house transform change. |
| `cad_quality.py` | Check ports using actual uniform INSERT transforms instead of rejecting every scale other than 1. |
| `sld_generator.py` | Same normalized symbols and paper units in PDF; caption size/rotation/truncation there still needs closure. |
| `cad_rendered_drafting_gate.py` | Independent delivered-meter measurement, stub touches, breaker contact/blade/trip coordinates, caption/glyph/wire intersections. Invalid recipe or overlap sets its category to zero. |
| Existing mapper/truth tests | Reuse exports for shrink, missing stub, removed/moved trip, caption-on-meter and caption-on-wire mutations. Synthetic fuse gate-mechanics fixture now has an actual editable cartridge. No thresholds lowered or tests removed. |

### Evidence Matrix

| Requirement | Level | Evidence | Verification | Status | Gap |
|---|---|---|---|---|---|
| R1 | MUST | `sld-paper-size-red.xml`, native v4 DXF/PDF | Old ring 0.825 mm rejected; new DXF 8 mm / native plot 7.9798 mm | LOCAL_ONLY | Full-house/native deployed bytes |
| R2/R3 | MUST | `sld-geometry-wire-final.xml` | Four source variants plus six geometry/text mutations; coordinates checked independently of registry declarations | LOCAL_ONLY | Full vocabulary / source-profile / human approval |
| R4 | MUST | Caption red logs and v4 render/audit | Old artifact has 5 glyph overlaps / 3 wire collisions; v3 still had 1 wire collision and failed; v4 has zero in this fixture | LOCAL_ONLY | Large/long-name cases, native CT pilot, Linux font substitution, all PDF labels |
| R5 | MUST | `sld-symbol-local-audit-v4.json` | Topology proof bytes identical before/after; SHA `dd6bff4e6c9ac87b841c773bbb274e77ebc6c9e2925b51fbc38e6c2967878de9` | LOCAL_ONLY | DB/API/full-house lineage |
| R6 | MUST | `sld-symbol-native-v4/output/local-native-report.json` | Open/AUDIT/save/reopen/AUDIT found/fixed 0/0; 7/7 E layouts plotted | LOCAL_ONLY | Production download bytes and GUI edits |

### Verification Log

Evidence root: `scratch/acceptance-runs/phase28i-detail-closure-20261001/`.
Pure tests use `--confcutdir=tests/services`; they are not API/DB/live tests.
`sld-symbol-final-regression.xml`: 118 passed in 273.26 s before the final
wire-intersection and positioned-trip hardening. After that change,
`sld-geometry-wire-final.xml`: 97 passed / 21 deselected in 51.89 s (the 93
source/gate cases plus all four SLD export variants). These are overlapping,
not additive acceptance points. `git diff --check` exit 0.

Harness: `generate_phase28i_basis_native_evidence.py --scenario canonical --electrical-artifacts`;
`verify-local-native.ps1 -EvidenceRoot .../sld-symbol-native-v4`; independent
`audit-sld-symbol-checkpoint.py` exits 0 against the retained generated bytes.
Old/native-v3 artifact was rejected for the actual PANEL caption touching a feeder.

### Visual And Runtime Evidence

Native v4 ZIP SHA: `bead11548a8448bea43ba69017b31aaf839c320e883ffaa5aae363c2cdb496c6`.
E DXF SHA: `31d093caa952323a1fd6d8a2d9ccbebe586b639f7b9ab0cce2f2962a9061da64`.
Native PDF SHA: `91ee9385ba4d2a3b639177c665f2beb286c394da1129de959afc869d805b5e13`.
E601 PNG SHA: `fa14207d35f49f0194f74b87292538ec9676d2d074f8eed04358ac97f7a30127`.
The native PDF contains ArialMT, not a silent SHX placeholder for SLD captions.
E101/E201/E102/E202/E602 native PNG hashes stayed identical in v1 through v4.
That is useful local scope evidence, not approval of their content.

### Known Risks

Caption whitespace/case can change for presentation; exact engineering values
remain model-owned. Over-wide individual words can still break across lines;
that is not considered professional-readability closure. The oracle covers
specific meter/breaker/fuse features, not every required symbol feature or
IEC compliance. CT/indicator native composition needs its own source-backed
pilot. PDF caption typography is still too small/truncated in an older path.
Legacy floor DXFs retain legacy glyph-size behavior; the canonical discipline
package is the paper-size path and legacy is not engineer-ready evidence.

### Unverified Items

E602 1P/3P source panel slots and paired workbook templates; complete A/P
reference details; all-device glyph geometry and internal meter kWh marking;
native long-name/large-house variations; cross-platform font availability;
complete Prompt/Brief/Spec/calculation/artifact parity; live UI/Files/download,
cleanup/isolation, engineer and GUI approval. All stay open. No >=80% reference
detail or Phase PASS claim is made. Actions runs/uploads and GCS uploads: zero.

## 2026-10-01 electrical service truth and native readability checkpoint

Status: LOCAL PRODUCT PROGRESS / REFERENCE DETAIL FAIL / NEEDS_EVIDENCE.
This checkpoint implements part of the approved attachment and existing tasks
27/33/36. It does not close Phase 28I or approve the symbol/table pilots.

### Authority and acceptance

- Re-read the approved `2d65a855-ac95-499a-bdf4-d13b45746d01/pasted-text-1.txt`,
  active Phase 28 SPEC/CONTEXT/28I plan, live/review contracts and CAD skill.
- Re-read Obsidian E601/E602 comments; inspected their 1P/3P table references.
  Earlier 27-note/18-reference receipt remains in the detail-closure plan.
- Residential service inventory must not add CT/fuse/indicator merely because
  the reference has one; explicit False/None outranks defaults field by field.
  Missing main type/poles stay unverified, visibly reported, not assumed MCCB.
- Native symbol/detail comparison remains mandatory. Passing semantic scores
  cannot override unreadable glyphs, overlapping native text or generic E602.

### Product changes and ownership

| Owner | Change / invariant |
|---|---|
| `mep_design_basis.py`, `electrical_models.py` | Preliminary direct-meter service default; source-conditioned optional devices. Shared topology/panel service contract with field provenance. Calculator > ledger > frozen explicit basis > frozen effective profile > identified compatibility defaults. No connected/demand/current/price formula change. |
| `electrical_models.py` | Remove fabricated default engineer verification; propagate unknown service fields to source status. Legacy compatibility paths no longer claim an absent frozen basis for service selections. |
| `dxf_architectural_views.py` | Separate long main-type warning from N/PE/earth caption band; warning retained. No building-coordinate or physical-scale change. |
| `sld_generator.py` | PDF layout emits only actual service devices; fixes missing-fuse KeyError. Full missing-type warning retained rather than truncated. Larger PDF typography/composition remains open. |
| `electrical_model_proof.py`, `cad_quality.py`, `drawing_sheet_scorecard.py` | Extract one shared proof hash/count validator; never return corrupt proof as source. Conditional semantic criteria are driven by verified source intent; actual INSERT inventory/type/hash mismatch is hard FAIL. Thresholds remain 80, with external final gates still mandatory. |
| `cad_package_contract.py`, narrow `dxf_generator.py` wiring | Bind source equipment gaps to E000/E601/E602, file status and assumptions PDF. Never print NONE DECLARED for unresolved main type/poles. No broad generator/architecture refactor. |

### Red and green evidence

Evidence root: `scratch/acceptance-runs/phase28i-detail-closure-20261001/`.
All tests below are local; `--confcutdir=tests/services` selects pure service
tests because the root DB fixture is unavailable. This is not API/DB/live proof.

| Evidence | Observed result |
|---|---|
| `service-sld-collision-diagnostic.xml` | RED: main-type warning overlapped N BUS. |
| `service-sld-after-layout.xml` | RED: collision cleared, old unconditional CT/fuse rubric scored 78.57; no threshold was lowered. |
| `service-source-path-red.xml` / `service-source-path-green.xml` | 3 source-contract failures reproduced, then 19 source-model cases passed. |
| `service-inventory-tamper-red.xml` | RED: removal of required CT was not a hard inventory failure in the old rubric. |
| `service-sld-source-oracles.xml` | RED: PDF generator raised KeyError INCOMING-FUSE; 24 other selected cases passed. |
| `service-pdf-layout-red.xml` | RED: PDF position inventory included nonexistent optional service devices. |
| `service-sld-source-oracles-v2.xml` | 25 passed after PDF inventory fix; overlapping with later suites, not additive acceptance points. |
| `service-visible-gap-red.xml` | RED: E601 title contract omitted both main-source gaps. |
| `service-visible-gap-and-parity-green.xml` | 6 passed: four SLD exports, paired floor PDF/DXF, and electrical/sanitary PDF/XLSX/DXF trace. Reuses each export for tamper controls. |
| `service-proof-and-truth-regression-v2.xml` | 93 passed: source/proof and gate-mechanics regression, including corrupt byte hash/model hash/count/missing proof. Not 93 visually approved house sheets. |
| `service-full-mapper-regression.xml` | 25 passed in 383.28 s: complete current mapper suite, including A/P coordination, delivered metrology and electrical/sanitary mutations. Local generator paths, not fresh deployed UI. |

### Actual native bytes and visual verdict

Fresh local fixture output is under `service-native-v2/input/`; this is the
historical four-room canonical diagnostic input, NOT the approved full-house
Chat/Brief scenario. Direct generator calls are not fresh deployed acceptance.

- ZIP SHA256: `a572c03f74bf7e2430daf674de72ccbaf96152157e445b4555a2a0b6d72e7f5d`.
- E-ELECTRICAL.dxf SHA256: `c3dab06a0fba84871249e80f857ffe40d742522dbff99186455940c6684af987`.
- Existing native-harness functions opened this DXF, AUDIT found/fixed 0/0,
  saved DWG, reopened it, AUDIT found/fixed 0/0, and plotted 7/7 E layouts.
  Logs/hashes: `service-native-v2/output/local-native-report.json`.
- E601/E602 native PNGs were inspected. Main warning now clears N BUS and
  E601 visibly declares two gaps / PENDING ENGINEER INPUT. Meter/branch glyphs
  are still too small; native captions still overflow some branch bands.
  E602 remains a generic flat table, not the required source-based 1P/3P layout.
- Independent delivered-DXF measurement: E601 paper/model ratio 0.005,
  meter INSERT xscale 1.0, meter ring diameter **0.825 paper mm**. Section 6.4
  proposes an 8 mm meter envelope pending native pilot review. No visual
  percentage, IEC conformity or human approval is claimed.
- E101/E201/E102/E202 native PNG hashes are unchanged between v1/v2 gap
  binding; this only bounds the gap-title change, not all engineering regressions.
- Required next work: shared paper glyph/port transform, native font/wrap-aware
  collision checks, label-hidden symbol pilot and real E602 1P/3P pilots. Then
  complete source/full-house, BOQ and deployed Files/download/native/human gates.

### Review and cost

Self-review only, as authorized; no GLM/Claude/subagents. No final reviewer PASS.
No production deployment, Actions dispatch/upload, GCS operation or cloud cost.
`source-fingerprint-and-cost.json` records uncommitted source hashes and measured
local evidence size 9.42 MiB before that report / final mapper XML; upload/run
counts are zero. Base HEAD is not a deployed SHA for these uncommitted edits.
The new service selection provenance does not certify all pre-existing generic
grounding/meter-rating/feeder references or legacy adapter defaults; those audits
and full E602 value contracts remain open. No numeric rule was activated from
the reference pictures or an unverified standards clause.
Saved local packages/native logs are reusable proof input, not runtime fixtures
or changes to existing live-gate requirements. Existing dirty work was preserved.

## 2026-10-01 reference-detail plan refinement (docs only, historical)

- Request scope: reread Obsidian AutoCAD review and refine per-sheet reference
  contracts, concrete drawing recipes and distinct E602 1P/3P templates.
- Reread all 27 review Markdown notes; opened all 26 baseline output PNGs and
  all 18 reference images in the existing plan register. Blank comments are not
  approval; the historical local mock remains insufficient full-Brief proof.
- Refined the same `PHASE28I_DETAIL_ACCURACY_CLOSURE_PLAN_20261001.md`:
  sections 6.2.2 (named reference regions and verified code owners), 6.4.1
  (plotted glyph/port transforms), 6.5/6.5.2 (confirmed table defects and ordered
  model-first CAD/XLSX migration). No new phase or duplicate generation API.
- Local code inspection confirms fixed symbol scale 150 mm, CAD E602's generic
  topology table and XLSX bus/main/capacity/wire/feeder assumptions. These are
  defect inputs for planned red tests, not repaired runtime behavior.
- Verification is documentation/static-owner and table-width checking only.
  Both proposed main table widths sum to 398 mm; no runtime, native, deployed
  UI or human-result acceptance was rerun. No Actions/GCS job or upload.
- Only this index and the plan changed in this refinement; existing code/test
  edits remain untouched. Earlier checkpoint hashes describe their capture
  time, not these revised documents; re-freeze plan/profile hashes before
  implementation evidence or reference approval.
- Status: PLAN_REFINED / NEEDS_EVIDENCE. Implementation, label-hidden native
  proof, paired E602 workbook pilots and live Files/download gates remain open.

## 2026-10-01 source determinism and physical-scale checkpoint

### Task Identity

Artesia implements and self-reviews the approved
`PHASE28I_DETAIL_ACCURACY_CLOSURE_PLAN_20261001.md`, refining existing
28I-21 through 38. Workspace: `D:\Linux_Work\SCAFFOLD_canvas_detail`;
branch: `codex/phase28-engineer-ready-cad`; base HEAD:
`299a94b6693ba2fc1a2620d8b5be5b0708818763`. Changes are uncommitted.
Pre-existing untracked files, historical evidence and Obsidian comments are
retained. No new worktree, external reviewer, deployment or cloud job.

The previous goal turn made verified progress: it froze the local review
inventory, added source-default/revision handling, reproduced a false-green
scale mutation and ran local tests. This continuation adds the source-policy
negative control and re-verifies the latest gate, rather than treating the
earlier green result as evidence for later edits.

### Authority References

- `AGENTS.md`; `.planning/ROADMAP.md` and `.planning/STATE.md`; active Phase 28
  SPEC/CONTEXT/28I-PLAN. Their dated historical green entries do not close 28I.
- `src/docs/SECOND_BRAIN_AGENT_OS.md`; relevant GPT reviewer operating contract;
  `src/docs/governance/REVIEW_PACKET_CONTRACT.md` and
  `src/docs/testing/LIVE_ACCEPTANCE_TEST_PROTOCOL.md`.
- CAD Quality Gate, DXF composition and geometry/drawing convention contracts.
- Approved pasted plan `2d65a855-ac95-499a-bdf4-d13b45746d01/pasted-text-1.txt`
  and its repo copy in `src/docs/outputs/`.
- All 27 Markdown notes under Obsidian `CAD Design Review - Phase 28I`, their
  frozen output/reference inventory and the existing 2026-09-29 all-sheet audit.
  E-602's embedded 1P/3P references were reopened in this continuation.

The approved plan sections 6.2-6.5 specify per-sheet visible requirements,
paper/line/hatch/symbol recipes and separate 1P/3P panel compositions. Those
planning contracts are not yet implemented reference-detail acceptance.

### Acceptance Contract

- R-O1 MUST: keep this workspace, preserve prior artifacts/user comments and
  source-owned values; no formula, pricing, auth or renderer rewrite.
- R-O2 MUST: newly compiled Brief specs freeze the approved preliminary layout
  profile; explicit intent wins; compiler inheritance cannot mutate prior JSON.
- R-O3 MUST: real Brief API revisions preserve resolved legacy layout and prior
  specs; historical/protected geometry must be proved through DB integration.
- R-O4 MUST: the local DXF truth gate measures actual viewport ratio, source
  allowed scales, printed scale, paper plot settings and scale-bar geometry;
  tampering must fail even with a recomputed member hash.
- R-O5 MUST: native/PDF physical dimensions, DIMSTYLE effective sizes and text
  readability/overlap must also be proved; a parser ratio is insufficient.
- R-O6 MUST: full-house A/E/P source and applicable reference detail, including
  E-602 1P/3P with paired XLSX, must meet the approved contract.
- R-O7 MUST: exact-SHA live Files/Preview/Download, isolation, cleanup and
  native/human proof remain required, with measured evidence-storage controls.
- NON_GOAL: construction approval, rewriting protected legacy geometry or
  substituting synthetic images/metadata scores for actual house output.

### Changed Files

| File | Scoped change / reason |
|---|---|
| `src/ai/nlp/spec_compiler.py` | Freeze `wet_core_left` with `residential-layout-v1` provenance when new Brief intent is omitted; deep-copy inherited intent; explicit correction wins. |
| `src/backend/app/api/brief.py` | Read prior latest spec before compilation; record legacy UUID-selected layout in the new spec only, retaining the historical version. |
| `src/backend/app/services/calculators/layout_engine.py` | Documentation only: UUID fallback is legacy compatibility, not the new Brief design default. |
| `src/backend/app/services/generators/cad_truth_gate.py` | Independent delivered-entity/settings metrology; enforce source allowed scales and 1:1 millimeter layout plotting, not scale-to-fit. |
| `src/backend/tests/unit/test_spec_compiler.py` | Default, explicit variants, inheritance/no-mutation and correction tests. |
| `src/backend/tests/test_layout_engine.py` | Same compiled intent yields equal room geometry across distinct project/room IDs, with IDs preserved. |
| `src/backend/tests/api/test_brief_state_contract.py` | Spec readback and legacy/explicit revision tests through existing API paths; DB execution not yet established. |
| `src/backend/tests/services/test_phase28_mep_dxf_mapper.py` | One real-export negative-control test reuses a generated package for eight scale mutations; no new export per mutation. |
| `src/backend/tests/services/test_phase28i_cad_truth_contracts.py` | Six cheap gate-mechanics cases for 1:25/50/100, 0/90-degree twist and native-standard 1:1 plot settings; not visual/native acceptance. |

### Evidence Matrix

Evidence root: `scratch/acceptance-runs/phase28i-detail-closure-20261001/`.
`checkpoint-index.json` binds current source/evidence hashes separately from
the historical `baseline-index.json` capture.

| Requirement | Level | Evidence / verification | Status | Remaining gap |
|---|---|---|---|---|
| R-O1 | MUST | `baseline-index.json`: 83 frozen review/output/reference/native/paired/plan records, all 83 hashes rechecked unchanged; scoped diff and `git diff --check`. | PASS | Local preservation proof only; historical renderer SHA remains UNPROVEN. |
| R-O2 | MUST | `layout-red.xml` then `layout-green.xml`; latest `source-and-policy-gate.xml`: 200 unit/gate tests passed. | PASS | Compiler/layout scope; not proof of the full Chat/run path. |
| R-O3 | MUST | New actual API tests in `brief-api.xml`: 2 setup errors; earlier source integration: 130 passed / 8 DB setup errors. | NEEDS_EVIDENCE | Local PostgreSQL refused connection; assertions not reached. No production DB substituted. |
| R-O4 | MUST | `metrology-red.xml` captures old false-green; `metrology-policy-green.xml` and latest `export-policy-regression.xml`: 24 export tests passed, including eight negative controls. | PASS | Local emitted-byte metrology only; not native or full reference detail. |
| R-O5 | MUST | Existing readability mechanics retained; no new native plots or physical PDF measurement in this increment. | NEEDS_EVIDENCE | Native landmark/dimension/plot/text proof and human reading remain open. |
| R-O6 | MUST | Per-sheet/recipe/table plan and 26-sheet historical defect audit. | NEEDS_EVIDENCE | Source stairs/rooms/devices/routes, reference detail and E-602 implementations/pilots remain open. |
| R-O7 | MUST | No cloud calls or deploy; locally measured retained evidence size in checkpoint index. | NEEDS_EVIDENCE | Deployed identity/UI/logs/native/human/cleanup and production GCS/cost controls not proved. |

The metrology controls change viewport height, title scale, an NTS disguise,
custom plot ratio, standard scale-to-fit, bar width, bar label, and finally
P-701 to internally consistent 1:100 despite its source policy requiring
1:25. The last control also asserts plot and bar checks still pass, proving
rejection is not merely a contradictory printed label. Every mutated member
gets a recomputed SHA; hash mismatch cannot hide a weak semantic oracle.

### Verification Log

Local pytest cwd is `src/backend`; each command explicitly sets DATABASE_URL
to disposable `127.0.0.1:55432/scaffold_ci`, never a production connection.

| Command / evidence | Exit / result |
|---|---|
| Compiler/layout red baseline (`layout-red.xml`) | Exit 1: 5 failed / 20 passed before source fix. |
| Initial scale mutation (`metrology-red.xml`) | Exit 1: old gate returned PASS after viewport scale changed. |
| `py -3 -m pytest tests/services/test_phase28_mep_dxf_mapper.py -q -k false_scale` | Exit 0: 1 passed / 23 deselected, 40.56 s; latest source-policy mutation included. |
| `py -3 -m pytest tests/services/test_phase28_mep_dxf_mapper.py -q` | Exit 0: 24 passed, 237.90 s; `export-policy-regression.xml`. |
| `py -3 -m pytest tests/unit/test_spec_compiler.py tests/unit/test_brief_fixes.py tests/unit/test_rag_brief_contract.py tests/test_layout_engine.py tests/test_room_program.py tests/test_opening_layout.py tests/services/test_phase28i_cad_truth_contracts.py -q` | Exit 0: 200 passed, 10.58 s; `source-and-policy-gate.xml`. |
| New Brief revision DB tests | Exit 1: 2 setup errors, connection refused; `brief-api.xml`, not an assertion PASS. |
| `py -3 -m compileall -q` on nine changed Python files; `git diff --check` | Both exit 0; Git line-ending notices only. |
| Ruff diagnostic-code/message multiset comparison against base HEAD | No added diagnostics; 43 pre-existing diagnostics remain. This is not full Ruff PASS; `lint-delta.json`. |

The 200/24 counts describe named local suites, not all product tests or all
phase requirements. Their fixture-backed generator outputs are real files,
but do not prove a fresh full-house Brief, real service/DB path or deployed
UI. No test removed, skipped to green or assertion threshold reduced.

### Visual And Runtime Evidence

The frozen historical inventory contains 27 notes, 26 output PNGs and 18
references, plus native source and paired files. This increment reread the
notes without editing them. It produces no new approved house image, native
round-trip, GUI editability sign-off or deployed-byte proof. Six synthetic
rectangle tests are explicitly gate mechanics, never a readability score.

### Known Risks

- Direct/manual legacy spec paths retain the prior fallback; the new default
  applies to the Brief compiler path. API concurrency/latest-spec behavior
  is not redesigned and must be exercised with the existing DB tests.
- Local DB is unavailable. Docker Desktop initialization failed; no factory
  reset, unrelated configuration repair or cloud DB workaround was performed.
- Metrology currently checks source allowed scale, orthographic ratio,
  plot settings and bar X widths/continuity/labels. It does not prove all bar
  corner/Y geometry, actual native PDF landmarks, DIMLFAC or printed text size.
- Other truth/detail/standards/protection/BOQ gates remain independent. A
  parser PASS cannot compensate for a missing stair, switch, breaker glyph,
  route, panel field or false provenance.

### Unverified Items

28I-21 inventory preservation is locally verified but historical source SHA
remains open. 28I-28.2 is PARTIAL_LOCAL pending DB/materialization/history
proof. 28I-22.2/36.1 have a stronger scale negative control, not complete
domain-feature oracles. Full mandatory-feature freeze, source checkpoint,
native A/E/P pilots, E-602 templates/paired workbook, text collision proof,
shared quantities/prices, live/human gates and GCS/budget migration remain
open. No claim that the output now resembles Ref by 80%; no phase PASS,
commit, merge, current billing estimate or quota-reset claim.

## 2026-09-10 local repair evidence, not closure

The currently uncommitted repair first reproduced v2 rendered drafting failure
on 6/98 sheets.  Its cause was source-backed but shared floor layers being
visible in incompatible role viewports, notably RCP content in power plans and
a roof annotation in the site plan.  Controlled semantic view-role qualifiers
were then applied to canonical discipline layers.  The v3 rerun passes 98/98
rendered sheets with no gate errors (minimum sheet 97.75/100; minimum category
88.74/100), and the same local package passes AutoCAD 2026 Core Console
open/AUDIT/save-DWG/reopen/AUDIT for canonical/A/B/C with zero audit errors.

This evidence is explicitly local and has commit identity
`UNCOMMITTED-8b31be9`.  It does not replace the deployed failure recorded
below, satisfy R3/R4/R5, or justify a final CAD/engineer-ready claim.  The
next exact-SHA CD must prove the new discipline ZIP manifest, export lineage,
live Documents Preview/Download same-byte registry, native deployed bytes and
run-owned cleanup before this section can be promoted.

## Task identity and boundaries

Artesia; existing `D:\Linux_Work\SCAFFOLD_canvas_detail`, branch
`codex/phase28-engineer-ready-cad`. Baseline HEAD:
`dbbcf8b568f4b11d17e0f213024b79c7e0dfcb5e`. Initial tracked diff was empty;
existing untracked evidence and files are retained. User requires minimal
refactoring and Brief → calculation → PDF/XLSX → CAD numerical consistency.

Authority: AGENTS.md; governance constitution/skill/review-packet contract;
SECOND_BRAIN_AGENT_OS.md; Phase 28 SPEC/CONTEXT and 28I-PLAN; CAD quality gate;
DXF test/verdict and composition contracts; live acceptance protocol; supplied
`84bf9a1d-48ed-4098-944b-1377997519ff/pasted-text-1.txt`.

## Acceptance contract

- R1 MUST: preserve existing worktree and source-owned engineering data; no
  formula, quantity, pricing, migration or unrelated frontend refactor.
- R2 MUST: reproduce the basis-note overflow and retain a red regression.
  Bound/wrap/paginate notes without truncating gaps, reducing text below 2.5 mm,
  increasing scale limits or changing source building coordinates.
- R3 MUST: compare full source fields and extracted PDF/XLSX/CAD values from
  one design run. Exact canonical values before display rounding; source
  coordinates within 1 mm and money within 0.01 THB. Area, openings, equipment,
  routes and BOQ must be explicitly covered where emitted.
- R4 MUST: live Documents inventory/Preview/Download, same-artifact hashes,
  native downloaded-byte roundtrip, isolation and run-owned cleanup proof.
- R5 MUST: independent rendered checks and real human GUI sign-off for closure.
- NON_GOAL: construction approval, new CAD subsystem or renderer rewrite.

## 21.a–b reconciled baseline

GitHub readback on 2026-09-09 verified PR #102 merged at `1a9ed1e`, PR #103 at
`ee479698`, and CD `33975818580` completed FAILURE on baseline HEAD. Build and
deploy succeeded; file-open, E2E, visual and final live gate failed; native was
SKIPPED. Older handoff prose describing an open PR is historical.

| Input/evidence | Identity | Meaning |
|---|---|---|
| v26 canonical local | fixture project/spec/run/export prefixes 1000/2000/3000/4000, suffix 028; native marker `worktree-f7d0c19-phase28i-v26` | Local evidence only, not current deployed bytes |
| v26 canonical ZIP | `ca3b6170e20af73187f7e3e4d58fd93937e2230d9f636900f10fdac310d79e5d` | Historical package identity |
| v26 P-SANITARY.dxf | recomputed `22ecf1d88a568077b4ff760ba5945ff126de580734d850d03cf824e715ee40d4` | Matches local manifest |
| CD shared document run | project `b70c5c66-a3d1-47ed-ab2b-92c2bfd08538`, spec `d6d01c2d-63a9-452b-b780-6d978f4d3be8`, run `803ff554-2be0-4ef2-afe4-701b1306e6d1` | PDF evidence cannot be joined to another project's CAD |
| CD CAD variation | project `e90721a3-0b7b-42b7-9c7d-95a79d0d9ce0`; artifacts empty; cleanup 204 then GET 404 | Export FAIL; exact complete source payload absent from saved oracle |

The old task `ชี้แจงลำดับ Phase 24` was recovered via local SQLite thread index
and its matched JSONL transcript. Its September 8 final response created the
closure plan and expressly did not implement it. Transcript claims route the
investigation; source and current run evidence decide correctness.

## 22.a–b reproduced failure and limits

Command: `py -3 scratch/probe_phase28i_fontless.py --fontless --structural`.
Baseline exit 1; raw output:
`scratch/acceptance-runs/phase28i-closure-20260909/basis-fontless-baseline-red.log`.

Actual failing sheet is S-000, TEXT on S-ANNO-S000, height 1250 mm. The full
`column_intersection_needs_source_geometry` warning spans 206250 mm; repeated
scale normalization enlarges the note and fails supported A3 bounds. Its text
comes from `drawing_set_model.py` source validation, not sanitary coordinates.
Local extent is 206250 × 10766 mm. Live reports 206250 × 12866 mm. This proves
the mechanism, not exact production-input replay. Do not change sanitary
geometry based on the shared error string. Full live input still needs a
source-shape replay or a new controlled end-to-end run after the scoped fix.

## Remaining measured gaps

- v26 P-202 area fill is 0.375937; policy minimum is 0.55. Current solver
  computes area fill without enforcing/reporting the minimum. Require a
  declared geometric reason/review result; retain threshold and source geometry.
- v26 P-202 declares ARCH_DOOR_SOURCE_GAP and has A-WIND but no A-DOOR.
  Investigate source materialization before changing symbols or layers.
- Saved X2/structural oracle PASS checks terms/tags/presence. It does not prove
  all shared numerical values across CAD/PDF/XLSX/BOQ. R3 remains NEEDS_EVIDENCE.
- Existing `exports.py` builds HouseSourceLedger and manifest from the same
  design run; `house_source_ledger.py` already groups discipline and BOQ ledgers.
  Reuse these owners and the existing live shared artifact registry.
- Codegraph query lacked current CAD functions. May document graph establishes
  source → calculation → document → BOQ → QuantityTrace expectations; current
  source reads confirm ownership. Graph links are not runtime evidence.

## Verification and review status

R1 baseline verified; R2 red reproduced, fix in progress; R3–R5 NEEDS_EVIDENCE.
No final reviewer PASS or human sign-off. No deployment was triggered.

Legacy audit refreshed through its imported `main()` with OUT_DIR overridden to
`scratch/acceptance-runs/phase28i-closure-20260909/legacy-audit-refresh` (exit 0).
Historical output was not overwritten. The script has stale hardcoded claims
about absent parsers/gates; its fresh generated entities are usable diagnostics,
but its static matrix text is superseded by the current-source matrix below.

## Current 25-row CAD matrix

Q = generators/cad_quality.py; D = generators/dxf_generator.py;
T = tests/test_generators.py; F = tests/semantic/test_dxf_full.py, all under
src/backend (generators under app/services). Line references are baseline HEAD.
No row has current-SHA live CAD proof: export failed before mandatory verdict.
Presence of a test is not a new passing execution.

| Requirement | Doc §12 row | Code | Parser/test evidence | Live proof | Status | Owner |
|---|---:|---|---|---|---|---|
| AC1024/mm | 1 | exists | Q444–450; F134,158 | absent | LOCAL_ONLY | Export |
| Canonical layers | 2 | exists | Q516; F214,237 | absent | LOCAL_ONLY | CAD |
| Floor audit XDATA | 3 | exists | Q1327; F523,558 | absent | LOCAL_ONLY | Lineage |
| Manifest lineage/hash | 4 | exists | Q1254,1320,1688 | absent | LOCAL_ONLY | Export |
| Building differs from run | 5 | exists | Q1263 | absent | LOCAL_ONLY | Lineage |
| Contiguous floors | 6 | exists | dedicated current enforcement unverified | absent | NEEDS_TEST_PROMOTION | Parser |
| Viewport scale truth | 7 | exists | Q753,955 | absent | LOCAL_ONLY | CAD |
| Scale bar | 8 | exists | Q1074 | absent | LOCAL_ONLY | Parser |
| At least four dimensions | 9 | exists | F350; Q1384 only requires two map entries | absent | PARTIAL_SHALLOW | Parser |
| Dimension tolerance | 10 | exists | Q1391–1428 | absent | LOCAL_ONLY | Source/parser |
| DIMSTYLE lock | 11 | exists | Q692 resolves style; full attribute enforcement unverified | absent | PARTIAL_SHALLOW | Parser |
| Arrow style | 12 | exists | historical probe; mutation coverage unverified | absent | LOCAL_ONLY | Parser |
| Layer lineweight | 13 | exists | Q473 | absent | LOCAL_ONLY | CAD |
| Title block fields | 14 | exists | Q883,1003 | absent | LOCAL_ONLY | CAD |
| Source status enum | 15 | exists | Q1295,1408,1434; full discipline coverage unverified | absent | PARTIAL_SHALLOW | Source/parser |
| PDF/DXF scale | 16 | exists | T1576; Q1442–1449 | absent | LOCAL_ONLY | Cross-artifact |
| PDF/DXF dimensions | 17 | exists | paired verifier as above | absent | LOCAL_ONLY | Cross-artifact |
| PDF glyph correctness | 18 | font path exists | file-open checks; paired proof unverified | absent | NEEDS_TEST_PROMOTION | PDF |
| Mode 2 no stacking | 19 | D2456–2475 | dedicated disjoint-bounds test unverified | absent | NEEDS_TEST_PROMOTION | Parser |
| Verdict fail-closed | 20 | exists | Q1451–1464; live caller 4124,4239 | final gate fails; CAD verdict absent | NEEDS_TEST_PROMOTION | Live gate |
| Section markers | 21 | source-driven | T2297,2340; exact marker check unverified | absent | PARTIAL_SHALLOW | Architecture |
| Roof geometry | 22 | D71,3056 | T2377; Q830,955 | absent | LOCAL_ONLY | Architecture |
| Setbacks | 23 | site path exists | T2297,2340; numeric compliance unverified | absent | PARTIAL_SHALLOW | Site/parser |
| DIMSCALE/layout | 24 | exists | historical probe; mutation unverified | absent | LOCAL_ONLY | Style/parser |
| Visual gate | 25 | separate UI gate | Playwright | FAIL | SEPARATE_GATE_NOT_CAD_QUALITY | Live/UI |

Conditional section/roof/site rows require source and emitted inventory before
applicability decisions. Do not infer missing engineering inputs.
