# LOD Audit Matrix — SCAFFOLD Document Generators

> **Purpose:** Track LOD (Level of Development) status for all 24 document generators.
> **Date:** 2026-05-26
> **Convention:** SCAFFOLD defines LOD 100 = preliminary concept, LOD 200 = schematic design with approximate quantities, LOD 300 = detailed design with verified geometry.
> **Current `ProjectSpec.lod_level`:** Hardcoded to **100** in `brief.py`. All generators see `spec_json.get("lod_level", 100)` → LOD 100.

---

## Matrix

| # | Doc Code | Document Name | Generator File | Target LOD | Current Honest LOD | Source Data Exists? | Code Exists? | Semantic/Parser Test Exists? | Live Proof Exists? | Status |
|---|----------|---------------|---------------|------------|---------------------|---------------------|-------------|------------------------------|-------------------|--------|
| 1 | OWNER-SUMMARY | Owner Summary Report | `owner_summary_generator.py` | 200 | 200 | ✅ `calc_results.architecture`, `boq_items`, `rooms`, `spec_json` | ✅ | ✅ `test_live_file_open_artifacts.py::TestPDFExport::test_owner_summary_pdf_opens_and_has_content` | NEEDS_EVIDENCE (CD runner only) | LOD_200_ONLY |
| 2 | FLR-PLAN-PDF | Floor Plan PDF | `floor_plan_pdf_generator.py` | 300 | 200 | ✅ `geometry_data` floors/walls/rooms | ✅ | ✅ `test_live_file_open_artifacts.py::TestPDFExport::test_flr_plan_pdf_opens_and_has_content` | NEEDS_EVIDENCE (CD runner only) | LOD_200_ONLY |
| 3 | FLR-PLAN-DXF | Floor Plan DXF | `dxf_generator.py` | 300 | 200 | ✅ `geometry_data` floors/walls/openings | ✅ | ✅ `test_live_file_open_artifacts.py::TestDXFExport::test_flr_plan_dxf_opens_and_has_content` | NEEDS_EVIDENCE (CD runner only) | LOD_200_ONLY |
| 4 | STR-CALC | Structural Calculation | `structural_calc_generator.py` | 200 | 200 | ✅ `calc_results.civil`, `rooms` | ✅ | ✅ `test_live_file_open_artifacts.py::TestPDFExport::test_str_calc_pdf_opens_and_has_content` | NEEDS_EVIDENCE (CD runner only) | LOD_200_ONLY |
| 5 | PUMP-CALC | Pump & Water Supply Calculation | `pump_calc_generator.py` | 200 | 200 | ✅ `calc_results.sanitary`, `rooms`, `spec_json.occupants` | ✅ | ✅ `test_live_file_open_artifacts.py::TestPDFExport::test_pump_calc_pdf_opens_and_has_content` | NEEDS_EVIDENCE (CD runner only) | LOD_200_ONLY |
| 6 | SLD | Single Line Diagram | `sld_generator.py` | 200 | 200 | ✅ `calc_results.electrical`, `circuits` | ✅ | ✅ `test_live_file_open_artifacts.py::TestPDFExport::test_sld_pdf_opens_and_has_content` | NEEDS_EVIDENCE (CD runner only) | LOD_200_ONLY |
| 7 | PIPE-LAYOUT | Pipe Layout | `pipe_layout_generator.py` | 200 | 200 | ✅ `calc_results.sanitary` | ✅ | ✅ `test_live_file_open_artifacts.py::TestPDFExport::test_pipe_layout_pdf_opens_and_has_content` | NEEDS_EVIDENCE (CD runner only) | LOD_200_ONLY |
| 8 | A2 | Elevations | `elevation_generator.py` | 300 | 100 | ✅ `geometry_data` walls/openings/roof | ✅ | ✅ `validate_document_semantics()` via semantic expectations | NEEDS_EVIDENCE (CD runner only) | LOD_200_ONLY |
| 9 | A6 | Building Sections | `section_generator.py` | 300 | 100 | ❌ `geometry_data.section_lines` — empty unless spec_json has section data | ✅ | ✅ `test_live_file_open_artifacts.py::TestAdvancedDocumentProof::test_a6_section_has_source_data` | NEEDS_EVIDENCE (known gap) | NEEDS_DATA |
| 10 | A7 | Roof Plan | `roof_plan_generator.py` | 300 | 100 | ❌ `geometry_data.roof_planes` — empty unless spec_json has roof data | ✅ | ✅ `test_live_file_open_artifacts.py::TestAdvancedDocumentProof::test_a7_roof_plan_has_source_data` | NEEDS_EVIDENCE (known gap) | NEEDS_DATA |
| 11 | C4 | Foundation Plan | `foundation_plan_generator.py` | 300 | 100 | ❌ `geometry_data.footings`/`columns` — empty unless spec_json has foundation data | ✅ | ✅ `test_live_file_open_artifacts.py::TestAdvancedDocumentProof::test_c4_foundation_has_source_data` | NEEDS_EVIDENCE (known gap) | NEEDS_DATA |
| 12 | X3 | Site Plan | `site_plan_generator.py` | 300 | 100 | ❌ `geometry_data.site_boundary` — empty unless spec_json has site data | ✅ | ✅ `test_live_file_open_artifacts.py::TestAdvancedDocumentProof::test_x3_site_plan_has_source_data` | NEEDS_EVIDENCE (known gap) | NEEDS_DATA |
| 13 | X2 | Validation Report | `validation_report_generator.py` | 200 | 200 | ✅ `calc_results` (all disciplines), `rooms`, `boq_items` | ✅ | ✅ `test_live_file_open_artifacts.py::TestAdvancedDocumentProof::test_x2_validation_report_has_source_data` | NEEDS_EVIDENCE (CD runner only) | LOD_200_ONLY |
| 14 | AUTOLISP | AutoLISP Script | `autolisp_generator.py` | 200 | 200 | ✅ `rooms` (dimensions, names) | ✅ | ✅ `test_live_file_open_artifacts.py::TestLSPExport::test_autolisp_opens_and_has_content` | NEEDS_EVIDENCE (CD runner only) | LOD_200_ONLY |
| 15 | BOQ-ARCH | BOQ Architecture | `boq_generator.py` | 200 | 200 | ✅ `boq_items` (discipline=architecture) | ✅ | ✅ `test_live_file_open_artifacts.py::TestXLSXExport::test_boq_arch_xlsx_opens_and_has_content` | NEEDS_EVIDENCE (CD runner only) | LOD_200_ONLY |
| 16 | BOQ-ELEC | BOQ Electrical | `boq_generator.py` | 200 | 200 | ✅ `boq_items` (discipline=electrical) | ✅ | ✅ `test_live_file_open_artifacts.py::TestXLSXExport::test_boq_elec_xlsx_opens_and_has_content` | NEEDS_EVIDENCE (CD runner only) | LOD_200_ONLY |
| 17 | BOQ-SAN | BOQ Sanitary | `boq_generator.py` | 200 | 200 | ✅ `boq_items` (discipline=sanitary) | ✅ | ✅ `test_live_file_open_artifacts.py::TestXLSXExport::test_boq_san_xlsx_opens_and_has_content` | NEEDS_EVIDENCE (CD runner only) | LOD_200_ONLY |
| 18 | BOQ-CONC | BOQ Concrete | `boq_generator.py` | 200 | 200 | ✅ `boq_items` (discipline=civil/concrete) | ✅ | ✅ `test_live_file_open_artifacts.py::TestXLSXExport::test_boq_conc_xlsx_opens_and_has_content` | NEEDS_EVIDENCE (CD runner only) | LOD_200_ONLY |
| 19 | BOQ-DW | BOQ Door/Window | `boq_generator.py` | 200 | 200 | ✅ `boq_items` (discipline=dw) | ✅ | ✅ `test_live_file_open_artifacts.py::TestXLSXExport::test_boq_dw_xlsx_opens_and_has_content` | NEEDS_EVIDENCE (CD runner only) | LOD_200_ONLY |
| 20 | LOAD-SCHEDULE | Load Schedule | `schedule_generator.py` | 200 | 200 | ✅ `calc_results.electrical.circuits` | ✅ | ✅ `test_live_file_open_artifacts.py::TestXLSXExport::test_load_schedule_xlsx_opens_and_has_content` | NEEDS_EVIDENCE (CD runner only) | LOD_200_ONLY |
| 21 | FIXTURE-SCHEDULE | Fixture Schedule | `schedule_generator.py` | 200 | 200 | ✅ `calc_results.sanitary` fixtures | ✅ | ✅ `test_live_file_open_artifacts.py::TestXLSXExport::test_fixture_schedule_xlsx_opens_and_has_content` | NEEDS_EVIDENCE (CD runner only) | LOD_200_ONLY |
| 22 | REBAR-SCHEDULE | Rebar Schedule | `schedule_generator.py` | 200 | 200 | ✅ `calc_results.civil` | ✅ | ✅ `test_live_file_open_artifacts.py::TestXLSXExport::test_rebar_schedule_xlsx_opens_and_has_content` | NEEDS_EVIDENCE (CD runner only) | LOD_200_ONLY |
| 23 | E3 | Lighting RCP | `lighting_rcp_generator.py` | 300 | 100 | ✅ `geometry_data` floors/rooms | ✅ | ✅ `validate_document_semantics()` via semantic expectations | NEEDS_EVIDENCE (CD runner only) | LOD_200_ONLY |
| 24 | E4 | Receptacle Plan | `receptacle_plan_generator.py` | 300 | 100 | ✅ `geometry_data` floors/rooms | ✅ | ✅ `validate_document_semantics()` via semantic expectations | NEEDS_EVIDENCE (CD runner only) | LOD_200_ONLY |
| — | AUDIT-PACK | Audit Package | `audit_pack_generator.py` | 200 | 100 | ✅ `calc_results`, `spec_json` | ✅ | ❌ No semantic test defined | NEEDS_EVIDENCE | LOD_200_ONLY |

---

## Summary

| Category | Count | Items |
|----------|-------|-------|
| **PASS_WITH_EVIDENCE** | 0 | — (no CD-run live evidence in this audit) |
| **LOD_200_ONLY** | 17 | OWNER-SUMMARY, FLR-PLAN-PDF, FLR-PLAN-DXF, STR-CALC, PUMP-CALC, SLD, PIPE-LAYOUT, A2, X2, AUTOLISP, BOQ-ARCH, BOQ-ELEC, BOQ-SAN, BOQ-CONC, BOQ-DW, LOAD-SCHEDULE, FIXTURE-SCHEDULE, REBAR-SCHEDULE, E3, E4, AUDIT-PACK |
| **NEEDS_DATA** | 4 | A6 (sections), A7 (roof), C4 (foundations), X3 (site boundary) |
| **NEEDS_IMPLEMENTATION** | 0 | — |

### Key Gaps

1. **A6 Section (Sections):** `geometry_data.section_lines`, `floors`, and `walls` are empty when spec_json has no floor/wall data. Requires garden/mapping level structure data to populate geometry.
2. **A7 Roof Plan:** `geometry_data.roof_planes` is empty when spec_json has no roof structure. Roof data needs to come from brief mapping.
3. **C4 Foundation Plan:** `geometry_data.footings`, `columns`, `structural_grids` all empty without structural data from mapping.
4. **X3 Site Plan:** `geometry_data.site_boundary` requires lot/site survey data that brief mapping currently doesn't extract.

### LOD Promotion Path

The critical blocker is `brief.py` hardcoding `lod_level=100`. Until this is changed:
- No generator can reach LOD 300 regardless of content quality
- `is_preliminary()` returns `True` for all generators
- "PRELIMINARY" watermark appears on every document
- The `source_status` mechanism in `BaseGenerator._compute_source_status()` supports `verified`/`preliminary`/`needs_data` but doesn't affect the LOD watermark

**Recommended next step:** Implement a LOD promotion pipeline where:
1. `brief.py` mapping can set `lod_level=200` when mapping has all required keys
2. `geometry_loader.load_geometry()` can detect DB-verified geometry and set `source_status="verified"`
3. Generators use `source_status` (not just `lod_level`) to determine watermark behavior
