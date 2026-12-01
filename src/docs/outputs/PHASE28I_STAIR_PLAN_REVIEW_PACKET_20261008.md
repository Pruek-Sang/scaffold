# Phase 28I Actual Stair Plans And Dimension Ink Review

## Task Identity

Date: 2026-10-08. Worker/self-review: Artesia.
Workspace: `D:\Linux_Work\SCAFFOLD_canvas_detail` only.
Branch: `codex/phase28-engineer-ready-cad`.
Base HEAD: `299a94b6693ba2fc1a2620d8b5be5b0708818763`.
Delivery: LOCAL_PARTIAL / NEEDS_EVIDENCE; original goal ACTIVE.
No new phase/worktree, commit, push, cloud dispatch, or LOD350 implementation.
The inherited dirty worktree is not collectively accepted by this packet.

## Latest Void And Arrow Amendment

Current scope: source/reader hardening only, no new engineering defaults or
rendered linework. The first15 negative controls failed because existing
validators incorrectly accepted all three malformed source voids and twelve
bad delivered paths/heads/void edges across four cardinal rotations.
Retained red JUnit: `scratch/stair-void-path-red-20261008.xml`,
SHA256 `c114953fb78e2fe8c7345a1afd581cca6daa9c1036a16c8ebd41c2a76e230d5f`.

- `stair_presentation.py` validates ordered upper void vertices against the
  actual last return-flight riser/access corner, allowing equivalent cyclic
  order/winding but rejecting duplicate, displaced or reordered boundaries.
- `stair_plan_proof.py` independently checks every delivered travel vertex,
  open straight polyline, upper reservation edge coverage, and two attached,
  readable backward arrowhead strokes straddling the final direction.
- Existing DrawingSet tests reuse the production ZIP for three additional
  rehashed A-ARCH member mutations; the shared live CAD Quality entry point
  rejects the actual A-202 defect with its component diagnostic.

Final three-file command:
`SCAFFOLD_SKIP_DB_SEED=1 scratch/tooling/phase28i-checks/Scripts/python.exe -m pytest src/backend/tests/services/test_phase28_drawing_set_model.py src/backend/tests/services/test_phase28i_cad_truth_contracts.py src/backend/tests/golden/test_live_acceptance_test_contracts.py -q --junitxml=scratch/stair-void-path-final-20261008.xml`.
Terminal result430 PASS in53.98s, zero failures/errors/skips. No real-DB cases
are in this suite. Earlier829-case regression below predates this amendment;
the suites overlap and must not be added together.
Ruff and py_compile pass for modified source/readers/helper.

Current receipt: `scratch/stair-void-path-final-checkpoint-20261008.json`,
SHA256 `45486733807b9b649a41bb06feab18a4d228f748eab096cf534dbb3cee046d31`.
It binds18 current source/test/live/helper hashes, final JUnit,33 scoped AST
calls and the same native bytes. Current readers still pass final local
drafting/scale, reject retained broken output and preserve the overall
CAD Quality FAIL for source-incomplete facades. No new AutoCAD/export/DB/cloud
run or upload; native glyph, void/arrow ink metrology, actual slab cuts,
sections/Canvas/access/headroom and full same-run live/human acceptance remain
OPEN. This amendment does not certify installed stair safety or Ref80.

## Authority And Acceptance Contract

Read with `AGENTS.md`, governance constitution/skill/REVIEW_PACKET_CONTRACT,
active 28-SPEC/28-CONTEXT, ROADMAP/STATE, Agent OS, GPT reviewer contract,
LIVE_ACCEPTANCE_TEST_PROTOCOL, SCAFFOLD_CAD_QUALITY_GATE section12,
SCAFFOLD_BIM_NATIVE_SOURCE_OF_TRUTH and DXF_COMPOSITION_SPEC_v2.
Canonical plan: `PHASE28I_DETAIL_ACCURACY_CLOSURE_PLAN_20261001.md` and the
approved attachment `2d65a855-ac95-499a-bdf4-d13b45746d01/pasted-text-1.txt`.
Previous source checkpoint: `PHASE28I_STAIR_SURFACE_SOURCE_REVIEW_PACKET_20261008.md`.

1. Render actual frozen riser/tread/landing coordinates without solving stair
   engineering in the renderer, stretching geometry, or inventing quantities.
2. Validate provided surfaces, IDs, adjacency, levels and source hash before
   rendering. Legacy shaft-only inputs remain explicitly incomplete.
3. Preserve editable native entities, source IDs, layer isolation and WCS
   orientation. Distinguish lower cut/overhead representation and upper plan.
4. Independently read delivered DXF coordinates and numeric ink. Missing,
   wrong, hidden, duplicate or unreadably small output is a hard failure.
5. Reuse actual native DXF -> AUDIT -> DWG -> reopen -> AUDIT -> PDF evidence
   with exact byte/hash bindings. Native PDF is not the product floor-plan PDF.
6. Do not promote local fixture/native checks to Chat/Brief/DB/live/isolation,
   full reference80, paired PDF/XLSX/BOQ, or human editing approval.

## Implementation Ownership

| File | Scoped change |
|---|---|
| `generators/stair_presentation.py` | Pure frozen-source surface validation and actual plan linework; no DB/Brief access |
| `generators/stair_plan_proof.py` | Independent measured surface coverage, riser endpoints, direction labels and travel endpoints; no renderer/solver calls |
| `generators/drawing_conventions.py` | A-STAIR continuous18 / A-STAIR-OVERHEAD HIDDEN13 |
| `generators/drawing_set_model.py` | Validate supplied surfaces; distinguish missing geometry from unresolved coordination |
| `generators/cad_package_contract.py` | Retain explicit stair access/void/section/headroom/guard/finish gaps |
| `generators/dxf_generator.py` | Draw sourced stairs before equipment; resolve DIMSTYLE numerical text style; separate overall dimension band and title status |
| `generators/discipline_dxf_package.py` | Preserve stair floor context; rebuild imported dimension graphics, discard stale virtual copy bounds, measure wall conflicts, gap grid lines around numerical text, fit DIMSTYLE to final viewport scale |
| `generators/cad_quality.py` | Existing live-reader path now checks actual stair geometry and cached dimension values, size, visibility, source inventory and viewport/style parity |
| `generators/cad_native_scale_proof.py` | Measure actual solid stair PDF vectors independently of wall and paper bar checks |
| `generators/cad_rendered_drafting_gate.py` | Count DIMENSION numerical text and title attributes; hard-fail dimension/grid/wall collisions with explicit errors |
| Existing DrawingSet/truth test files | Source corruption, ink mutations, rehashed ZIP controls, dimension/font-style/size controls and fitted scale checks |
| `scratch/build_stair_plan_probe.py` | Small production-generator local before/after fixture, explicitly not real Chat output |
| `scratch/review_stair_plan_checkpoint.py` | Immutable native/source/JUnit/current-code bindings, scoped AST references and measured local evidence cost |

No source room dimensions, calculator formulas, BOQ quantities, auth routing,
download endpoints, customer documents, or cloud storage policy were changed
by these renderer/oracle hunks. Existing live file-open consumer dynamically
loads `verify_dxf_zip_quality`; native evidence producer calls the same scale
reader as local inspection. This is code wiring, not proof of deployment.

## Failures Found And Retained

| Observation | Root cause / correction | Evidence interpretation |
|---|---|---|
| Export crashed on arrow tip | Consecutive identical source landing/path endpoint produced zero-length arrow vector; remove duplicate projected points | Initial red JUnit retained; source path unchanged |
| Stair boundaries double ink | Shared adjacent surface/void edges emitted twice, including solid/dashed overlap | Interval dedup retains all contributing source surface IDs |
| Project title/status collide | Status occupied project-name row; old gate ignored title ATTRIBs | Move status to free scale row; gate now sees attributes with 3mm separation |
| Dimension lines but no numbers | Importer dropped anonymous dimension blocks; text style handle unresolved | Re-render transformed DIMENSION into editable cached geometry with resolved Standard style |
| Restored 9500 overlaps grid B | Overall dimension band intersected grid bubble/text | Move overall width band beyond grid labels; include numerical ink in text collision checks |
| Restored 5000 touches wall | Placement only considered other rooms; imported virtual dimension content still returned stale bounds after re-render | Score actual numeric bounds against walls and clear copied virtual content before authoritative rendering |
| Large fitted plan risks tiny numbers | Normalization handled TEXT/MTEXT only, not DIMENSION style | Select matching SCAFFOLD DIMSTYLE at final fitted denominator; independently check cached text height and effective DIMSCALE |

Old diagnostic packages and native directories are immutable and retained.
Current oracle rejects old missing-number, grid-overlap and wall-overlap bytes.
No old PASS report was overwritten to manufacture current proof.

## Actual Native Evidence

Final local packages: `scratch/stair-plan-probe-clear-final-20261008/`.
Before is a legacy shaft-only source; after adds real preliminary surfaces to
that shaft. Nonstair source composition is compared field by field, not assumed
equal from similar screenshots. Neither package came from a deployed Brief.

| Case | ZIP SHA-256 | Bytes |
|---|---|---|
| Before | `69ff516061403fafdbe63df741e25c65a41a355d79a0c775ae981233f203bbf3` | 101154 |
| After | `f30cef8ffba1c394cc22f52f337ea4599643b35a0cf4342e46879969772cd029` | 114168 |

Native roots:
`scratch/acceptance-runs/stair-plan-native-clear-before-20261008` and
`scratch/acceptance-runs/stair-plan-native-clear-after-20261008`.
Actual AutoCAD2026 Core Console opens/AUDITs, saves DWG, reopens/AUDITs and plots
four A sheets per package: A-000/A-201/A-202/A-401. Both AUDIT passes found/fixed
zero errors. The inspector rechecks every source/DWG/log/PDF/image hash.

After: local native scale and drafting diagnostics PASS on these four TEST
sheets. Overall CAD Quality remains FAIL for four source-incomplete facades.
This is neither whole-house/reference acceptance nor approval of missing data.

- 5m paper bar at1:50 measures 99.991334mm, tolerance0.05mm.
- 16 actual wall-vector projections: maximum endpoint error0.030536 paper mm.
- 84 actual solid stair-vector projections (28 lower,56 upper): maximum
  endpoint error0.028994 paper mm, tolerance0.05mm.
- Lower stair uses presentation cut1500mm, not a headroom calculation. Upper
  void outline is a reservation, not a persisted slab cut.
- Actual rendered A-201/A-202 images inspected by Artesia: visible UP/DN,
  sourced treads/landings, 4000/5000/9500/6500 labels; numeric/grid/wall collisions
  from diagnostics removed. Not a human engineer editing/sign-off gate.
- SHX comments contain matching numbers but are metadata only. Native outlined
  glyph-value automation remains NEEDS_EVIDENCE; parser/drafting PASS does not
  prove arbitrary missing/wrong native glyph shapes or font substitution.

Before/after whole sheets use the same1:50 plot scale. Native outputs:
`a-arch-rendered-layouts/layout-2.png` (A-201) and `layout-3.png` (A-202), under
each bound native root. No bitmap image was substituted into the editable DXF.

## Verification And Shared Live Path

Use `scratch/tooling/phase28i-checks/Scripts/python.exe`,
`SCAFFOLD_SKIP_DB_SEED=1`; no production database connection.
Final regression/JUnit and exact current file hashes are bound by
`scratch/stair-plan-dimension-final-checkpoint-20261008.json`.
Final raw JUnit: `scratch/stair-plan-dimension-final-all-20261008.xml`.
Terminal command result: 829 passed, 15 deselected, 17 warnings in295.10s;
JUnit confirms829 cases, zero failures/errors/skips. Checkpoint SHA-256:
`ed59c137df6c3393d0ba8c3341ef36f15134295745bc0e5a05dcb588d93d04bf`.
The checkpoint re-read five native packages with current readers, rejected
the three retained broken outputs, and verified unchanged nonstair source
fields. Its29 AST call references are scoped references, not a regenerated
full repository graph or dynamic runtime proof.
The 15 `TestBriefMaterialization` real-DB cases are deliberately deselected;
no claim that those tests ran or that local runtime equals cloud runtime.

Controls extend existing tests, reuse one generated ZIP and mutate actual
members with updated hashes: missing cached block, wrong numerical ink, small
text, missing DIMENSION, duplicate DIMENSION and viewport-frozen dimension
layer. Cheap isolated controls cover hidden/white text and unresolved styles.
Independent native stair controls remove/scale/white-out stair vectors while
correct wall vectors and scale bar remain intact. All must fail specifically.

Existing live consumer: `scratch/test_live_file_open_artifacts.py` dynamically
loads `cad_quality.py` and checks downloaded real ZIP bytes, including new
stair/dimension predicates. Existing native producer:
`scratch/build_cad_rendered_drafting_evidence.py` calls native scale metrology.
Cloud execution, current-SHA build, UI/Files/Download/isolation/cleanup and
native/human editing remain unexecuted for this working tree.

## CAD Quality Matrix

All25 original rows remain required. LOCAL_ONLY never means live acceptance.

| Requirement | Doc row | Code exists | Parser/current evidence | Live/post-deploy | Status | Owner |
|---|---|---|---|---|---|---|
| AC1024/mm | 1 | Existing + source stairs | Actual ZIP parse/native AUDIT | None current | LOCAL_ONLY | Artesia |
| Canonical layers | 2 | Stair registry/context | Actual layer/visibility and ink checks | None current | LOCAL_ONLY | Artesia |
| Audit XDATA per floor | 3 | Surface IDs/hash/floor | Actual editable entity bindings | None current | LOCAL_ONLY | Artesia |
| Manifest lineage | 4 | Existing proof transport | Exact ZIP/member/source hashes | Not real run | LOCAL_ONLY | Artesia |
| Building != run | 5 | Existing identity contract | Existing scoped sentinels | None current | LOCAL_ONLY | Artesia |
| Contiguous floors | 6 | Actual source FFLs | Surface source and upper/lower projection | No DB run | LOCAL_ONLY | Artesia |
| Viewport == scale label | 7 | Fitted viewport policy | Native1:50/source projections | None current | LOCAL_ONLY | Artesia |
| Scale bar | 8 | Existing physical bar | Actual native99.991334mm/5m | None current | LOCAL_ONLY | Artesia |
| Dimension count >=4 | 9 | Editable floor dimensions | Source inventory rejects omission/duplication | None current | LOCAL_ONLY | Artesia |
| Dimension tolerance | 10 | Existing source map + cached ink reader | Numerical graphics vs measured defpoints | No paired live | LOCAL_ONLY | Artesia |
| DIMSTYLE locked | 11 | Resolved style + final fit | Effective denominator/cached height | None current | LOCAL_ONLY | Artesia |
| Arrowheads | 12 | DIMSTYLE + stair paths | Stair travel endpoints; native visual inspection | No human edit | PARTIAL_SHALLOW | Artesia |
| Lineweights | 13 | Registry + stair recipes | Layer/source/native strokes | None current | LOCAL_ONLY | Artesia |
| Title block fields | 14 | Status/name separation | Actual ATTRIB collision gate/native image | No long-title full matrix | PARTIAL_SHALLOW | Artesia |
| Source status | 15 | Gaps retained visibly | No inferred headroom/guard/slab approval | None current | LOCAL_ONLY | Artesia |
| PDF/DXF scale | 16 | Existing paired generators | Native plot only, not product PDF pair | Missing | NEEDS_TEST_PROMOTION | Artesia |
| PDF/DXF dimensions | 17 | Existing proof/map + numeric reader | No new product PDF/XLSX pair | Missing | NEEDS_TEST_PROMOTION | Artesia |
| PDF mojibake | 18 | Existing fonts | SHX comments not glyph-value proof | Missing | NEEDS_TEST_PROMOTION | Artesia |
| Combined no stacking | 19 | Floor layers/presentation bays | Two-floor source/ink/native checks | None current | LOCAL_ONLY | Artesia |
| Fail-closed verdict | 20 | Source/ink/native readers | Rehashed controls; facades remain FAIL | None current | LOCAL_ONLY | Artesia |
| A6 sections | 21 | Actual source surfaces available | Cut/void/slab integration not implemented | Missing | NEEDS_IMPLEMENTATION | Artesia |
| A7 roof | 22 | Existing source renderer | Actual overhead/headroom source unresolved | Missing | NEEDS_DATA | Artesia |
| X3 setbacks | 23 | Existing site logic | Source reservation not site/common-envelope fit | Missing | NEEDS_IMPLEMENTATION | Artesia |
| DIMSCALE per layout | 24 | Final-style fitting | Actual cached text + fitted-scale control | None current | LOCAL_ONLY | Artesia |
| Visual live gate | 25 | Shared live file reader | Static wiring only, no browser acceptance | Missing | SEPARATE_GATE_NOT_CAD_QUALITY | Artesia |

## Risks, Cost And Next Work

Native metrology checks solid stair edges longer than5 paper mm. Dashed
overhead paths, every arrow vertex/head and arbitrary extra ink are not fully
native-metrologized. The independent DXF reader checks actual risers and
tread/landing/upper reservation coverage and complete travel path; native
void/dashed/arrow coverage and rail assembly details remain unproven.
Source validator is not a construction compliance/permit approval.

Access connectivity, shared floor/site envelope, actual slab void/cuts,
headroom/overhead sources, stair sections, guard/finish source and Canvas
stair presentation remain OPEN. Do not draw timber grain or guard thickness
without declared source/profile; do not infer staircase BOQ from these lines.
Very long project titles and dense/rotated dimension arrangements still need
full variation/human review. Fail the actual sheet rather than hide evidence.

Cost: zero Actions dispatches/uploads and zero GCS uploaded bytes in this
checkpoint. Five bound native roots contain7,401,716 measured bytes, including
retained-red evidence; this is not an estimate of4GB/CD or account-wide usage.
No account-wide quota/billing claim. Retained
local diagnostics are not production storage, and no required proof is removed
to fit a budget. Cloud cost preflight remains mandatory before dispatch.

Next: finish source envelope/access/void and actual stair section/Canvas;
isolated real DB/API rollback tests; native glyph-value checks; paired same-run
product PDF/XLSX/DXF/BOQ and exact-SHA live UI/Files/isolation/native/human
gates. Close original28I before LOD350 implementation; plan later gaps separately.

GLM primary: NOT_RUN, user-directed self-review.
GPT secondary: Artesia self-review, not an external reviewer PASS.
Opus UX: NOT_RUN; no frontend implementation in this checkpoint.
Delivery: LOCAL_PARTIAL / NEEDS_EVIDENCE. Full goal remains ACTIVE.
