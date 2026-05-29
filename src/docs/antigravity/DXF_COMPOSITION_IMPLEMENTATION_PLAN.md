# DXF Composition & One-House Deliverable — Implementation Plan (Revised v3)

This plan details the code changes, structure, and database loading queries needed to implement the DXF composition refactor.

---

## 1. Files-to-Edit List

The following files will be edited in this phase:
1. [base.py](file:///d:/Linux_Work/SCAFFOLD/src/backend/app/services/generators/base.py)
   * Add typed dataclass definitions for `DXFCompositionInput`, `DXFFloorInput`, `DXFRouteInput`, `DXFDeviceInput`, `DXFSiteBoundaryInput`, `DXFRoofInput`, `DXFFootingInput`.
   * Add the `dxf_composition` attribute to `GeneratorInput`.
2. [exports.py](file:///d:/Linux_Work/SCAFFOLD/src/backend/app/services/exports.py)
   * Update database queries to fetch from all 9 tables: room boundaries, walls, openings, electrical placements, plumbing placements, pipe routes, site boundary vertices, roof planes, and footings.
   * Map database outputs to the typed `DXFCompositionInput` object inside `GeneratorInput`.
3. [dxf_generator.py](file:///d:/Linux_Work/SCAFFOLD/src/backend/app/services/generators/dxf_generator.py)
   * Implement `CompositeAssembler` and trade contributors (`ArchContributor`, `OpeningContributor`, etc.).
   * Refactor floor layout generation to support Mode 1 floor splitting and Mode 2 side-by-side spacing with `5000mm` gap and per-floor XDATA anchor entities.
4. [package_bundles.py](file:///d:/Linux_Work/SCAFFOLD/src/backend/app/services/package_bundles.py)
   * Implement `manifest.json` generation inside ZIP files containing sha256 checksums, byte sizes, and lineage metadata.
   * Bundle individual floor DXF drawings inside target ZIP directories for Mode 1.

---

## 2. Enriched Typed Input Data Contracts

We define formal dataclasses in [base.py](file:///d:/Linux_Work/SCAFFOLD/src/backend/app/services/generators/base.py) to prevent fallback to loose dictionaries:

```python
from dataclasses import dataclass, field
import uuid
from typing import Any

@dataclass
class DXFDeviceInput:
    id: uuid.UUID
    device_type: str
    mounting: str
    x_mm: float
    y_mm: float
    z_mm: float | None = None
    label: str | None = None

@dataclass
class DXFRouteInput:
    route_id: uuid.UUID
    route_type: str
    diameter_mm: float
    slope_percent: float | None
    vertices: list[dict[str, Any]] # x, y, z coordinate points + typed role

@dataclass
class DXFFloorInput:
    floor_id: uuid.UUID
    floor_number: int
    level_z_mm: float
    footprint: list[tuple[float, float]]
    rooms: list[dict[str, Any]]
    wall_segments: list[dict[str, Any]]
    openings: list[dict[str, Any]]

@dataclass
class DXFSiteBoundaryInput:
    vertices: list[tuple[float, float]]

@dataclass
class DXFRoofInput:
    planes: list[dict[str, Any]]

@dataclass
class DXFFootingInput:
    footings: list[dict[str, Any]]

@dataclass
class DXFCompositionInput:
    building_id: uuid.UUID
    profile: str
    floor_count: int
    stair_shaft: dict[str, Any] | None
    riser_zones: list[dict[str, Any]]
    source_status: str # "verified" | "preliminary" | "needs_data"
    floors: list[DXFFloorInput] = field(default_factory=list)
    devices: list[DXFDeviceInput] = field(default_factory=list)
    routes: list[DXFRouteInput] = field(default_factory=list)
    site_boundary: DXFSiteBoundaryInput | None = None
    roof: DXFRoofInput | None = None
    footings: DXFFootingInput | None = None
```

We will add a `dxf_composition: DXFCompositionInput | None = None` attribute to the `GeneratorInput` dataclass.

---

## 3. Database Queries in `ExportService`

In [exports.py](file:///d:/Linux_Work/SCAFFOLD/src/backend/app/services/exports.py), the `_load_generation_data` and `_build_generator_input` methods will be updated to query the database using SQLAlchemy ORM:
* Select from `RoomBoundaryVertex`, `WallSegment`, `Opening`, `ElectricalDevicePlacement`, `PlumbingFixturePlacement`, `PipeRoute`, `SiteBoundaryVertex`, `RoofPlane`, and `Footing`.
* If any of the query results are empty, the corresponding attribute in `DXFCompositionInput` is set, and the `source_status` for that trade/section is set to `"needs_data"`.

---

## 4. Manifest Schema (`manifest.json`)

The package service in `package_bundles.py` will generate a `manifest.json` file placed in the ZIP root matching this validation schema:
```json
{
  "project_id": "string (uuid)",
  "design_run_id": "string (uuid)",
  "building_id": "string (uuid)",
  "audience": "string",
  "generated_at": "string (iso8601)",
  "files": [
    {
      "path": "string",
      "floor_number": "integer",
      "sha256": "string",
      "bytes": "integer",
      "source_status": "string"
    }
  ]
}
```

---

## 5. Parser-Based Verification Strategy

Automated tests will enforce strict format parsing rules:
1. **`ezdxf` Library Verification:**
   * Open the DXF and assert `$INSUNITS` == 4 (metric mm).
   * Query modelspace elements using ezdxf selectors (e.g., `msp.query('POINT[layer=="DEFPOINTS"]')`).
   * Extract XDATA entity lists for key `SCAFFOLD` and verify lineage tags. No magic-byte checking is allowed.
2. **`zipfile` Verification:**
   * Read ZIP package file lists. Verify that audience packages (e.g. `owner`) do not contain forbidden document formats or leaked trade files.
3. **JSON Manifest Verification:**
   * Parse `manifest.json` inside the ZIP. Assert matching hashes, bytes, and check that lineage fields align with database record UUIDs.
4. **AutoCAD/BricsCAD Inspection:**
   * Demoted to manual secondary check. Visual verification is only performed after automated tests pass.
