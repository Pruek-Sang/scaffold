# CAD Executed Coverage And Remaining Proof

This report describes this actual local probe, not a source-name scan of the test suite.
Existing test files and implemented parsers are not proof that a required scenario was executed.
No PDF, native or Cloud proof is inferred. See the retained package and independent readback JSON.

| Requirement | Executed observation | Status | Remaining proof |
| --- | --- | --- | --- |
| AC1024 / mm | Read 3 DXFs; errors=[] | LOCAL_ONLY | Verify the same checks on exact-revision deployed downloads. |
| Canonical layers | Actual verify_dxf_zip_quality readback: checks=['modelspace_canonical_layers'] count=2 failures=[] | LOCAL_ONLY | Verify the same checks on exact-revision deployed downloads. |
| Audit XDATA per floor | Actual per-floor inventory={'dxf/floor-1.dxf': {'entities': 707, 'missing_dim_ids': []}, 'dxf/floor-2.dxf': {'entities': 413, 'missing_dim_ids': []}}; complete per-entity/export lineage is not checked by this summary. | NEEDS_TEST_PROMOTION | Promote full required entity/export XDATA coverage, not only dimension-ID presence. |
| Manifest lineage | Actual floor-file hashes and project/spec/run/export nonempty=True; semantic proof joins are separate quality checks. | LOCAL_ONLY | Verify the same checks on exact-revision deployed downloads. |
| Building != Run id | Actual building=f8a7999a-e7b6-5d1d-8f9b-4637a8859b0b run=4a9df7d9-731d-5ef2-a3e2-70d42fcc5033 | LOCAL_ONLY | Verify the same checks on exact-revision deployed downloads. |
| Floor 1..N contiguous | Actual floors=[1, 2]; declared_count=2 | LOCAL_ONLY | Verify the same checks on exact-revision deployed downloads. |
| Scale viewport == label | Actual roles, finite physical ratio, source tag and plotted title scale; errors=[] | LOCAL_ONLY | Verify the same checks on exact-revision deployed downloads. |
| Scale bar matches | Actual verify_dxf_zip_quality readback: checks=['paperspace_scale_bar'] count=2 failures=[] | LOCAL_ONLY | Verify the same checks on exact-revision deployed downloads. |
| Dim count >= 4 (A1) | Actual primary floor dimension counts={'dxf/floor-1.dxf': 14, 'dxf/floor-2.dxf': 12} | LOCAL_ONLY | Verify the same checks on exact-revision deployed downloads. |
| Dim value within tolerance | Actual verify_dxf_zip_quality readback: checks=['dxf_dim_agreement'] count=2 failures=[] | LOCAL_ONLY | Verify the same checks on exact-revision deployed downloads. |
| DIMSTYLE locked | Actual style attributes are inventoried in probe DXFs; this audit does not compare every locked attribute/override. | NEEDS_TEST_PROMOTION | Compare all required DIMSTYLE attributes and effective entity overrides. |
| Arrows OBLIQUE/CLOSEDFILLED | DIMBLK values are inventoried; no complete per-dimension terminator/block/size comparison executed here. | NEEDS_TEST_PROMOTION | Inspect effective DIMBLK, DIMASZ and block identity per dimension. |
| Lineweight per layer | Actual verify_dxf_zip_quality readback: checks=['canonical_layer_lineweight'] count=118 failures=[] | LOCAL_ONLY | Verify the same checks on exact-revision deployed downloads. |
| Title block 10 fields | Actual verify_dxf_zip_quality readback: checks=['floor_title_block'] count=2 failures=[] | LOCAL_ONLY | Verify the same checks on exact-revision deployed downloads. |
| source_status enum | Actual enum membership=True; enum validity never certifies missing source as verified. | LOCAL_ONLY | Verify the same checks on exact-revision deployed downloads. |
| PDF<->DXF scale match | NOT_EXECUTED: no paired PDF was supplied to this local probe. A test function name is not execution evidence. | NEEDS_DATA | Supply the actual same-run floor-plan PDF; execute paired scale/dimension/glyph checks. |
| PDF<->DXF dim agree | NOT_EXECUTED: no paired PDF was supplied to this local probe. A test function name is not execution evidence. | NEEDS_DATA | Supply the actual same-run floor-plan PDF; execute paired scale/dimension/glyph checks. |
| No mojibake (PDF) | NOT_EXECUTED: no paired PDF was supplied to this local probe. A test function name is not execution evidence. | NEEDS_DATA | Supply the actual same-run floor-plan PDF; execute paired scale/dimension/glyph checks. |
| Mode 2 no stacking | NOT_EXECUTED: this generated probe is mode_1, not a measured mode_2 disjoint-bounds run. | NEEDS_TEST_PROMOTION | Execute combined mode and measure every required floor bounding box. |
| Verdict gate fail-closed | Actual independent quality=FAIL local=FAIL errors=['Auxiliary sheets below local Phase 28 contract: ELEV-SOUTH, ELEV-NORTH, ELEV-WEST, ELEV-EAST']; truth=PASS errors=[]; binding=[]. Reader rejection is local gate evidence, NOT package acceptance or deployed gate execution. | LOCAL_ONLY | Verify the same checks on exact-revision deployed downloads. |
| A6 section markers | Actual declared composition source section_lines=0; no complete row-specific compliance verdict is inferred from absent or merely present source. | NEEDS_DATA | Use actual section_lines source and inspect every relevant emitted sheet/instance; never invent source to pass. |
| A7 roof geometry | Actual declared composition source roof=False; no complete row-specific compliance verdict is inferred from absent or merely present source. | NEEDS_DATA | Use actual roof source and inspect every relevant emitted sheet/instance; never invent source to pass. |
| X3 setback compliance | Actual declared composition source site_boundary=False; no complete row-specific compliance verdict is inferred from absent or merely present source. | NEEDS_DATA | Use actual site_boundary source and inspect every relevant emitted sheet/instance; never invent source to pass. |
| DIMSCALE per layout | Primary style attributes are inventoried; this audit has not joined every effective dimension style to every auxiliary layout. | NEEDS_TEST_PROMOTION | Execute complete per-layout style/override association and physical text-size checks. |
| Visual gate clean | NOT_EXECUTED: this CLI does not open a browser or native AutoCAD. | SEPARATE_GATE_NOT_CAD_QUALITY | Run actual deployed UI/native visual checks on the same export. |
