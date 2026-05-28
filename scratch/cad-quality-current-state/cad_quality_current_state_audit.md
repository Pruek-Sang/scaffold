# CAD Quality Gate Current-State Audit

Scope: read-only audit against `src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md` acceptance matrix rows 1-25.
This is not a PASS claim. It separates current code/test presence from live/post-deploy proof.

## Status Summary

- EXISTING_FILE_OPEN_ONLY: 1
- FAIL_CONTRACT: 1
- FAIL_CONTRACT_RISK: 1
- LOCAL_ONLY: 1
- NEEDS_IMPLEMENTATION: 12
- NEEDS_TEST_PROMOTION: 2
- PARTIAL_LOCAL_ONLY: 1
- PARTIAL_RISK: 1
- PARTIAL_SHALLOW: 3
- PASS_CURRENT_SHALLOW: 1
- SEPARATE_GATE_NOT_CAD_QUALITY: 1

## Matrix

| Requirement | Doc row | Code exists | Parser test exists | Live/post-deploy proof exists | Status | Fix owner |
| --- | --- | --- | --- | --- | --- | --- |
| AC1024 / mm | src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md:856 | Yes: DXFGenerator creates AC1024 and $INSUNITS=4 in dxf_generator.py:80-82. | Yes: validate_dxf_format and assert_dxf_unit_contract check version/units. | Shallow: live file-open parses FLR-PLAN-DXF and checks version/units. | PASS_CURRENT_SHALLOW | None for baseline; cad_quality.py should keep it as row 1. |
| Canonical layers | src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md:857 | Partial: drawing_conventions.py has A/* and X-SCAL-BAR only; generator emits E-LITE/E-POWR/S-PIPE-CW/S-PIPE-DR without layer registration. | Partial: validators check layer membership but currently use older E-LIGHT/E-POWER/S-PIPE names. | Shallow: live file-open checks layers only for generated artifact; it may not exercise E/S entities. | FAIL_CONTRACT_RISK | Wave 1: canonical layer table + validator/doc alignment. |
| Audit XDATA per floor | src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md:858 | Partial: add_anchor writes SCAFFOLD XDATA per floor; many entities have XDATA but dimensions do not carry dim_id. | Local tests check XDATA existence, not per-floor completeness. | No exact live row verdict. | PARTIAL_LOCAL_ONLY | Wave 2: XDATA schema and parser completeness. |
| Manifest lineage | src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md:859 | Partial: mode_1 ZIP writes manifest.json with sha256 and floor list. | Partial: live file-open checks manifest presence, not full lineage/hash contract. | Shallow manifest presence only. | PARTIAL_SHALLOW | Wave 3: cad_quality manifest checks. |
| Building != Run id | src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md:860 | No in export mapping: exports.py:378 sets building_id = design_run.id. | No manifest comparison guard. | No. | FAIL_CONTRACT | Wave 2/3: export mapping must use real building row id; parser must compare. |
| Floor 1..N contiguous | src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md:861 | Partial: manifest records supplied floor numbers; generator does not enforce contiguous numbering. | No exact manifest floors[] contiguous guard. | No exact row verdict. | NEEDS_TEST_PROMOTION | Wave 3: manifest verifier. |
| Scale viewport == label | src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md:862 | No real viewport scale proof; title/label says 1:50. | No viewport ratio parser. | No. | NEEDS_IMPLEMENTATION | Wave 3/4: cad_quality scale parser + generator viewport or explicit scale proof. |
| Scale bar matches | src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md:863 | Partial: _draw_scale_bar creates graphics and label. | Local tests check presence only; no bbox/model-length ratio. | No exact scale-bar ratio verdict. | PARTIAL_SHALLOW | Wave 3: scale-bar measurement parser. |
| Dim count >= 4 (A1) | src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md:864 | Partial: _draw_dimensions emits 2 DIMENSION entities per room. | Local semantic test checks count >= 4 for current fixture. | No row-level live dimension-count verdict. | LOCAL_ONLY | Wave 4: promote to post-deploy CAD quality. |
| Dim value within tolerance | src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md:865 | No: no dim_source_map.json and dimensions have no dim_id XDATA. | No. | No. | NEEDS_IMPLEMENTATION | Wave 2: dim_source_map + dim_id XDATA. |
| DIMSTYLE locked | src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md:866 | No locked SCAFFOLD-DIM-* styles; dimensions use default style. | No. | No. | NEEDS_IMPLEMENTATION | Wave 1: DIMSTYLE bootstrap. |
| Arrows OBLIQUE/CLOSEDFILLED | src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md:867 | No DIMBLK lock. | No. | No. | NEEDS_IMPLEMENTATION | Wave 1: DIMSTYLE terminator lock. |
| Lineweight per layer | src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md:868 | No: LayerSpec has name/color/linetype/description only; _ensure_layers does not set lineweight. | No. | No. | NEEDS_IMPLEMENTATION | Wave 1: LayerSpec lineweight + parser. |
| Title block 10 fields | src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md:869 | Partial: A-TITLE frame and 6 text rows only; no X-TBLK, no 10 ATTRIB/MTEXT fields. | Presence-only local tests. | No field-level live verdict. | PARTIAL_SHALLOW | Wave 1: title block schema. |
| source_status enum | src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md:870 | Partial: manifest floors include source_status; title block does not expose it and export mapping marks verified if any geometry exists. | Partial metadata/source status checks exist outside CAD quality. | No CAD row verdict. | PARTIAL_RISK | Wave 3: per-discipline source status validation. |
| PDF<->DXF scale match | src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md:871 | No cross-artifact join. | No pypdf+ezdxf scale comparison. | No. | NEEDS_IMPLEMENTATION | Wave 5: cross-artifact verifier. |
| PDF<->DXF dim agree | src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md:872 | No dim_id shared key. | No. | No. | NEEDS_IMPLEMENTATION | Wave 5, after Wave 2. |
| No mojibake (PDF) | src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md:873 | Existing PDF font/text generation varies by document. | Yes in live file-open for PDF text extraction, but not tied to CAD floor PDF/DXF pair. | Existing file-open proof, not CAD-quality row verdict. | EXISTING_FILE_OPEN_ONLY | Wave 5: include paired floor PDF where applicable. |
| Mode 2 no stacking | src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md:874 | Partial: mode_2 offsets floors side-by-side by width + 5000mm. | No bbox disjoint parser. | No. | NEEDS_TEST_PROMOTION | Wave 3/4: bbox parser and live run. |
| Verdict gate fail-closed | src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md:875 | No dedicated CAD quality verdict gate yet. | No cad_quality.py verdict output. | No CAD quality post-deploy job. | NEEDS_IMPLEMENTATION | Wave 3/4: cad_quality.py + post-deploy job. |
| A6 section markers | src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md:876 | A6 source materialization exists, but FLR-PLAN-DXF does not draw section markers on A-ANNO. | No CAD parser for section marker entities. | No. | NEEDS_IMPLEMENTATION | Wave 5 or A6 DXF scope: generator + parser. |
| A7 roof geometry | src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md:877 | Roof source can be mapped, but current FLR-PLAN-DXF does not draw roof entities. | No A7 DXF entity parser. | No. | NEEDS_IMPLEMENTATION | Wave 5 or A7 DXF scope. |
| X3 setback compliance | src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md:878 | Site boundary can be mapped, but current FLR-PLAN-DXF does not draw site/setback entities. | No X3 DXF setback/table parser. | No. | NEEDS_IMPLEMENTATION | Wave 5 or X3 DXF scope. |
| DIMSCALE per layout | src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md:879 | No layout DIMSCALE/annotative decision enforced. | No. | No. | NEEDS_IMPLEMENTATION | Wave 1 plus Claude decision on fixed-scale vs annotative. |
| Visual gate clean | src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md:880 | Separate Visual Live Gate exists outside CAD quality scope. | Separate Playwright visual tests, not CAD parser. | Separate live visual job; not revalidated by this read-only audit. | SEPARATE_GATE_NOT_CAD_QUALITY | No CAD owner; keep as dependency only. |

## Reality Probe Pointer

- Generated format: `zip`
- ZIP entries: `dxf/floor-1.dxf, dxf/floor-2.dxf, manifest.json`
- Manifest present: `True`
- Parsed DXF files: `2`

Detailed probe JSON/MD is written next to this report.
