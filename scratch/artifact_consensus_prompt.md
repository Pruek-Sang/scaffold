MULTI-AGENT CONSENSUS REQUEST — SCAFFOLD ARTIFACT GOLDEN TEST STRATEGY

Context:
- Repo: D:\Linux_Work\SCAFFOLD
- Related reference repo: D:\Linux_Work\ACA_Mozart
- SCAFFOLD CD is now green, but current post-deploy-smoke only proves API/SPA/RAG live flow, not final artifact correctness.
- User concern: SCAFFOLD documentation in `src/docs/BIM native Series` appears detailed, but we need to know how to make FINAL OUTPUT ARTIFACTS as rigorously validated as ACA_Mozart golden tests.

Known SCAFFOLD doc assessment:
- RAG / Brief extraction correctness: STRONG in docs; has `src/docs/testing/RAG_TEST_ARCHITECTURE.md`, adapted from ACA_Mozart, L0-L3 layers and Thai golden test cases.
- Load table / calculation table spec: STRONG in docs; calculation engine spec includes formula unit tests, tolerance, audit trail, regression/property tests.
- XLSX / BOQ spec: STRONG in docs; document generator/catalog mention status columns, compliance sheets, hidden audit metadata, snapshot tests.
- PDF/report spec: STRONG in docs; PDF/A check via veraPDF, visual regression pixel diff, audit metadata.
- BIM component completeness: STRONG/PARTIAL; validation engine checks objects/rules, but need stronger component inventory/golden completeness tests.
- AutoCAD/DXF geometry correctness: PARTIAL; docs define layers, blocks, units mm, model space 1:1, XDATA round-trip, but no found `03_DXF_GENERATION_PIPELINE.md`; explicit automated checks for coordinate tolerances, wall/room closure, skew, alignment, block count, symbol placement are not fully documented.

ACA_Mozart reference pattern:
- compute.py uses “Compute Once, Render Many” producing canonical DisplayData JSON.
- one_shot_qa has Layer 0 structure/schema checks, Layer 1 rule-based engineering checks using ground_truth.py, Layer 2 LLM-as-judge.
- e2e_one_shot golden_generator creates `_spec.json` and `_result.json` golden outputs.
- test_runner compares live outputs against golden files and emits detailed reports.

Task:
Propose a concrete, implementable strategy to raise SCAFFOLD to ACA_Mozart-level golden-test rigor, focusing on:
1. AutoCAD/DXF geometry correctness (currently PARTIAL)
2. BIM component completeness (currently STRONG/PARTIAL)
3. Improving already-STRONG areas to actual executable golden tests:
   - RAG / Brief extraction correctness
   - Load tables / calculation tables
   - XLSX / BOQ outputs
   - PDF/report outputs

Please answer:
A. What architecture should SCAFFOLD adopt? e.g. canonical Artifact IR, golden input/output datasets, validator layers.
B. What exact validators should exist for DXF/CAD? Include ezdxf checks: layer, block, XDATA, unit/scale, coordinate tolerance, wall closure, room polygon validity, skew/alignment, entity counts, symbol placement, round-trip parse.
C. What exact validators should exist for BIM component completeness? Include required components per room template, ID uniqueness, parent/child relationships, object source/confidence, unknown/default flags, quantity totals.
D. How to improve RAG/load table/XLSX/PDF to ACA-level? Include schema, numerical tolerance, cell-level XLSX checks, PDF/A + text extraction + visual regression, golden JSON diff.
E. Prioritized roadmap: P0/P1/P2 implementation phases.
F. Risks/edge cases and how to avoid false positives/false negatives.

Output format:
- Executive recommendation
- Consensus architecture
- Validator matrix by artifact type
- P0/P1/P2 roadmap
- Critical risks
- What must be measured beyond visual inspection
