# Phase 23.5 Research — Production Test Hardening / DoD Evidence Foundation

**Status:** Research complete  
**Source:** Cipher verification + DeepSeek researcher handoff  
**GEMINI_ALLOWED:** NO  
**RCA_GATE:** OFF

## Findings

- Current live/runtime evidence is strong for the existing Brief → Canvas → Documents pipeline, but Refactor/DoD test-hardening infrastructure is incomplete.
- `src/backend/tests/fixtures/` currently has only `canonical_brief.json` and `__init__.py`; required YAML scenario matrix is missing.
- `src/backend/tests/helpers/` has no reusable lineage or scenario runner helpers.
- `src/backend/tests/foundation/`, `tests/golden/`, `tests/isolation/`, `tests/security/`, and `tests/rag/` are missing.
- Existing semantic tests cover PDF/XLSX/DXF/ZIP partially and should be extended rather than rewritten.
- `py -3 -m pytest src/backend/tests --collect-only -q` collected 1174 tests successfully; no collection errors were verified, but `pytest.mark.live` is currently unregistered.
- `src/backend/app/services/design_runs.py` still contains legacy `_build_house_spec()` values (`orientation: south`, `land_area_sqw: 80.0`); active path should be guarded by tests around `compile_runtime_house_spec()`.

## Source Documents

- `src/docs/reference/Refactor/00_MASTER_TEST_PLAN.md`
- `src/docs/reference/Refactor/01_LINEAGE_AND_SCENARIO_MATRIX.md`
- `src/docs/reference/Refactor/02_DOCUMENT_SEMANTIC_TESTS.md`
- `src/docs/reference/Refactor/03_LIVE_ACCEPTANCE_AND_ISOLATION.md`
- `src/docs/reference/Refactor/04_RAG_AND_ENCODING_TESTS.md`
- `src/docs/reference/Refactor/05_DATA_POLLUTION_AND_GOVERNANCE.md`
- `src/docs/reference/Refactor/06_REVIEW_PACKET_TEMPLATE.md`
- `src/docs/reference/SCAFFOLD_DEFINITION_OF_DONE.md`

## Recommendation

Insert Phase 23.5 before Phase 24 as an evidence/test-hardening phase. Do not expand product generator scope here; classify missing generator/product capabilities as `@future` with explicit rationale.
