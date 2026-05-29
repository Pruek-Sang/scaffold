# Cipher Implementation Checklist - Phase 24 CAD Quality Gate

Use this as a handoff prompt/checklist. Do not implement until the canonical Quality Gate doc is locked or explicitly approved.

## Hard Rules

- Read AGENTS.md first.
- No mock, no fake PASS, no parser bait, no hidden text, no lowering tests.
- Fix generator/source data when a quality assertion fails.
- A current local/golden proof is not live acceptance until post-deploy parses fresh artifacts.
- Keep graph/chunk regeneration until after Claude changes the CAD Quality docs.

## Wave 1 - Layer, DIMSTYLE, Lineweight, Title Block

- Lock canonical layer names across `drawing_conventions.py`, `format_validators.py`, docs, and generator contributors.
- Add `lineweight` to LayerSpec and set DXF layer lineweight plus `$LWDISPLAY=1`.
- Create locked `SCAFFOLD-DIM-PLAN`, `SCAFFOLD-DIM-ELEV`, `SCAFFOLD-DIM-DETAIL` styles.
- Set DIMTXT/DIMASZ/DIMEXO/DIMEXE/DIMDEC/DIMBLK/DIMSCALE according to the doc.
- Replace A-TITLE free text with title-block schema: X-TBLK frame plus required fields/ATTRIB or parser-readable MTEXT.

## Wave 2 - dim_source_map + dim_id XDATA

- Emit `dim_source_map.json` during generation, not as a post-hoc artifact.
- Attach `dim_id` XDATA to every DIMENSION entity.
- Map each dimension to source path, expected_mm, actual_mm, tolerance_mm, status, and provenance.
- Keep BIM source, DXF dimension, and PDF label keyed by the same dim_id.

## Wave 3 - cad_quality.py

- Implement parser-readable checks for CAD Quality rows 1-24.
- Output machine-readable verdict.json with PASS/LOCAL_ONLY/NEEDS_DATA/NEEDS_IMPLEMENTATION/FAIL_CONTRACT.
- Fail closed when required artifact, parser input, manifest field, or source map is missing.
- Reuse the same parser from local semantic tests and post-deploy tests.

## Wave 4 - Post-Deploy CAD Quality Job

- Add a blocking post-deploy CAD quality job after live file-open and before final live gate.
- Use real live export artifacts from `LIVE_API_URL`; no route mocking or fixture substitution.
- Upload DXF ZIP, dim_source_map, verdict.json, parser logs, and any cross-artifact evidence.
- Add final gate `needs` enforcement; no continue-on-error.

## Wave 5 - Cross-Artifact PDF/DXF/BIM Proof

- Parse BIM/source data, DXF dimensions, PDF labels, and source map by dim_id.
- Verify scale label and scale bar consistency across PDF/DXF.
- Verify dimension values match source within tolerance.
- Add A6/A7/X3 DXF or artifact-specific parsers only when real source data exists.

## Required Final Output

- Changed files and reason per file.
- Contract mapping row by row.
- Commands run.
- Artifacts and run IDs.
- Final status: PASS_WITH_EVIDENCE only if post-deploy CAD quality is blocking and green.
