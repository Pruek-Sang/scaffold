# BIM Native Context Index

Purpose: make `src/docs/BIM native Series/` usable as agent context before planning, coding, review, or post-test acceptance work.

This file is an agent entry point. It does not replace the source documents. It tells Cipher, Antigravity, Codex, and reviewers which BIM Native files to read for each task.

Generated graph artifacts:

- `src/docs/50_LLM_WIKI/generated/scaffold_docs_graph.json`
- `src/docs/50_LLM_WIKI/generated/scaffold_docs_graph.mmd`
- `src/docs/50_LLM_WIKI/generated/scaffold_docs_graph_index.md`

Regenerate with:

```powershell
py -3 scratch/context_graph/generate_scaffold_docs_graph.py
```

## Canonical Read Order

Use this order when work touches BIM source-of-truth, Brief, Canvas, document generation, validation, live acceptance, or review evidence.

1. `AGENTS.md`
2. `src/docs/SECOND_BRAIN_AGENT_OS.md`
3. `src/docs/50_LLM_WIKI/CONTEXT_ROUTER.md`
4. `src/docs/50_LLM_WIKI/AGENT_CONTEXT_RECEIPT_CONTRACT.md`
5. `src/docs/BIM native Series/AI_DOCUMENT_TEST_HANDOFF/2026-05-20_PIPELINE_CODE_VS_BIM_NATIVE_HANDOFF.md`
6. Task-specific BIM Native files from the route table below
7. Current code paths
8. Current tests and post-deploy evidence requirements

## Route Table

| Task | Required BIM Native Docs | Why They Matter |
|---|---|---|
| Brief / NLP / RAG | `SCAFFOLD_AI_SERVICE_SPEC.md`, `SCAFFOLD_BIM_NATIVE_AI_COMMAND_GUIDE.md`, `AI_DOCUMENT_TEST_HANDOFF/2026-05-20_LIVE_BRIEF_NLP_MATERIALIZATION_RCA_HANDOFF.md` | Defines AI role, mapping expectations, citation honesty, and known live materialization gaps. |
| Formula / calculation logic | `SCAFFOLD_01_formula_registry.txt`, `SCAFFOLD_CALCULATION_ENGINE_SPEC.md`, `SCAFFOLD_04_special_standards_handbook.txt` | Prevents invented engineering math and anchors formulas to documented standards. |
| Document generator | `SCAFFOLD_DOCUMENT_GENERATOR_SPEC.md`, `SCAFFOLD_DOCUMENT_CATALOG.md`, `SCAFFOLD_02_document_engine_spec.txt` | Defines document classes, generated artifact behavior, and required document semantics. |
| CAD / DXF / geometry | `SCAFFOLD_03_text_to_2d_cad_plugin_spec.txt`, `SCAFFOLD_BIM_NATIVE_ENGINEER_HANDOFF.md`, `07_FAILURE_MODES.md` | Defines CAD output, geometry failure modes, and engineer handoff expectations. |
| Frontend / Canvas / UX | `SCAFFOLD_FRONTEND_HANDOFF.md`, `SCAFFOLD_COMPONENT_LIBRARY.md`, `SCAFFOLD_DESIGN.md` | Defines role-based UI, property display patterns, and Canvas/component expectations. |
| Validation engine | `SCAFFOLD_VALIDATION_ENGINE_SPEC.md`, `07_FAILURE_MODES.md` | Defines rule behavior, severity, evidence, and failure handling. |
| Storage / package / export | `SCAFFOLD_STORAGE_STRATEGY_SPEC.md`, `SCAFFOLD_DOCUMENT_GENERATOR_SPEC.md`, `07_FAILURE_MODES.md` | Defines artifact persistence, package metadata, checksums, and download failure behavior. |
| Realtime / collaboration | `SCAFFOLD_REALTIME_SYNC_SPEC.md`, `SCAFFOLD_FRONTEND_HANDOFF.md` | Defines WebSocket sync, presence, locking, conflict behavior, and frontend obligations. |
| Observability / cost | `SCAFFOLD_OBSERVABILITY_SPEC.md`, `SCAFFOLD_BIM_NATIVE_APPENDIX_v2_1.md` | Defines monitoring, AI cost dashboards, quotas, and operational constraints. |
| Production acceptance / post-test | `AI_DOCUMENT_TEST_HANDOFF/2026-05-20_PIPELINE_CODE_VS_BIM_NATIVE_HANDOFF.md`, `07_FAILURE_MODES.md` | Defines PASS/NEEDS_EVIDENCE/FAIL boundaries and evidence required for real document quality. |

## Critical Interpretation Rules

- BIM Native docs define target behavior.
- Current code defines what exists now.
- Tests must expose the delta. Do not fake compliance by weakening assertions.
- Row-packing or preview geometry is not construction-grade geometry unless DB source data and artifact evidence prove it.
- CI/CD green is not final acceptance. Live artifact parsing, lineage, isolation, and review packet evidence are still required where applicable.
- If a requirement lacks source data, mark it `NEEDS_EVIDENCE` or `@future` with owner, rationale, and unblock condition.

## Duplicate / Encoding Notes

- `SCAFFOLD_BIM_NATIVE_APPENDIX_v2_1.md` and `SCAFFOLD_BIM_NATIVE_APPENDIX_v2_1 (1).md` both exist. Treat the non-`(1)` file as preferred unless hashes prove they differ materially.
- Some old BIM Native files display mojibake in PowerShell headings. Do not infer product encoding correctness from terminal display. Validate actual file encoding, PDF text extraction, browser rendering, and document parser output.
