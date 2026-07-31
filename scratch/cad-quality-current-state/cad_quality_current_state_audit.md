# CAD Quality Gate Current-State Audit

Scope: read-only audit against `src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md` acceptance matrix rows 1-25.
This is not a PASS claim. It separates current code/test presence from live/post-deploy proof.

## Status Summary

- EXISTING_FILE_OPEN_ONLY: 1
- LOCAL_ONLY: 14
- LOCAL_TEST_ONLY: 2
- NEEDS_IMPLEMENTATION: 4
- NEEDS_TEST_PROMOTION: 1
- PARTIAL_SHALLOW: 1
- PASS_CURRENT_SHALLOW: 1
- SEPARATE_GATE_NOT_CAD_QUALITY: 1

## Matrix

| Requirement | Doc row | Code exists | Parser test exists | Live/post-deploy proof exists | Status | Fix owner |
| --- | --- | --- | --- | --- | --- | --- |
| AC1024 / mm | src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md:856 | Yes: DXFGenerator creates AC1024 and $INSUNITS=4 in dxf_generator.py:80-82. | Yes: validate_dxf_format and assert_dxf_unit_contract check version/units. | Shallow: live file-open parses FLR-PLAN-DXF and checks version/units. | PASS_CURRENT_SHALLOW | None for baseline; cad_quality.py should keep it as row 1. |
| Canonical layers | src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md:857 | Yes locally: drawing_conventions.py registers architecture, electrical, sanitary, civil, and title/scale layers used by the generator. | Reality probe validator_unknown_layers is empty for every floor: True. | Not proven for the deployed artifact in this audit. | LOCAL_ONLY | Promote the same canonical-layer parser to blocking post-deploy CAD quality. |
| Audit XDATA per floor | src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md:858 | Yes locally: generated walls, openings, rooms, annotations, MEP entities, and DIMENSION entities carry SCAFFOLD XDATA. | Reality probe finds XDATA and no dimensions missing dim_id on every floor: True. | No exact deployed per-floor XDATA verdict yet. | LOCAL_ONLY | Promote per-floor XDATA and dim_id completeness to blocking post-deploy CAD quality. |
| Manifest lineage | src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md:859 | Yes locally: manifest includes project/spec/run/export lineage plus per-floor SHA-256. | Reality probe re-hashes every floor and rejects missing lineage: True. | The live validator contains the same lineage/hash checks; deployed execution is still required. | LOCAL_ONLY | Run the promoted validator against the deployed UI download. |
| Building != Run id | src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md:860 | Yes locally: export mapping uses project/building identity independently from design_run_id. | Reality probe compares manifest building_id and design_run_id: True. | Not yet executed against the deployed artifact. | LOCAL_ONLY | Promote the comparison to the deployed CAD verdict. |
| Floor 1..N contiguous | src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md:861 | Yes for generated per-floor packages: manifest preserves sorted floor numbers. | Reality probe validates floors exactly 1..N: True. | Not yet executed against the deployed artifact. | LOCAL_ONLY | Run the same guard on the live downloaded ZIP. |
| Scale viewport == label | src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md:862 | Yes locally: each Layout1 owns one paperspace viewport and a matching title-block scale. | Reality probe computes view_height/paper_height and compares viewport XDATA: True. | Not yet executed against the deployed artifact. | LOCAL_ONLY | Run the same parser on the live downloaded ZIP. |
| Scale bar matches | src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md:863 | Partial: _draw_scale_bar creates graphics and label. | Local tests check presence only; no bbox/model-length ratio. | No exact scale-bar ratio verdict. | PARTIAL_SHALLOW | Wave 3: scale-bar measurement parser. |
| Dim count >= 4 (A1) | src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md:864 | Partial: _draw_dimensions emits 2 DIMENSION entities per room. | Local semantic test checks count >= 4 for current fixture. | No row-level live dimension-count verdict. | LOCAL_ONLY | Wave 4: promote to post-deploy CAD quality. |
| Dim value within tolerance | src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md:865 | Yes locally: ZIP contains per-floor dim_source_map and dimensions carry matching dim_id XDATA. | Reality probe confirms per-floor proof paths/hashes and complete dimension IDs: True. | No deployed source-map tolerance verdict yet. | LOCAL_ONLY | Run the same tolerance comparison against the live downloaded ZIP. |
| DIMSTYLE locked | src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md:866 | Yes locally: generator bootstraps SCAFFOLD-DIM plan/elevation/detail styles. | Reality probe parses each floor's scale-specific SCAFFOLD-DIM-PLAN style and confirms it is used: True. | No deployed DIMSTYLE verdict yet. | LOCAL_ONLY | Promote DIMSTYLE attribute checks to post-deploy CAD quality. |
| Arrows OBLIQUE/CLOSEDFILLED | src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md:867 | Yes locally: plan/detail styles use OBLIQUE and elevation styles use AutoCAD CLOSEDFILLED default. | Reality probe parses DIMBLK values from generated styles: True. | No deployed arrow-style verdict yet. | LOCAL_ONLY | Promote parsed DIMBLK checks to post-deploy CAD quality. |
| Lineweight per layer | src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md:868 | Yes locally: LayerSpec carries hundredths-mm lineweight and generator writes it to DXF layer records. | Reality probe confirms representative A-WALL=50, A-DIMS=13, X-TBLK=35: True. | No deployed lineweight verdict yet. | LOCAL_ONLY | Promote full canonical lineweight table comparison to post-deploy CAD quality. |
| Title block 10 fields | src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md:869 | Yes locally: X-TBLK block reference exposes project, sheet, scale, date, run/export lineage, status, and LOD attributes. | Reality probe extracts at least 10 title-block values from every floor: True. | No field-level deployed verdict yet. | LOCAL_ONLY | Promote title-block field/schema checks to post-deploy CAD quality. |
| source_status enum | src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md:870 | Yes locally: manifest records floor and per-discipline source status without upgrading absent MEP data. | Reality probe validates the allowed enum for every floor and discipline: True. | Not yet executed against the deployed artifact. | LOCAL_ONLY | Run the same enum guard on the live downloaded ZIP. |
| PDF<->DXF scale match | src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md:871 | Yes locally: Floor Plan PDF publishes per-floor drawing_scales and DXF publishes the same scale in metadata, DIMSTYLE, viewport, and title block. | Paired pypdf+ezdxf test compares PDF metadata/text with the generated DXF scale: True. | No paired deployed PDF/DXF scale verdict yet. | LOCAL_TEST_ONLY | Promote the paired scale comparison to the deployed export gate. |
| PDF<->DXF dim agree | src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md:872 | Yes locally: PDF emits source dimensions in millimetres and DXF dimensions carry shared dim_id XDATA. | Paired test checks 6000/8000 mm PDF labels against DXF room-1-width/room-1-length measurements: True. | No paired deployed PDF/DXF dimension verdict yet. | LOCAL_TEST_ONLY | Promote the paired dimension comparison to the deployed export gate. |
| No mojibake (PDF) | src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md:873 | Existing PDF font/text generation varies by document. | Yes in live file-open for PDF text extraction, but not tied to CAD floor PDF/DXF pair. | Existing file-open proof, not CAD-quality row verdict. | EXISTING_FILE_OPEN_ONLY | Wave 5: include paired floor PDF where applicable. |
| Mode 2 no stacking | src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md:874 | Partial: mode_2 offsets floors side-by-side by width + 5000mm. | No bbox disjoint parser. | No. | NEEDS_TEST_PROMOTION | Wave 3/4: bbox parser and live run. |
| Verdict gate fail-closed | src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md:875 | No dedicated CAD quality verdict gate yet. | No cad_quality.py verdict output. | No CAD quality post-deploy job. | NEEDS_IMPLEMENTATION | Wave 3/4: cad_quality.py + post-deploy job. |
| A6 section markers | src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md:876 | A6 source materialization exists, but FLR-PLAN-DXF does not draw section markers on A-ANNO. | No CAD parser for section marker entities. | No. | NEEDS_IMPLEMENTATION | Wave 5 or A6 DXF scope: generator + parser. |
| A7 roof geometry | src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md:877 | Roof source can be mapped, but current FLR-PLAN-DXF does not draw roof entities. | No A7 DXF entity parser. | No. | NEEDS_IMPLEMENTATION | Wave 5 or A7 DXF scope. |
| X3 setback compliance | src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md:878 | Site boundary can be mapped, but current FLR-PLAN-DXF does not draw site/setback entities. | No X3 DXF setback/table parser. | No. | NEEDS_IMPLEMENTATION | Wave 5 or X3 DXF scope. |
| DIMSCALE per layout | src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md:879 | Yes locally: fixed-scale DIMSTYLE is selected from the per-floor drawing scale. | Reality probe compares DIMSTYLE.dimscale with the manifest drawing scale: True. | Not yet executed against the deployed artifact. | LOCAL_ONLY | Run the same DIMSTYLE guard on the live downloaded ZIP. |
| Visual gate clean | src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md:880 | Separate Visual Live Gate exists outside CAD quality scope. | Separate Playwright visual tests, not CAD parser. | Separate live visual job; not revalidated by this read-only audit. | SEPARATE_GATE_NOT_CAD_QUALITY | No CAD owner; keep as dependency only. |

## Reality Probe Pointer

- Generated format: `zip`
- ZIP entries: `dxf/floor-1.dxf, dxf/floor-2.dxf, manifest.json, proofs/cross_artifact_verdict.json, proofs/dim_label_map_floor-1.json, proofs/dim_label_map_floor-2.json, proofs/dim_source_map_floor-1.json, proofs/dim_source_map_floor-2.json`
- Manifest present: `True`
- Parsed DXF files: `2`

Detailed probe JSON/MD is written next to this report.
