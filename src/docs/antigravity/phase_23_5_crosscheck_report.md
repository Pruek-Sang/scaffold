# Phase 23.5 Spec Compliance Crosscheck & Code Audit Report

**Date:** 2026-05-23  
**Audience:** Engineer-of-Record, QA Lead, Cipher Orchestrator  
**Status:** COMPLETE (No-code local crosscheck audit)  
**Target Repository:** `D:\Linux_Work\SCAFFOLD`  
**Report File Path:** [phase_23_5_crosscheck_report.md](file:///D:/Linux_Work/SCAFFOLD/src/docs/antigravity/phase_23_5_crosscheck_report.md)

---

## 1. Executive Summary

This audit performs a comprehensive crosscheck of the current SCAFFOLD codebase against Phase 23.5 specifications, covering **Track A** (Product/BIM/Document Generator specifications) and **Track B** (Test/Acceptance/DoD contracts).

The audit reveals a strong foundational framework capable of running an end-to-end document generation pipeline. However, significant architectural gaps remain before reaching Level of Development (LOD) 300 (Construction Document) readiness:
- **Track A Findings:** Of the 22 required document outputs, **11 are partially implemented (GAP)**, **9 are missing entirely (NOT_IMPLEMENTED)**, and only **2 are fully compliant (NO_CHANGE_REQUIRED)**.
- **Key Realizations:**
  1. **Heuristic Layout (BIM Centerlines Gap):** The generators bypass the spatial database. Coordinates are generated in-memory via row-packing heuristics. The migration `020_bim_geometry_runtime.py` is currently a **proposed draft** rather than an active part of the database deployment.
  2. **PDF Font Embedding Gap:** PDF generators hardcode `Helvetica` for Thai text rendering, which blocks proper visualization. This is a font registration and embedding gap, not an encoding bug.
  3. **DXF Encoding:** DXF generators use UTF-8. Forcing legacy encodings (like TIS-620) is a **compatibility risk** rather than a confirmed bug and must be tested against target legacy CAD packages first.

---

## 2. Track A — Product / BIM / Document Generator Crosscheck

This section details the compliance status of each document code specified in the v1.1 Document Catalog and Layout Specifications.

| Doc Code | Document Name | Verdict | Code Location | Key Gap / Details |
|----------|---------------|---------|---------------|-------------------|
| **A1-PDF** | Floor Plans (PDF) | **GAP** | [floor_plan_pdf_generator.py](file:///D:/Linux_Work/SCAFFOLD/src/backend/app/services/generators/floor_plan_pdf_generator.py) | Draws basic room rectangles; lacks door swing arcs, window frame symbols, overall dimensioning, and structural details. |
| **A1-DXF** | Floor Plans (DXF) | **GAP** | [dxf_generator.py](file:///D:/Linux_Work/SCAFFOLD/src/backend/app/services/generators/dxf_generator.py) | Closed room polylines exist on A-ROOM-AREA layer, but lacks block inserts for doors/windows, wall graphs, and paper-space viewports. |
| **A2** | Elevations | **NOT_IMPLEMENTED** | — | No elevation generator file exists. |
| **A3** | Door Schedule | **GAP** | [boq_generator.py](file:///D:/Linux_Work/SCAFFOLD/src/backend/app/services/generators/boq_generator.py) | Combined under the `BOQ-DW` schedule with quantities only; lacks detailed D1/D2 tagging, door dimensions, hardware sets, and frame specs. |
| **A4** | Window Schedule | **GAP** | [boq_generator.py](file:///D:/Linux_Work/SCAFFOLD/src/backend/app/services/generators/boq_generator.py) | Combined under the `BOQ-DW` schedule with quantities only; lacks detailed W1/W2 tagging, glass types, and frame specs. |
| **A5** | Architecture BOQ | **NO_CHANGE_REQUIRED** | [boq_generator.py](file:///D:/Linux_Work/SCAFFOLD/src/backend/app/services/generators/boq_generator.py) | Properly filters and exports architectural elements to `BOQ-ARCH` XLSX. |
| **A6** | Building Sections | **NOT_IMPLEMENTED** | — | No building section generator exists. |
| **A7** | Roof Plan | **NOT_IMPLEMENTED** | — | No roof plan generator exists. |
| **E1** | SLD + Panel Schedule | **GAP** | [sld_generator.py](file:///D:/Linux_Work/SCAFFOLD/src/backend/app/services/generators/sld_generator.py) | Generates a text-based SLD; lacks dynamic breaker ratings, earthing/grounding schemes, and detailed feeder sizing. |
| **E2** | Load Schedule | **GAP** | [schedule_generator.py](file:///D:/Linux_Work/SCAFFOLD/src/backend/app/services/generators/schedule_generator.py) | Generates `LOAD-SCHEDULE` sheet; lacks phase balance (1φ vs 3φ) calculations, cable/conduit routing, and circuit loading validation. |
| **E3** | Lighting RCP | **NOT_IMPLEMENTED** | — | No Reflected Ceiling Plan generator exists. |
| **E4** | Receptacle Plan | **NOT_IMPLEMENTED** | — | No receptacle layout generator exists. |
| **E5** | AutoLISP | **GAP** | [autolisp_generator.py](file:///D:/Linux_Work/SCAFFOLD/src/backend/app/services/generators/autolisp_generator.py) | Generates LISP scripts using legacy/deprecated layers instead of the new canonical layer specs. |
| **C1** | Structural Calc | **GAP** | [structural_calc_generator.py](file:///D:/Linux_Work/SCAFFOLD/src/backend/app/services/generators/structural_calc_generator.py) | Outputs basic PDF calculations; lacks LRFD design code combinations (วสท. / ACI 318) and tributary area checks. |
| **C2** | Rebar Schedule | **GAP** | [schedule_generator.py](file:///D:/Linux_Work/SCAFFOLD/src/backend/app/services/generators/schedule_generator.py) | Generates static estimated rebar lists; lacks dynamic calculations based on structural elements and DB10/RB6 sizing validation. |
| **C3** | Load Combinations | **NOT_IMPLEMENTED** | — | No structural load combination reports exist. |
| **C4** | Foundation Plan | **NOT_IMPLEMENTED** | — | No foundation plan or schedule sheet generator exists. |
| **S1** | Pipe Layout | **GAP** | [pipe_layout_generator.py](file:///D:/Linux_Work/SCAFFOLD/src/backend/app/services/generators/pipe_layout_generator.py) | Draws disconnected fixture nodes; lacks real 3D pipe routing segments and slope calculations. |
| **S2** | Fixture Schedule | **GAP** | [schedule_generator.py](file:///D:/Linux_Work/SCAFFOLD/src/backend/app/services/generators/schedule_generator.py) | Generates static tables; lacks dynamic WSFU/DFU (Water Supply/Drainage Fixture Unit) calculations. |
| **S3** | Pump & Tank Calc | **GAP** | [pump_calc_generator.py](file:///D:/Linux_Work/SCAFFOLD/src/backend/app/services/generators/pump_calc_generator.py) | Demands and heads use static values; lacks dynamic sizing calculations. |
| **X1** | Project Summary | **NO_CHANGE_REQUIRED** | [owner_summary_generator.py](file:///D:/Linux_Work/SCAFFOLD/src/backend/app/services/generators/owner_summary_generator.py) | Satisfies the specification for the X1 document. |
| **X2** | Validation Report | **GAP** | [audit_pack_generator.py](file:///D:/Linux_Work/SCAFFOLD/src/backend/app/services/generators/audit_pack_generator.py) | Generates basic metadata validation status, but lacks validation rule details. |
| **X3** | Site Plan | **NOT_IMPLEMENTED** | — | No lot-level site plan generator exists. |

### 2.1 Code Audit: Heuristic Layout Generator vs. Database Geometry Schema
While the database migration [020_bim_geometry_runtime.py](file:///D:/Linux_Work/SCAFFOLD/src/database/migrations/versions/020_bim_geometry_runtime.py) successfully registers the spatial geometry schema (e.g. `RoomBoundaryVertex`, `WallSegment`, `Opening`), the document generator pipeline does not query these tables. 

Instead, [floor_plan_pdf_generator.py:L235-240](file:///D:/Linux_Work/SCAFFOLD/src/backend/app/services/generators/floor_plan_pdf_generator.py#L235-L240) calls the row-packing heuristic layout engine:
```python
235:             generate_layout(
236:                 rooms=floor["rooms"],
237:                 floor_id=floor["floor_id"],
238:                 floor_name=floor["floor_name"],
239:                 floor_number=floor["floor_number"],
240:             )
```

In [layout_engine.py:L90-157](file:///D:/Linux_Work/SCAFFOLD/src/backend/app/services/calculators/layout_engine.py#L90-L157), coordinates (`x`, `y`) are dynamically calculated *in-memory* by placing rooms left-to-right up to a `MAX_ROW_WIDTH_M` of 10 meters.

**Database Schema Integration Gap:**
Furthermore, the migration `020_bim_geometry_runtime.py` is currently a proposed draft and is not fully integrated into the active migration deployment state. There is also no materialization logic in [brief_materialization.py](file:///D:/Linux_Work/SCAFFOLD/src/backend/app/services/brief_materialization.py) to write layout geometry to these tables.

### 2.2 Code Audit: Helvetica Font Fallback (Thai Text Rendering Blocker)
In [floor_plan_pdf_generator.py:L69-73](file:///D:/Linux_Work/SCAFFOLD/src/backend/app/services/generators/floor_plan_pdf_generator.py#L69-L73) and [L95-96](file:///D:/Linux_Work/SCAFFOLD/src/backend/app/services/generators/floor_plan_pdf_generator.py#L95-L96), the generator registers a fallback to **Helvetica** because the `Sarabun-Regular.ttf` font asset is not bundled in the environment.

This is a widespread issue across PDF generators. For instance, [owner_summary_generator.py](file:///D:/Linux_Work/SCAFFOLD/src/backend/app/services/generators/owner_summary_generator.py) hardcodes Thai text:
```python
291:             "รายงานนี้สร้างโดยอัตโนมัติจากระบบ SCAFFOLD — "
292:             "โปรดตรวจสอบโดยวิศวกรผู้มีใบอนุญาตก่อนใช้งาน"
```
But formats it using:
```python
343:                 "Small", fontName="Helvetica", fontSize=8,
```
This forces a fallback to Helvetica, which has no Thai glyphs, resulting in empty/blank character rendering on the page.

---

## 3. Track B — Test / Acceptance / DoD Contract Upgrade

This section crosschecks the active test suite against the requirements defined in the Refactor and Testing specifications.

| Requirement | Verdict | Current Status | Gap / Technical Debt |
|-------------|---------|----------------|----------------------|
| **Lineage & Scenario Validation** | **SATISFIED** | [test_child_resource_access.py](file:///D:/Linux_Work/SCAFFOLD/src/backend/tests/test_child_resource_access.py) | Verifies correct scoping of `project_id` → `design_run_id` → `export_id`. |
| **User & Tenant Isolation** | **SATISFIED** | [test_child_resource_access.py](file:///D:/Linux_Work/SCAFFOLD/src/backend/tests/test_child_resource_access.py) | Verifies that User B cannot download or access User A's design runs and exports (returns HTTP 404). |
| **Thai Encoding Validation** | **GAP / RISK** | [test_thai_encoding.py](file:///D:/Linux_Work/SCAFFOLD/src/backend/tests/encoding/test_thai_encoding.py) | Only tests JSON serialization and deserialization. It does not validate binary streams (`.pdf`, `.dxf`, `.xlsx`) to ensure they do not produce Mojibake in standard reader clients. |
| **Negative Controls** | **GAP** | — | There are no tests for corrupt input payloads, malformed brief files, or incorrect request parameters. |
| **Review Packet Automated Check** | **GAP** | — | No automated validator checks output packages against `REVIEW_PACKET_CONTRACT.md`. |
| **Live Acceptance Testing** | **SATISFIED** | `live-integration.spec.ts` | Runs Playwright tests against deployed environment. |
| **File-Open Proof** | **GAP** | [test_generators.py](file:///D:/Linux_Work/SCAFFOLD/src/backend/tests/test_generators.py) | Asserts that generated files are non-empty (`size > 500`), but does not verify if they can be opened and parsed by a real CAD or PDF reader. |
| **Magic Byte Checks** | **GAP** | [test_generators.py](file:///D:/Linux_Work/SCAFFOLD/src/backend/tests/test_generators.py) | Uses basic file extension and non-zero size checks without deep structural validations. |
| **xfail/skip Markers Abuse** | **GAP** | [test_future_document_quality.py](file:///D:/Linux_Work/SCAFFOLD/src/backend/tests/semantic/test_future_document_quality.py) | Critical LOD 300 tests (F1–F10, e.g. door/window sched, wall face lines, Sarabun font) are skipped. They lack linked issue numbers, owners, or target milestones. |

### 3.1 DXF Encoding: Compatibility Risk vs. Definite Bug
In [dxf_generator.py:L99](file:///D:/Linux_Work/SCAFFOLD/src/backend/app/services/generators/dxf_generator.py#L99), DXF text is encoded in UTF-8:
```python
99:         content = buf.getvalue().encode("utf-8")
```
Since AutoCAD R2007 (AC1021) and newer natively support UTF-8/Unicode, this format is standards-compliant. Forcing legacy encodings (like TIS-620) is classified as a **compatibility risk** for older CAD clients rather than a bug, and should only be refactored if backed by compatibility test evidence.

---

## 4. Neon Database / Local Test Environment Conflict

Running `pytest` locally fails because the local test suite targets a PostgreSQL database named `scaffold_ci` (via default credentials in `conftest.py`).
Since `scaffold_ci` is missing from the environment, all DB-dependent tests fail with:
`asyncpg.exceptions.InvalidCatalogNameError: database "scaffold_ci" does not exist`

**DoD v1.1 Verification Strategy:**
To reconcile local test executions with the strict post-test acceptance contract, developers must deploy a local PostgreSQL instance, run migration scripts, and seed testing databases (or use Testcontainers / Neon dry-run schema validation). Mocking database queries inside semantic or live integration test suites is explicitly prohibited.

---

## 5. Conclusion & Recommendations

1. **Implement Safe Coercion on Materialization:** Refactor [brief_materialization.py](file:///D:/Linux_Work/SCAFFOLD/src/backend/app/services/brief_materialization.py) to validate and coerce `floor_count` and `bedroom_count` using numeric checks before parsing, preventing uncaught `ValueError`.
2. **Shared Font Helper for PDF Generators:** Write a shared helper to bundle, register, and apply `Sarabun` font globally across all PDF generators (e.g. Owner Summary, Floor Plan, Structural Calc).
3. **Database Geometry Pipeline Deployment:** Deploy the proposed `020_bim_geometry_runtime.py` migration, create seed data, and update [brief_materialization.py](file:///D:/Linux_Work/SCAFFOLD/src/backend/app/services/brief_materialization.py) to write coordinates and vertices.
4. **DXF Compatibility Testing:** Create a test harness using legacy CAD formats to verify encoding requirements before refactoring output encodings.
