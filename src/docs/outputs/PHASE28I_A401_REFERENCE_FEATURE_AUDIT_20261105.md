# Phase28I A401 Reference Feature Audit

## Evidence And Scope

Manual visual audit by Artesia,2026-11-05;not a percentage score or full native/
engineering acceptance. Current actual local frozen-source ZIP
4cb839e2b024346c2d5ed3e3a5025bd85e76ce0f4b8168d3d155d59468d0b4dc,
actual AutoCAD2026A401PNG
`scratch/acceptance-runs/phase28i-elevation-dimension-native-repaired-20261105/a-arch-rendered-layouts/layout-6.png`,
SHA256032d977daec7f4975ab1e6852466ebc0fffde0f813e963ec3c7839299c639d03.
Actual native scale is1:150. Separate same-source A2PDF uses its own declared
and measured1:75 layout;do not relabel either image as the other's scale.
Both native image and following two reference images were opened this audit.
Current native image and Reference1reopened after dimension repair;Reference1
SHA independently rechecked. Previouse47.../feedb157...is retained historical
pre-dimension evidence,not replaced bytes or current Cloud proof. New observer-
only PDF changes do not rebind later generated ZIPs to this native image.

Vault A401comment requests at least80%visible detail,not just stacked boxes.
Reference1 `Pasted image 20260930225939.png`,SHA
f7f477fe117de909ec966eb65d517b0f420135cbb527f521de986f9d47b0b1a2.
Reference2 `Pasted image 20260930225858.png`,SHA
3bb1bfbeb3ae07df8cc9b32cff906c566df317067230bb27646ff6e1d1fc1035.
Use Reference2for composition only:blur prevents reading its numeric details.
The first reference depicts a DIFFERENT house. No copied dimensions,roof shape,
window/column position,material or ornament becomes runtime source truth.

Canonical contracts:current Phase28SPEC/CONTEXT/28I-PLAN;closure plan6.7.1,
6.7.3,D-ELEV/D-OPEN/D-ROOF;D9facade RCA/review packet;D2floor RCA;IngeTrazo
policy and `phase28i-reference/INGETRAZO_2D_REGION_REGISTER_20261004.json`.
IngeTrazo cap/arch examples guide line hierarchy/dimension/level treatment,
not new residential shapes. Imported GPL reference is not runtime code.

## Reviewer-Owned Reference Locators

Normalized top-left image coordinates below are visual locators,NOT metres,
paper mm or measurements. Original reference-byte hashes above bind them.

|Locator|Reference|Region bounds x0,y0,x1,y1|Visible feature|
|---|---|---|---|
|R1-TL|1|0.02,0.09,0.52,0.47|Roof courses/fascia,openings/recess,wall finish,levels,lower dimension/grid bands|
|R1-TR|1|0.52,0.09,0.99,0.47|Side roof covering/eave,window datum,external dimension/grid bands|
|R1-BL|1|0.02,0.55,0.52,0.94|Repeated windows with frames/glazing,roof cover,levels and external chains|
|R1-BR|1|0.52,0.55,0.99,0.94|Small hosted openings,roof cover,floor/roof datum and external chains|
|R2-FACES|2|0.03,0.05,0.62,0.60|Four-face composition and level/grid bands;fine values unreadable|
|R2-SCHEDULE|2|0.63,0.05,0.96,0.84|Related opening type schedule belongs to A601,not duplicated as false A401content|

## Per-Face Visible Checkpoint

Each direction is a separate mandatory predicate. A pass on EAST cannot hide
missing NORTH/SOUTHfeatures. VISIBLE means observed graphic only;LOCAL_PROVEN
requires the separately listed exact-source check and is not Cloud acceptance.

|Feature family / each face|SOUTH|NORTH|WEST|EAST|Evidence / remaining requirement|
|---|---|---|---|---|---|
|Source depth-visible wall faces|LOCAL_PROVEN|LOCAL_PROVEN|LOCAL_PROVEN|LOCAL_PROVEN|D9actual source RED/reader/CAD-PDF geometry/native;not full solid HLR|
|Complete floor/storey joining|SOURCE_GAP|SOURCE_GAP|SOURCE_GAP|SOURCE_GAP|Two floor plate outlines absent;150mm thickness exists;do not bbox-fill200mm storey gaps|
|Hosted visible aperture/frame/pane notation|APPLICABILITY_OPEN|VISIBLE|VISIBLE|VISIBLE|SOUTHstair_passage warning is pending RCA;others require complete per-instance source/profile verification,not visual counting alone|
|Roof silhouette/eave/fascia|VISIBLE|VISIBLE|VISIBLE|VISIBLE|Existing solved roof/trim;soffit/fixings/structure source not fully provided|
|Roof covering on visible positive-area roof faces|SOURCE_PREDICATE|SOURCE_PREDICATE|VISIBLE|VISIBLE|Metal-seam lines on WEST/EAST;gable-end triangle is not automatically an exposed roof surface to hatch|
|FFL labels/datum symbols|VISIBLE|VISIBLE|VISIBLE|VISIBLE|L1+0.000m,L2+3.000m from frozen source;roof/eave level bands still need applicable source checks|
|External overall/sub dimensions|PARTIAL_PROVEN|PARTIAL_PROVEN|PARTIAL_PROVEN|PARTIAL_PROVEN|Three real native source dimensions per face:wall span8500or12660,height5800,FFL3000;actual1:150native/reader proof. Per-opening/subchains/roof datums remain incomplete|
|Coordinated grid/reference bands|MISSING_SOURCE|MISSING_SOURCE|MISSING_SOURCE|MISSING_SOURCE|DXFFloorInput/composition has no sourced grid;existing plan bbox/midpoint grid is NOT structural column truth|
|Material/type callouts and resolvable detail links|INCOMPLETE|INCOMPLETE|INCOMPLETE|INCOMPLETE|No complete per-face source material/opening-type/detail callout set in image|

## Drawing Recipes And Independent Negative Controls

|Feature ID expanded per direction|Source / recipe / paper contract|Independent failure and expected diagnosis|
|---|---|---|
|A401-{DIR}-VISIBLE-FACE|Exact frozen wall endpoint/level/height and depth;D-ELEV;keep common model origin and measured physical viewport|Delete/move/duplicate/white/nonplot/freeze visible contour -> view/wall/handle/span failure;existing D9actual tests cover supported wall convention|
|A401-{DIR}-APERTURE-{ID}|Actual host/position/width/height/sill and assembly profile only;D-OPEN;clip to visible region|Missing/wrong-host/one-face width mismatch/extra physical frame -> opening ID and exact coordinate discrepancy;unknown intent is not exemption|
|A401-{DIR}-ROOF-{FACE}|Validated solved roof face/material/trim;D-ROOF;course direction/clipped covering,distinct outline weight|Erase hatch while keeping tag,wrong material/seam axis,overflow edge or invented hip -> named roof face/edge mismatch|
|A401-{DIR}-FFL-{FLOOR}|Frozen level_z_mm;metres formatted from mm,datum and separated readable landing|Alter label independently from geometry or scale bar -> floor ID/value/paper transform failure|
|A401-{DIR}-DIM-{SOURCE-ENDPOINTS}|Projected source endpoints/heights,not pixel/Ref widths;reuse native DIMENSION and dim_source_map/dim_id;existing D-TEXT/D-ELEV physical text/spacing minimums|Remove/change/double-scale dim,or collide with FFL/roof/name -> source IDs/dim_id/expected mm/paper bounds failure;not mere marker count|
|A401-{DIR}-GRID-{SOURCE-AXIS}|Only a coordinated frozen design/reference axis;explicitly label preliminary drafting datum if not an engineered column grid|Axis absent from authoritative model or inconsistent across front/side/plan -> source gap;never fabricate column centre from bbox midpoint|
|A401-{DIR}-MATERIAL-{SOURCE}|Source-bound selected wall/roof/opening finish/type/status;graphic recess tone is not physical depth or BOQ|Missing/wrong source tag,unsupported finish or unresolved target detail sheet -> named material/type/reference error|
|A401-{DIR}-STOREY-{FLOOR}|Versioned complete floor plate source with voids/holes;D2pending;keep source thickness/quantity/review status|Fill stair void,invent slab extent,alter frozen old snapshot/quantity -> hard fail;warning does not count as complete geometry|

No arbitrary new annotation sizes,solid depths or numeric tolerances are
authorized by this audit. Use existing approved paper contracts;enlarge or
split layout rather than shrink text/change geometry to fit. Name/dimension
leaders stay distinct and must not obscure scale/numerals. Reference roof/
finish styles are conditional on actual source,not an excuse to decorate.

## Acceptance Still Open

Current rendering functions inspected:
`dxf_section_elevation_views.py::draw_elevation_views`,
`elevation_generator.py::_draw_facade`,and
`cad_truth_gate.py::_verify_elevation_opening_projection`/joinery.
CAD/PDF elevation producers now provide source wall-span/height/adjacent-FFL
dimensions;actual native image/scale and source/cache readback are local proof.
Product PDF now has independent line/extension/arrow/numeral/paint checks,
20valid controls and145normal-generator/CI-relatedPASS,not full/native/Cloud
or all-variation acceptance. Per-opening/subchains,source-grid and material/
detail-callout bands remain incomplete. Full CAD green alone CANNOT prove
these missing details or a per-Ref80percentage.

Next after current full execution:promote remaining source-backed per-opening/
roof-datum/material/reference checks into genuine RED before renderer repair;
resolve passage applicability without invented joinery;upstream D2floor
source decision remains separate. Finish per-instance/native proof,then actual
API/exact-SHA CI/Cloud/download parity. No computed Ref80score yet;do not infer
a percentage from row counts,semantic marker density or drafting100.
