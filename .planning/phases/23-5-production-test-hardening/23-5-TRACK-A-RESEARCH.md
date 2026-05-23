# Phase 23.5 — Track A Research: LOD 300 Crosscheck Matrix

**Author:** DeepSeek Coder (researcher)  
**Date:** 2026-05-23  
**Task:** Crosscheck the LOD 300 Document Detail Specification against the current codebase.  
**Scope:** All 22 documents (A1–A7, C1–C4, E1–E5, S1–S3, X1–X3)  
**Commitment:** Research only — zero code written, zero source files edited.

---

## 1. Executive Summary

After reading 27 files (2 spec files, 7 reference docs, 15 generator source files, 3 model files), the following picture emerges:

### Registry Reality

The current `exports.py` registry exposes **16 document codes**. The LOD 300 spec demands **22 documents**. The gap is 6 missing and several shallow.

### Classification Summary

| Status | Count | Documents |
|--------|-------|-----------|
| **NO_CHANGE_REQUIRED** | 1 | X1 (Owner Summary — already LOD 200 per spec intent) |
| **ENRICH** | 8 | A1, A5, C1, C2, C3, E1, E2, S2, S3 |
| **MISSING** | 6 | A2, A6, A7, E4, X2, X3 |
| **GAP** | 4 | A3, A4, E3, C4 |
| **FUTURE** | 2 | C4 (plan layout), S1 (routed geometry) |

### Key Finding

**The largest single unblock** is the Opening Model (doors/windows with wall placement). This single DB gap blocks:
- A1: real door/window symbols at correct positions (currently schematic only)
- A3: per-instance door schedule (type+count is possible now = TIER 1)
- A4: per-instance window schedule (same as A3)
- A2: elevation opening positions on each facade
- A6: true wall-face sections

**Second unblock:** Civil calculator must emit structured member design (beam/column/slab tables). This is TIER 2 (calculator logic, no DB change) and unlocks the core "balance fix" the Detail Spec targets.

**Third unblock:** Electrical calculator must emit expanded circuit fields (pole, IC, conduit, feeder, phase assignment). Also TIER 2.

---

## 2. Complete 22-Document Crosscheck Matrix

### 2.1 Architecture Documents

| Doc | Spec Code | Generator Exists? | Generator File | LOD Level | Spec § Requirements Met | Missing Elements | Data Available? | Classification |
|-----|-----------|-------------------|----------------|-----------|------------------------|-----------------|-----------------|----------------|
| **A1** | FLR-PLAN-PDF/FLR-PLAN-DXF | YES | `floor_plan_pdf_generator.py`, `dxf_generator.py` | 200–250 | Room rectangles + labels + area + FFL + north arrow + scale bar + legend (PDF) + dimension strings (per room) + grid lines + title block + audit tag + PRELIMINARY watermark | Wall hatch/poché (fabricated outlines, not two-face walls), Door/window symbols with swing+tag (no wall placement data), Fixtures in wet rooms (no placement within room), Furniture schematic (no placement model), Section markers (A-A, B-B) referencing A6 (no section line model), Overall + opening dimension chains (only room W×L dimensions) | DB has room width_m/length_m/area_sqm/room_type. No wall centerline/thickness, no opening placement, no fixture placement. | **ENRICH** |
| **A2** | *(missing)* | NO | — | N/A | Building outline + 4 elevations with FFL lines + windows/doors on each face + roof profile + height dimensions + material notes | Everything — no elevation generator exists at all | DB has floor_count × floor_height for massing. No wall-face opening mapping, no roof model, no orientation-aware facade logic. | **MISSING** |
| **A3** | *(BOQ-DW partial)* | PARTIAL via BOQ-DW | `boq_generator.py` (BOQ-DW) | 100–200 | Type-based door schedule: ID, Type, W×H, Material, Frame, Hardware, Fire rating, Location (rooms), Quantity | Per-instance IDs with wall placement positions (needs Opening model). Current BOQ-DW is a quantity-based BOQ form, not a structured schedule. Location info (which rooms) is not populated — BOQ-DW has no room-adjacency logic. | `RoomElement` has `element_type='door'` with `quantity` and `catalog_ref` but NO wall position. Room adjacency is derivable from room boundary proximity (TIER 2). | **GAP** |
| **A4** | *(BOQ-DW partial)* | PARTIAL via BOQ-DW | `boq_generator.py` (BOQ-DW) | 100–200 | Same as A3 — type-based window schedule with ID, Type, W×H, Sill, Head, Glass, Frame, Location, Quantity | Same gap as A3: BOQ-DW is quantity-based, not a structured schedule. No sill/head height data, no glass type data per window instance. | Same constraints as A3. Window dimensions can be defaulted per BIM Convention §11 (TIER 1). | **GAP** |
| **A5** | BOQ-ARCH | YES | `boq_generator.py` (BOQ-ARCH) | 200 | Trade section grouping (Earthwork/Concrete/...), quantities with traces, real prices, summary sheet, Thai labels, grand total | Section grouping exists but is flat (not CSI-like hierarchical). Trace column works when quantity_traces present. Prices may be 0 (document as "no price book entry"). Missing: Cover sheet, _metadata hidden sheet, Summary sheet with subtotals, proper Tab colors per Layout Spec §2.1. Thai labels risk mojibake (known bug). | Fully TIER 1: all data in `boq_items[]` with `section`, `quantity_trace`, discipline filtering. | **ENRICH** |
| **A6** | *(missing)* | NO | — | N/A | Sections A-A + B-B with FFL labels, ceiling heights, wall thickness, floor build-up, roof structure, foundation cross-section, ground line, dimension chain, material annotations, title block + scale + audit tag | Everything — no generator exists. Requires wall/floor/roof assembly model + section cut plane geometry. | DB has floor stack with z-coordinates from Floor model. No wall height/thickness, no section cut model, no roof structure. | **MISSING** |
| **A7** | *(missing)* | NO | — | N/A | Roof outline + type + ridge/hip/valley lines + slope arrows + downspouts + gutter + drainage + material + solar zone + north arrow + scale + title block | Everything — no generator exists. Requires roof model (type, pitch, ridge/valley geometry, drainage). | DB has no roof model. `has_solar` boolean and `calc_results["solar"].roof_area` are available for solar zone support. `has_solar` flag exists in GeneratorInput. | **MISSING** |

### 2.2 Civil/Structural Documents

| Doc | Spec Code | Generator Exists? | Generator File | LOD Level | Spec § Requirements Met | Missing Elements | Data Available? | Classification |
|-----|-----------|-------------------|----------------|-----------|------------------------|-----------------|-----------------|----------------|
| **C1** | STR-CALC | YES | `structural_calc_generator.py` | 200–250 | §A Materials (concrete grade, rebar grade from defaults) ✓, §B Loads (DL per element, LL per room type) ✓, §F Foundation summary (footing size from load calc) ✓, formulas shown (step-by-step) ✓, code references cited (มยผ., มอก.) ✓, PRELIMINARY watermark ✓ | §C Beam Design table (NO beam design at all — loads computed but no member sizing), §D Column Design table (column count derived but NO per-column design with rebar), §E Slab Design table (slab thickness from dead load but NO per-slab reinforcement), §G Load Combinations (only 2 combos shown: 1.4DL and 1.2DL+1.6LL, not all 6 U1-U6), sample derivations for critical member (not done), deflection/slenderness/stirrup checks (not done), engineer signoff placeholder (missing) | `civil.calc_results` has slab_dead_load, room_live_loads, total_live_load, floor_load_combination_kn, footing info, water_tank_load. No per-beam/column/slab design — this is a calculator OUTPUT change, NOT a DB change (TIER 2). | **ENRICH** |
| **C2** | REBAR-SCHEDULE | YES | `schedule_generator.py` (REBAR-SCHEDULE) | 200 | Footing rebar rows present (footing-count based estimates) ✓, Bending shapes mentioned ✓, Total steel weight computed ✓, Grade column ✓ | Beam/column rebar rows are ESTIMATED from footing area, not derived from actual member design. No per-member bending schedule (shape codes, bar marks). No cross-reference to C1 member count. Rebar items are hardcoded (8 rows) rather than data-driven. | `civil.calc_results.footing` has `required_area_m2`. No per-beam/column design data yet. Will inherit from C1 ENRICH output (linked TIER 2). | **ENRICH** |
| **C3** | *(partial in civil calc)* | NO dedicated doc | — (data exists in civil calc_results) | 100 | U1-U6 load combinations per code + worst-case identification + reference standard citation | No dedicated document. `floor_load_combination_kn` exists but only provides a single combined value, NOT the 6 explicit LRFD combos. Current STR-CALC shows only 2 combos (U1=1.4DL, U2=1.2DL+1.6LL). No per-member governing combo. No worst-case envelope. | `civil.calc_results` has DL and LL values from which all 6 combos CAN be derived (standard math — TIER 2). | **ENRICH** |
| **C4** | *(missing geometry source)* | NO dedicated doc for plan | — | 100–200 | Footing sizes ✓ (from `civil.calc_results.footing`), Soil assumption ✓ (default Bangkok clay), Bearing capacity ✓, Engineer notes (not in current code) | Footing schedule table (not rendered in any current doc). Foundation PLAN layout (no grid/column geometry). Grade beam routing (no geometry model). Column position markers (no grid model). Pile schedule (no pile model). Cross-section detail (not drawn). | `civil.calc_results.footing` has required_area_m2. No structural_grid/column/footing geometry in DB. Foundation schedule data is TIER 1. Plan layout is TIER 3. | **GAP** *(schedule yes, plan no)* |

### 2.3 Electrical Documents

| Doc | Spec Code | Generator Exists? | Generator File | LOD Level | Spec § Requirements Met | Missing Elements | Data Available? | Classification |
|-----|-----------|-------------------|----------------|-----------|------------------------|-----------------|-----------------|----------------|
| **E1** | SLD | YES | `sld_generator.py` | 200 | Circuits listed with MCB rating + wire size ✓, Main breaker value ✓, Connected/demand load ✓, Equipment schedule ✓, Solar/EV tie-in (conditional) ✓, PRELIMINARY ✓, Load summary ✓ | Diagram is **prose text** (`"Meter → Main DB → ..."`) NOT a true single-line diagram with boxes + lines. Missing: Service entrance with meter symbol, Grounding/bonding (partial in earthing calc), Feeder sizing for sub-panels (not computed), Cable type per circuit (wire_mm2 available but cable type not stored), Equipotential bonding, Phase/voltage declaration integrated into diagram, On-diagram panel schedule (table is separate). | `electrical.circuits[]` has name, type, power_w, current_a, wire_mm2, mcb_a. Electrical calc has main_breaker_a, total_connected/demand_w, spare_capacity_pct. Solar calc has pv_kw, panel_count. No grounding/bonding model in output. | **ENRICH** |
| **E2** | LOAD-SCHEDULE | YES | `schedule_generator.py` (LOAD-SCHEDULE) | 200 | 8 base columns: Circuit, Description, Type, Power(W), Current(A), Wire(mm²), MCB(A), Util(%) ✓, Main breaker row ✓, Category subtotals derivable from circuit.type | Spec wants 18+ column panel-grade schedule. Missing: Service type determination (1φ vs 3φ) — currently always labeled "1 Ph" without dynamic split, Phase assignment column (L1/L2/L3) — not computed, Phase balance table (3φ only) — not computed, NO POLE — not computed, CB TYPE — not computed, IC >= — not computed, WIRE TYPE — not computed, CONDUIT SIZE/TYPE — not computed, CONNECTED LOAD VA — currently Power(W) approximates PF=1, Feeder cable — not computed. Phase split is a TIER 2 calculator change. | `electrical.circuits[]` provides power_w, current_a. total_demand_w available. Total connected load > threshold → can derive 3φ recommendation. Voltage drop stays @future (no route length per circuit). | **ENRICH** |
| **E3** | *(missing)* | NO dedicated doc | — | 100 | Fixture COUNT per room is derivable (TIER 1) → e.g., 1 downlight per non-storage room | Lighting RCP drawing with: Light fixtures per room (≥1) with positions/type tag, Fixture schedule with wattage/lumens/mounting, Switch locations + types, Switch-to-fixture associations, Ceiling height per room, Emergency/exit lighting, Legend + north + scale + title block. | DB has no ceiling grid model, no device placement model, no switch/circuit association. `room_elements` with `element_type='light_fixture'` exists as quantity-only. `electrical_loads` has lighting loads per room but NO positions. | **GAP** *(count schedule possible, plan requires placement model)* |
| **E4** | *(missing)* | NO | — | N/A | Outlet types (general, GFCI, dedicated, floor) per code min, GFCI in wet areas, Mounting heights, Code-compliant spacing, Legend + north + scale + title block | Everything — no receptacle plan generator. Outlet COUNT is derivable (code-minimum per room type) but POSITIONED plan needs device placement model. GFCI-in-wet-area rule derivable from room_type (TIER 1 for count/schedule). | DB has no device placement model. Same as E3: `room_elements` with `element_type='outlet'` quantity-only. | **FUTURE** |
| **E5** | AUTOLISP | YES | `autolisp_generator.py` | 150–200 | Script compiles without error ✓, Correct layers per BIM Convention (CANONICAL_LAYER_SPECS used) ✓, Room geometry drawn ✓, Room labels on correct layer (A-ROOM-NAME) ✓, Dimension lines on correct layer (A-DIMS) ✓, XDATA for round-trip ✓, Header comment with audit info ✓, Idempotent design (commands can be re-run) ✓ | LOD 300 spec wants: Script that when run produces LOD 300 drawing with dimensions (currently room W×L only, not opening dimensions), block insertions (doors/windows/fixtures — not created), paper-space title block + scale bar (not created), sets up all convention layers + linetypes + text styles (missing CENTER linetype setup and many civil/electrical layers). Current layout places rooms side-by-side (`x = idx * (w + 0.2)`) which is purely schematic, not architectural floor plan layout. | Inherits A1 limitations: no wall face data, no opening placement. Room boxes are schematic relative layout. | **ENRICH** |

### 2.4 Sanitary Documents

| Doc | Spec Code | Generator Exists? | Generator File | LOD Level | Spec § Requirements Met | Missing Elements | Data Available? | Classification |
|-----|-----------|-------------------|----------------|-----------|------------------------|-----------------|-----------------|----------------|
| **S1** | PIPE-LAYOUT | YES | `pipe_layout_generator.py` | 150 | Fixture list displayed ✓, North arrow ✓, Scale bar ✓, System summary (fixture count, DFU, demand) ✓, Schematic zone boxes ✓, Legend (cold water + waste/vent) ✓, PRELIMINARY watermark ✓, Disclaimer ✓, Audit tag ✓ | Spec wants 5-section layout: §1 Cold water supply plan (pipe diameters labeled, material, shut-off valves, pressure zones) — current shows only schematic lines, §2 Hot water supply (not shown — no hot water calc), §3 Drainage/Waste plan (slope direction+ratio, cleanouts, floor drains, sewer connection — none present), §4 Vent plan (not shown), §5 Riser diagram (vertical schematic by floor — not present). Current layout draws FIXED zones (2F Bathroom, 1F Bathroom, Kitchen, Water Tank, Septic Tank) at hardcoded pixel positions — NOT from model data. Pipe lines are hardcoded coordinates. No pipe diameters. No slope annotations. | `sanitary.calc_results` has wsfu, dfu_total, fixture_count, daily_demand_l. No pipe routing model, no riser schematic. Schematic system separation (cold/hot/drain/vent) is derivable from fixture types (TIER 2). Routed geometry is TIER 3. | **ENRICH** |
| **S2** | FIXTURE-SCHEDULE | YES | `schedule_generator.py` (FIXTURE-SCHEDULE) | 200 | Fixture list present ✓, Room name column ✓, Quantity ✓, WSFU column ✓, DFU column ✓, Per-fixture WSFU/DFU values (hardcoded fallback) ✓ | Missing: ID/tag column (no per-fixture ID), Trap size column, Supply connection size column, Brand/spec placeholder column, Hot water WSFU column (for hot water calc), Total WSFU/DFU summary row, Per-fixture type breakdown (current fixture list is aggregated, not per-instance), Source/reference column. WSFU/DFU values are hardcoded defaults (not from standard table lookup). No per-room fixture assignment (grouped by room, then fixture type). | `sanitary.calc_results.wsfu` dict provides fixture types with quantities. No plumbing_fixture model with per-fixture specs (trap size, connection). WSFU/DFU standard values are in BIM Convention — can be added as constants (TIER 1). | **ENRICH** |
| **S3** | PUMP-CALC | YES | `pump_calc_generator.py` | 200–250 | §A Demand calc (from daily demand or occupant-derived) ✓, §B Tank sizing (derived or from calc) ✓, §C Pump sizing with head calc + power calc ✓, Formulas shown (Darcy-Weisbach equation) ✓, Code references (วสท.) ✓, Pipe sizing summary ✓ | §A Demand: Hunter's curve / วสท. method not shown — uses simple occupant×200 L/day. Peak demand (gpm/lpm) using Hunter's curve not implemented. §B Tank: 1.5-day storage factor assumed; underground vs overhead decision not made. §C Pump: head friction assumed at 15% of static head (documented but not computed from actual pipe length/fittings). Pump selection (HP/kW conversion) done but no commercial model selection. §D Drainage check: total DFU shown in S1 but NOT connected back to pipe sizing here. §E Hot water sizing: NOT implemented. Pressure tank sizing: not done. | `sanitary.calc_results` has daily_demand_l, tank_size, pump_power_w, wsfu, dfu_total. Building height derived from floor stack. Room count available. Head derivation is TIER 2 (improve calculation, add hot water). | **ENRICH** |

### 2.5 Cross-Discipline Documents

| Doc | Spec Code | Generator Exists? | Generator File | LOD Level | Spec § Requirements Met | Missing Elements | Data Available? | Classification |
|-----|-----------|-------------------|----------------|-----------|------------------------|-----------------|-----------------|----------------|
| **X1** | OWNER-SUMMARY | YES | `owner_summary_generator.py` | 200 (intentional) | Cover page with project info ✓, Key metrics (GFA, rooms, floors, estimated cost) ✓, Discipline summaries ✓, Cost breakdown ✓, Solar ROI section (conditional) ✓, EV charger info (conditional) ✓, Disclaimer ✓, PRELIMINARY watermark ✓ | Spec wants: Table of contents page (missing), Document list (all 22 docs with status — X1 currently shows discipline metrics, not doc list), Drawing thumbnails (optional — not done), Engineer review status block (missing), Next steps for owner (missing). Current structure is good for LOD 200. Low priority to enrich — spec says LOD 200 is OK. | Fully TIER 1. All data in calc_results + boq_items + spec_json. | **NO_CHANGE_REQUIRED** *(LOD 200 acceptable per spec)* |
| **X2** | *(missing)* | NO | — | N/A | Per-discipline validation results (PASS/FAIL/WARNING/INFO), Standards referenced per rule, Cross-document consistency checks, LOD 300 completeness check per document, Element count verification (per §3 contract), Action items for engineer, Overall verdict, Audit tag | Everything — no validation report generator exists. No validation engine emits structured pass/fail. Cross-document checks (A1 room count = A6 sections, C1 columns = C4 footings, etc.) have no implementation. Element count verification has no counter logic. | `calc_results` available per discipline. BOQ data available. No validation engine. Cross-document consistency logic is a TIER 2 calculator task — logic only, no DB change. Element count verification is derived from (spec_values vs model_values). | **MISSING** |
| **X3** | *(missing)* | NO | — | N/A | Lot boundary with dimensions, Building footprint positioned, All 4 setbacks dimensioned + labeled, Setback compliance table (PASS/FAIL each), Driveway, Parking, North arrow, Adjacent properties, Utility connections, Drainage, FAR calculation, Building height note, Building Control Act reference, Scale + title block + audit tag | Everything — no site plan generator exists. Rectangular lot assumption is acceptable for MVP (TIER 2) but generator doesn't exist yet. | `spec_json` has `site.orientation` and `site.land_area`. Room boundary vertices for ground floor (for building footprint) are derivable from rooms[] w×l (TIER 2). SITE BOUNDARY IS NOT in DB (needs survey/deed model for TIER 3, rectangular assumption is TIER 2). | **MISSING** |

---

## 3. Missing Generators Analysis

### 3.1 A2 — Elevations (PDF)

| Aspect | Details |
|--------|---------|
| **Output format** | PDF (A3 landscape per Layout Spec §1.3) |
| **Data from model needed** | Building massing (floor_count × floor_height per occupant, or better: floor stack from Floor model), FFL levels (floor_number → derived height), Roof profile (needs roof model → MISSING), Windows/doors per face (needs Opening model → MISSING), Material defaults (spec_json or conventions) |
| **Data available in current schema** | `Floor.floor_number`, `Floor.name`. Room boundary vertices derivable from `Room.width_m/length_m`. `spec_json.site.orientation` for which face is front. |
| **What needs to be available for TIER 2** | Massing model (compute envelope from footprint + floor heights + roof assumption). Orientation-aware facade assignment (which rooms are on which face). This is computation, not schema. |
| **What needs schema change** | Opening model for window/door positions on facades. Roof model for profile. |
| **Classification** | **MISSING** — no generator exists. Massing-driven elevation (rectangular box with FFL lines) is reachable as TIER 2 with calculator work, but TIER 3 openings need Opening model. |

### 3.2 A6 — Building Sections (PDF)

| Aspect | Details |
|--------|---------|
| **Output format** | PDF (A3 landscape per Layout Spec §1.3), 2+ sheets (A-A + B-B) |
| **Data from model needed** | Wall segments with height/thickness (needs wall_segments model → MISSING), Floor slabs with thickness (derivable from Floor model + defaults), Roof structure (needs roof model → MISSING), Section cut line on A1 (needs section_line model → MISSING), FFL levels (derivable from Floor), Foundation cross-section (needs C4 geometry + footing model → MISSING), Ceiling heights (default from convention) |
| **Data available in current schema** | `Floor.floor_number`, `Floor.name`. Default slab thickness 150mm. Default ceiling height 2.70m. Default FFL per floor (z_top_mm concept). |
| **What needs schema change** | `wall_segments` table (from geometry runtime model handoff), `openings` table, `roof_planes` table, `section_line` table (or similar cut plane model). Footing geometry from `footings` table. |
| **Classification** | **MISSING** — no generator exists. A schematic stack diagram (floors as horizontal bands with FFL labels) is possible without schema changes (TIER 2). True LOD 300 section requires all geometry tables. |

### 3.3 A7 — Roof Plan (PDF)

| Aspect | Details |
|--------|---------|
| **Output format** | PDF (A3 landscape per Layout Spec §1.3) |
| **Data from model needed** | Roof outline (top floor footprint + eave offset, TIER 2), Roof type (brief or default "gable"), Ridge/valley/hip lines (needs roof model), Slope direction arrows + ratio, Downspout locations, Drainage flow, Solar zone (solar calc available), Material note, Skylight (if applicable) |
| **Data available in current schema** | Top floor room bounds (ground floor rooms projected up). `has_solar` flag. `calc_results["solar"].roof_area` for solar zone sizing. |
| **What needs schema change** | `roof_planes` and `roof_plane_boundary_vertices` tables (from geometry runtime model handoff). |
| **Classification** | **MISSING** — no generator exists. Footprint-only roof outline (without pitch/ridge/drainage) would be too schematic for LOD 300. |

### 3.4 C4 — Foundation Plan (PDF — PLAN VIEW)

| Aspect | Details |
|--------|---------|
| **Output format** | PDF (A3 landscape per Layout Spec §1.3) |
| **Data from model needed** | Footing schedule (data available in civil calc_results), Column grid (needs structural_grids model → MISSING), Column positions on grid (needs columns model → MISSING), Footing positions at column intersections (needs footings model → MISSING), Grade beam routing (needs geometry), Soil assumptions block (available as text), Engineer notes (available as text defaults) |
| **Data available in current schema** | `calc_results["civil"].footing` has `required_area_m2`, `soil_bearing_kpa`. Footing schedule data CAN be rendered (TIER 1). |
| **What needs schema change** | `structural_grids`, `columns`, `footings` tables (from geometry runtime model handoff). |
| **Classification** | **GAP** — foundation SCHEDULE (footing sizes + soil + notes) is TIER 1 and could be generated now as a table-only document. Foundation PLAN with positioned geometry is TIER 3. |

### 3.5 E3 — Lighting RCP (PDF)

| Aspect | Details |
|--------|---------|
| **Output format** | PDF (A3 landscape per Layout Spec §1.3) |
| **Data from model needed** | Room outline (available), Light fixture COUNT per room (derivable — TIER 1), Light fixture placements (needs device placement model → MISSING), Ceiling grid (needs model), Switch locations + circuit routing (needs model) |
| **Data available in current schema** | `rooms[]` with width/length/area. `room_elements` with `element_type='light_fixture'`, `quantity`. `electrical_loads` with lighting loads per room. |
| **What needs schema change** | `electrical_device_placements` table (from geometry runtime model handoff). |
| **Classification** | **GAP** — a lighting fixture COUNT/SCHEDULE is TIER 1. The RCP plan drawing is TIER 3. Spec defines E3 as a PLAN drawing, so it's GAP. |

### 3.6 E4 — Receptacle Plan (PDF)

| Aspect | Details |
|--------|---------|
| **Output format** | PDF (A3 landscape per Layout Spec §1.3) |
| **Data from model needed** | Outlet COUNT per room (code-minimum derivable, TIER 1), Outlet types (general/GFCI/dedicated — derivable from room_type, TIER 1), GFCI in wet areas (bathroom/kitchen/laundry → GFCI — derivable), Mounting heights (standard by type — TIER 1), Code-compliant spacing (wall-length-based heuristic — TIER 2), Outlet-to-circuit associations (available from calc_results). |
| **Data available in current schema** | `rooms[]` with `room_type`. Code minimums derivable. No device placement model. |
| **What needs schema change** | `electrical_device_placements` table (from geometry runtime model handoff). |
| **Classification** | **FUTURE** — a receptacle-count-per-room SCHEDULE is TIER 1. The positioned plan is TIER 3. Spec defines E4 as a plan drawing. |

### 3.7 X2 — Validation Report (PDF)

| Aspect | Details |
|--------|---------|
| **Output format** | PDF (A4 portrait per Layout Spec §1.3) |
| **Data from model needed** | Per-discipline validation rules (TIER 2 — needs rule engine), Cross-document consistency checks (TIER 2), Element count verification per §3 contract (TIER 2 — spec values vs model), Severity taxonomy (definition), Overall verdict, Audit tag |
| **Data available in current schema** | All calc_results per discipline, boq_items, room count, floor count, circuit count. The INPUT DATA exists. What's missing is the VALIDATION ENGINE that runs rules over it. |
| **What needs schema change** | No schema change — this is a calculator engine that reads existing data and emits PASS/FAIL/WARNING/INFO. |
| **Classification** | **MISSING** — no generator exists. This is a TIER 2 task (build validation engine, then build report renderer). |

### 3.8 X3 — Site Plan (PDF)

| Aspect | Details |
|--------|---------|
| **Output format** | PDF (A3 landscape per Layout Spec §1.3) |
| **Data from model needed** | Lot boundary (rectangular from land_area — TIER 2), Building footprint (ground floor room bounds — TIER 2), Setback dimensions (compute from lot vs building edges — TIER 2), Setback compliance table (Thai code comparison — TIER 2), Driveway (location from front orientation — TIER 2), North arrow (available), FAR calculation (derivable — TIER 2), Building height (from floor stack — TIER 1), Utility connections (schematic — TIER 2), Adjacent properties (schematic — TIER 2) |
| **Data available in current schema** | `spec_json.site.orientation`, `spec_json.site.land_area` (optional), ground floor room bounds derivable from rooms[]. `floor_count` available. Rectangular assumption documented. |
| **What needs schema change** | Real survey/deed boundary (TIER 3). For rectangular MVP, no schema change — computation only. |
| **Classification** | **MISSING** — no generator exists. Rectangular lot approach is TIER 2 (acceptable for MVP with explicit "assumed" annotation). Need generator implementation. |

---

## 4. Enrichment Analysis

### 4.1 A1 — Floor Plans

**Current code sections needing modification:**

| Code Area | What to add | Priority |
|-----------|-------------|----------|
| `drawing_conventions.py` | Add wall hatch pattern constants | MEDIUM |
| `dxf_generator.py` `_draw_room()` | Add wall hatch/poché (two-face walls not possible — add schematic fill instead) | MEDIUM |
| `floor_plan_pdf_generator.py` `_draw_room()` | Same as DXF — add room fill (already has ROOM_COLORS fill ✓) | LOW (already has fill) |
| `dxf_generator.py` | Add schematic door placement on shortest shared wall between rooms (rule-based, document as "schematic") | HIGH (moves from bare outline to useful plan) |
| `floor_plan_pdf_generator.py` | Same schematic door+window placement | HIGH |
| Both generators | Add dimension chains: overall building width/length + opening dimensions + room dimensions (currently room W×L only) | MEDIUM |
| Both generators | Add section markers (A-A, B-B) referencing A6 | MEDIUM |
| Both generators | Add FFL per room (currently in name layer but not as distinct label) | MEDIUM |
| `drawing_conventions.py` | Add general notes block | LOW |

**Enrichment delta from current→target LOD:**
- Current: Room rectangles + name + area + FFL + north + scale bar + legend (8 items, ~LOD 200-250)
- Target: + schematic openings + wall fill + dimension chains + section markers + FFL markers (5 items → LOD 280-300)

### 4.2 A5 — Architecture BOQ

**Current code sections needing modification:**

| Code Area | What to add | Priority |
|-----------|-------------|----------|
| `boq_generator.py` `generate()` | Add Cover sheet (not currently created — workbook starts with header directly on main sheet) | HIGH |
| `boq_generator.py` | Add _metadata hidden sheet with audit lineage (project_id, design_run_id, export_id, spec_version) | HIGH |
| `boq_generator.py` | Add Summary sheet with section subtotals + grand total (currently only grand total in footer) | MEDIUM |
| `boq_generator.py` | Add Tab colors: Cover=blue, Main=none, Summary=green, _metadata=red (per Layout Spec §2.1) | MEDIUM |
| `boq_generator.py` | Fix Thai text encoding (current mojibake risk — use UTF-8 + Sarabun font) | CRITICAL (Phase 1 bug) |
| `boq_generator.py` | Add CSI-like section hierarchy (Earthwork/Concrete/Masonry/Finishes/...) — currently flat | MEDIUM |
| `boq_generator.py` | Add quantity_trace column with proper formatting when traces exist (already has `has_trace` logic but formatting can improve) | LOW |
| `boq_generator.py` | Add price source note when price=0 ("no price book entry") | MEDIUM |

**Enrichment delta:**
- Current: Single-sheet XLSX with header + items + totals + solar/EV appendices (~LOD 200)
- Target: Multi-sheet (Cover, BOQ, Summary, _metadata) with trace columns, section hierarchy, price source notes, proper tab colors, no mojibake (~LOD 300)

### 4.3 C1 — Structural Calculation

**Current code sections needing modification:**

| Code Area | What to add | Priority |
|-----------|-------------|----------|
| `structural_calc_generator.py` §C | Beam Design table — COMPUTE from spans (room widths) + loads (existing DL/LL) → size + rebar + stirrups | CRITICAL (Detail Spec requirement) |
| `structural_calc_generator.py` §D | Column Design table — COMPUTE from tributary area + floor count → axial load → size + rebar + ties | CRITICAL |
| `structural_calc_generator.py` §E | Slab Design table — COMPUTE from span + load → thickness + rebar (both directions) + one-way/two-way determination | CRITICAL |
| `structural_calc_generator.py` §G | Load Combinations — emit all 6 LRFD combos (U1-U6) instead of just 2 | HIGH |
| `structural_calc_generator.py` | Add sample derivation for critical beam (show formula with numbers) | MEDIUM |
| `structural_calc_generator.py` | Add deflection check for critical beam | MEDIUM |
| `structural_calc_generator.py` | Add slenderness check for columns | MEDIUM |
| `structural_calc_generator.py` | Add engineer signoff block (name, license, date, seal placeholder) | HIGH |
| **Calculator:** `calculators/orchestrator.py` or new `structural_calculator.py` | **Implement member design functions**: `design_beam(span, load)`, `design_column(tributary_area, floors, load)`, `design_slab(span, load)` | **CRITICAL** (this is the core TIER 2 change) |

**Enrichment delta:**
- Current: Materials + loads + footing + 2 load combos + PRELIMINARY watermark (~LOD 200-250)
- Target: + Beam table + Column table + Slab table + 6 combos + derivations + engineer signoff (~LOD 300)

### 4.4 C2 — Rebar Schedule

**Current code sections needing modification:**

| Code Area | What to add | Priority |
|-----------|-------------|----------|
| `schedule_generator.py` `_write_rebar_schedule()` | Replace hardcoded 8-row rebar items with data-driven output from civil calculator member design | HIGH (linked to C1) |
| `schedule_generator.py` | Add per-member bending shape codes (current: "bottom", "top", "vertical", "stirrup" as remark) | MEDIUM |
| `schedule_generator.py` | Add bar mark column for unique identification | MEDIUM |
| `schedule_generator.py` | Add unit weight column (currently embedded in weight column) | MEDIUM |
| `schedule_generator.py` | Cross-reference member count with C1 beam/column/slab tables | HIGH |

**Enrichment delta:**
- Current: 8 hardcoded rows estimated from footing area (~LOD 200)
- Target: Data-driven rows matching C1 member design with bending shapes + bar marks + cross-references (~LOD 300)

### 4.5 C3 — Load Combinations

**Current code sections needing modification:**

| Code Area | What to add | Priority |
|-----------|-------------|----------|
| `structural_calc_generator.py` or new `C3_generator.py` | Emit explicit 6 LRFD combos table from existing DL/LL/W values | HIGH |
| `structural_calc_generator.py` or new generator | Identify worst-case combination per member type (beam, column, slab) | MEDIUM |
| `structural_calc_generator.py` or new generator | Add governing combo identification with envelope | MEDIUM |
| `calculators/orchestrator.py` | Persist all 6 LRFD combos in `calc_results["civil"]["load_combinations"]` | HIGH |

**Enrichment delta:**
- Current: 2 combos inlined in C1, no dedicated document (~LOD 100)
- Target: Dedicated C3 document (or integrated C1 §G) with all 6 combos + worst-case + envelope (~LOD 300)

### 4.6 E1 — SLD

**Current code sections needing modification:**

| Code Area | What to add | Priority |
|-----------|-------------|----------|
| `sld_generator.py` | **Replace prose text diagram** `"Meter → Main DB → ..."` with actual diagram elements (boxes + lines using ReportLab shapes) | CRITICAL (spec wants diagram, not text) |
| `sld_generator.py` | Add service entrance symbol with meter | MEDIUM |
| `sld_generator.py` | Add grounding system (TN-C-S) with earth electrode symbol | MEDIUM |
| `sld_generator.py` | Add equipotential bonding lines | MEDIUM |
| `sld_generator.py` | Add cable type labels to each branch (currently shows wire_mm2 only) | MEDIUM |
| `sld_generator.py` | Add feeder sizing for sub-panels (calculator change needed) | MEDIUM (TIER 2) |
| `sld_generator.py` | Add on-diagram panel schedule (currently separate page) | MEDIUM |
| `sld_generator.py` | Split layout: 50% diagram + 50% schedule (per Layout Spec §7.2) | HIGH |

**Enrichment delta:**
- Current: Text list of circuits + equipment table + load summary (~LOD 200)
- Target: True diagram with boxes+lines + integrated panel schedule (~LOD 300)

### 4.7 E2 — Load Schedule (the phase split)

**Current code sections needing modification:**

| Code Area | What to add | Priority |
|-----------|-------------|----------|
| `calculators/orchestrator.py` electrical pass | Add circuit field expansions: `pole_count`, `cb_type`, `ic_ka`, `wire_type`, `conduit_size`, `feeder` | HIGH (TIER 2) |
| `calculators/orchestrator.py` | Add service type determination (1φ vs 3φ) from `total_demand_w` threshold | CRITICAL |
| `calculators/orchestrator.py` electrical pass | Add phase assignment logic (L1/L2/L3 distribution for 3φ) | CRITICAL |
| `calculators/orchestrator.py` electrical pass | Add phase balance computation (load per phase, imbalance pct) | HIGH |
| `schedule_generator.py` `_write_load_schedule()` | Expand columns from 8 to 12+ (add Pole, CB Type, IC≥, Wire Type, Conduit, VA, Phase) | CRITICAL |
| `schedule_generator.py` | Add service type declaration section (1φ or 3φ with reasoning) | CRITICAL |
| `schedule_generator.py` | Add phase balance table section when 3φ | HIGH |
| `schedule_generator.py` | Add demand factor column per circuit (currently not displayed) | MEDIUM |
| `schedule_generator.py` | Add category subtotal rows with formulas | MEDIUM |
| `schedule_generator.py` | Add voltage drop annotation: "NEEDS_DATA — requires route length model" | LOW (honest gap) |

**Enrichment delta:**
- Current: 8 columns, flat circuit list, no phase awareness (~LOD 200)
- Target: 12+ columns with phase split, service type, balance check, formula-driven (~LOD 300)

### 4.8 S1 — Pipe Layout

**Current code sections needing modification:**

| Code Area | What to add | Priority |
|-----------|-------------|----------|
| `pipe_layout_generator.py` | Replace hardcoded zone positions with DATA-DRIVEN layout from room data | HIGH |
| `pipe_layout_generator.py` | Add separate supply/hot/drain/vent system differentiation (currently only cold water + waste) | HIGH |
| `pipe_layout_generator.py` | Add pipe diameter labels (derive from fixture units / S2) | MEDIUM |
| `pipe_layout_generator.py` | Add schematic riser diagram (vertical stack with floor separation) | MEDIUM (TIER 2) |
| `pipe_layout_generator.py` | Add slope annotations (1:100 default for drainage) | MEDIUM |
| `pipe_layout_generator.py` | Add cleanout + valve location markers (schematic) | LOW |
| `pipe_layout_generator.py` | Add legend with pipe types + diameters | MEDIUM |
| `pipe_layout_generator.py` | Use convention layers from drawing_conventions.py (current code hardcodes colors) | MEDIUM |

**Enrichment delta:**
- Current: Hardcoded zone positions + 2 system types + box schematic (~LOD 150)
- Target: Data-driven room layout + 4 systems + diameters + riser (~LOD 250-300, routed geometry stays @future)

### 4.9 S2 — Fixture Schedule

**Current code sections needing modification:**

| Code Area | What to add | Priority |
|-----------|-------------|----------|
| `schedule_generator.py` `_write_fixture_schedule()` | Add ID/tag column for per-fixture identification | MEDIUM |
| `schedule_generator.py` | Add trap size column (default per fixture type from convention) | MEDIUM |
| `schedule_generator.py` | Add supply connection size column | MEDIUM |
| `schedule_generator.py` | Add brand/spec placeholder column | LOW |
| `schedule_generator.py` | Add total WSFU/DFU summary row at bottom | HIGH |
| `schedule_generator.py` | Add per-room fixture breakdown (current: aggregated by type) | MEDIUM |
| `schedule_generator.py` | Add hot water WSFU column (for S3 hot water sizing) | MEDIUM |
| `schedule_generator.py` | Add source/reference column (วสท. table reference) | LOW |

**Enrichment delta:**
- Current: 8 columns with aggregated fixture data (~LOD 200)
- Target: 12+ columns with per-instance detail + totals + WSFU/DFU breakdown (~LOD 300)

### 4.10 S3 — Pump & Tank Calculation

**Current code sections needing modification:**

| Code Area | What to add | Priority |
|-----------|-------------|----------|
| `pump_calc_generator.py` §A | Replace simple occupant-based demand with Hunter's curve / วสท. method from WSFU | MEDIUM |
| `pump_calc_generator.py` §B | Add underground vs overhead tank decision heuristic | LOW |
| `pump_calc_generator.py` §B | Add roof tank sizing (if gravity feed) | LOW |
| `pump_calc_generator.py` §C | Compute pump head from actual building height + pipe length estimate (current: assumed + 15% friction) | MEDIUM |
| `pump_calc_generator.py` §C | Add pump selection (HP/kW → commercial model suggestion) | LOW |
| `pump_calc_generator.py` §C | Add pressure tank sizing (for auto-pump) | MEDIUM |
| `pump_calc_generator.py` §D | Add drainage check section (connect DFU from S2 to drain sizing) | MEDIUM |
| `pump_calc_generator.py` §E | Add hot water heater sizing (occupants × demand) | MEDIUM |

**Enrichment delta:**
- Current: 5 sections (demand, tank, pump head, pump power, pipe sizing) with simple derivations (~LOD 200-250)
- Target: 5 sections with improved methodology + drainage + hot water + pressure tank (~LOD 300)

---

## 5. DB/Model Gap Analysis

### 5.1 What Data Exists in Current Schema (can be used directly)

| Table | Key Fields | Used by Docs |
|-------|-----------|--------------|
| `bim.projects` | id, name, code, status | ALL (lineage) |
| `bim.project_specs` | spec_json (JSONB), lod_level, version | ALL (spec data, LOD detection) |
| `bim.floors` | id, floor_number, name, area_sqm | A1, A6, C1, S1, X1, X3 |
| `bim.rooms` | id, name, room_type, area_sqm, width_m, length_m, floor_id | A1, C1, S1, S2, E1, E2, E5, X3 |
| `bim.room_elements` | element_type, catalog_ref, quantity | A3, A4, E3 (count data) |
| `bim.calc_results` | discipline (text), output_data (JSONB), input_data (JSONB) | ALL (calc data per doc) |
| `bim.boq_items` | discipline, section, description, quantity, unit, unit_price_thb, total_price_thb | A5, BOQ-* docs, X1 |

### 5.2 What Data is Derivable (no schema change — TIER 2 calculator work)

| Data | Derivation Method | Needed By |
|------|------------------|-----------|
| Room boundary polygon | From Room.width_m × length_m → 4 vertices | A1 (wall outline), X3 (building footprint) |
| Room adjacency | Polygon proximity test | A3 (door adjacency), C1 (load sharing) |
| Floor height stack | floor_number × floor_height constant (3.2m default) | A2 (FFL), A6 (FFL), S3 (pump head) |
| Building envelope massing | Footprint + floor stack | A2 (box elevation) |
| Member design (beams/columns/slabs) | Load + span → size + rebar per code | C1, C2 |
| All 6 LRFD combos | DL × factor + LL × factor + W/E × factor | C3, C1 |
| Service type (1φ/3φ) | Total demand > threshold → recommend 3φ | E2 |
| Phase balance | Loads distributed across L1/L2/L3 | E2 |
| Pole count, CB type, IC | Circuit current → standard defaults | E2 |
| Schematic door placement | Room adjacency shortest shared wall → place door | A1 |
| Schematic window placement | Longest exterior wall face → place window | A1 |
| Code-minimum outlet count | Room type × area → outlet count | E4 (count schedule) |
| Code-minimum GFCI placement | Wet room types (bathroom/kitchen) → GFCI required | E4 |
| Outlet mounting heights | Device type → standard height (300mm outlets, 1200mm switches) | E4 |
| Rectangular lot boundary | land_area → rectangle with area-matching dimensions | X3 (MVP) |
| Setback compliance | Lot rectangle vs building footprint positions | X3 |
| FAR calculation | Building area / lot area | X3 |
| Pipe slope annotations | Standard 1:100 for drainage | S1 |
| Schematic riser diagram | Floor stack + fixture types per floor | S1 |
| Validation engine | Rules over calc_results + counts → PASS/FAIL | X2 |
| Wall face mapping (which face is exterior) | Room position in floor layout → exterior wall identification | A1, A2 |
| Door/window standard sizes | Room_type → standard door/window dimensions (from BIM Convention §11) | A3, A4 |
| Ceiling grid center points | Room centroid → default light fixture position | E3 (schematic) |

### 5.3 What Data is Missing from Schema (needs DB migration — TIER 3)

| Missing Data | Proposed Table | Needed By | Unblock Condition |
|-------------|---------------|-----------|-------------------|
| Wall centerline + thickness | `wall_segments` (geometry runtime model) | A1 (two-face walls), A6 (section cuts), S1 (routed connections) | Migration 020_bim_geometry_runtime |
| Door instance with wall position | `openings` (geometry runtime model) | A1 (door symbols), A3 (per-instance schedule), A2 (elev openings), A6 (section doors) | `020` migration |
| Window instance with wall position | `openings` (same table) | A1 (window symbols), A4 (per-instance schedule), A2 (elev windows), A6 (section windows) | `020` migration |
| Electrical device placement | `electrical_device_placements` | E3 (positioned lights), E4 (positioned outlets/switches) | `020` migration |
| Plumbing fixture placement | `plumbing_fixture_placements` | S1 (located fixtures on plan), S2 (per-room fixture assignment) | `020` migration |
| Pipe routing segments | `pipe_routes` | S1 (routed geometry), isometric drawings | `020` migration |
| Roof planes + boundary | `roof_planes` + `roof_plane_boundary_vertices` | A7 (roof plan), A6 (roof in section) | `020` migration |
| Site boundary polygon | `site_boundary_vertices` | X3 (site plan), setback validation | `020` migration |
| Structural grid lines | `structural_grids` | C4 (foundation plan), A1 (column grid) | `020` migration |
| Columns on grid | `columns` | C4 (foundation plan), C1 (column design) | `020` migration |
| Footings at column positions | `footings` | C4 (foundation plan) | `020` migration |
| Section cut plane | `section_lines` (new) | A6 (building sections), A1 (section markers on plan) | New spec/a proposed |
| Building assembly model | New composite table (wall/floor/roof assemblies) | A6 (true section showing build-up) | Future spec |
| Room boundary vertices | `room_boundary_vertices` | A1 (rooms with more than rectangular shape) | `020` migration |

---

## 6. Prioritized Action List

### Phase 0 — Lock the Contract (do before any new work)

| # | Action | Effort | Risk | Dependencies |
|---|--------|--------|------|-------------|
| 0.1 | Test: generator registry = exactly 16 current docs | 1 day | Low | None |
| 0.2 | Test: every export carries lineage (project/run/export id) | 1 day | Low | None |
| 0.3 | Test: every current doc has parseable content evidence | 2 days | Medium | None |

### Phase 1 — Fix Mojibake (before any layout polish)

| # | Action | Effort | Risk | Dependencies |
|---|--------|--------|------|-------------|
| 1.1 | Find mojibake source (encoding at write or template) | 1 day | Medium | None |
| 1.2 | Fix at source (UTF-8 end to end, Sarabun font bundling) | 2 days | Medium | Font licensing, Docker image |
| 1.3 | Add mojibake guard test on every doc | 1 day | Low | Fix from 1.2 |

### Phase 2 — Enrich Current Documents (TIER 1-2, no DB change)

| # | Document | Action | Effort | Value |
|---|----------|--------|--------|-------|
| **2.1** | **E2** | Add derived panel fields + service type + phase split + balance | **5 days** | **HIGHEST** (นายท่าน's concern) |
| 2.2 | E1 | Convert prose → diagram renderer | 3 days | HIGH |
| 2.3 | A5 | Add Cover/Summary/_metadata sheets, section grouping, fix mojibake | 2 days | HIGH |
| 2.4 | S2 | Enrich columns (trap size, connection, totals, per-room) | 1 day | MEDIUM |
| 2.5 | S3 | Add hot water sizing, drainage check, improve pump head | 2 days | MEDIUM |
| 2.6 | A1 | Add schematic doors/windows on room edges, dimension chains, section markers | 4 days | HIGH (moves to useful plan) |
| 2.7 | C1 | Add beam/column/slab member design tables (calculator work) | 5 days | **CRITICAL** (balance fix) |
| 2.8 | C2 | Link rebar schedule to C1 member output | 1 day | Depends on 2.7 |
| 2.9 | C3 | Emit 6 LRFD combos in structured table | 2 days | Depends on 2.7 |
| 2.10 | X1 | Add document list, engineer status block (low priority — LOD 200 OK) | 1 day | LOW |
| 2.11 | S1 | Replace hardcoded zones with data-driven layout + diameters + riser | 3 days | MEDIUM |
| 2.12 | E5 | Improve layout (not side-by-side schematic), add comment for missing openings | 1 day | MEDIUM |

### Phase 3 — Build Missing Generators (TIER 2 — calculator/render only)

| # | Document | Action | Effort | Value | Dependencies |
|---|----------|--------|--------|-------|-------------|
| 3.1 | **X3** | Build site plan generator (rectangular lot, setback compliance) | **4 days** | **HIGH** | Phase 2.6 (A1 footprint) |
| 3.2 | **X2** | Build validation engine + report generator | **4 days** | **HIGH** | Phase 2.7-2.9 (C1/C2/C3 output) |
| 3.3 | A2 | Build massing-based elevation (box + FFL + height dims, mark openings @future) | 3 days | MEDIUM | None (massing only) |
| 3.4 | C4 schedule | Build foundation schedule PDF (footing table + soil + notes, no plan view) | 2 days | MEDIUM | None (TIER 1 data exists) |

### Phase 4 — DB Migration + True LOD 300 Drawings (TIER 3)

| # | Migration | Action | Effort | Value | Dependencies |
|---|-----------|--------|--------|-------|-------------|
| 4.1 | **020** | Create geometry runtime tables (`wall_segments`, `openings`, `electrical_device_placements`, `roof_planes`, `site_boundary_vertices`, `structural_grids`, `columns`, `footings`, `pipe_routes`) | **10 days** | **CRITICAL** (unblocks all FUTURE docs) | Agree on schema design per geometry runtime model handoff |
| 4.2 | Catalog seeds | Seed catalog_entries for new device types | 1 day | HIGH | 4.1 |
| 4.3 | Brief materialization | Generate preliminary geometry from rooms + defaults | 3 days | HIGH | 4.1 |
| 4.4 | A3/A4 | Upgrade to per-instance door/window schedules from openings table | 2 days | HIGH | 4.1, 4.3 |
| 4.5 | A1 | Add real door/window block insertions from openings table | 3 days | HIGH | 4.1, 4.3 |
| 4.6 | A7 | Build roof plan generator from roof_planes table | 3 days | MEDIUM | 4.1, 4.3 |
| 4.7 | A6 | Build building section generator from wall/floor/roof data | 5 days | HIGH | 4.1, 4.3, 4.5 |
| 4.8 | A2 | Upgrade elevation with real opening positions from openings | 2 days | MEDIUM | 4.1, 4.5 |
| 4.9 | C4 plan | Build foundation plan with grid + column + footing geometry | 3 days | MEDIUM | 4.1, 4.3 |
| 4.10 | E3 | Build lighting RCP from electrical_device_placements | 4 days | MEDIUM | 4.1, 4.3 |
| 4.11 | E4 | Build receptacle plan from electrical_device_placements | 3 days | MEDIUM | 4.1, 4.3 |
| 4.12 | X3 | Upgrade with real site boundary (from survey/TL data) | 2 days | LOW | 4.1 |

---

## Appendix: Key Insight — The Opening Model

The single DB change with the highest multiplier effect is the **Opening model** (doors/windows with wall placement). One migration unlocks:

| Before Opening Model (current) | After Opening Model |
|-------------------------------|---------------------|
| A1: room boxes only | A1: doors + windows at real positions with swing |
| A3: quantity-based BOQ | A3: per-instance door schedule with wall locations |
| A4: quantity-based BOQ | A4: per-instance window schedule |
| A2: box elevation only | A2: openings visible on facades |
| A6: schematic section only | A6: openings on cut walls |

The geometry runtime model handoff (`DOCUMENT_GEOMETRY_RUNTIME_MODEL_HANDOFF.md`) describes 12 new tables in migration `020_bim_geometry_runtime` that collectively unblock all TIER 3 items.

---

## Research Completion Statement

This research is complete. All 22 documents were crosschecked against the current codebase. The output is written to this file only — no source code was modified.

**For Cipher handoff:** The prioritized action list above (Section 6) provides a dependency-aware implementation order starting with Phase 0 (contract locking), then mojibake fix (Phase 1), then highest-value enrichments (Phase 2), then missing generators (Phase 3), then the DB migration for true LOD 300 drawings (Phase 4).
