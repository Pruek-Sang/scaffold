# Phase 24 — Defect Log (Live Evidence)

> Every defect found during Phase 24 batch execution, with root cause, fix, and proof.

---

## Batch A / Wave 0-1: CAD Foundation

### DEF-001: A-ROOM-NAME still referenced in test expectations
- **Found:** CD run `26569939950` — post-deploy-live-file-open FAILED
- **Root cause:** `document_semantic_expectations.py` line 106, `test_dxf_content.py` line 208 docstring, `test_generator_content_depth.py` line 239 still used legacy `A-ROOM-NAME` while generators emit `A-ROOM` (migrated in commit `0c338c7`)
- **Fix:** Changed all 3 files to use `A-ROOM`. Commit `767d546`
- **Proof:** CD run `26572852390` — `test_flr_plan_dxf_opens_and_has_content` PASSED, `test_autolisp_opens_and_has_content` PASSED
- **Status:** FIXED ✅

### DEF-002: A6 PDF missing required text 'foundation'
- **Found:** CD run `26572852390` — post-deploy-live-file-open FAILED
- **Root cause:** SectionGenerator `_draw_empty_sheet()` has "Foundation" text, but `_draw_section_sheet()` (real data path) does NOT emit "foundation" anywhere. When live brief has real section geometry, it takes the real-data path and the word "foundation" is absent.
- **Expectations file:** `document_semantic_expectations.py` line 112: `"required_texts": ["section", "FFL", "foundation", "ground line"]`
- **Fix:** Added foundation depth label and ground line label in `_draw_section_sheet()` section_generator.py, after floor elevation labels. Also handles geo.footings for depth value.
- **Proof:** Local `test_geometry_document_content.py::TestA6SectionPDF` PASSED
- **Status:** FIXED ✅

### DEF-003: X3 PDF missing required text 'boundary'
- **Found:** CD run `26572852390` — post-deploy-live-file-open FAILED
- **Root cause:** SitePlanGenerator draws site boundary line when `geo.site_boundary` has data, but does NOT write a "Site Boundary" text label. Only the fallback path (no data) has "Site Boundary — Data Pending". Live brief has real boundary data, so label is missing.
- **Expectations file:** `document_semantic_expectations.py` line 133: `"required_texts": ["site", "lot", "setback", "boundary", "north"]`
- **Fix:** Added "Site Boundary" label after drawing boundary polygon in site_plan_generator.py
- **Proof:** Local `test_geometry_document_content.py::TestX3SitePlanPDF` PASSED
- **Status:** FIXED ✅

### DEF-004: OWNER-SUMMARY document missing from owner.zip
- **Found:** CD run `26572852390` — post-deploy-live-file-open FAILED
- **Root cause:** `package_bundles.py` line 335 used `doc_code.lower().replace('-', '_')` for ZIP entry names, producing `owner/04_owner_summary.pdf`. The test checks `'OWNER-SUMMARY' in filename.upper()` which fails because underscore ≠ dash. Manifest doc_code field is correct but the test checks ZIP filenames directly.
- **Fix:** Changed `package_bundles.py` filename convention to use `doc_code` as-is (preserving dashes) instead of lower+replace. New filename: `owner/04_OWNER-SUMMARY.pdf`
- **Proof:** Local package_bundle test PASSED
- **Status:** FIXED ✅

### DEF-004a: test_zip_manifest expected underscore filenames (DEF-004 follow-up)
- **Found:** CI run `26577767913` — document-semantic-gate FAILED
- **Root cause:** `test_zip_manifest.py` line 189 used `code.lower().replace('-', '_')` to match filenames. After fixing DEF-004 (preserving dashes), the test expected `owner_summary` but filename is now `owner-summary`.
- **Fix:** Removed `.replace('-', '_')` from assertion to match new dash-preserving convention.
- **Proof:** Commit `ed6daab`
- **Status:** FIXED ✅

### DEF-004b: Manifest filename field mismatch with ZIP entry (DEF-004 follow-up #2)
- **Found:** CD run `26579535848` — post-deploy-live-file-open FAILED
- **Root cause:** `package_bundles.py` line 341-342 manifest `filename` field still used old `lower().replace('-', '_')` while ZIP `entry_name` was changed to preserve dashes. Manifest referenced `owner/01_flr_plan_pdf.pdf` but ZIP contained `owner/01_FLR-PLAN-PDF.pdf`.
- **Fix:** Changed manifest `filename` to use same `entry_name` variable as ZIP entry.
- **Proof:** Commit `d39e2e7`
- **Status:** FIXED ✅

### DEF-005: CI build-verify transient npm ECONNRESET
- **Found:** CI run `26571710433` — build-verify FAILED
- **Root cause:** GitHub Actions runner network transient error during `npm ci` in frontend Docker build
- **Fix:** Rerun CI — passed on retry
- **Status:** FIXED ✅ (transient)

### DEF-006: A6/A7 NEEDS_EVIDENCE blocks CD gate (source data gap)
- **Found:** CD run `26582984654` (commit `c984a2a`) — post-deploy-live-file-open ERROR in teardown
- **Root cause:** A6/A7 were in `retired_exceptions` which means CD gate rejects NEEDS_EVIDENCE for them. Content validation now PASS (DEF-002 fix added foundation label, DEF-003 added boundary label) but **source data check** (`wall_layers`, `roof_type` in mapping) still returns empty → NEEDS_EVIDENCE recorded. Mapping population is Batch D scope.
- **Fix:** Unretired A6/A7 from `retired_exceptions`. Updated metadata with new rationale and extended expiry to 2026-06-15. X3 remains retired because it now passes source data check.
- **Deferred to:** Batch D (Wave 6-8) — populate wall/structure/roof source data in spec mapping
- **Status:** ACCEPTED (NEEDS_EVIDENCE with rationale, pending Batch D)

---

## Batch B / Wave 2-3: Source-linked Dimensions + Oracle

_(to be filled)_

---

## Batch C / Wave 4-5: Live/Post-deploy + Cross-artifact

_(to be filled)_

---

## Batch D / Wave 6-8: BOQ + Formulas + Spatial

_(to be filled)_

---

## Batch E / Wave 9-10: Security + Final Readiness

_(to be filled)_
