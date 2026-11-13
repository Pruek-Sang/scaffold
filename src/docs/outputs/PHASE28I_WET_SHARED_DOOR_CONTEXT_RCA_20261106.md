# Wet-Room Shared Door Context RCA

Status:LOCAL_SOURCE_CONTEXT_AND_ORACLE_REPAIRED;FULL_ACCEPTANCE_OPEN.
This is original BC10/per-instance Ref work,not a cosmetic spacing exception.
Do not confuse native scale/drafting PASS with complete architectural context.

## Actual Evidence

New disclosure replay ZIP455df66b808aa84db67dad531e02e7ee36b09e2dc793734faa2478980e7348ce,
scratch/phase28i-sanitary-disclosure-final-temp-20261106/
test_actual_captured_new_floor0/actual-new-floor-frozen-replay.zip.
Input is the pinned actual API GeneratorInput fixture
phase28i_floor_plate_actual_generator_input_20261106.json,SHA
ea95ac3657fe1c3751ea5f5d9e0f23b98598ac39f792dc4a0a413ba2e976c9df.
Fresh local regeneration,not a new public API/download or Cloud receipt.

Actual AutoCAD P702image inspected:
scratch/acceptance-runs/phase28i-sanitary-disclosure-native-20261106/
p-sanitary-rendered-layouts/layout-12.png.
Bathroom1source room e9511e22-faf1-4c58-a950-91f43cd2a62c,
floor1,bounds[2075,14775,3875,16975]mm,1800x2200mm.
Shared actual opening2513de36-524d-493f-8793-9a09c03d1533:
room_id=Utility52fc1262-df77-404a-b4ce-c5e88d265b58,
connects_to_room_id=Bathroom1above,source width900mm,height2000mm,
host_wall_segment_id=b3da6800-fc83-439e-8768-92c8eeb5ada5,
position550mm,inward/left,single_swing,source-backed preliminary assembly.
The source DOES contain this door;do not invent a missing-source explanation.

Actual ezdxf entity/XDATA inventory of that exact opening ID:
- dxf/floor-1.dxf:2LINE+1ARC;
- P-SANITARY/P201overview:2LINE+1ARC;
- P211zone:2LINE+1ARC;
- P702wet-room detail:1LINE,NO ARC.

The native image likewise lacks a complete leaf/swing in this room detail.
This omission was observed after disclosure repair,which changes no renderer
geometry;do not classify it as a newly moved fixture or proof of physical tray
collision. Exact leaf/arc source bounds still need automated RED measurements.

## Data Flow And Likely Filter Owner

Frozen opening source -> floor geometry with opening_id/host_wall_id/room_id
XDATA -> discipline_dxf_package._wet_room_detail_source/belongs_to_detail ->
P702import/crop -> native plot. Current WET_ROOM_CONTEXT_MARGIN_MM=600.
Opening is owned by the neighboring Utility room,not Bathroom1._wet_room_detail_source
only gives own-room A-DOOR/A-WIND the overlap rule;neighbor contextual objects
must fit fully inside the600mm-expanded crop. That can discard parts of a
900mmconnected door while retaining one line. Exact bounds/reproduction must
confirm this filter before implementation;do not globally relax neighbor
containment,which protects against misleading foreign fixture fragments.

Current generic cold/native checks PASS41pages but do not enforce every
BC10connected opening assembly. That acceptance gap is part of the repair.

## Required Red-First Subtasks

1. Pin the actual evidence/provenance or deterministically regenerate from
   the unchanged pinned actual source;assert exact shared-room opening IDs,
   host geometry,leaf and arc inventory before any renderer edit.
2. RED per-instance check must fail specifically for missing P702leaf/swing,
   while overview/zone/source geometry still passes. Repeat for either owning
   side of an actual connected opening,orientation and crop boundary cases.
3. Use explicit source connection/host identity to preserve a connected door
   assembly. Expand its source crop/paper when necessary;never move the door,
   resize the room or copy reference dimensions. Preserve foreign fixture
   containment and owned dimension/crop lineage checks.
4. Independent delivered/native checks must reject a deleted/shifted leaf or
   swing and a door from an unrelated room. Real source IDs/hinge/radius/scale
   and room dimensions must agree. Do not treat one retained jamb as a door.
5. New current generation,full regression/API/native/exact-SHA CI/Cloud/live
   and original per-sheet/per-instance Ref80remain required. Disclosure gaps
   do not waive an existing source-backed door or complete this subtask.

Goal ACTIVE.No implementation or PASS claimed by this RCA.

## Actual Baseline / Source Boundary Contract Before Implementation

Exact ZIP copied unchanged into backend/tests/fixtures/
phase28i_wet_shared_door_actual_20261106.zip (783472bytes,same455df66b...SHA),
with captured-input/executed-test/native provenance JSON.Initial direct
archive audit RED3FAIL1PASS3.57s,0error/skip revealed THREE omissions:two doors
on P701Kitchen and one on P702Bathroom1.P703control is complete.Source/overview
parts and source radii pass;failure is missing detail parts,not setup.
Raw log/XML:scratch/phase28i-wet-shared-opening-red-20261106.

Do NOT expect renderer changes to rewrite this immutable archive.Adjust the
new producer test BEFORE implementation to exercise current
_sheet_source_groups on these actual frozen floor DXFs/model/contract;
preserve the original three archive defects as an exact permanent negative.
Require all actual leaf/swing parts,full measured source bounds in crop and
physical paper capacity at unchanged1:25. Re-run this current-selector test
RED before runtime edits.The raw original RED stays unchanged.

Additional owners confirmed:_sheet_source_groups already receives frozen
drawing_set_payload,so source connections can be bound without fabricating
new schema/XDATA or changing base-floor bytes._sanitary_contract currently
chooses paper using room+600mm alone;its capacity decision must also include
the complete connected-opening context,not leave enlarged renderer crops
incompatible with declared paper.The independent oracle must measure raw
source primitives,not call the same crop recipe as expected truth.

Keep standalone geometry-unit callers of _wet_room_detail_source compatible;
production must pass actual floor/opening source from the validated model.
No global overlapping-neighbor exemption;full connected opening assemblies
are a source-identity rule,not an excuse to import foreign fixture fragments.

Current-selector RED confirmed3FAIL2PASS7.77s,EXIT1,0error/skip before runtime
edits:scratch/phase28i-wet-shared-opening-selector-red-20261106.log/xml.
Archived exact negative remains PASS;current selector omits the same3assemblies.

Implementation recipe:one source-only wet_room_source_context helper in
cad_package_contract computes room padding plus linked source-door closed/
leaf/sweep bounds from persisted host/start-offset/width and explicit swing.
Use existing strict opening_endpoints/wall_geometry and swing contract,not
reference values. Contract paper capacity and renderer selection must consume
this same source-context recipe;the test measures original raw DXF primitives
independently. _sheet_source_groups passes the real matching floor model;
standalone geometry-unit callers keep their existing no-model context mode.
Only identified connected door primitives bypass neighbor containment,and
their entire source envelope extends the context. Foreign fixtures retain
the original strict owner/containment rules. No geometry,scale or calculation
input changes. Explicit subdivided-zone contracts and independent delivered
coverage checks still need regression proof;do not claim them from5unit cases.

Current source-selector5PASS6.15s and actual sanitary-only producer4PASS13.03s:
complete parts exist and are plotted,without changing the original ZIP or
source geometry.These are local projection checks,not a full package/API/native
PASS.Reader omission separately proved RED1FAIL20.21s:current full truth still
accepts the exact incomplete archive.Implement a separate source-based
connected-opening oracle,not a copy of the context helper.Expected threshold,
hinge,leaf and90degree sweep come from actual host/offset/width/explicit swing;
validate real LINE/ARC counts,source WCS positions/radius and plotted viewport
visibility.Wet-room plans stay at WCS,not presentation bays. No weakened
tolerances.Full-room and explicit coordination-zone coverage must be treated
according to their actual source crop contract,not a blanket skip.

## Current Local Repair Evidence / Full Gates Still Open

Whole new25tests PASS45.26s,0error/skip.Same actual pinned source and real
sanitary projection used;five display-only WCS controls0/37/90/180/270degrees
are unit geometry controls,NOT alternate API projects.Nine actual saved/
reopened corruption variants must fail the exact opening;foreign fixture
inventory remains confined to its actual room. Mypy248/scoped Ruff PASS.

Independent reader checks sanitary full-floor overviews plus source-connected
wet-room details. For explicit fixture coordination zones,the actual source
threshold midpoint determines focus;outside IDs are explicitly recorded and
the complete overview is checked separately.No renderer-availability exemption.
Focused threshold/leaf/arc positions,radius/sweep and plot/viewport visibility
are verified from frozen source without calling the crop/context recipe.

Earlier795/native41belong to BEFORE this geometry/oracle repair;do not rebind
them as current full proof. Fresh whole generator and source/proof parity,
native,broader/full regression,actual API and exact-SHA CI/Cloud/live/Ref80
remain OPEN.No physical installation approval or final Goal closure.

Fresh whole generator/source-support module10PASS123.56s,EXIT0. Real complete
CAD ZIP56b9e984be10da9b31c0e51e1ff34ad6bd59502bcbc22b63edb21c5a27379e33,
from unchanged pinned actual input with genuine local-only export binding.
Independent complete package truth PASS,full model/footer/PDF/JSON controls
pass. Raw log/XML:scratch/phase28i-wet-shared-door-whole-generator-first-20261106;
package under matching whole-generator-temp/test_actual_captured_new_floor0.
This is NOT new public API/DB/download or native proof;native/broad/full/
CI/Cloud/live and original source/Ref80requirements still OPEN.

## Completed Broader RED / Test Compatibility Owners

Whole8modules/2observed partitions terminal1106PASS2FAIL1182.74smaximum,
0error/skip/xfail,3324actual setup/call/teardown events.Complete/disjoint
inventory audited at source0523ef09...,both receipts unchanged through runs.
scratch/phase28i-shared-door-related-observed-20261106/ retains full tracebacks;
phase28i-shared-door-related-observed-audit-20261106.json verdict FAIL.
All owned test processes terminal before following test edits.

1. test_phase28i_floor_plate_facade_datum.py,
   test_actual_download_preserves_facade_truth_and_rejects_undisclosed_installation_gaps:
   old actual one-floor ZIPbfcf4b1e...has TWO further P702missing doors,
   8b4331b6-8c46-4d8f-aad9-8cb6ad7ea3f5 and
   8e22feef-df4f-4dfc-b9a3-23dabcaa8223.Source each2LINE+1ARC,detail each1LINE,
   same900mmconnected-door omission.New reader correctly rejects them;
   the old exact-negative expected list only contained installation disclosure.
   Preserve immutable original bytes and all20facade PASS;assert exact added
   door inventories/IDs and fail closed on any other unexpected failure.
2. test_phase28_mep_dxf_mapper.py,
   test_discipline_truth_gate_reads_delivered_bytes_and_rejects_tampering:
   test expected ARCH_DOOR_SOURCE_GAP literally in footer.But actual source
   now has that architectural gap plus3genuine installation source gaps;
   established multi-gap contract prints GAPS:4-SEE ASSUMPTIONS PDF.
   Assert exact4sheet/ledger codes and printed summary before corrupting
   caption to NONE;retain exact visible_source_gaps rejection afterward.

These are test precondition/negative-inventory repairs,not permission to
rewrite archives or relax runtime source checks.Current full normal producer
and full package truth already passed before adapting either expectation.
Native41/cold41/RCP18also passed exact56b9e984...before these test-only edits.
Fresh complete rerun is required;do not merge1106old passes with2new passes
and call the result a current whole-suite PASS.

First compatibility retry2PASS1FAIL90.04s preserved at
scratch/phase28i-shared-door-compat-first-20261106.log/xml.The failure is an
authoring KeyError:the new assertion incorrectly looked for a package-level
gaps field;the actual persisted ledger is per discipline file.Correct the
assertion to sanitary_contract.gaps,not the production schema.No production
or evidence edits,or claim that this authoring failure is engineering RED.

## Final Observed Local Related And API Evidence

Fresh whole8module/two partitions1108PASS,0error/skip/xfail;2existing warnings.
Group1 551PASS1231.02s,group2 557PASS1108.16s.Independent same1108baseline
inventory/complete disjoint3324phase events auditPASS,no merged test outcomes.
Actual local API8PASS948.57s,24events and5actual downloaded export ZIPs;
independent API/source/hash/lineage auditPASS.Both use frozen70ae64bf...source,
same dependencies/HEAD.No source edits during execution/audit.All terminal;
freeze ENDED after audits.Final paths and full hashes in review packet.

Fresh native41/cold41/RCP18PASS exact replay56b9e984...,8AUDIT0/0,12font
resources released. Actual PNG comparison only P701/P702changed;39other sheets
byte-identical.New separate41image gallery,prior comments/images preserved.
This native proof is LOCAL captured-API-input regeneration,NOT these newly
downloaded API export IDs or Cloud. Current9source-blocked scorecards and
original Ref80/full/CI/Cloud/live remain OPEN.Goal ACTIVE.No deploy.

## Full Registered CAD Baseline Exposes Paper Regression

2026-11-06full CAD group3 actual451PASS2FAIL802.94s,raw receipt/log/XML at
scratch/phase28i-shared-door-full-cad-20261106/cad-3.*.Source freeze remains
active while other groups run.No fix or global PASS claimed yet.

Actual current normal producer test_phase28i_cad_font_adoption.
test_actual_engine_export_delivers_readback_verified_font_without_source_mutation
now fails P702 final frame3200x4181mm,fixed1:25,A3usable168x170paper-mm.
Fixture is the pinned actual semantic source from
tests/unit/test_phase28i_rcp_stair_coverage.actual_semantic_source(),not dummy
geometry.Immutable fixture ZIPphase28i_semantic_rcp_stair_source_20261027.zip,
SHAd2e91b8b670b7d93ed372098815941fb078a47a0cccc3f153c279fa1d2b1e563.

Owning contract:_sanitary_contract in cad_package_contract.py selects paper
from wet_room_source_context physical context only.Rendering subsequently
normalizes glyphs and relocates actual owned dimensions,then
_wet_room_dimension_frame_bounds in discipline_dxf_package.py expands the
frame._normalize_text_for_scale -> _select_viewport_solution correctly
refuses capacity when final ink no longer fits declared paper at1:25.
This is a REAL contract/final-ink capacity regression,not a test-only old
negative inventory adjustment.Do not weaken the font-adoption test or force
the source smaller.The earlier successful10/25/1108/API8fixtures did not
cover this actual source variant.

Required next:retain whole baseline results;capture actual failing source/
final protected dimension geometry after exception;RED a source-bound
contract/final-ink capacity check before implementation.Choose general paper
capacity using real final annotation/context envelope and fixed physical
font/scale policy,then regenerate same source.No per-room/sheet/project IDs,
arbitrary fixed margin,ignored dimensions or renderer-only paper labels.
Contract/manifest/viewport/native paper must agree after repair.

## Final-Ink Root Refined By Captured Geometry Before Implementation

Full baseline/audits now TERMINAL:CAD3613PASS8FAIL/10863events;API60PASS1FAIL/
183events.Source unchanged754ebd6a...;no errors/skips/xfail.Freeze ENDED only
after independent identity/inventory/phase/hash audits retained FAIL.

New actual sanitary-only producer RED1FAIL2PASS14.45s BEFORE renderer edits:
tests/unit/test_phase28i_wet_final_ink_capacity.py,raw scratch/
phase28i-wet-final-ink-red-20261106.log/xml.P701/P703controls render;P702fails
same3200x4181A3capacity.Inspect after-exception failed-final-frame.json/dxf
under matching red-temp/test_actual_final_wet_ink_fits1.No tracing/mock core.

Actual physical source crop1272,6975,4472,10775 is3200x3800mm and fits the
declared A3at1:25.The owned width DIMENSION glyph was placed down at y6643.75,
so union with the newly complete door up to10775requires4181.25mmheight.
No foreign room/fixture caused that extent.The actual available paper has a
legal numerical lane;this is NOT proven insufficient physical paper.

Confirmed owner:_normalize_text_for_scale wet branch calls
_move_room_dimensions_outside_adjacent_rooms WITHOUT numeric_viewport_bounds.
The existing same planner already supports actual viewport constraints for
power sheets.With the true wet viewport centered at source crop,physical
paper capacity divided by the unchanged1.05fit padding,and existing1mm
numeric buffers,the unchanged planner places the real dimension glyph safely:
padded final extent3360x4184.12499895mm versus4200x4250mmcapacity.Witness
points and measured values stay unchanged.The corrected diagnostic explicitly
bound verified canonical Sarabun;the first reopened diagnostic emitted host
font fallback warnings and is NOT the metric acceptance evidence.

Implement the already-proven shared numeric-frame parameter for wet details,
using current selected paper/twist/scale/source center,not hardcoded bounds,
sheet IDs or extra margins.No dimension/source/room/door movement;only the
annotation lane may change.At actual insufficiency retain fail-closed paper
capacity handling;do not hide/scale ink.This refinement supersedes the earlier
unproven suggestion that paper must always grow for this particular source.
