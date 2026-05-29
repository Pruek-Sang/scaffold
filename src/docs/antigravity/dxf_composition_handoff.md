# SCAFFOLD DXF Composition & One-House Deliverable — Design Handoff (Revised v3)

This document details the refined design and implementation path for the **SCAFFOLD DXF Composition** and **One-House Deliverable** package generation. It addresses the floor stacking bug, details the data contract for geometry runtime models, and maps out the implementation sequence to achieve a production-grade, regression-safe system.

---

## 1. Context Receipt

### Graphify Queries Run
* `powershell -ExecutionPolicy Bypass -File scratch/context_graph/invoke_graphify.ps1 query "DXF composition v2 geometry source data one house package"`
  * **Findings:** Traced linkages between `SCAFFOLD_DXF_COMPOSITION_SPEC_v2.md`, `DOCUMENT_GEOMETRY_RUNTIME_MODEL_HANDOFF.md`, and the various post-deploy/live verification scripts.

### Context Packs Read
* `scratch/agent_context_rag/context_packs/ANTIGRAVITY_CONTEXT_BOOTSTRAP.md`
  * **Key Constraint:** Do not claim green build/PASS on CI alone; post-deploy/live acceptance must check physical files; faking of geometry is strictly forbidden.
* `scratch/agent_context_rag/context_packs/antigravity_dxf_geometry_context_pack.md`
  * **Key Constraint:** Verified ezdxf header variable properties (`$INSUNITS=4` for mm, `$ACADVER` AutoCAD R2010), layered structure, and vertical alignment constraints.
* `scratch/agent_context_rag/context_packs/antigravity_bim_native_document_context_pack.md`
  * **Key Constraint:** Highlighted `db-contract.json` requirements and the transition from 2D mockup views to database-driven geometry sources for A6, A7, C4, and X3.

### Dynamic Chunks Read
* `ctx_96840b7758_0001` (SCAFFOLD_DXF_COMPOSITION_SPEC_v2.md:12) — "Model vs. View" distinction (one design run = one canonical model; exports are views).
* `ctx_0cce47774e_0028` (SCAFFOLD_DXF_COMPOSITION_SPEC_v2.md:677) — Floor arrangement defaults and combined side-by-side spacing.
* `ctx_0bbca60e20_0037` (SCAFFOLD_DXF_COMPOSITION_SPEC_v2.md:904) — Missing first-class source data (stair shafts, riser zones, routes).
* `ctx_0ab15b965b_0041` (SCAFFOLD_DXF_COMPOSITION_SPEC_v2.md:1045) — Preliminary geometry guard rules.
* `ctx_bc48a24b78_0000` (PHASE_23_6_GEOMETRY_SOURCE_CASES_HANDOFF.md) — Analyzed the 4 geometry testing cases.

### CodeGraph / Code Surfaces Inspected
* [base.py](file:///d:/Linux_Work/SCAFFOLD/src/backend/app/services/generators/base.py) — Checked `GeneratorInput` layout.
* [exports.py](file:///d:/Linux_Work/SCAFFOLD/src/backend/app/services/exports.py) — Inspected how generation data is loaded and adapts database tables to `GeneratorInput`.
* [dxf_generator.py](file:///d:/Linux_Work/SCAFFOLD/src/backend/app/services/generators/dxf_generator.py) — Pinpointed the floor stacking bug inside `generate()` where floor layouts are sequentially drawn at `(0.0, 0.0)` in the same modelspace.
* [layout_engine.py](file:///d:/Linux_Work/SCAFFOLD/src/backend/app/services/calculators/layout_engine.py) — Inspected deterministic row-packing coordinate layouts.
* [geometry_runtime.py](file:///d:/Linux_Work/SCAFFOLD/src/backend/app/models/geometry_runtime.py) — Validated existing `bim` ORM database models.
* [package_bundles.py](file:///d:/Linux_Work/SCAFFOLD/src/backend/app/services/package_bundles.py) — Inspected ZIP archiving and comment-based metadata lineage.

---

## 2. Clarifying "1 fileบ้าน" in Product Terms

The term **"1 fileบ้าน" (One-file House Deliverable)** has three product mode interpretations:

1. **One Canonical House Model:** This is the logical model representing a single house design run. It is the single source of truth and contains all rooms, structural components, and routes across all floors.
2. **One House Deliverable Package:** The audience ZIP files (`owner.zip`, `engineer.zip`, `contractor.zip`).
3. **One DXF/CAD File:** A physical `.dxf` drawing.

### Decision Table for Deliverable Modes

| Metric | Mode 1 (Recommended MVP): One Composite DXF per Floor | Mode 2: Combined Side-by-Side DXF | Mode 3: Combined DXF with Paperspace Layouts |
| :--- | :--- | :--- | :--- |
| **Deliverable Format** | Zipped folder containing separate files: `dxf/floor-1.dxf`, `dxf/floor-2.dxf`, etc. | Single `.dxf` file containing all floors side-by-side. | Single `.dxf` file with multiple sheets (`FLOOR-1`, `FLOOR-2`). |
| **CAD Coords (0,0)** | Native local `(0,0)` origin per floor. snapped points align vertically. | Transformed coordinate space with offset X/Y per floor index. | Transformed coordinate space in modelspace; cropped views in paperspace. |
| **Floor Stacking Risk** | **None**. Each floor lives in a separate drawing file. | **Low** (managed via horizontal spacing gap, e.g., 5000mm along X). | **Low** (managed via layout viewports clipping modelspace). |
| **Implementation Risk** | **Low**. Safest for downstream CAD import/BIM engines. | **Medium**. Requires coordinate coordinate-shift logic. | **High**. Complex paperspace viewport configurations. |
| **Audit Lineage Tag** | Placed in XDATA of each floor file. | Placed on a per-floor region marker/anchor entity (never only on one shared block). | Placed on a per-floor region marker/anchor entity (never only on one shared block). |
| **Why Implement First?** | **DEFAULT MVP**. Fits the LOCKED spec contract: *"ONE composite DXF per floor; split is by floor only"*. | **Optional**. Enabled if a single file is explicitly requested. | **Advanced**. Defer to future iterations due to ezdxf viewport complexity. |

> [!IMPORTANT]
> **Mode 1 is our default production MVP**. Stacking floors on top of each other at identical coordinates (the current generator's behavior) is a **drawing corruption bug** and is strictly **forbidden**.
>
> If a combined single file is explicitly requested, **Mode 2 (Side-by-side with 5000mm spacing)** will be used, never Mode 1 stacked.

---

## 3. Current-Code Reality Map

### Database Geometry Runtime Model Mapping

ORM/migration/code define these models; deployed DB schema and populated source data must be verified by migration check + `db-contract.json`. Do not imply live Neon database data is complete until proven.

The `ExportService` will query and map the following 9 tables explicitly:
1. `bim.room_boundary_vertices` (Mapped to `DXFFloorInput.rooms`)
2. `bim.wall_segments` (Mapped to `DXFFloorInput.wall_segments`)
3. `bim.openings` (Mapped to `DXFFloorInput.openings`)
4. `bim.electrical_device_placements` (Mapped to `DXFCompositionInput.electrical.devices`)
5. `bim.plumbing_fixture_placements` (Mapped to `DXFCompositionInput.sanitary.fixtures`)
6. `bim.pipe_routes` (Mapped to `DXFCompositionInput.sanitary.pipe_routes`)
7. `bim.site_boundary_vertices` (Mapped to `DXFCompositionInput.site_boundary`)
8. `bim.roof_planes` (Mapped to `DXFCompositionInput.roof_planes`)
9. `bim.footings` (Mapped to `DXFCompositionInput.footings`)

If source data is missing in database rows for any of these systems, the respective segment status is marked as `NEEDS_DATA` or `PRELIMINARY` in the generated package metadata and drawing markers.

---

## 4. Output Naming and Single-Export Delivery

To avoid silent data loss, overwriting, or dropping of floor drawings:
1. **Mode 1 Default Output Structure:**
   * Each floor has a dedicated physical file inside the ZIP package: `dxf/floor-1.dxf`, `dxf/floor-2.dxf`, `dxf/floor-3.dxf`.
2. **Single-Export `FLR-PLAN-DXF` Mapping for Multi-Floor:**
   * When a multi-floor design is generated, the single public document code `FLR-PLAN-DXF` must be packaged as either a **ZIP archive** containing the separate files, or as separate **child exports** registered in the database.
   * Under no circumstances will the system silently return only a single floor's file or overwrite floors.

---

## 5. Lineage and Region Verification (Mode 2 / 3 Combined DXF)

In Mode 2 or Mode 3 combined DXF files, the lineage and audit tags cannot live on a single shared title block.
1. **Per-Floor Region Anchor Entities:**
   * Every floor plan region in modelspace must contain a dedicated anchor point entity (drawn on a non-plotting layer like `DEFPOINTS`).
   * This anchor entity must contain ezdxf XDATA lineage variables:
     * `project_id`
     * `spec_version`
     * `design_run_id`
     * `building_id`
     * `floor_number`
     * `export_id` (or `child_file_id`)
2. **Automated Testing:**
   * A semantic test must scan the output modelspace, identify all floor boundary coordinates, extract the anchor points for each floor, and assert that every individual floor layout is tagged with the correct, matching lineage.

---

## 6. Manifest Schema (`manifest.json`)

Each generated audience package ZIP file must contain a parsed `manifest.json` at the root folder mapping the exact lineage and files:

```json
{
  "project_id": "uuid-string",
  "design_run_id": "uuid-string",
  "building_id": "uuid-string",
  "audience": "owner|engineer|contractor",
  "generated_at": "timestamp",
  "files": [
    {
      "path": "dxf/floor-1.dxf",
      "floor_number": 1,
      "sha256": "hash-string",
      "bytes": 102400,
      "source_status": "verified|preliminary|needs_data"
    }
  ]
}
```

---

## 7. Mandatory Parser-Based Verification (No Magic-Bytes)

All automated tests in the test suite must parse and validate artifacts using genuine format libraries:
* **DXF Validation:** Parse with `ezdxf` to check file version (R2010 / AC1024), units variable `$INSUNITS` = 4, layer tables, and query entities directly to verify layer assignment and XDATA lineage tags.
* **ZIP Validation:** Parse with python `zipfile` to verify integrity, folder structures, and check for forbidden audience leaks.
* **Manifest Validation:** Parse the included `manifest.json` with `json` and validate all fields (`project_id`, `design_run_id`, `bytes`, `sha256`, and `source_status`).
* **AutoCAD/BricsCAD Inspection:** Position manual CAD inspection as secondary visual verification only. The primary gate remains the automated parser checks.
