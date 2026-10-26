# Phase28I Bathroom Detail And Presentation Reference Contract

Date:2026-10-25. Status:USER_AUTHORIZED_PLAN, NOT_IMPLEMENTED/NOT_ACCEPTED.
Goal remains ACTIVE with its full Ref80/detail/exact-scale/source consistency,
readability, regression and exact-SHA CI/Cloud/live gates. Artesia self-review;
no external reviewer/subagent. This adds deliverables, not a substitute for
closing current source-scale/annotation failures. Human CAD edit and business
engineering/market-price correctness remain DEFERRED, not PASS.

## Authority And Reference Register

User:retain the current sanitary output, add the first image's bathroom detail;
4-5 CAD divisions permitted. Also adopt the second image's presentation layout,
including3D views and tables adapted to equipment actually present in SCAFFOLD.

1. SD-REF-01: [Sanitary Detail Reference](../references/phase28i-sanitary-20261025/sanitary-detail-reference.jpg).
   Original: C:/Users/Welcome/Downloads/00D6F8D4-B2CB-411E-B88B-F22FBE721866.jpg.
   SHA256:794db739321a54ed87ab8e3541fc50f479148bddd7437940a02ae99097dd2ac6.
   Visible grammar:two bathroom plans at top, sections A/B/C across the middle,
   fixture key bottom-left and installation-profile strip along the bottom.
2. SD-REF-02: [Bathroom Presentation Reference](../references/phase28i-sanitary-20261025/bathroom-presentation-reference.jpg).
   Original: C:/Users/Welcome/Downloads/420E97AC-37CE-40E8-A7B0-908251573395.jpg.
   SHA256:02e69403f309d2e1d0b036b0d8b11bb2fd73f4b0434d5b973ffabd08ec770925.
   Visible grammar:large interior view, two secondary interior views, top-right
   roofless/isometric view, drawing-reference panel, source facts/design options,
   quantity/cost table and explicit limitations.

Copies retain exact user-provided bytes. These are visual references, not
engineering data, permission to copy signatures/government seals/title-block
identity, imported catalog values or verified prices. Existing IngeTrazo and
IngeCAD license/reference-only policies remain in force.

Required reads:AGENTS;active28-SPEC/CONTEXT/28I-PLAN;Goal attachment;
CAD_DOCUMENT_SKILL_ROUTING;CAD quality skill and25-row gate;LIVE_ACCEPTANCE_TEST_
PROTOCOL;REVIEW_PACKET_CONTRACT;drawing_conventions;THIRD_PARTY_2D_REFERENCE_POLICY.
Use current canonical CodeGraph/docs graph/agent BM25;read actual images, not
only OCR or graph metadata. PDF, aether-scaffold and webapp-testing skills are
required when implementing the corresponding document/3D/live surfaces.

## Scope And Sequencing

B0 MUST first retain/fix current sanitary leaders and shared physical framing:
PHASE28I_SANITARY_LANDING_RCA_20261025.md P1-P6 and
PHASE28I_STAIR_VISUAL_FRAME_RCA_20261025.md T1-T4. Keep all raw RED evidence.
B1 MUST register exact visual regions/components from both references before
renderer changes:reference ID/region,visible feature,applicability,source paths,
recipe owner,expected geometry/text,independent reader and native crop proof.
B2-B6 add the CAD package below. B7 adds the bathroom presentation document.
B8-B10 prove source parity, mutations, native/live and no regression.

4-5 is a permitted organization, NOT a cap that hides additional bathrooms or
forces five duplicate files. Prefer5 logical drawing groups in the existing
P-SANITARY.dxf/layout contract;split additional files/pages only when actual
paper capacity requires it. All applicable rooms/floors remain visible.
Inspect existing IDs before allocating stable IDs. Existing P-401 riser,
P-601 fixture schedule,P-602 route schedule and dynamic P-7xx wet-room details
must not be renamed/replaced/collided with merely to resemble the reference.
Current wet-room details use1:25;the reference example uses1:50. Each delivered
view must declare and physically measure its actual supported scale, never
copy a1:50 title onto1:25 geometry. E overview100/linked details50 unaffected.

## CAD Reference Contract / Five Groups

|ID / group|Visible detail to adopt|Required source and recipe|Acceptance|
|---|---|---|---|
|B2 Bathroom enlarged plans|Wall thickness/cut hatch;recognizable LAV/WC/shower/FD;door swing/window/shaft;floor tile joints;drain direction;fixture tags;overall and chained dimensions;section arrows|Actual room polygon/wall faces/openings;fixture ID/type/position/orientation/profile;actual drains/material module/source slope;registered section cut planes|Every applicable fixture once per owned view;exact coordinates and dimensions;tile pattern clipped to room minus holes/fixtures;no invented slope/shaft/opening|
|B3 Wall elevations and sections|A/B/C or all necessary wall views;tile courses;WC tank/bowl;basin rim/trap/faucet;shower fittings;door/window frames;slab cut;floor/ceiling/sill levels;finish tags|Shared room/fixture/wall/opening geometry and actual vertical profiles;real section plane IDs;material/finish sources|Plan/front/side agree on widths/heights/locations;cut items differ from projected items;actual datum and level values;missing heights/material/slab source remains named gap,not copied from Ref|
|B4 Installation and fixture profiles|Distinct silhouette and installation dimension/profile for each actually used fixture class;reference code,connection points and supported mounting data|Current fixture catalog/profile/spec and applicable standards registry,with explicit source status;no new safety/installation values inferred from photo|Rows/types equal actual applicable catalog instances;WC/LAV/shower/FD/kitchen sink only when used;no bathtub/bidet/mirror/towel rail merely because Ref includes them;unsupported mounting datum blocks numerical approval|
|B5 Water/drain/vent coordination|Source branches,stack/riser,trap/cleanout,connections and flow direction;detail links,diameters/slopes where available|Existing sanitary route/topology/calculation model and actual fixture connection ports;P-401/P-602 remain linked|Geometry connects to the correct actual fixture/system/floor;IDs/units/diameter/slope equal source;no annotation leader mistaken for a water/waste pipe|
|B6 Schedules,key and notes|Compact fixture key,actual IDs/counts/rooms/floors;installation/finish/material summary;source gaps and cross-references|Existing P-601/P-602 models and owned finish/profile data,not independently typed copies|Totals/type coverage match the same source and CAD;unsupported rows absent or clearly NOT_MODELLED/PROPOSED,never0 pretending present;legible multi-line cells and centered numeric cells|

### Component Recipe Lock

Read PHASE28I_BATHROOM_COMPONENT_REFERENCE_REGISTER_20261025.md:32visible
component contracts with exact Ref regions,current source owners/contour roles,
physical ink/scale,missing-source distinctions and independent failure codes.
This owner map is planning evidence,not a B1-B10 implementation/native PASS.

Before implementation,B1 must enumerate EACH applicable visible part,not merely
declare that the image is detailed. Required component register includes:
- WC:tank outline,bowl outer/inner rim,seat axis/orientation and source connection.
- Basin:outer rim/inner bowl,faucet/connection and trap in supported elevation.
- Shower:source head/handset/valve/riser where modeled;FD grille/connection.
- Building:wall cut faces/finish layers,door frame/leaf/swing,window frame/sill,
  slab/ceiling surfaces only when source exists;tile grout joints and cut edges.
- Annotation:overall/chain dimensions,level datum,fixture/reference tags,
  section arrows/cut IDs and correct linked sheets.

For each:geometry primitives/profile ID,local axes,size source,layer/linetype/
lineweight resolved to explicit paper-mm values from the existing registry,
cut/visible/hidden role,hatch pitch/clip region,text anchor and independent
failure code. Do not distribute an unknown BYLAYER/BYBLOCK style as resolved.
Keep current3.0mm names/2.5mm references unless a stricter locked contract applies;
no text shrinking to meet capacity. Measure actual glyphs/lineweights at print
scale. Add pages or enlarge paper when necessary;preserve source geometry.

Do not transfer2.50x1.50m,3.75m2,+0.50/+2.90,installation heights,tile area or
the Ref's fixture quantities into product truth. Missing critical dimensions
are explicit gaps/clarification inputs. Any authorized preliminary profile
must be named,versioned,disclosed and recalculated,not silently presented as
measured/as-built/engineer-approved data.

## B7 Bathroom Presentation Document

Adopt SD-REF-02's composition,not its room/design values or official identity:
- Actual project/room/floor identity and source-derived area/dimensions.
- One primary interior view,two useful secondary views,and a roofless/top-down
  3D/isometric view,all depicting the SAME source room and fixture inventory.
- Real linked CAD plan/sections inset,source facts,proposed finish options and
  a concise preliminary-status/unknown-source note.
- Equipment/material/quantity table with columns:item,unit,quantity,material
  cost,labour,total,basis/status. Bind room/fixture/material IDs and export lineage.

3D is explicitly authorized for this bathroom presentation ONLY;it does not
enable all deferred IngeCAD/3D/LOD350 product capabilities. Extend the existing
source-bound renderer;for frontend3D use the existing Three.js stack/patterns.
Images must be actual renders of the same model,not AI-generated lookalike
evidence. A missing vertical source cannot become an invented photoreal fixture
height;show the supported preview status and gap. Camera/cutaway may hide a wall
for inspection but must not change the underlying model or takeoff.

Mirror,glass screen,wood finish,towel rail or decorative lighting may appear
only when modeled/confirmed,or in a CLEARLY SEPARATE proposed-option view/list.
Do not add them to existing-condition views or actual BOQ quantities. No
special casing to make the sample room match the Ref's layout.

For actual items,count fixture IDs;floor finish from actual finish polygon;
wall finish from modeled finish height/length minus real openings;ceiling from
actual ceiling source. If a necessary quantity basis is missing,show a named
gap,not an assumed Ref value. No double count across floor/CAD/detail views.
Prices remain NOT_PRICED when verified current price source is absent;never
display0 as a verified quote. Existing pricing/catalog lineage is reused when
available;new market-price validation/business correctness needs separate review.
This authorizes the new presentation and source-aligned tables,not full release
acceptance of all existing PDF/Excel/BOQ business engineering or prices.

## B8-B10 Tests / Proof / Completion

|ID|MUST gate|Evidence required|
|---|---|---|
|B8 Source/semantic parity|Same project/spec/run/export and room/fixture/material/profile IDs in CAD,PDF,3D and quantities;exact supported dimensions/levels/units|Real source -> generated files -> independent parsed values;no mock calculation/CAD/Cloud logic;quantity basis and absent-item negatives|
|B9 Detail/geometry RED-first|Each registered visible part has an independent criterion;mutate/remove a rim/tank/drain/frame/tile/section/level and fail by sheet/room/fixture/component|Real serialized CAD and model projection;curve/closed-region and overlap/leader/scale checks,not merely entity count or status200;front/side agreement;rotation/reflection/crop controls|
|B10 Native/live/visual/regression|Actual AutoCAD open/AUDIT/save/reopen/plot;physical scale/text/hatch/circle/detail crops and full-sheet comparison;actual preview/download/3D rendering in local AND exact-SHA Cloud/live|Readable printed output with>=80% applicable reference detail AND exact physical scale;nonblank/moving/correctly framed3D canvas desktop/mobile;painted PDF;downloaded same bytes and isolation;named failure diagnostics,not hidden text/marker bait|

Error evidence must name requirement,sheet/view,room/fixture/component ID,
source path,expected/actual value or geometry and measured paper clearance.
Minor permitted annotation crossings remain distinct from forbidden shared
trunks,overlapping names or covered scale/dimension numbers. Source-lock,
electrical,sanitary routing and all existing regression gates remain enabled.

Reuse current unit/integration/E2E/native/CI jobs;do not add a job or upload
every render by default. Keep hashes/compact semantic logs and critical crops;
upload larger artifacts on failure or explicit bounded retention only. Local
PASS is not Cloud/live proof. No skip/xfail/error suppression or relaxed truth.
Update this contract and the Obsidian issue with actual receipts before any
feature/Goal PASS. Until then B1-B10 are PLANNED/NEEDS_EVIDENCE.

## Implementation Ownership

Inspect current owners before editing:cad_package_contract.py/drawing_set_model
for layout IDs/source contracts;discipline_dxf_package.py for composition;
sanitary_fixture_presentation.py and architectural_plan_geometry/stair/slab
source readers for actual geometry;sanitary_annotation_layout.py and
orthogonal_annotation_route.py for paper labels;cad_truth_gate.py and
cad_rendered_drafting_gate.py for independent file evidence. Find current3D/
PDF/BOQ and frontend document owners through CodeGraph before selecting them;
do not create a parallel geometry model or claim an uninspected owner exists.
