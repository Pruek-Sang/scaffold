# Phase28I D9 Facade Visible Source Selection RCA

## Context And Actual Visual Review

2026-11-05 read actual A-401 review comment and both embedded references in
the canonical vault. First reference shows complete four facade silhouettes,
roof covering/eaves,openings and external grid/dimension/level bands. Second
reference is blurred;use composition only,not fine numeric geometry.
Reference geometry/material/product dimensions are not SCAFFOLD model truth.

Actual a073948d...AutoCAD44source cohort,A-401 native layout-6.png visually
still has detached wall rectangles and incomplete front/rear silhouettes.
Roof seams now appear on side faces,but this is NOT Ref80. Scoped native
drafting/physical-scale/table PASS must not conceal this mandatory gap.

Bindings:
- Source ZIPa073948d54147bca351994786ff71a3d756701d257e9ec5da0dbbbe39010090b.
- Native PNG SHA6f254db1d1864478fed133601088f9e3dd5192ba04c57eb398a59b2f734c5eb3.
- Vault Pasted image20260930225939.png SHA
  f7f477fe117de909ec966eb65d517b0f420135cbb527f521de986f9d47b0b1a2.
- Vault Pasted image20260930225858.png SHA
  3bb1bfbeb3ae07df8cc9b32cff906c566df317067230bb27646ff6e1d1fc1035.

## Source And Root Mapping

architectural_plan_geometry.py::elevation_facades selects exterior walls only
when both endpoints lie within250mm of that floor's extremal envelope plane.
This is not depth-aware visibility. Recessed walls are excluded even when the
nearest extremal wall does not cover their projected horizontal/vertical span.
draw_elevation_views renders rectangles/openings only from facade.walls.
Thus valid source geometry can disappear before the renderer draws it.
Complete-source and independent reader applicability must not be defined by
this same already-filtered list. Do not automatically waive missing openings
just because the current selector finds none on NORTH/SOUTH.

Reader root is also confirmed:cad_truth_gate.py::
_verify_elevation_opening_projection independently reimplements the SAME250mm
extremal-envelope test when building hosts/expected_walls. It does not call the
producer helper,but repeats its geometric assumption,so both can omit the same
real wall and report matching inventories. elevation_generator.py uses
elevation_facades/facade.walls too. Three paths must be repaired to a source-
defined visibility contract;do not merely add renderer-only extra rectangles
or change expected output to follow the new renderer without independent proof.

D2floor plate source is a separate real gap:actual150mm thickness exists but
no complete rings. Repairing that source alone does not justify keeping the
extremal-only wall selector or copying reference boxes/windows into the model.

## Read-Only Independent Diagnostic

scratch/inspect_phase28i_facade_visibility.py reads exact source and validates
model byte/lineage binding. Independent Shapely projected opaque centreline
wall rectangles are sorted by source depth;nearer projected rectangles occlude
farther spans. Current source has omitted positive-area candidates:
SOUTH5/NORTH3/WEST2/EAST6face-instances,not sixteen unique physical walls.
Receipt scratch/phase28i-facade-visible-source-diagnostic-20261105.json.
Source bytes unchanged. This diagnostic is NOT general solid HLR,roof/normal/
wall-thickness/aperture proof or an automated Ref80 score.

Concrete source-owned EAST candidate07007164-3370-4680-afaa-ace28506885b,
floor1,x9675.1,y13485..15685,z0..2800mm has6160000mm2unoccluded centreline
projection in the bounded diagnostic,despite exclusion by the current selector.
Other actual IDs/spans are preserved in the receipt,not inferred from Ref.

## Required Red-First Sub-Tasks / Acceptance

1. Bind actual saved model/source/PNG and independent expected visible spans;
   prove RED on existing generator AND independently implemented truth reader
   before source edits. Keep current full regression results immutable.
2. Specify supported wall solid normals/thickness/opening and depth policy.
   Use actual source opaque regions and supported projected depth,not a new
   global bbox/250mm visibility threshold or renderer-derived expectation.
   Non-axis-aligned/unsupported visibility remains explicit unassessed,not PASS.
3. Preserve all visible wall/hosted-opening fragments,clip truly hidden parts,
   retain common origin/levels/source widths and front/side consistency. A
   visible jamb/pane cannot vanish because another unrelated wall is nearer.
4. Actual-source mutations:delete an exposed recessed wall/opening,keep a
   hidden line,swap depth,change only one view width/level or hide plotted parts;
   report exact view/wall/opening/source span. Test coplanar joins,setbacks,
   partial occlusion and upper/lower floor differences. No invented slabs.
5. Use existing shared CAD/PDF source projection owners without making the
   independent expected visibility reader reuse producer selection logic.
6. Native monochrome output/four Ref comparisons and own dimension/level/grid
   bands,then current API/CI/Cloud parity. Correct pixel score alone is not80%.

The initial pre-test checkpoint below was historical: no D9production or RED.
It was inspected source/visual RCA and
bounded diagnostic,not repaired/closed. D2floor design authorization remains
pending;D5per-feature reference evidence and11source gaps stay OPEN. Goal ACTIVE.

## Executed Actual Source RED / Projection Contract

New actual-source module independently casts a physical wall-thickness sight
ray at y14500,z1000mm through ALL source walls. Nearest hit is the omitted
EASTwall07007164...;its window600x600at sill1500is source-bound,not copied Ref.
First baseline contains one test-member authoring error (legacy floor DXF has
no A401);retain that log separately. Corrected baseline uses exact hash-bound
A-ARCH.dxf. Actual selection,CAD including rigid translation,independent saved
reader and vector PDF all require source visibility before repair.

Keep the existing elevation wall-centre-plane source convention and exact
projected dimensions;this change does not invent exterior surface offsets,
reveal depth,slab extents or new physical assemblies. The source-depth wall
visibility repair is not general solid-aware HLR/LOD350. Wall thickness remains
unchanged/traceable in model/plan/sections;the sight-ray counterexample uses it
only as independent proof that the actual omitted source is exposed.
Define opaque wall-centre-plane rectangles at exact source endpoints/levels,
with affine source depth for oblique walls. Intersect projected source domains
against genuinely nearer faces (including partial spans and per-floor z).
Never substitute an extremal bbox or250mm proximity for visibility. CAD/PDF
must clip wall/opening/assembly contours,glazing and recess notation to visible
regions;do not merely include every wall and show hidden lines. Coplanar source
boundaries retain their legitimate owners;ordering cannot change visibility.
Independent reader must use its own source arrangement/sight-ray algorithm,
not import renderer masks or repeat producer pairwise clipping implementation.
Existing rectangle/view/source/roof/storey assertions remain mandatory.

## Current Implementation And Executed Evidence

Corrected actual source baseline5FAIL7.36s,exit1,no error/skip;expanded partial
occlusion baseline9FAIL4PASS7.87s. First producer repair12PASS1FAIL12.71s keeps
the independent saved-reader negative RED. After independent arrangement reader
13PASS26.14s. These are overlapping cohorts,not summed.

Producer architectural_plan_geometry::_visible_elevation_walls performs source
pairwise projected-domain subtraction with affine depth. ElevationFacade holds
ephemeral visible regions;no persisted model/calculation data changes. Shared
CAD/PDF contributors clip actual wall/aperture/frame polygons,glazing lines and
tone boundaries,including disconnected regions/holes. No bbox replacement,
white masks,hidden parser bait,new surface offsets or source width changes.
The pre-existing centre-plane elevation convention remains explicit,not a claim
of general solid HLR. Closed contours preserve winding and source ownership.

Independent cad_truth_gate::_reader_elevation_regions partitions source u/z
domains and depth-order crossings into cells,then casts a source-depth ray per
cell. It does NOT import producer selection/masks or its pairwise subtraction.
Delivered visible rings are consumed once against independently expected
boundaries,with source IDs/levels/plane/geometry diagnostics. Joinery is clipped
against reader-owned visibility while all profile/checksum/type/gray/primitive
checks remain. Duplicate/displaced/missing contours cannot hide in union counts.

Additional controls initially had6fixture authoring errors:raw replay lacked
the A401 layout required by roof checking. Preserve that log;do not count as
product RED. Corrected fixture uses real roof source/actual geometry bounds and
a real viewport. Its projection/joinery assertions are scoped;separate roof
paper-pattern errors from the unnormalized direct view are NOT claimed PASS.
Corrected controls1FAIL18PASS7.00s expose hidden-entity blind spot. Extended
plot-state baseline5FAIL18PASS7.86s independently catches hidden,white,nonplot,
transparent and viewport-frozen wall admission before the visibility guard.

Final new module plus whole CI ownership guards102PASS31.45s,no errors/skips.
Actual geometry/control module23cases plus79CI protocol cases,not102houses.
Full backend mypy245files/Ruff PASS after6new annotation/local-name type errors
were repaired;earlier type failure log retained. Complete new module admitted
to existing CAD lane. No product-specific exceptions or reduced tolerances.

Frozen current source is now running two separate checks:existing architecture
tests selected for elevation/storey/joinery/projection (exec9127) and whole
actual full generator test module (exec91883). No terminal result yet. Logs:
phase28i-facade-existing-regression-20261105 and
phase28i-facade-source-producer-20261105. Poll same handles;observation timeout
is not termination. Do not edit included source/AGENTS/CI while they run.

Native four-face plots/per-Ref dimensions/grid/material detail,full current
CAD/API/exact-SHA CI/Cloud/live/parity remain OPEN. D2plate/source authorization
and11auxiliary source gaps remain independent;no Ref80/Goal closure or deploy.

## Local Native / Actual Source Terminal Checkpoint

Existing architecture elevation/storey/joinery/projection selection73PASS,
101deselected,373.01s,exit0. This is explicit scoped execution,not the whole
174case architecture module or full current lane. Actual full generator module
1PASS175.70s,no error/skip:original API source unchanged,four calculation/model/
standard/source proof files byte-identical;truth PASS and power numerical/
inventory/scale assertions retained. New ZIP
e47f957255b588acd43544224dfc07a862fc975c803dfee2b3ec9af478d6b115.
This is frozen-source replay,not new API/Cloud generation.

AutoCAD2026actual new ZIP44pages A9/E18/P15/S2opened/AUDITed/saved/reopened/
plotted,terminal0. Independent cold inspector/observer terminal0/PASS44,
no drafting/scale/panel/sanitary errors or font fallback. Actual A401PNG viewed:
recessed walls and the source600mm window reappear. New source still has floor/
storey gaps;do not call the image Ref80 or complete construction geometry.
Root scratch/acceptance-runs/phase28i-facade-visible-native-20261105;
log phase28i-facade-visible-native-20261105 and native-inspection counterpart.

Full quality reread remains exit1/FAIL11auxiliary sheets;raw JSON
phase28i-facade-source-quality-20261105.json. No missing-source waiver.
Actual same-source A2PDF generated and independently paired with this CAD:
four facade geometry checks PASS,overall FAIL for storey_source_readiness and
four storey_geometry checks. Preserve phase28i-facade-actual-pdf-parity-20261105
JSON/log and PDF;geometry-only diagnostic exit0 is not whole-document PASS.
Promote these exact same-source assertions into the existing actual full
producer module without dropping prior checks. New exec28125is running that
strengthened complete module against fresh owned output;poll same handle.

Terminal follow-up:exec28125completed exit0,1PASS171.79s,no error/skip.
Actual PDF four facade geometry checks pass while the exact five existing
source/storey readiness failures remain asserted. No complete-source waiver.
Current full eight-partition execution is48959,see
PHASE28I_FULL_CAD_FACADE_CHECKPOINT_20261105.md;do not alter frozen inputs.

New SOUTH assembly note has a separate eligibility question,not a missing
window source:actual only2openings without assembly_profile both have
opening_type=opening/opening_subtype=stair_passage,1000x2800mm. Source unframed
passage intent may be conflated with a missing manufactured frame. Do not
invent frames,automatically exempt unknown opening types or hide the note.
Require source-semantic RCA/RED before changing applicability. Still OPEN.
Inspected source chain/acceptance tasks are recorded in
PHASE28I_UNFRAMED_PASSAGE_APPLICABILITY_RCA_20261105.md;not implemented or RED yet.

Actual A401and both embedded Ref images re-opened in current audit. See
PHASE28I_A401_REFERENCE_FEATURE_AUDIT_20261105.md for hash-bound reference
regions,per-face feature statuses and independent negative-control recipes.
External dimension/grid/material/detail-reference bands are not proven by
D9visibility/native drafting PASS. No numerical Ref80score was manufactured.
