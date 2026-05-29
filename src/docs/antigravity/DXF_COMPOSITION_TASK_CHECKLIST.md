# DXF Composition & One-House Deliverable — Task Checklist

This checklist tracks the design, development, and validation stages of the DXF composition refactoring.

---

## 1. Design & Handoff Phase
- `[x]` Deepen design validation using Graphify and BM25 RAG query evidence
- `[x]` Inspect `base.py`, `exports.py`, `dxf_generator.py`, `layout_engine.py`, `geometry_runtime.py`, and `package_bundles.py`
- `[x]` Identify floor stacking drawing corruption bug in `dxf_generator.py`
- `[x]` Propose product modes and decision rules for "1 fileบ้าน"
- `[x]` Map database schemas to `GeneratorInput` geometry payloads and identify missing tables
- `[x]` Design sequence for refactoring `DXFGenerator` into `CompositeAssembler` and contributors
- `[x]` Define test criteria and negative controls (room overlap, disjoint floor bounding boxes, lineage checks, preview-only guards)
- `[x]` Create `dxf_composition_handoff.md` design document under `src/docs/antigravity/`
- `[x]` Revise handoff document to include Neon DB verification, per-floor combined lineage, and explicit Mode 1 ZIP paths
- `[x]` Refine plan with typed `DXFCompositionInput` schemas, 9-table mapping, and mandatory `ezdxf` / `zipfile` / `json` parser tests

---

## 2. Refactoring & Code Modification Phase (Pending Approval)
- `[ ]` Refactor `GeneratorInput` schema in `base.py` to add typed `DXFCompositionInput` fields
- `[ ]` Update database query logic in `exports.py` to fetch room boundaries, wall segments, openings, and all 9 geometry tables
- `[ ]` Implement `CompositeAssembler` orchestrator in `dxf_generator.py`
- `[ ]` Convert monolithic drawing loop into trade contributors (`ArchContributor`, `OpeningContributor`, etc.)
- `[ ]` Implement Mode 1 floor splitting and Mode 2 side-by-side spacing with `5000mm` gap
- `[ ]` Add per-floor anchor entities with full ezdxf XDATA lineage in Mode 2 and Mode 3
- `[ ]` Update `package_bundles.py` to output multiple floor files in package and generate structured `manifest.json`

---

## 3. Testing & Verification Phase
- `[ ]` Add room boundary overlap test to semantic suite
- `[ ]` Add symbol point-in-polygon verification test
- `[ ]` Add Mode 2 disjoint bounding box spacing test
- `[ ]` Add lineage check test to verify all files inside audience ZIP share parent design run id using actual ezdxf XDATA queries
- `[ ]` Validate ZIP structure using zipfile library and check manifest.json schema fields
- `[ ]` Add preview geometry guard verification tests
- `[ ]` Verify that all tests pass cleanly in local pytest run
