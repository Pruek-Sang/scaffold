# Geometry Case Validation Notes

> **⚠️ STATUS: Source-data prep only — @future**
> These fixtures validate JSON structural integrity only.
> PT-DOC-003~006 / A6/A7/C4/X3 remain @future until runtime DB source data
> + generators consume DB source directly + semantic tests prove generated artifacts.

This document describes the validation rules, checking criteria, and execution results for the 4 geometry source-data cases designed for Phase 23.6.

---

## 🔍 Validation Approach & Tooling

To ensure that all 4 geometry cases conform structurally to the database models and contain the required metadata and lineage fields, we created and executed a programmatic validation script:
- **Validator Script:** [validate_geometry_cases.py](file:///D:/Linux_Work/SCAFFOLD/scratch/validate_geometry_cases.py)
- **Target Fixtures Folder:** [src/backend/tests/fixtures/geometry_cases/](file:///D:/Linux_Work/SCAFFOLD/src/backend/tests/fixtures/geometry_cases/)

### Execution Command
```powershell
.\src\backend\.venv\Scripts\python scratch/validate_geometry_cases.py
```

### Validation Results (2026-05-24)
```
Validating geometry_case_a_canonical.json...
  -> PASS
Validating geometry_case_b_narrow_lot.json...
  -> PASS
Validating geometry_case_c_corner_lot.json...
  -> PASS
Validating geometry_case_d_soft_soil.json...
  -> PASS
All geometry case files are structurally VALID.
```

---

## 📐 Detailed Checking Criteria

The validation tool enforces checking across the following groups:

### 1. Site Group (X3 Site Plan)
- Verifies that `site_boundary_vertices` is present and non-empty.
- Checks that `is_road_frontage` is declared on at least one site vertex properties.
- Ensures lot dimensioning and orientations are correctly represented.

### 2. Roof Group (A7 Roof Plan)
- Verifies that `roof_planes` is present.
- Checks for roof parameters (`slope_deg`, `slope_direction_deg`, `ridge_elevation_m`, `eave_elevation_m`, `overhang_m`, `material`).
- Checks that drainage attributes (e.g., `drainage_type` and `downspout_positions`) are provided inside `properties`.

### 3. Foundation Group (C4 Foundation Plan)
- Checks that the `footings` collection exists.
- Validates the presence of standard columns like `footing_type`, `depth_m`, `width_m`, `length_m`, and `bearing_capacity_kpa`.
- Checks for structural soil parameters (like `soil_type` and pile details) inside `properties`.

### 4. Section Group (A6 Building Sections)
- Verifies that `floors` are defined with floor levels and slab/plinth details.
- Validates that `section_lines` (containing `section_id`, `start_point`, `end_point`, and `view_direction`) are present to dictate where a vertical cut through the model will be calculated.

### 5. Lineage & Identity Group
- Checks that top-level `project` identity exists with `id`, `code`, `name`, and `status`.
- Verifies standard lineage fields (`status`, `source`, `confidence`) exist on all geometry collection items.
- Ensures `valid_for_construction: false` is explicitly set to prevent unverified designs from being released.

---

## 🚧 Database Gaps & Mocking Conventions

Where the current PostgreSQL schema cannot store a required field natively:
- **Grade Beams:** Represented as an empty/null collection in JSON as they are not defined in `geometry_runtime.py`.
- **Road Frontage / Setbacks / Utilities:** Stored inside the JSONB `properties` dictionary of `project` and `site_boundary_vertices`.
- **Downspout Positions & Gutter Drainage:** Stored inside `properties` of `roof_planes`.
- **Soil Type & Pile Lengths:** Stored inside `properties` of `footings`.
- **Section Lines:** Stored as a custom top-level key `section_lines` in the JSON fixture as there is no corresponding table in the database schema.
