# Native Detail Gaps Root Analysis

Status: D1/D6A_LOCAL_REPAIRED / D2-D5,D6B,D7_OPEN. Goal ACTIVE, not release acceptance.

D1 local checkpoint:10actualRED ->259relatedPASS446.88s,no errors/skips;
the intermediate13PASS/1test-classificationFAIL is retained. Narrow production
change adds only supported solar material to the renderer registry and the
independently maintained truth grammar. Historical API ZIP remains exact
SHA1e6a6071... and now correctly fails missing-covering face checks.
Fresh source replayc5d01704... truthPASS/source unchanged;4calculation/model/
source proof files byte-identical. New native44AUDIT/save/reopen/plot and scoped
drafting/scale/table checks PASS. A401 side faces now visibly contain seams;
floor/storey gaps remain. Read PHASE28I_SOLAR_ROOF_REVIEW_PACKET_20261104.md.

Separate quality gate remains FAIL77on BOTH original and regenerated ZIP,
with exactly identical error lists; no new/removed errors. This is not dismissed
or accepted. Source-proof comparison and full original/new quality JSON are
retained under scratch/phase28i-solar-roof-source-replay-20261104/.
The replay helper proves truth only; its exit0 is not full quality acceptance.
Current full regression/real API/hosted/Cloud/live/Ref80 are not closed by259.
Expanded lane3199COLLECTED ONLY,0execution events; source/dependency-bound full
rerun remains required after the remaining root repairs. Old3186is pre-D1.
Read the actual full CAD/native checkpoint dated20261104 first. Do not treat
3186local tests or44native drafting/scale checks as Ref80/complete-source PASS.

## Actual Evidence And Owners

1. Retained API ZIP1e6a6071... native A401 contains roof material warnings and
   no roof seams. Actual source material=metal_sheet_solar_ready. Production
   src/ai/rag/brief_contract.py::_parse_roof emits that code when solar is
   requested; NLP/conversation tests explicitly preserve it. Current
   roof_material_presentation.py::_MATERIAL_RECIPES supports metal_sheet and
   standing_seam_metal_sheet but not the emitted solar-ready code.
   dxf_section_elevation_views.py::draw_elevation_views consequently reports
   ELEVATION_ROOF_MATERIAL_GAP and omits covering hatch. This is vocabulary/
   drawing-profile integration, not evidence that the user supplied no material.
2. Actual floor1/2 have level0/3000mm and slab thickness150mm,24/28walls, but
   zero footprint points. exports.py::_map_dxf_composition always supplies
   DXFFloorInput(footprint=[]), so it cannot propagate any upstream footprint.
   architectural_plan_geometry.py::elevation_storey_projection emits
   FLOOR_SLAB_OUTLINE_MISSING:L1/L2; native A401 prints the generic slab/storey
   warning. This proves the adapter omission; exact authoritative upstream
   polygon availability/lineage must still be inspected before choosing repair.
3. scratch/inspect_current_cad_native.py::main invokes scale/panel/sanitary
   readers before build_rendered_cad_drafting_report, which binds canonical
   font resources internally. The actual fresh reader emitted8ARIALUNI warnings.
   Native GDI sessions independently prove canonical Sarabun and cleanup. The
   warning cause/impact on Python metric selection requires real call-order
   and selected-face tracing before claiming a confirmed false verdict.

## Required RED And Acceptance

Executed D1 RED: phase28i-solar-roof-red-20261104.log/.xml,10FAIL/4PASS,
30.44s,exit1,no errors/skips. Actual old API reader falsely accepted missing
WEST/EASTcovering,plan/elevation/PDF producers omitted strokes,and CI missed
the new direct reader module. Narrow registry/independent-grammar repair first
replay13PASS/1FAIL40.57s. Remaining failure is the extended old plan test's
hardcoded plain-metal-only expected pattern count:solar-ready correctly emits
one3mm metal seam line,but the test's else expects three tile pattern lines.
Correct only that declared material classification;retain all spacing,angle,
boundary,source-immutability and unknown-material assertions. Raw FAIL retained.

D2 upstream inspection: Floor ORM and architecture_snapshot._serialize_floor/
restore currently retain level/thickness/area but no floor polygon. Thus the
exporter's footprint=[] is confirmed, but removing that literal alone cannot
recover an authoritative absent boundary. A future upstream source contract
must represent a supported exact floor plate (including any holes/disconnected
parts) in existing snapshot JSON before mapping; no bbox/roof-envelope guess
or DB migration is authorized by this observation. D2 remains NOT_FIXED.

D1 dependency inspection before edits: cad_truth_gate.py::_verify_elevation_roof
has an independent material_patterns table which ALSO omits the supported
metal_sheet_solar_ready value. Thus renderer and reader both classify known
source as missing profile. Preserve independence: tests must make the retained
actual API ZIP with no covering FAIL the source-derived face inventory, not
only teach the renderer a recipe and reuse its output as the expected result.
Existing tests cover plain metal/tile but not the actual Brief solar code.
Planned narrow repair: declared material vocabulary in presentation registry
and the independently specified truth grammar; no geometry/calculation change.
Use the real retained API ZIP SHA1e6a6071... as a portable historical negative,
retain its original source/status/hash, and add new actual generation positives
plus vector-PDF/visible-face/unknown-material negatives before implementation.

- D1 MUST: actual supported solar-ready Brief/source produces expected metal
  seam notation on every applicable roof face in CAD/vector PDF, with valid
  clipping/orientation and unchanged model numbers/geometry/quantities. Write
  actual current-source RED before repair. Cover known material vocabulary and
  unknown material negative; do not use arbitrary prefix matching or copy Ref
  geometry/engineering numbers. Preserve solar intent/source provenance.
- D2 MUST: inspect canonical immutable floor polygon/room-wall source flow,
  then actual mapper/API RED for lost footprint. Propagate sourced geometry,
  or persist an explicitly versioned authorized derivation upstream if needed;
  do not substitute a renderer bounding rectangle, fill holes/terraces, invent
  slab extents or alter protected walls. Cover nonrectangular/per-floor shapes,
  missing/invalid source, scale and cross-view/source area agreement.
- D3 MUST: prove cold consumer order and selected canonical face on actual
  retained/generated bytes without core mocks. If confirmed, bind exact delivered
  font before ALL metrics, reject missing/corrupt resource before evaluation,
  retain native/print tolerances and show warning-free actual replay. If harmless,
  prove the relevant selected faces/metric parity; do not merely suppress logs.
- D4 MUST: add direct tests and real mutation controls to existing required
  local/CI/live lanes with exact ownership/freeze coverage. Re-run full affected
  regression/native/API, then exact-SHA hosted/deployed UI paths. A green new
  assertion or complete source flag alone cannot close Ref80-per-sheet.

- D5 MUST: keep independent reference-detail coverage separate from drafting
  scores (actual minimum99/95 does NOT prove Ref80). Eligibility must come from
  authoritative semantic material/component contracts, not whether the renderer
  happens to recognize the material code. Missing required source/part stays
  NEEDS_DATA/FAIL for original closure, never an automatically exempt instance.
  Include supported source vocabulary that currently loses visible detail.

- D6 MUST: RCA and RED the77baseline current quality errors, keeping legitimate
  missing-source failures distinct from any crop-policy mismatch. Actual
  cad_quality.py::_check_drawing_set_proofs invokes check_stair_plan_ink on every
  floor/power/sanitary sheet, without forwarding viewport_crop_mode/bounds.
  stair_plan_proof.py::check_stair_plan_ink has no crop argument and expects full
  stair inventory. This suggests a caller/visible-source-domain mismatch on
  E201-Z*/E202-Z*, but is not permission to ignore the errors. Prove actual
  viewport-visible stair primitives and negative mutations before repairing;
  do not skip all cropped sheets or remove stair checks. Remaining11auxiliary
  sheet source/contract failures also require row-specific evidence.

## D6 Visible Stair Domain And Arrow Size RCA - 2026-11-04

CONTEXT_RECEIPT: route Geometry/CAD/DXF and package validation. Read current
AGENTS/Goal,28-SPEC/CONTEXT/28I-PLAN,STATE/ROADMAP,current detail plan,
SECOND_BRAIN_AGENT_OS,CONTEXT_ROUTER/receipt contract,CAD skill/skill routing,
quality scale/source rules,live/review contracts and IngeTrazo policy.
Docs graph index:470nodes/5912edges. Agent BM25 ctx_547e2177d6_0005 and
ctx_5857be5053_0000 return this RCA; CodeGraph context again ranks old scratch
packaging copies. Exact current src/backend files below,not those copies,
are the authority. Original report items2/3 require real readable stair context
and access; this repair does not claim to close access/source gaps.

Actual byte inspection of unchanged API ZIP1e6a6071... confirms:
- E201-Z01/E202-Z01 crops are wholly north of the stair and have zero stair
  entities. Full-stair reader still reports missing ink there.
- E201-Z02/Z03 retain only context entities whose source bounds overlap their
  crop. The producer retains editable full lines/polylines; the viewport clips
  them,not a new stair shape. Reader wrongly requires off-crop step/boundary
  entities and both arrowhead strokes even when the arrow tip is outside.
- A genuine producer defect remains: E201-Z02 heads measure3.28975683mm and
  E202-Z02 heads4.38634244mm on paper at1:50,above the existing3mm maximum.
  Their parent overviews measure1.64487841mm/2.19317122mm at1:100.
  The reader is correct to reject those oversized glyphs; do NOT relax3mm.

Root owners: cad_quality._check_drawing_set_proofs does not pass crop bounds;
stair_plan_proof.check_stair_plan_ink assumes full inventory; producer
discipline_dxf_package._normalize_text_for_scale adjusts text/dimensions but
never fits existing stair heads to the final viewport scale. Existing
stair_presentation.draw_stair_plan sizes heads only at the original scale.

Acceptance before implementation:
1. Real saved package reader RED demonstrates false missing/off-crop failures;
   independently intersect source step/surface/path geometry with declared
   source crop,without consulting producer-selected entities as expected truth.
2. Reader still rejects actual historical oversized heads. New producer RED
   exercises final-scale normalization from actual captured source,not mocks.
3. Missing/moved/hidden visible steps,missing/reversed arrows and bad visible
   heads/direction labels fail with sheet/source IDs after rehash/save/readback.
   Cropped sheets are never skipped wholesale. Full views retain prior checks.
4. Fit existing arrowhead notation only at the final scale; preserve source,
   stair vertices,travel path,units,scale and glyph-size bounds. Test rotations
   and actual source bytes. No manufactured source/extra accepted skips.
5. Keep auxiliary11sheet failures separate and OPEN. Run related complete
   modules,required CI ownership guard and fresh actual-package readback;
   current full/API/native/Cloud/live/Ref80 remain separate required gates.

Additional confirmed schema mismatch: the actual manifest CAD registry is a
summary and has NO coordinate_system. The full,hash-bound
proofs/cad_package_contract.json owns coordinate_system.building_rotation_deg.
The reader currently looks in the summary and silently defaults to0. Add
controlled real-byte/contract rotation negatives90/180/270 before changing
this lookup; consume the full hash-checked proof,not per-entity self-asserted
rotation tags. This is reader dependency scope,not permission to change source.

Executed first RED22FAIL91PASS102.34s,no errors/skips. Preserved
phase28i-stair-domain-red-20261104.log/.xml. Initial domain/head repair and
full-module CI admission113PASS196.80s; full backend mypy245files/Ruff PASS.
This targeted result is NOT full original CAD/Cloud acceptance. Rotation
lookup and new controls are being verified separately before final regression.

## D6A Executed Local Checkpoint

Original RED22FAIL91PASS102.34s; independent coordinate-contract RED3FAIL
37.81s. Raw logs/XML retained. Final related complete modules234PASS189.58s,
no errors/skips; earlier113PASS overlaps and must not be added. Full backend
mypy245files and app/affected-test/CI/inspection-helper Ruff pass.

Reader now intersects independently projected source geometry with the
declared source-zone domain,retains visible-source mutation checks and reads
the actual hash-bound coordinate proof. This is NOT a claim that the source
zone equals the full physical viewport: paper fitting may add context margins,
and D7 below separately exposes real clipped numerical ink.
Producer fits existing schematic heads to the final paper scale only.
No stair surfaces,path,source inventory,numbers,scale or tolerance changed.

Actual source replay69d1bbdafd138602bcb728b4af56ceec274f2c3537bd95f7788882451114247a,
inputcc502643... unchanged,truthPASS. Four calculation/standards/model/source
proofs are byte-identical to the original actual API ZIP. Current reader on
original ZIP rejects4genuine heads plus1aggregate auxiliary failure; new ZIP
rejects only the same aggregate11sheet failure. Thus72false full-view errors
were corrected and4real oversized heads repaired,not76problems waived.
New heads measure2.19317122mm paper; retained bounds0.25..3mm.
Actual quality inspection EXIT1/FAIL is intentional and preserved under
scratch/phase28i-stair-domain-quality-20261104/,not reported as quality PASS.

AutoCAD actual44pages A9/E18/P15/S2 AUDIT/save/reopen/plot completed EXIT0.
Independent scale/drafting/table readers return scoped PASS,not full acceptance;
Python still emits8ARIALUNI fallback warnings (D3). Actual12font-session
receipts all show completed/released/unchanged font file and registry.
Native E201-Z02/E202-Z02 PNGs viewed and compared to previous D1native PNG.
The D7 defect below is visible in BOTH generations,not waived as historical.

## D6B Auxiliary11: Source Gaps And Eligibility Still OPEN

Actual retained quality JSON names unresolved service/main/panel-layout source
on E-SLD,ceiling notes on RCP-F1/F2,road source on SITE-PLAN,slab/opening assembly/
stair-coordination on sections,storey gaps on all4elevations,and roof drainage/
structure gaps. It also requires ELEVATION_OPENING on every face and both
ROOF_RIDGE/ROOF_HIP regardless of actual source shape. These are distinct
questions: source completeness versus independently proven eligible inventory.
Do not dismiss all11as parser bugs or fill missing engineering source with
renderer guesses. Next RCA/TDD must bind each criterion to actual source faces,
roof_family and missing fields,then preserve legitimate failures.

## D7 Native Numeric Dimension Clipping - Confirmed OPEN

Actual current and previous native images show bottom width numerals cut by
viewport on E201-Z02/E202-Z02. Saved-byte measurement using full virtual MTEXT
font bounds and the ACTUAL viewport (not source_crop_bounds_mm) confirms:
- E201-Z02 room-2-width=2700; glyph y5114.642857..5282.857143mm;
  actual viewport bottom5216.404762mm at1:50.
- E202-Z02 room-7-width=2800; glyph y2184.642857..2352.857143mm;
  actual viewport bottom2286.404762mm at1:50.
Both lose101.761905model mm =2.035238paper mm at the bottom. Exact numeric
source is present,but its printed representation is incomplete. The physical
viewport is wider/taller than declared source crop due to paper fitting;
using source crop alone overcounts missing annotations and is NOT this proof.

Root owners inspected: discipline_dxf_package._normalize_text_for_scale keeps
viewport_bounds as framing domain for power zones after changing dimension
text heights; only wet_room_detail rebuilds a dimension-aware final frame.
cad_rendered_drafting_gate.measure-sheet path around1960-2025 treats A-DIMS as
croppable context for source_plan_zone,including numeric DIMENSION graphics.
This lets current scoped drafting checks return PASS despite visibly cut digits.

D7 MUST before repair: actual-source producer RED plus real native saved-byte
reader RED for these IDs; assert whole numeric glyph in ACTUAL viewport after
twist/target/scale transforms. Preserve dimension defpoints,measured values,
source IDs,readable height,device inventory and exact physical scale. Croppable
wall/grid/context lines must never exempt clipped numeric glyphs. Use approved
paper/annotation/frame design rather than shrinking or hiding numbers; cover
all cropped E/P/A sheets and deliberate moved/clipped-digit negatives. Keep
original native/image/log evidence. No D7 production fix or RED executed yet.

Before further edits, reread current
AGENTS/Goal, skills, graphs and report comments; preserve actual source ZIP,
warnings,44native images and full3186receipt. Source-critical values may not
be fabricated to remove a needs-data caption. User-approved human/business
deferrals do not waive correct/complete CAD or actual Cloud verification.

## D7 Reader Dependency Step - 2026-11-05

Previous goal turn made concrete D6A code/test/native progress; Goal remains
ACTIVE. Current Goal attachment and exact producer/reader/source tests reread.
Required lane now3244COLLECTED ONLY,281assigned/0events; no full execution
claim. CodeGraph2580files/78612nodes/240753edges up-to-date;docs471/5926;
BM25535files/11480chunks fresh. Current D7 context:ctx_4f5a336ffd_0012.

Additional producer dependency: power zones are explicitly locked1:50 and
computed from geometric bounds in cad_package_contract._electrical_contract.
_normalize_text_for_scale cannot silently expand those source crops or change
scale. Existing test_wet_dimension_framing_does_not_silently_expand_other_crop_contracts
expressly preserves power/RCP crop contracts. Thus do NOT blindly enable wet
framing for every power zone to get one glyph in view. Exact source zones,
physical viewport fitting and numeric annotation framing must be separated;
approved larger paper must be planned consistently if it is needed.

Next dependency repair: first add actual immutable API-byte reader RED for
room-2-width2700 and room-7-width2800 plus positive full-overview and moved-ink
controls. Fix the reader's A-DIMS exemption so numerical glyphs are never
croppable context,while intentionally cropped dimension extension/context
lines with fully contained numbers remain valid. Diagnostics must name actual
sheet,dim_id and clipped numeric text. Test saved-byte readback,not mocked
metric dictionaries. This reader repair alone does not repair producer output;
actual old/new native package MUST then remain FAIL until producer framing is
corrected and real native numerical containment is verified.

Executed D7 reader RED6FAIL4PASS51.01s,exit1,no errors/skips:
scratch/phase28i-power-dimension-red-20261105.log/.xml. Two actual chopped
2700/2800glyphs and4moved cached-ink controls falsely yield0clipping errors.
Both complete overviews and both complete-number/cropped-context positives
already pass; preserve these while fixing the numeric-specific exemption.

Reader dependency repaired locally:142relatedPASS171.67s,no errors/skips;
mypy245files/Ruff PASS. Added complete10case module to required CAD lane.
Actual existing44native-sheet package is now correctly EXIT1/FAIL on
E201-Z01/Z02 and E202-Z01/Z02,with dim_id and clipped_numeric_text examples.
Scale,panel and sanitary numeric reports still have no errors. This is NOT a
new native generation or a producer repair. Old PASS receipt retained as
historical evidence of the blind spot. New receipt:
scratch/acceptance-runs/phase28i-stair-domain-native-20261104/independent-d7-clipping-reader-20261105.json.

Further producer root mapping: _reflow_sheet_annotations invokes
_move_room_dimensions_outside_adjacent_rooms before final normalization. Its
candidate scoring knows room/wall/device/text obstacles,but not viewport
containment. Final normalization restyles dimension text and never rechecks
power dimension lanes against the actual paper window. Thus a source-correct
number can be moved to a clear but clipped outboard lane. In addition,
_sheet_source_groups.complete_dimension_owner scopes room dimensions but
unconditionally accepts floor-overall dimensions even in a partial-floor
zone; native E201-Z01 proves floor-1-overall-width8500 is then not visible.

Next producer TDD must distinguish overall dimensions on a complete parent
overview from owned complete-room dimensions on detail sheets. Never remove
a value from the whole drawing set to obtain PASS: assert exact parent/global
and child/owned inventories,source refs and values. Plan final readable
dimension lanes against actual viewport/twist/scale,not a source-crop AABB or
a soft best-score that accepts clipping. Existing bounded candidates may be
tested for feasibility; if no valid lane fits,plan approved larger paper or
split coverage without changing geometry/numbers/font size/scale. Do not
blindly enlarge every sheet,drop all dimensions on details or add project-ID
exceptions. Actual-source producer RED and actual regenerated/native numerical
containment remain required before marking D7fixed. Broad reader regression
is running separately; no full current/API/Cloud/Ref80 closure claim.

Producer RED is now executing through the actual full DXFGenerator,not a
stubbed intermediate renderer. Portable exact original API input copied as
tests/fixtures/phase28i_actual_complete_power_source_20261029.json with
provenance and SHA256cc502643...;2254983original bytes,not reconstructed or
trimmed engineering payload. Exact retained original ZIP binds lineage.
New full generator test checks immutable input,four byte-identical source/
calculation proofs,independent truth,all floor detail coverage,exact1:50 and
actual saved-byte numeric clipping. Entire test module is admitted to CAD lane
even while RED; no selective passing subset. This is local frozen-source
generation,not a new API/Cloud request. Wait for terminal result before citing
producer RED as proven; scaffolding/infra errors are not that evidence.

Executed producer RED1FAIL203.70s,exit1,no errors/skips: actual full generator
produces saved ZIP,unchanged input/four source proofs,independent truthPASS,
then fails numeric clipping on the same4sheets/6IDs. Scope is real frozen
source regeneration,not new API. Separate independent owner RED4FAIL3PASS
10.81s: parent inventories pass; partial zones incorrectly retain floor-overall
dimensions (E201-Z03 already has no such visible overall dimension).
Logs/XML:phase28i-power-dimension-producer-red-20261105 and
phase28i-power-dimension-owner-red-20261105. No test assertion weakened.

Bounded producer implementation contract: scope floor-overall dimensions by
complete floor owner,exactly as existing room dimensions require complete room
owners; preserve all parent values. During final power-zone normalization,
fit the existing dimension lane candidates to the actual same-scale physical
viewport derived from declared paper policy and final scale/twist. Add hard
numeric glyph containment and a named capacity error when no lane fits,not a
soft penalty accepting clipping. Clamp/filter existing bounded candidates;
do not add routing states,move dimension measurement endpoints,change source
crop,scale,font size,device coordinates or silently drop required room sizes.
Keep wet/RCP framing contracts unchanged. Validate actual full generation and
native output after this repair; if no capacity remains,larger-paper/source-
coverage planning remains required rather than accepting bad ink.

Initial bounded producer repair passes15tests354.47s (real generation,owner
inventory and unchanged wet framing); full mypy245files/Ruff PASS. CI ownership
guard78PASS69.34s. Reader broader unchanged modules130PASS452.41s,no errors/
skips; overlaps with142and is not a full current CAD execution. Native replay
of the NEW generated bytes is still required before layout closure.

API-promotion root inspected: tests/helpers/report_power_export.py computes
viewport clipping metrics but omits viewport_clipped_entity_count from
critical_fields. Actual integration/test_phase28h_design_run_roundtrip.py
asserts critical_failures=={},so an API export can still be falsely green for
clipped digits despite the reader fix. Add actual saved-source API-boundary
RED,then promote this critical field; retain all existing value,coordinate,
inventory,scale and source assertions. This is local reader/API assertion
wiring,not evidence that the Cloud job executed it. R16/R17 exact-SHA live
workflow/lifecycle work remains OPEN.

API-boundary RED executed1FAIL18.22s,10deselected targeted scope,exit1:
actual old source/ZIP readback returns empty critical_failures despite the
same6clipped digits. Promote the counter in the shared download helper,then
re-run actual source replay/helper controls and relevant API path. Strengthen
full generator assertions with exact post-projection parent/detail dimension
inventories derived independently from the retained source floor geometry;
do not let deletion of dimensions make the clipping test green.

## D7 Producer / Native Terminal Checkpoint - 2026-11-05

Final complete related modules151PASS421.76s,no errors/skips; raw
scratch/phase28i-power-dimension-final-20261105.log/.xml. Exact post-projection
parent/global and child/complete-owner dimension ID/value inventories now
asserted independently from original floor DXF and Shapely room/crop geometry.
Actual API helper promotes clipping as critical; new real API run still needed.

New actual-source ZIPa7b37f9b7523dbea2a1575635e5a617b725b8cbd30f716d5c872b3d037990a96
opened/AUDITed/saved/reopened/plotted in AutoCAD2026,44pages A9/E18/P15/S2.
Independent scoped numeric/scale/table readerPASS; actual4electrical PNGs
viewed:2700/2800complete top/bottom. Twelve font sessions released/file+registry
unchanged;D3eight Python fallback warnings retained. Four source/calculation/
model proof files byte-identical original API. Not new API/Cloud generation.

Quality remainsEXIT1/FAIL11auxiliary sheets,not a full CAD/Ref80PASS. Read
PHASE28I_NUMERIC_CLIPPING_PRODUCER_REVIEW_PACKET_20261105.md. Strict second
replay comparison remainsFAIL for2DICTIONARYVAR records per DXF; readonly
inspection identifies rootdict EZDXF_META/CREATED_BY_EZDXF and WRITTEN_BY_EZDXF
library1.4.5UTC timestamps. Original strict report retained; no broad ignore
or full repeatability/Cloud parity PASS claimed.

## D8 Cross-Space North / Grid Occupancy - 2026-11-05

Actual native E201-Z01/E202-Z01 reveals Paper N overlaps Model grid C.
Independent projection:2.386057142857285paper mm2 in BOTH original API and D7
new package. This is a pre-existing reader/producer blind spot,not a reason
to accept current native output. See PHASE28I_NORTH_CROSS_SPACE_RCA_20261105.md.
Before repair8FAIL4PASS52.09s,no errors/skips:actual reader/producer and4twist/
target variants,plus4unplotted/outside controls. After bounded rigid annotation
packing and reader repair43relatedPASS48.13s. Whole actual source/regression
run is still live at this checkpoint; do not claim its result or new native.
Full backend mypy245files/Ruff pass. Source/device/measurement/scale/bearing/
font/search budgets unchanged. Full original Goal remains ACTIVE/unaccepted.

Subsequent D8terminal checkpoint:197broadPASS508.44s,no errors/skips. New ZIP
a073948d... source4proofs byte-identical;AutoCAD44pages and scoped independent
native scale/drafting/table PASS. Actual E201-Z01/E202-Z01 viewed and saved
glyph intersection0mm2. Quality stillFAIL11auxiliary sheets,not a finalPASS.
Supplemental whole15case module PASS73.60s,no errors/skips,including exhausted
capacity/order/idempotence/clear-placement controls;overlaps197,not added.
Read PHASE28I_NORTH_CROSS_SPACE_REVIEW_PACKET_20261105.md for exact hashes,
logs,scope and open gates. D2-D6B/Ref80/full current API/CI/Cloud/live unchanged.

## D3 Cold Native Font Consumer Closure - 2026-11-05

Actual two observer runs each produce8fallback warnings and exit1,despite old
scoped native PASS. Precise root:standalone sanitary title/note MTEXT bbox is
measured before package resource registration. Main inspector deferred font
preflight until rendered checks. Fixed standalone binding plus explicit actual
package preflight in inspector/CI evidence builder;no host font install/silencing.
Corrected unit baseline5FAIL1PASS;first5FAIL includes one guessed test-ID error
and is classified separately. Initial related130PASS1FAIL retained:old fe8d8e17
font-positive fixture also has7true D7clipped dimensions. Preserve exact negative
2/1/2/2map and use verified actual source replaya073948d as current positive.

Final147relatedPASS184.09s,no error/skip;12supplemental table/gate unit mechanics
PASS14.19s. Full backend mypy245/Ruff PASS. Cold reread of unchanged native44
and samea073948d ZIP now terminal0/PASS with0fallbacks. Actual quantities,text,
PDF ink,cap heights,numeric alignment and PASS flags unchanged;only title/note
allocation rectangles differ with correct font. Not new generation/API/Cloud.
Read COLD_NATIVE_FONT_RCA and REVIEW_PACKET dated20261105. New3284lane collected
only,not executed in full. D3covered local paths repaired;D2/D5/D6B/quality11/
full current API/CAD/exact-SHA CI/Cloud/live/parity remain OPEN. Goal ACTIVE.
