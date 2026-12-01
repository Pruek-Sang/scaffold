# Actual P701 Dimension Crop RCA

Status:LOCAL_FRAMING_AND_METADATA_PROVEN;API/runtime/Cloud OPEN;Goal ACTIVE.
This is NOT the previous E201/Generate rail failure.

## Reproduction And Evidence

Current real local Brief/DB/calculation/Generate/download matrix:
3PASS1FAIL610.84s,exit1,0errors/skips. Canonical-basic-1-2-1 fails at
tests/helpers/report_wet_room_export.verify_downloaded_wet_room_dimensions,
WET_EXPORT_ACTUAL_INK P701 viewport_clipped_entity_count=1. Its downstream
circulation/power/RCP checks are NOT EXECUTED. Other3cases pass all assertions.
Full traceback/XML: scratch/annotation-site-api-matrix-20261026.log/xml.
Actual failed package:
scratch/annotation-site-api-matrix-20261026/test_phase28i_report_actual_co2/package.zip.
SHA2560f2a8d78363953655f5ad14a61d7fd701f34cb06e6b2c37958d9038bd8c59151.
1171source/dependency freeze unchanged after terminal,manifest
annotation-site-broad-regression-freeze-20261026.json.

Read-only reinspection of exact saved bytes reproduces:
DIMENSION A-DIMS-F1-DTL01 source_layer=A-DIMS
bounds=4087.5,6543.8,5075.1,9606.2 modelmm. No paper-page clipping.
P701 is LEVEL1 Kitchen wet_room_detail,1:25,twist90,full crop mode
source_wet_room;crop4475.1,5975.0,8375.1,10175.0modelmm.
The dimension entity extends outside its delivered viewport;do not authorize
A-DIMS as croppable context to hide the failure. Room/scale/value source must
remain unchanged. A kitchen wet-room detail is not mislabeled as a bathroom.

## Source Owners / Hypothesis To Prove

discipline_dxf_package._wet_room_detail_source selects owned source room and
original dimensions. _reflow_sheet_annotations calls
_move_room_dimensions_outside_adjacent_rooms for wet_room_detail. That helper
selects outboard dimension lanes using glyph/context collisions but has no
viewport-bounds argument. The composition calls this reflow around
_normalize_text_for_scale,passing viewport_bounds into the normalization,
then draw_paper_space uses both model_bounds and viewport_crop.
cad_rendered_drafting_gate._model_metrics independently rejects clipped
dimension entities;the integration reader exposes this correctly.

Hypothesis:outboard dimension selection and fixed wet-room framing are not
jointly constrained. Need exact failing dimension ID,viewport transform and
candidate/normalization trace before declaring the final root cause. Do not
assume the90degree twist is the sole cause from one case.

Code inspection confirms both normalization calls repeatedly set bounds to
viewport_bounds OR entity bounds,so nonempty source crop completely excludes
final dimension extents from framing. This is independent of dimension lane
selection. _render_discipline passes these returned bounds to paper drawing;
dxf_generator._draw_paper_space centers the physical-scale viewport on them.
Root owners:_normalize_text_for_scale fixed-crop bounds refresh and its
_render_discipline callers,not clipping classification or engineering values.
Keep source context crop metadata unchanged;fit protected owned DIMENSION ink
after final text/style normalization. Do not include arbitrary neighboring
context geometry or extend this behavior silently to other model kinds.
Prove returned framing and actual exported viewport separately,including
negative original cropped bytes and0/90physical orientations.

Exact protected source bounds:room5075.1/6575..7775.1/9575;door within
5075.1/8675..5875.1/9475;window7725.1/7175..7825.1/8975;fixture
5423.1/8090..6023.1/8540. Both dimension bounds union:
4087.4895/6543.75..7806.35/9962.6105. Protected ink fits the existing physical
1:25 viewport when recentered;the entire blank600mm context margin need not
be preserved at the same center. A blind union with all original context
margins would unnecessarily overflow A3. Recenter the frame on feasible owned
room/opening/fixture/dimension ink,retaining context size where it fits and
original crop provenance. No wall/door/fixture coordinates or dimensions move.
Keep full owned geometry as hard checks;continuous neighboring walls remain
intentionally cropped context. Fail actual capacity overflow,never shrink scale.
The first test's full blank-crop containment assertion was stronger than this
actual ownership requirement;replace it by complete owned physical geometry
containment. The dimensional RED assertion remains unchanged and must rerun
before production repair. This is not permission to clip owned geometry.

## 2026-10-27 Pre-Fit Boundary RED

Initial repair15unit controlsPASS14.16s and related1077PASS168.84s. Actual
API repeated3PASS1FAIL560.72s:canonical-basic now correctly rejects capacity
instead of emitting clipped ink. It is NOT fixed. P7014639x4200mm cannot fit
the declared A3/1:25 viewport.1173runtime inputs verified unchanged after API.
Freeze4cdf62f0945107d784eec76134fb6c349d2fa3e1ae8d7342fbeae83061c5f47d.

Full-generator tracing hit E201's unchanged64s wall-time cap before reaching
P701;this instrumented diagnostic is NOT evidence of a new electrical root
cause. An initial diagnostic also omitted required export_id and failed input
validation;neither is the target RED. Logs retained. Do not increase budgets.

Isolate only the actual P701 contract after observing public-generator source
construction,before other discipline routing;no mocked source/geometry/core
functions. This reproduces the same4639x4200 ValueError at the FIRST
normalization call. Actual pre-fit DXF SHA256
e3b1bfa9ee814664127cd5be3b4cdd9669d9a09f44666ab8f14848a21b221009.
Framing3210.7216644429595,5975..7850.1,10175. New source-stage fixture is
component diagnostic evidence,NOT an API export/native/Cloud artifact.

Second root dependency:_reflow_sheet_annotations first uses provisional200mm
clearance;normalization changes DIMSTYLE/glyph size before final reflow at25mm.
Framing those provisional lanes rejects capacity before final reflow can run.
Final owned dimension lane placement must consume final paper scale/style
BEFORE its protected frame is validated. Capture this exact stage as another
RED unit control before editing;preserve endpoint/value/source and actual ink
clearance. A delivered-file-only fixture cannot prove this earlier boundary.

## Required Acceptance Before Closure

R1 MUST capture exact owned dimensions/viewport/source mapping and reproduce
RED from saved actual source;not a hand-built lookalike or metadata-only check.
R2 MUST fix general placement/framing ownership,not project/sheet-ID special
casing. Keep original measurement endpoints/values/IDs,physical1:25 and text
minimums;do not hide/clip dimensions or increase routing budgets.
R3 MUST test0/90twists and boundary/adjacent-context cases plus actual negative
clipped-ink mutation. Preserve noncollision and source locks. If paper capacity
requires larger approved media,declare/measure it;no fake scale caption.
R4 MUST repeat failed actual API and full4case matrix,related broad regressions,
native print and eventual current-source CI/Cloud/live. Original failed bytes
and log remain immutable. No current deployment or full-Goal PASS.

## Final-Scale Repair / Current Terminal Evidence - 2026-10-27

_normalize_text_for_scale now resolves wet-room dimension lanes after final
glyph sizing,then fits protected room/opening/furniture/fixture/dimension ink.
_wet_room_dimension_frame_bounds recenters the viewport rather than moving
source geometry or blindly growing blank context margins. Original source crop
provenance remains intact. One-paper-mm margin and outward one-ULP frame edges
protect actual ink;no relaxed assertion epsilon,smaller text or false scale.
Other plan kinds retain their original crop behavior. Actual capacity overflow
still raises;no paper-policy/routing-budget/engineering-formula change.

Actual pre-fit boundary1RED8.62s -> final targeted16PASS21.14s;related
9files1078PASS347.85s,exit0,0error/skip. Do not add overlapping counts.
Original delivered crop still fails its negative readback. Oversize mutation
changes a measured endpoint to true100000mm additional span,not merely a
movable dimension-line position;source mutation stays unchanged through readback
and capacity fails. A movable presentation line is not genuine source overflow.
Scoped Ruff and diff --checkPASS. Raw log/XML:wet-dimension-pre-fit-*20261027.
1174runtime inputs verified unchanged;freeze
a2a1a63191dcf6d3b9bb0ce19cc8c23d220f87d873704baabfdbcb075380e1eb.

Same actual source P701 component renderer now returns real DXF,all critical
clipping/collision/dimension/text/leader metrics0;SHA256
d353a0588e37f9ed5ddc7c3128c56d34374ebaabcec8fdcce5ec7756f758dc50.
Receipt:scratch/wet-dimension-fixed-component-20261027/readback.json.
Scope REAL_SOURCE_COMPONENT_RENDER_NOT_API_NATIVE_OR_CLOUD. This does not
substitute for full package/download/native evidence.

Fresh untraced actual Basic API failed169.54s before target completion:
CAD_TEXT_LAYOUT_OVERFLOW sourcebb5f6542-5a8d-49bf-be48-1a3da59b8c94,
phase horizontal_hint_generation,816593/3800000states,64.063/64.0seconds.
Source inspection identifies Dining Room,NOT a sanitary fixture. Exact sheet
is not yet proven by that bare shared-router error. Do not infer E201 from
the earlier instrumented diagnostic. CPU snapshot62percent overall with other
active workloads is contextual evidence,NOT a causal proof or waiver. No other
processes stopped and no cap increased. Full traceback and source retained at
scratch/wet-dimension-pre-fit-basic-api-20261027.log/xml and its basetemp.
Actual download/P701/native assertions NOT_EXECUTED. R4 remains OPEN.
One serial untraced replay of the SAME frozen failing source,without the
concurrent regression suite,is a controlled diagnostic,not a new API run or
permission to erase this failure. Record its terminal result separately.

### Serial Replay Terminal / Routing Dependency

The one serial untraced frozen-source replay also FAILED,exit1. Its final
exception explicitly names E201:sourcea0477bfa-5929-523f-85d5-734a40a3fbdc,
path_expansion,887125/3800000states,64.000/64.0seconds. Thus concurrent
regression alone is NOT an adequate explanation. Other workstation workloads
remain uncontrolled;no unsupported causal/performance certainty is claimed.
Raw full traceback:scratch/wet-dimension-serial-frozen-replay-20261027.log.
No ZIP/native was produced;no further retry in this checkpoint.

Observed dependency:_draw_rcp_room_paper_callout_attempt ->
route_orthogonal_annotations.plan_options/plan_fixed_landing ->
completed_fixed_path -> route_orthogonal_annotation -> shared budget check.
Need capture exact requests/obstacles/source identity AFTER the real exception,
without sys.settrace overhead,and write actual RED throughput/geometry tests
before any router optimization. Keep existing total states/time,readability,
inventory/scale/endpoint and protected-ink guards. No E201/pump/sheet-specific
production special case.8hosted shards improve isolation/turnaround but are
not proof this algorithm meets its existing runtime contract.

### 2026-10-27 Full Frozen Output / Crop Metadata Boundary RED

A later no-trace exception-capture run on the SAME source completed generation
instead of failing;no routing exception was captured and no router repair was
made. Do not erase earlier64s failures or call throughput stable. New actual
frozen-source ZIP31dcfe7d0524bcdd585a83a3468d87e2a855bc3d3f5dae4b193284734035663b.
Semantic truth is FAIL and wet readback fails P702:two A-WALL LINEs clipped.
P702 is this project's Kitchen;room/sheet order differs across project IDs.
Underlying dimension framing is repaired,but _render_discipline still forwards
ORIGINAL context crop bounds in viewport_crop while drawing at RECENTERED
model_bounds. Both existing truth/rendered gates require that declared crop
is actually visible;otherwise they correctly reject intentional wall-context
cropping. Gate semantics must not be weakened or A-DIMS added as croppable.

Third root owner:_render_discipline must emit actual final framing as plotted
bounds_mm and preserve original source context separately in source_bounds_mm.
These fields already exist;keep source room ID/mode/geometry/scale and original
contract immutable. Add a real component producer regression from this exact
source/legacy floor/model handoff BEFORE editing,plus original-file negative
and source-dimension/physical-frame checks. The prior bounds-only unit controls
did not test the producer-to-consumer metadata boundary.

Native diagnostic of this rejected ZIP completed A8/E21/P8/S2=39pages. This
is retained failure evidence,NOT accepted native/Ref80/Cloud proof or a new
gallery replacement. Raw root:wet-dimension-frozen-capture-native-20261027
under scratch/acceptance-runs. Do not publish it as a passing latest snapshot.

### Crop Metadata Repair / Native Terminal Evidence

Actual component producer regression1RED1PASS13.22s reproduces P702's two
wall-context false rejections. _render_discipline now emits actual final
model_bounds as plotted bounds_mm,preserving original context/source bounds
in existing source_bounds_mm. Contract/source room/geometry/values/scales
unchanged. No truth/rendered gate edit or new clipping exemption.
Targeted18PASS27.30s;related truth+wet729PASS57.47s,exit0,0error/skip. Counts
overlap. Original bad file remains rejected by the negative control. Scoped
Ruff and diff --checkPASS.

Full frozen regeneration on the SAME source/package identity now truthPASS,
source unchanged. ZIP SHA256
ab0aa9f35f164dc94f77e3e0a06c67d83fbbe9e177073bfaf394981895cc5aee.
Receipt:scratch/wet-crop-metadata-fixed-replay-20261027/replay.json.
Scope LOCAL_FROZEN_REAL_API_SOURCE_REGENERATION_NOT_NEW_API_OR_NATIVE;
binding actual_original_package_manifest,NOT a new persisted API export.
Independent wet readback:P701/P702,4source-owned dimension IDs,1:25,critical
ink0;separate serialized inventory/value/style readerPASS. Prior API FAIL is
not retroactively converted to PASS.

Fresh AutoCAD audit/save/reopen/plot39pages A8/E21/P8/S2 on that exact ZIP;
native generic39PASS physical scale/drafting/panel/sanitary;RCP26arc legsPASS.
P702 native image inspected:2700/3000 readable,context walls intentionally
cropped with valid provenance.12font sessions removed;file/registry unchanged.
Root:scratch/acceptance-runs/wet-crop-metadata-fixed-native-20261027.
Receipts:scratch/wet-crop-metadata-fixed-native-generic-20261027.json and
wet-crop-metadata-fixed-native-rcp-20261027.json. No latest gallery replacement:
keep explicit frozen diagnostic scope,not new API or deployed acceptance.
1176runtime inputs/dependencies unchanged through replay/tests/native/readers;
freeze SHA256dfd209e9185a6e7867e1d33d5b63eac936b35d4dd37f20a1c03806da4cac8242.

This closes the covered local metadata producer/consumer defect,NOT full R4,
Ref80/bathroom B1-B10/API matrix/Cloud/live or runtime stability. See separate
PHASE28I_E201_ROUTING_THROUGHPUT_RCA_20261027.md:no routing failure captured in
the later successful run,no router optimization claimed.8shards still require
implementation and exact-SHA hosted execution. Full Goal remains ACTIVE.

## Review Packet

### Task Identity
Phase28I,Artesia self-review,2026-10-26/27. Canonical dirty worktree
D:/Linux_Work/SCAFFOLD_canvas_detail,HEAD299a94b. Unrelated edits retained.

### Authority References
AGENTS;Goal attachment;STATE/ROADMAP;28-SPEC/CONTEXT/28I-PLAN;Agent OS;
CAD_DOCUMENT_SKILL_ROUTING;AGENT_GRAPH_TOOLING;CAD quality/Graphify skills;
LIVE_ACCEPTANCE_TEST_PROTOCOL;REVIEW_PACKET_CONTRACT;prior outboard/context
dimension RCA and current actual API/serialized source evidence.

### Acceptance Contract
R1-R4 above remain MUST. No Ref80,source,scale,readability or deployment waiver.
Do not label a component render or source replay a full API/native/live PASS.

### Changed Files
discipline_dxf_package.py:wet dimension frame bounds and final-scale lane
ordering only. test_phase28i_wet_dimension_crop.py and2byte-pinned fixtures:
exact downloaded/pre-fit source controls,source identity,physical geometry,
0/90views,idempotence,other-kind preservation and genuine source overflow.
Scratch diagnostics record actual stages/rethrow failures;RCA/authorities/vault
record receipts. No DB/schema/engineering-value/routing-cap change.

### Evidence Matrix
|Requirement|Level|Evidence|Verification|Status|Gap|
|---|---|---|---|---|---|
|R1|MUST|Exact failed API ZIP/DXF and pre-fit stage|2RED delivered controls;1RED pre-fit boundary;hashes above|PASS|none for captured samples|
|R2|MUST|Final-style lanes before capacity;protected framing|16targeted controls;actual component DXF|NEEDS_EVIDENCE|Full current API/native still unproven|
|R3|MUST|Actual0/90,source/geometry/idempotence/overflow/old clipped negative|16controls and1078related PASS|NEEDS_EVIDENCE|Full scenario/rotation/context/native coverage|
|R4|MUST|Untraced actual API retained FAIL|169.54s and bare router trace/source|FAIL|Full current matrix/native/CI/exact-SHA Cloud/live|

### Verification Log
All raw RED and attempted intermediate green logs retained,including first
one-ULP border failure and initial API4639mm rejection. Original7file+added
1352PASS predates this repair;do not report it as current full regression.
Commands:pytest actual fixtures/related suite;freeze --verify;scoped Ruff and
git diff --check;actual API;read-only source inspection;real source component
render. Exit codes/results above;no mocked core logic,skip/xfail or suppression.

### Visual And Runtime Evidence
No new native or Cloud/live proof yet. Prior native44images remain their old
source/ZIP. Do not relabel or replace gallery images using component evidence.

### Known Risks
Shared router wall-time sensitivity/source-order behavior still needs separate
RCA if the serial replay reproduces. The dimension frame repair cannot prove
router throughput,old-run sanitary hashes or all per-component Ref details.

### Unverified Items
Full current mapper/scenario regression and API matrix;native print/physical
scale;all protected-source rotations;old-run hash compatibility;Ref80/bathroom
B1-B10;8shard implementation;exact-SHA CI/Cloud/live/isolation/cleanup OPEN.
Human CAD editing/business engineering/market-price correctness DEFERRED.
