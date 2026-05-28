# CAD Test Coverage Gap Audit

This audit answers what the current tests really measure. Green here does not mean Phase 24 CAD Quality accepted.

| Test file | Current proof | Quality depth | Missing for CAD gate | Promotion |
| --- | --- | --- | --- | --- |
| src/backend/tests/semantic/test_dxf_content.py | Local semantic DXF parse; expected layers; units; room text; north arrow; paper-space title/scale-bar presence; audit XDATA existence. | SHALLOW_LOCAL | No exact scale ratio, no dim value vs source, no DIMSTYLE/lineweight lock, no title 10-field schema, no cross-artifact check. | Reuse fixtures, but add assertions through cad_quality.py so local and live share one parser. |
| src/backend/tests/semantic/test_dxf_full.py | Local full-ish DXF semantic checks: version/units, known layers, rooms, dimensions count, north arrow, openings/blocks, XDATA presence. | LOCAL_SEMANTIC_BUT_NOT_SOURCE_PROOF | No dim_source_map, no dim_id XDATA, no measurement tolerance, no lineweight, no DIMBLK, no live artifact. | Keep as fast regression; add source-map fixtures and call cad_quality.py in local mode. |
| scratch/test_live_file_open_artifacts.py | Post-deploy/live file-open parser for generated artifacts; parses ZIP/PDF/XLSX/DXF, checks units/layers/mojibake/manifest presence and accepted NEEDS_EVIDENCE handling. | LIVE_SHALLOW | No 25-row CAD verdict, no exact scale/dim/DIMSTYLE/lineweight/title-field/cross-artifact proof. | Call cad_quality.py against live FLR-PLAN-DXF ZIP and upload verdict.json; fail closed unless accepted exception is explicit. |

Verdict: current tests are useful regression nets, but the post-deploy path is still shallow for CAD quality. The parser should be promoted into a shared `cad_quality.py` used by both local semantic tests and live file-open/post-deploy.
