# PHASE 23.6 GEOMETRY SOURCE CASES HANDOFF

This document details the design of the 4 geometry source-data cases created for Phase 23.6 testing and verification. These cases are stored as JSON files under [src/backend/tests/fixtures/geometry_cases/](file:///D:/Linux_Work/SCAFFOLD/src/backend/tests/fixtures/geometry_cases/).

---

## 📋 Summary of the 4 Geometry Cases

| Case | Name | Layout Characteristics | Foundation / Soil | Roof Type | Key Test Target |
|---|---|---|---|---|---|
| **Case A** | Canonical Detached House | 16m × 20m Rectangular lot, 2 floors (FFL +0.0m, +3.2m), setbacks 4m | Isolated footings (F1) at grid intersections. Medium-stiff clay. | Gable roof (slope 25°), overhang 0.6m, gutter + downspout. | Baseline for A6, A7, C4, X3. |
| **Case B** | Narrow Urban Townhouse Lot | 6m × 24m narrow lot, 2 floors (FFL +0.0m, +3.0m). side setbacks: Left=0m (party wall), Right=2m. | Strap/combined footing (FC1) at party wall. Medium clay. | Mono-slope (shed) roof sloping left to right. | A6 section and X3 setback constraints on narrow lot. |
| **Case C** | Corner Lot / L-Shaped House | 20m × 20m corner lot, 1 floor (FFL +0.3m). L-shaped footprint. 2 road frontages (Front + Left). | None (superstructure design only). | Hip roof with multi-slope planes and outer corners downspouts. | A7 non-trivial geometry and X3 two-road frontages. |
| **Case D** | Soft Soil / Raised Floor | 15m × 15m lot, 1 floor raised at FFL +1.2m. Plinth height = 1.2m. | Pile Cap (F1_PILE) + spin concrete piles (18m). Bangkok soft clay (8 t/m²). | None (superstructure design only). | C4 pile scheduler and A6 foundation-to-floor elevation relationship. |

---

## 📊 A6/A7/C4/X3 Coverage Matrix

| Document Code | Case A | Case B | Case C | Case D | Gaps & Edge Cases Covered |
|---|---|---|---|---|---|
| **A6 Building Sections** | **100%** | **100%** | **50%** | **100%** | Verifies floor heights, slab thickness, wall offsets, gable vs mono-slope profiles, and pile vs isolated footings in section cuts. |
| **A7 Roof Plan** | **100%** | **100%** | **100%** | **0%** | Validates ridge lines, slopes, hips meeting lines, gutter/downspout locations, and eave overhang offsets. |
| **C4 Foundation Plan** | **100%** | **80%** | **0%** | **100%** | Tests structural grids, rectangular columns, footing tag dimensions, strap footings, and pile schedules. |
| **X3 Site Plan** | **100%** | **100%** | **100%** | **100%** | Verifies setback compliance, FAR, single vs dual road frontages, utility meters, and driveway entries. |

---

## 🔀 Field-by-Field Mapping and DB Gaps

The table below maps the required fields for generators to the database tables in `geometry_runtime.py`, identifying gaps where columns or tables are missing:

| Fixture Field | Target Document | Existing DB Model | Model Status / Gap | Proposed Migration Addition |
|---|---|---|---|---|
| **Site boundaries** | X3 | `SiteBoundaryVertex` | Natively supported. | *None required.* |
| **Road frontage** | X3 | `SiteBoundaryVertex` | **GAP:** `is_road_frontage` and `road_name` are missing from model. Currently stored inside `properties`. | Add `is_road_frontage` (Boolean) and `road_name` (String) to `SiteBoundaryVertex`. |
| **Setback rules** | X3 | `SiteBoundaryVertex` | **GAP:** No model for lot setback constraints. Stored in `project.properties`. | Add `setback_rules` (JSONB) to `project` table. |
| **Utility connections** | X3 | `SiteBoundaryVertex` | **GAP:** No utility meter placement tables. Stored in `project.properties`. | Add `bim.utility_meters` table to store water/electric meters. |
| **Floor levels** | A6 | `Floor` (core schema) | **GAP:** Core `Floor` table lacks elevation markers (`z_top_mm`, `slab_thickness_mm`). Stored in `Floor.properties`. | Add `z_top_mm` (Integer), `z_bottom_mm` (Integer), and `slab_thickness_mm` (Integer) to `Floor`. |
| **Section cut lines** | A6 | *None* | **GAP:** No database model represents architectural section cut planes. Stored in custom key `section_lines` in JSON. | Create `bim.section_lines` table (`section_id`, `start_x_m`, `start_y_m`, `end_x_m`, `end_y_m`, `view_direction`). |
| **Grade beams** | C4 | *None* | **GAP:** Grade beams are missing from `geometry_runtime.py`. Stored as empty/null collection in JSON. | Create `bim.grade_beams` table (`start_footing_id`, `end_footing_id`, `width_m`, `depth_m`, `rebar_main`). |
| **Downspout / Drainage** | A7 | `RoofPlane` | **GAP:** Gutters and downspouts have no representation. Stored in `properties` of `RoofPlane`. | Add `downspout_positions` (JSONB) and `drainage_type` (String) to `RoofPlane`. |
| **Soil details** | C4 | `Footing` | **GAP:** Soil type and pile capacity details are missing columns. Stored in `Footing.properties`. | Add `soil_type` (String), `pile_type` (String), and `pile_length_m` (Numeric) to `Footing`. |

---

## 🧪 Test Execution Split Plan

### `@future` Tests (blocked until runtime pipeline is real)
These tests are **not** @current. They require:
- runtime DB has real source data/importer
- `_build_generator_input` loads geometry from DB
- generators consume DB source directly
- semantic tests prove generated A6/A7/C4/X3 artifacts

1. **Fixture Parsing & Model Insertion:** Validates that all 4 JSON files can be deserialized and loaded into DB tables without validation errors.
2. **X3 Setback Compliance Test:** Asserts that X3 Site Plan correctly verifies and flags when a building footprint violates setbacks.
3. **C4 Bearing Capacity Test:** Asserts that C4 Foundation Plan calculates isolated footing sizes correctly.
4. **A6 Vertical Truss Cuts:** Verifies drawing of roof truss sections.
5. **S1 Pipe Foundation Penetration:** Verifies that plumbing routes do not clash with foundation grade beams.

---

## 🏆 Verdict

### **SOURCE_DATA_PREP_ONLY — @future**

All 4 geometry case JSON fixtures have been programmatically generated and
verified as structurally valid via a custom validator. Database schema gaps
have been comprehensively mapped out.

**PT-DOC-003~006 / A6/A7/C4/X3 remain @future** until:
- runtime DB has real source data/importer
- generators consume DB source directly
- semantic tests prove generated artifacts with real evidence
