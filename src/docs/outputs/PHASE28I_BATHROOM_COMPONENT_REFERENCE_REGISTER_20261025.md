# Phase28I Bathroom Component Reference Register

Status:INSPECTED_REFERENCE_AND_OWNER_MAP,NOT_IMPLEMENTATION_OR_ACCEPTANCE.
Parent:PHASE28I_BATHROOM_REFERENCE_DETAIL_ADDENDUM_20261025.md B1-B10.
Both exact pinned images and current source owners inspected before this map.

## Reference Regions

Pixel boxes locate visible content,not engineering dimensions. SD-REF-01 image
1465x1020:PLANS=(190,40,1060,365),SECTIONS=(80,390,1300,740),KEY=(25,758,440,1018),
INSTALLATION=(443,758,1345,1018). SD-REF-02 image1491x1055:PRIMARY=(14,114,710,648),
SECONDARY=(716,114,1084,648),ISOMETRIC=(1093,114,1477,378),CAD_INSET=(1093,386,1477,648),
FACTS_OPTIONS=(14,662,710,869),QUANTITY_TABLE=(718,662,1477,1024).
Exact paths/hashes in parent contract;no fabricated reference crops.

## Actual Owners / Paper Contract

Source:immutable drawing_set_model composition and GeneratorInput Room/wall/
opening/fixture/route/profile data. Existing contours:resolve_fixture_presentation
and draw_fixture_contours in sanitary_fixture_presentation.py. Existing detail:
discipline_dxf_package._wet_room_detail_source/_wet_room_fixture_paper_callouts;
cad_package_contract dynamic P-7xx. Preserve P401/P601/P602 links and identities.
Current layer ink from drawing_conventions:A-WALL0.50mm,P-FIXT/P-ANNO0.18mm,
CW0.25mm,HW/SAN0.35mm,vent0.25mm DASHED2. Wall poche is fill,not hairline proof.
Model units mm;paper mm. Current detail1:25,Ref example1:50:do not relabel.
Names3mm/references2.5mm minimum;actual dimensions keep dim_id/source-map chain.

## Visible Component Contract

Existing means code found,not Ref/native/live acceptance. Each applicable row
requires per-instance evidence and remove/change mutation before closure.

|ID|Ref / visible item|Source-owned recipe and current scope|Independent failure criterion|
|---|---|---|---|
|BC01|PLANS WC bowl|Actual width/depth/rotation;existing bowl_outer closed bulged contour x[-.5,.5],y[-.5,.25]|WC_OUTER_RIM:missing/open/wrong envelope|
|BC02|PLANS WC seat|Same profile;seat_inner closed curve x[-.36,.36],y[-.38,.15]|WC_INNER_SEAT:missing/outer containment/curve drift|
|BC03|PLANS WC tank/flush|cistern x[-.5,.5],y[.25,.5],flush_mark;rotate with bowl|WC_TANK_ORIENTATION:missing/tank-bowl rotation mismatch|
|BC04|PLANS basin rim/bowl|Actual single-bowl profile;existing rim_outer/bowl_inner curved closed contours|BASIN_RIM:distinct contained contours/actual owner envelope|
|BC05|PLANS faucet|Existing tap_stem/tap_handle joined at profile coordinates;not physical outlet proof|BASIN_FAUCET_SYMBOL:missing/joint gap/rotation drift|
|BC06|PLANS shower|Selected footprint,tray/arm/head ARC/3spray strokes share source anchor|SHOWER_PLAN_PART:each part,exact bounds/orientation|
|BC07|PLANS FD grille|Selected drain footprint;frame plus4grille strokes,not a WC box|DRAIN_GRILLE:closed frame/strokes inside/missing stroke|
|BC08|PLANS kitchen sink if used|Actual kitchen_sink rim/bowl/tap/sink_rim_mark;not added to bathroom automatically|FIXTURE_APPLICABILITY:inventory/type/location agree|
|BC09|PLANS cut wall|Actual wall faces/thickness and opening voids;closed clipped poche|WALL_CUT_VOID:missing face/hatch crosses opening|
|BC10|PLANS door|Actual host,width,hinge,leaf/swing radius;existing building context|DOOR_HOST_SWEEP:host/width/sweep/fixture clearance|
|BC11|PLANS window/shaft|Actual modeled frame/shaft only;no shaft inferred from Ref|WINDOW_SHAFT_SOURCE:absent source stays gap|
|BC12|PLANS tile joints|NEW explicit floor finish surface/module/origin/rotation/void contract;not ceiling grid|FLOOR_TILE_SOURCE:unknown module/no clipping|
|BC13|PLANS slope arrow|NEW floor-gradient/drain identity source;route slope is not floor slope|FLOOR_SLOPE_TARGET:gradient/target/value disagree|
|BC14|PLANS dimensions|Actual overall/chained room/opening/fixture offsets;native DIMENSION/source map|BATH_DIMENSION_PARITY:measured sum/value/scale drift|
|BC15|PLANS section marks|NEW stable room/wall cut-plane IDs and real target views|BATH_SECTION_LINK:missing/duplicate/dangling view|
|BC16|SECTIONS WC front/side|NEW shared vertical body/seat/tank profile;never derive height from footprint|WC_VERTICAL_SOURCE:missing height/plan-front-side mismatch|
|BC17|SECTIONS basin/trap|NEW mounting datum,body/rim/trap and actual connection source|BASIN_TRAP_SOURCE:marker circle is not physical port|
|BC18|SECTIONS shower fittings|NEW head/handset/valve/riser profile and mounting datum|SHOWER_INSTALLATION_SOURCE:photo height not authoritative|
|BC19|SECTIONS wall tile|NEW wall finish extents/module/height/origin minus actual openings|WALL_TILE_OPENING_CLIP:course drift/hatch over void|
|BC20|SECTIONS openings|Same opening width/height/sill/frame profile as plan and other views|OPENING_VIEW_PARITY:no independent copied dimensions|
|BC21|SECTIONS slab/ceiling|Actual slab/floor datum/explicit ceiling source;cut versus projected ink|BATH_VERTICAL_DATUM:unknown vertical source stays gap|
|BC22|SECTIONS level tags|Actual project datum+source offsets;not Ref+0.50/+2.90|BATH_LEVEL_VALUE:read printed value against source|
|BC23|KEY code/type/count|Existing P601 applicable fixture IDs,rooms/floors/counts|FIXTURE_KEY_INVENTORY:extra/missing/double count|
|BC24|KEY accessories|Actual mirror/rail/soap/accessory selection only;otherwise separate proposed option|ACCESSORY_SOURCE:unmodeled item in actual CAD/BOQ|
|BC25|INSTALLATION silhouettes|NEW actual used fixture front/side profiles with source/catalog status|INSTALLATION_PROFILE_PART:recognizable without name|
|BC26|INSTALLATION dimensions|NEW mounting profile/standard selection/provenance and datum;witness actual points|MOUNTING_DIMENSION_SOURCE:unknown value blocks approval|
|BC27|Routes|Actual vertices/system/diameter/slope/fixture ports;existing narrower route engine|BATH_ROUTE_TOPOLOGY:leader mistaken for pipe/wrong connection|
|BC28|Quantity/materials|Actual fixture IDs;owned finish surface area minus voids,not repeated per view|BATH_QUANTITY_BASIS:unsupported area or duplicate count|
|BC29|PRIMARY/SECONDARY3D|NEW actual renders of same room/fixture/finish/profile model;not lookalike images|BATH_RENDER_SOURCE:missing vertical data/inventory mismatch|
|BC30|ISOMETRIC3D|NEW same model with display-only cutaway/camera;source walls/quantities unchanged|BATH_CAMERA_SOURCE_PARITY:camera alters model/quantity|
|BC31|CAD_INSET|NEW presentation uses actual delivered plan/section bytes and links|BATH_INSET_LINEAGE:Ref substituted/wrong source/scale caption|
|BC32|FACTS/OPTIONS/TABLE|NEW actual area/dimensions/equipment/material/unit/quantity;options separate;unsupported prices NOT_PRICED|BATH_TABLE_SOURCE:null price reported as verified zero|

## Source Gaps Are Work, Not Exemptions

Current presentation has width/depth/rotation/profile and explicit physical
host/outlet gaps. No inspected vertical body/mounting source. Floor/wall tile
modules/heights,floor gradients,accessories and bathroom section planes are not
proven existing properties. Do not invent API/field names or silently activate
renderer defaults. Before those rows,lock a versioned source contract with
status and selected spec/run identity,then RED absent/invalid/supplied data.
Reuse existing sources;any new preliminary design profile must be explicit,
versioned,disclosed/recalculated,not manufacturer/as-built/engineer approval.

Missing source/features stay NEEDS_SOURCE/NEEDS_IMPLEMENTATION in applicable
Ref contract. Do not remove them from>=80%denominator because unimplemented.
Genuinely inapplicable needs an actual inventory reason,egno selected bathtub,
not renderer lacks support. Exact scale/source/readability are100%hard gates,
not part of80%allowance. Counts or this register do not prove delivery.

## Implementation Sequence / Evidence

1. Finish per-instance source gap inventory from this B1 owner map.
2. Extend existing wet-room plan/source dimensions and explicit finish surfaces;
   preserve P-7xx IDs/1:25 truth and fixed neighboring-source crop ownership.
3. Lock vertical profile/section source;shared B3/B4 geometry,not shadow copies
   of dimensions. Add actual sections/installation strip and link each cut.
4. Bind B5/B6/P601/P602 and quantity basis to same source;B7 actual3D only from
   that model. Keep proposed decoration separate from actual quantities.
5. Independent DXF/PDF/native per-component mutations must name sheet,Room,
   fixture/component,source path,expected/actual value and paper clearance.
6. Actual local and exact-SHA CI/live downloaded files;printed2.5/3mm glyphs,
   physical scale/source IDs/nonblank3D. No mock/stub/status200-only/skip/xfail.

Pinned IngeTrazo core/dimension.py reviewed for actual transformed-geometry
measurement/anchoring principle. No GPL code copied or runtime imported;
SCAFFOLD units remain mm,not upstream metres. This is detailed planning input,
NOT a claim all32components or bathroom B1-B10 are delivered.
