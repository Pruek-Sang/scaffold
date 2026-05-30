# SCAFFOLD - Spec-to-Code Coverage Matrix

> Generated evidence map. This file routes canonical specs to likely code/test surfaces.
> It is not a semantic proof that implementation is correct.

- Generated at: `2026-05-30T23:26:30.448660+00:00`
- Source docs: `85`
- Excluded: `src/docs/50_LLM_WIKI/`, `src/docs/antigravity/`, `.planning/`, phase/RCA/report handoffs outside testing manual/post-test contracts, generated outputs, acceptance-run evidence

## Verdict Meaning

| Verdict | Meaning |
|---|---|
| `SURFACE_MAPPED_NEEDS_SEMANTIC_REVIEW` | Spec keywords, code surfaces, and test surfaces exist. A reviewer must still verify behavior. |
| `CODE_SURFACE_WITHOUT_TEST_SURFACE` | Code surface exists but no obvious tests were found by the matrix. |
| `SPEC_WITHOUT_CODE_SURFACE` | Canonical spec exists but no obvious implementation surface was found. |
| `NO_CANONICAL_SPEC` | No matching canonical source doc was found in the selected scope. |

## Topic Matrix

| Topic | Verdict | Source Docs | Code Surfaces | Test Surfaces |
|---|---:|---:|---:|---:|
| Brief / NLP / Materialization | `SURFACE_MAPPED_NEEDS_SEMANTIC_REVIEW` | 60 | 9 | 3 |
| Document Catalog / Generator Pipeline | `SURFACE_MAPPED_NEEDS_SEMANTIC_REVIEW` | 76 | 30 | 11 |
| DXF Composition / One-House CAD | `SURFACE_MAPPED_NEEDS_SEMANTIC_REVIEW` | 66 | 5 | 5 |
| BIM Geometry Runtime / Source Data | `SURFACE_MAPPED_NEEDS_SEMANTIC_REVIEW` | 40 | 4 | 6 |
| File-Open Proof / PDF XLSX DXF ZIP | `SURFACE_MAPPED_NEEDS_SEMANTIC_REVIEW` | 60 | 29 | 13 |
| Live / Post-Deploy Acceptance | `SURFACE_MAPPED_NEEDS_SEMANTIC_REVIEW` | 45 | 26 | 9 |
| RAG / Encoding / Citations | `SURFACE_MAPPED_NEEDS_SEMANTIC_REVIEW` | 56 | 10 | 3 |
| Security / Isolation / Governance | `SURFACE_MAPPED_NEEDS_SEMANTIC_REVIEW` | 51 | 14 | 7 |
| Frontend / Canvas / Visual QA | `SURFACE_MAPPED_NEEDS_SEMANTIC_REVIEW` | 61 | 56 | 13 |
| Review Packet / Evidence Verdict | `SURFACE_MAPPED_NEEDS_SEMANTIC_REVIEW` | 29 | 10 | 3 |

## Topic Details

### Brief / NLP / Materialization

- Verdict: `SURFACE_MAPPED_NEEDS_SEMANTIC_REVIEW`
- Requirement keywords: `brief, nlp, materialization, project_specs, mapping, needs_clarification`

Top source docs:
- `src/docs/reference/Refactor/03_WAVE3_FRONTEND_REFACTOR.md` (score `251`)
- `src/docs/reference/Refactor/02_WAVE2_DATA_CONTRACT.md` (score `168`)
- `src/docs/BIM native Series/AI_DOCUMENT_TEST_HANDOFF/2026-05-20_PIPELINE_CODE_VS_BIM_NATIVE_HANDOFF.md` (score `109`)
- `src/docs/reference/Refactor/00_REFACTOR_MASTER_PLAN.md` (score `93`)
- `src/docs/reference/Refactor/01_LINEAGE_AND_SCENARIO_MATRIX.md` (score `86`)
- `src/docs/reference/Refactor/File 55 Wave 4 — Semantic Tests.txt` (score `72`)
- `src/docs/reference/Refactor/04_RAG_AND_ENCODING_TESTS.md` (score `71`)
- `src/docs/testing/SCAFFOLD_TEST_STRATEGY_AND_LIVE_TESTING.md` (score `65`)

Code surfaces:
- `src/ai/nlp/__init__.py`
- `src/ai/nlp/conversation_state.py`
- `src/ai/nlp/gemini_extractor.py`
- `src/ai/nlp/pipeline.py`
- `src/ai/nlp/spec_compiler.py`
- `src/ai/nlp/thai_preprocess.py`
- `src/backend/app/api/brief.py`
- `src/backend/app/services/brief_materialization.py`
- `src/backend/app/services/runtime_spec.py`

Test surfaces:
- `src/backend/tests/live/test_live_pipeline.py`
- `src/backend/tests/llm/test_llm_brief_robustness.py`
- `src/backend/tests/services/test_brief_materialization.py`

### Document Catalog / Generator Pipeline

- Verdict: `SURFACE_MAPPED_NEEDS_SEMANTIC_REVIEW`
- Requirement keywords: `document, generator, catalog, export, package, manifest, zip`

Top source docs:
- `src/docs/reference/Refactor/03_WAVE3_FRONTEND_REFACTOR.md` (score `260`)
- `src/docs/reference/Refactor/02_DOCUMENT_SEMANTIC_TESTS.md` (score `205`)
- `src/docs/BIM native Series/AI_DOCUMENT_TEST_HANDOFF/2026-05-20_PIPELINE_CODE_VS_BIM_NATIVE_HANDOFF.md` (score `197`)
- `src/docs/BIM native Series/SCAFFOLD_DOCUMENT_CATALOG.md` (score `181`)
- `src/docs/reference/Refactor/File 55 Wave 4 — Semantic Tests.txt` (score `167`)
- `src/docs/DOCUMENT_GENERATOR_REAL_CODE_HANDOFF.md` (score `163`)
- `src/docs/BIM native Series/SCAFFOLD_FRONTEND_HANDOFF.md` (score `143`)
- `src/docs/BIM native Series/SCAFFOLD_DXF_COMPOSITION_SPEC_v2.md` (score `135`)

Code surfaces:
- `src/backend/app/api/exports.py`
- `src/backend/app/services/exports.py`
- `src/backend/app/services/generators/__init__.py`
- `src/backend/app/services/generators/audit_pack_generator.py`
- `src/backend/app/services/generators/autolisp_generator.py`
- `src/backend/app/services/generators/base.py`
- `src/backend/app/services/generators/boq_generator.py`
- `src/backend/app/services/generators/cad_quality.py`
- `src/backend/app/services/generators/cross_artifact_verifier.py`
- `src/backend/app/services/generators/dim_label_map_emit.py`
- `src/backend/app/services/generators/drawing_conventions.py`
- `src/backend/app/services/generators/dxf_generator.py`
- `src/backend/app/services/generators/elevation_generator.py`
- `src/backend/app/services/generators/floor_plan_pdf_generator.py`
- `src/backend/app/services/generators/foundation_plan_generator.py`
- `src/backend/app/services/generators/geometry_loader.py`

Test surfaces:
- `scratch/test_live_file_open_artifacts.py`
- `src/backend/tests/generators/test_batch_a_cad_foundation.py`
- `src/backend/tests/generators/test_batch_b_source_dims.py`
- `src/backend/tests/generators/test_batch_c_cross_artifact.py`
- `src/backend/tests/generators/test_batch_d_boq_formulas.py`
- `src/backend/tests/generators/test_drawing_convention.py`
- `src/backend/tests/generators/test_wave_c_boq_cross_artifact.py`
- `src/backend/tests/generators/test_wave_d_dim_traceability.py`
- `src/backend/tests/semantic/test_generator_content_depth.py`
- `src/backend/tests/semantic/test_zip_manifest.py`
- `src/backend/tests/semantic/test_zip_packages.py`

### DXF Composition / One-House CAD

- Verdict: `SURFACE_MAPPED_NEEDS_SEMANTIC_REVIEW`
- Requirement keywords: `dxf, cad, one house, one-house, floor, manifest.json, composition, AC1024, $INSUNITS`

Top source docs:
- `src/docs/BIM native Series/SCAFFOLD_DXF_COMPOSITION_SPEC_v2.md` (score `467`)
- `src/docs/testing/SCAFFOLD_DXF_TEST_AND_VERDICT_CONTRACT_v2.md` (score `450`)
- `src/docs/testing/SCAFFOLD_DXF_TEST_AND_VERDICT_CONTRACT.md` (score `335`)
- `src/docs/reference/Refactor/02_DOCUMENT_SEMANTIC_TESTS.md` (score `310`)
- `src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md` (score `292`)
- `src/docs/reference/Refactor/02_WAVE2_DATA_CONTRACT.md` (score `237`)
- `src/docs/reference/SCAFFOLD_CAD_QUALITY_GATE_HARDENING.md` (score `184`)
- `src/docs/BIM native Series/SCAFFOLD_DXF_COMPOSITION_SPEC.md` (score `157`)

Code surfaces:
- `src/backend/app/services/exports.py`
- `src/backend/app/services/generators/base.py`
- `src/backend/app/services/generators/drawing_conventions.py`
- `src/backend/app/services/generators/dxf_generator.py`
- `src/backend/app/services/package_bundles.py`

Test surfaces:
- `scratch/test_dxf_one_house_contract.py`
- `scratch/test_live_file_open_artifacts.py`
- `src/backend/tests/semantic/test_dxf_content.py`
- `src/backend/tests/semantic/test_dxf_full.py`
- `src/backend/tests/semantic/test_mojibake_guard.py`

### BIM Geometry Runtime / Source Data

- Verdict: `SURFACE_MAPPED_NEEDS_SEMANTIC_REVIEW`
- Requirement keywords: `geometry, roomboundaryvertex, wallsegment, opening, roofplane, footing, source data`

Top source docs:
- `src/docs/SCAFFOLD_GENERATOR_IMPLEMENTATION_GUIDE.md` (score `116`)
- `src/docs/testing/SCAFFOLD_DXF_TEST_AND_VERDICT_CONTRACT_v2.md` (score `61`)
- `src/docs/BIM native Series/SCAFFOLD_DXF_COMPOSITION_SPEC_v2.md` (score `42`)
- `src/docs/testing/SCAFFOLD_DXF_TEST_AND_VERDICT_CONTRACT.md` (score `42`)
- `src/docs/reference/SCAFFOLD_CAD_QUALITY_GATE_HARDENING.md` (score `40`)
- `src/docs/reference/SCAFFOLD_DOCUMENT_CATALOG_ADDENDUM_v2.md` (score `33`)
- `src/docs/reference/SCAFFOLD_BIM_CONVENTION_ADDENDUM_v1.1.md` (score `27`)
- `src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md` (score `26`)

Code surfaces:
- `src/backend/app/models/bim_core.py`
- `src/backend/app/models/geometry_runtime.py`
- `src/backend/app/services/generators/geometry_loader.py`
- `src/database/migrations/versions/020_bim_geometry_runtime.py`

Test surfaces:
- `src/backend/tests/geometry/__init__.py`
- `src/backend/tests/geometry/conftest.py`
- `src/backend/tests/geometry/test_construction_grade_guards.py`
- `src/backend/tests/geometry/test_db_to_dataclass_mapping.py`
- `src/backend/tests/geometry/test_geometry_models_metadata.py`
- `src/backend/tests/semantic/test_geometry_document_content.py`

### File-Open Proof / PDF XLSX DXF ZIP

- Verdict: `SURFACE_MAPPED_NEEDS_SEMANTIC_REVIEW`
- Requirement keywords: `pdf, xlsx, dxf, zip, file-open, parser, pypdf, openpyxl, ezdxf`

Top source docs:
- `src/docs/reference/Refactor/02_DOCUMENT_SEMANTIC_TESTS.md` (score `662`)
- `src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md` (score `243`)
- `src/docs/testing/SCAFFOLD_DXF_TEST_AND_VERDICT_CONTRACT_v2.md` (score `232`)
- `src/docs/BIM native Series/SCAFFOLD_DXF_COMPOSITION_SPEC_v2.md` (score `213`)
- `src/docs/reference/Refactor/File 55 Wave 4 — Semantic Tests.txt` (score `208`)
- `src/docs/testing/SCAFFOLD_DXF_TEST_AND_VERDICT_CONTRACT.md` (score `186`)
- `src/docs/BIM native Series/SCAFFOLD_DOCUMENT_CATALOG.md` (score `182`)
- `src/docs/BIM native Series/AI_DOCUMENT_TEST_HANDOFF/2026-05-20_PIPELINE_CODE_VS_BIM_NATIVE_HANDOFF.md` (score `153`)

Code surfaces:
- `src/backend/app/services/generators/__init__.py`
- `src/backend/app/services/generators/audit_pack_generator.py`
- `src/backend/app/services/generators/autolisp_generator.py`
- `src/backend/app/services/generators/base.py`
- `src/backend/app/services/generators/boq_generator.py`
- `src/backend/app/services/generators/cad_quality.py`
- `src/backend/app/services/generators/cross_artifact_verifier.py`
- `src/backend/app/services/generators/dim_label_map_emit.py`
- `src/backend/app/services/generators/drawing_conventions.py`
- `src/backend/app/services/generators/dxf_generator.py`
- `src/backend/app/services/generators/elevation_generator.py`
- `src/backend/app/services/generators/floor_plan_pdf_generator.py`
- `src/backend/app/services/generators/foundation_plan_generator.py`
- `src/backend/app/services/generators/geometry_loader.py`
- `src/backend/app/services/generators/geometry_materializer.py`
- `src/backend/app/services/generators/lighting_rcp_generator.py`

Test surfaces:
- `scratch/test_live_file_open_artifacts.py`
- `src/backend/tests/semantic/test_dxf_content.py`
- `src/backend/tests/semantic/test_dxf_full.py`
- `src/backend/tests/semantic/test_pdf_architecture.py`
- `src/backend/tests/semantic/test_pdf_civil.py`
- `src/backend/tests/semantic/test_pdf_content.py`
- `src/backend/tests/semantic/test_pdf_cross.py`
- `src/backend/tests/semantic/test_pdf_electrical.py`
- `src/backend/tests/semantic/test_pdf_sanitary.py`
- `src/backend/tests/semantic/test_xlsx_boq.py`
- `src/backend/tests/semantic/test_xlsx_content.py`
- `src/backend/tests/semantic/test_zip_manifest.py`
- `src/backend/tests/semantic/test_zip_packages.py`

### Live / Post-Deploy Acceptance

- Verdict: `SURFACE_MAPPED_NEEDS_SEMANTIC_REVIEW`
- Requirement keywords: `live, post-deploy, post deploy, e2e, playwright, evidence, verdict.json`

Top source docs:
- `src/docs/reference/Refactor/03_LIVE_ACCEPTANCE_AND_ISOLATION.md` (score `275`)
- `src/docs/testing/SCAFFOLD_TEST_IMPLEMENTATION_PLAN.md` (score `164`)
- `src/docs/testing/post-test/PHASE_23_5_HUMAN_ACCEPTANCE_POST_TEST_CASES.md` (score `137`)
- `src/docs/testing/SCAFFOLD_VISUAL_LIVE_GATE.md` (score `124`)
- `src/docs/testing/SCAFFOLD_HUMAN_ACCEPTANCE_TEST_DESIGN.md` (score `120`)
- `src/docs/reference/Refactor/06_REVIEW_PACKET_TEMPLATE.md` (score `102`)
- `src/docs/reference/Refactor/00_MASTER_TEST_PLAN.md` (score `95`)
- `src/docs/BIM native Series/AI_DOCUMENT_TEST_HANDOFF/2026-05-20_PIPELINE_CODE_VS_BIM_NATIVE_HANDOFF.md` (score `86`)

Code surfaces:
- `.github/workflows/ci-cd.yml`
- `src/backend/app/api/__init__.py`
- `src/backend/app/api/ai_governance.py`
- `src/backend/app/api/assumptions.py`
- `src/backend/app/api/auth.py`
- `src/backend/app/api/brief.py`
- `src/backend/app/api/calculators.py`
- `src/backend/app/api/canvas.py`
- `src/backend/app/api/catalog.py`
- `src/backend/app/api/conversations.py`
- `src/backend/app/api/design_runs.py`
- `src/backend/app/api/elements.py`
- `src/backend/app/api/exports.py`
- `src/backend/app/api/floors.py`
- `src/backend/app/api/health.py`
- `src/backend/app/api/me.py`

Test surfaces:
- `scratch/test_live_file_open_artifacts.py`
- `src/backend/tests/golden/test_live_acceptance_test_contracts.py`
- `src/backend/tests/live/test_live_isolation.py`
- `src/backend/tests/live/test_live_pipeline.py`
- `src/backend/tests/live/test_live_roles.py`
- `src/backend/tests/live/test_ops_security_runtime.py`
- `src/backend/tests/live/test_wave1d_smoke.py`
- `src/backend/tests/live/test_wave_2_3_live.py`
- `src/frontend/e2e/live-integration.spec.ts`

### RAG / Encoding / Citations

- Verdict: `SURFACE_MAPPED_NEEDS_SEMANTIC_REVIEW`
- Requirement keywords: `rag, citation, embedding, encoding, mojibake, corpus, source path`

Top source docs:
- `src/docs/reference/Refactor/04_RAG_AND_ENCODING_TESTS.md` (score `329`)
- `src/docs/BIM native Series/AI_DOCUMENT_TEST_HANDOFF/2026-05-20_PIPELINE_CODE_VS_BIM_NATIVE_HANDOFF.md` (score `103`)
- `src/docs/reference/Refactor/00_MASTER_TEST_PLAN.md` (score `68`)
- `src/docs/BIM native Series/SCAFFOLD_AI_SERVICE_SPEC.md` (score `55`)
- `src/docs/BIM native Series/SCAFFOLD_STORAGE_STRATEGY_SPEC.md` (score `50`)
- `src/docs/reference/Refactor/06_REVIEW_PACKET_TEMPLATE.md` (score `50`)
- `src/docs/reference/Refactor/05_DATA_POLLUTION_AND_GOVERNANCE.md` (score `48`)
- `src/docs/testing/post-test/PHASE_23_5_HUMAN_ACCEPTANCE_POST_TEST_CASES.md` (score `45`)

Code surfaces:
- `src/ai/rag/__init__.py`
- `src/ai/rag/brief_contract.py`
- `src/ai/rag/corpus.py`
- `src/ai/rag/embeddings.py`
- `src/ai/rag/golden_eval.py`
- `src/backend/app/api/rag.py`
- `src/backend/app/models/rag.py`
- `src/backend/app/services/rag/__init__.py`
- `src/backend/app/services/rag/client.py`
- `src/backend/app/services/rag/service.py`

Test surfaces:
- `src/ai/tests/__init__.py`
- `src/ai/tests/test_golden_eval_runner.py`
- `src/backend/tests/semantic/test_mojibake_guard.py`

### Security / Isolation / Governance

- Verdict: `SURFACE_MAPPED_NEEDS_SEMANTIC_REVIEW`
- Requirement keywords: `auth, token, isolation, rbac, pdpa, permission, wrong user`

Top source docs:
- `src/docs/reference/Refactor/03_LIVE_ACCEPTANCE_AND_ISOLATION.md` (score `167`)
- `src/docs/BIM native Series/SCAFFOLD_FRONTEND_HANDOFF.md` (score `109`)
- `src/docs/BIM native Series/SCAFFOLD_AI_SERVICE_SPEC.md` (score `90`)
- `src/docs/BIM native Series/SCAFFOLD_REALTIME_SYNC_SPEC.md` (score `90`)
- `src/docs/reference/Refactor/05_DATA_POLLUTION_AND_GOVERNANCE.md` (score `67`)
- `src/docs/reference/Refactor/04_RAG_AND_ENCODING_TESTS.md` (score `61`)
- `src/docs/BIM native Series/SCAFFOLD_BIM_NATIVE_APPENDIX_v2_1 (1).md` (score `55`)
- `src/docs/BIM native Series/SCAFFOLD_BIM_NATIVE_APPENDIX_v2_1.md` (score `55`)

Code surfaces:
- `src/backend/app/api/auth.py`
- `src/backend/app/auth/__init__.py`
- `src/backend/app/auth/constants.py`
- `src/backend/app/auth/dependencies.py`
- `src/backend/app/auth/errors.py`
- `src/backend/app/auth/jwt.py`
- `src/backend/app/auth/password.py`
- `src/backend/app/middleware/__init__.py`
- `src/backend/app/middleware/ai_governance.py`
- `src/backend/app/middleware/prometheus.py`
- `src/backend/app/middleware/rate_limit.py`
- `src/backend/app/security/__init__.py`
- `src/backend/app/security/project_access.py`
- `src/backend/app/services/auth.py`

Test surfaces:
- `src/backend/tests/api/test_auth.py`
- `src/backend/tests/golden/test_live_acceptance_test_contracts.py`
- `src/backend/tests/live/test_live_isolation.py`
- `src/backend/tests/live/test_live_roles.py`
- `src/backend/tests/middleware/__init__.py`
- `src/backend/tests/middleware/conftest.py`
- `src/backend/tests/middleware/test_rate_limit_storage.py`

### Frontend / Canvas / Visual QA

- Verdict: `SURFACE_MAPPED_NEEDS_SEMANTIC_REVIEW`
- Requirement keywords: `frontend, canvas, visual, responsive, screenshot, layout, overflow, konva`

Top source docs:
- `src/docs/testing/SCAFFOLD_VISUAL_QA_TEST_DESIGN.md` (score `225`)
- `src/docs/testing/SCAFFOLD_HUMAN_ACCEPTANCE_TEST_DESIGN.md` (score `182`)
- `src/docs/BIM native Series/SCAFFOLD_FRONTEND_HANDOFF.md` (score `155`)
- `src/docs/BIM native Series/SCAFFOLD_COMPONENT_LIBRARY.md` (score `142`)
- `src/docs/testing/SCAFFOLD_VISUAL_LIVE_GATE.md` (score `125`)
- `src/docs/reference/Refactor/00_REFACTOR_MASTER_PLAN.md` (score `99`)
- `src/docs/reference/Refactor/03_WAVE3_FRONTEND_REFACTOR.md` (score `73`)
- `src/docs/testing/manual-test/2026-05-30-brief-mode-bugs.md` (score `72`)

Code surfaces:
- `src/frontend/e2e/frontend-smoke.spec.ts`
- `src/frontend/e2e/global-setup.ts`
- `src/frontend/e2e/live-integration.spec.ts`
- `src/frontend/e2e/live-visual.spec.ts`
- `src/frontend/e2e/smoke/production-smoke.spec.ts`
- `src/frontend/src/App.tsx`
- `src/frontend/src/components/BriefMode/BriefChat.tsx`
- `src/frontend/src/components/BriefMode/BriefComposer.tsx`
- `src/frontend/src/components/BriefMode/BriefPreviewPanel.tsx`
- `src/frontend/src/components/BriefMode/ChatBubble.tsx`
- `src/frontend/src/components/BriefMode/LiveStatsPanel.tsx`
- `src/frontend/src/components/BriefMode/MiniFloorPlan.tsx`
- `src/frontend/src/components/BriefMode/PropertyBadge.tsx`
- `src/frontend/src/components/BriefMode/PropertyPanel.tsx`
- `src/frontend/src/components/BriefMode/__tests__/BriefChat.test.tsx`
- `src/frontend/src/components/BriefMode/__tests__/BriefDynamicPreview.test.tsx`

Test surfaces:
- `src/backend/tests/live/test_live_pipeline.py`
- `src/frontend/e2e/frontend-smoke.spec.ts`
- `src/frontend/e2e/global-setup.ts`
- `src/frontend/e2e/live-integration.spec.ts`
- `src/frontend/e2e/live-visual.spec.ts`
- `src/frontend/e2e/smoke/production-smoke.spec.ts`
- `src/frontend/src/components/BriefMode/__tests__/BriefChat.test.tsx`
- `src/frontend/src/components/BriefMode/__tests__/BriefDynamicPreview.test.tsx`
- `src/frontend/src/components/BriefMode/__tests__/sourceStatus.test.tsx`
- `src/frontend/src/components/Canvas2D/CanvasPage.test.tsx`
- `src/frontend/src/components/DocumentsPage.test.tsx`
- `src/frontend/src/components/ProjectPickerPage.test.tsx`
- `src/frontend/src/components/__tests__/PropertyField.test.tsx`

### Review Packet / Evidence Verdict

- Verdict: `SURFACE_MAPPED_NEEDS_SEMANTIC_REVIEW`
- Requirement keywords: `review packet, verdict, coverage-matrix, artifact-index, lineage, evidence`

Top source docs:
- `src/docs/reference/Refactor/06_REVIEW_PACKET_TEMPLATE.md` (score `249`)
- `src/docs/testing/SCAFFOLD_DXF_TEST_AND_VERDICT_CONTRACT_v2.md` (score `132`)
- `src/docs/reference/Refactor/01_LINEAGE_AND_SCENARIO_MATRIX.md` (score `110`)
- `src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md` (score `91`)
- `src/docs/testing/post-test/PHASE_23_5_HUMAN_ACCEPTANCE_POST_TEST_CASES.md` (score `91`)
- `src/docs/reference/Refactor/03_LIVE_ACCEPTANCE_AND_ISOLATION.md` (score `67`)
- `src/docs/reference/Refactor/00_MASTER_TEST_PLAN.md` (score `64`)
- `src/docs/testing/SCAFFOLD_DXF_TEST_AND_VERDICT_CONTRACT.md` (score `51`)

Code surfaces:
- `.github/workflows/ci-cd.yml`
- `scratch/governance/build_review_packet.ps1`
- `scratch/governance/run_governance_review.ps1`
- `scratch/governance/test_run_governance_review_mock.ps1`
- `scratch/governance/validate_review_packet.ps1`
- `src/backend/app/services/review_packet/__init__.py`
- `src/backend/app/services/review_packet/builder.py`
- `src/backend/app/services/review_packet/fingerprint.py`
- `src/backend/app/services/review_packet/lineage_writer.py`
- `src/backend/app/services/review_packet/verdict.py`

Test surfaces:
- `scratch/test_live_file_open_artifacts.py`
- `src/backend/tests/golden/test_live_acceptance_test_contracts.py`
- `src/backend/tests/review_packet/test_review_packet_service.py`

## Source Documents

- `src/docs/BIM native Series/07_FAILURE_MODES.md` (.md, 51147 bytes)
- `src/docs/BIM native Series/AI_DOCUMENT_TEST_HANDOFF/2026-05-20_PIPELINE_CODE_VS_BIM_NATIVE_HANDOFF.md` (.md, 37793 bytes)
- `src/docs/BIM native Series/SCAFFOLD_01_formula_registry.txt` (.txt, 10314 bytes)
- `src/docs/BIM native Series/SCAFFOLD_02_document_engine_spec.txt` (.txt, 8088 bytes)
- `src/docs/BIM native Series/SCAFFOLD_03_text_to_2d_cad_plugin_spec.txt` (.txt, 8571 bytes)
- `src/docs/BIM native Series/SCAFFOLD_04_special_standards_handbook.txt` (.txt, 12335 bytes)
- `src/docs/BIM native Series/SCAFFOLD_AI_SERVICE_SPEC.md` (.md, 57023 bytes)
- `src/docs/BIM native Series/SCAFFOLD_BIM_NATIVE_AI_COMMAND_GUIDE.md` (.md, 60950 bytes)
- `src/docs/BIM native Series/SCAFFOLD_BIM_NATIVE_APPENDIX_v2.md` (.md, 49949 bytes)
- `src/docs/BIM native Series/SCAFFOLD_BIM_NATIVE_APPENDIX_v2_1 (1).md` (.md, 57885 bytes)
- `src/docs/BIM native Series/SCAFFOLD_BIM_NATIVE_APPENDIX_v2_1.md` (.md, 57885 bytes)
- `src/docs/BIM native Series/SCAFFOLD_BIM_NATIVE_ENGINEER_HANDOFF.md` (.md, 46685 bytes)
- `src/docs/BIM native Series/SCAFFOLD_BIM_NATIVE_HANDOFF_v2.md` (.md, 78506 bytes)
- `src/docs/BIM native Series/SCAFFOLD_CALCULATION_ENGINE_SPEC.md` (.md, 40207 bytes)
- `src/docs/BIM native Series/SCAFFOLD_COMPONENT_LIBRARY.md` (.md, 78396 bytes)
- `src/docs/BIM native Series/SCAFFOLD_DESIGN.md` (.md, 47580 bytes)
- `src/docs/BIM native Series/SCAFFOLD_DOCUMENT_CATALOG.md` (.md, 93516 bytes)
- `src/docs/BIM native Series/SCAFFOLD_DOCUMENT_GENERATOR_SPEC.md` (.md, 42130 bytes)
- `src/docs/BIM native Series/SCAFFOLD_DXF_COMPOSITION_SPEC.md` (.md, 28049 bytes)
- `src/docs/BIM native Series/SCAFFOLD_DXF_COMPOSITION_SPEC_v2.md` (.md, 60379 bytes)
- `src/docs/BIM native Series/SCAFFOLD_FRONTEND_HANDOFF.md` (.md, 85830 bytes)
- `src/docs/BIM native Series/SCAFFOLD_OBSERVABILITY_SPEC.md` (.md, 34533 bytes)
- `src/docs/BIM native Series/SCAFFOLD_REALTIME_SYNC_SPEC.md` (.md, 38120 bytes)
- `src/docs/BIM native Series/SCAFFOLD_STORAGE_STRATEGY_SPEC.md` (.md, 36706 bytes)
- `src/docs/BIM native Series/SCAFFOLD_VALIDATION_ENGINE_SPEC.md` (.md, 30092 bytes)
- `src/docs/DOCUMENT_GENERATOR_REAL_CODE_HANDOFF.md` (.md, 25930 bytes)
- `src/docs/reference/BIM.txt` (.txt, 6753 bytes)
- `src/docs/reference/BIM_DB_DESIGN.md` (.md, 53211 bytes)
- `src/docs/reference/BIM_DB_RATIONALE.md` (.md, 7488 bytes)
- `src/docs/reference/BIM_DB_RECONCILED.md` (.md, 11010 bytes)
- `src/docs/reference/BRIEF_MODE_DEFAULTS.md` (.md, 83893 bytes)
- `src/docs/reference/civil_formulas.md` (.md, 8663 bytes)
- `src/docs/reference/combined_edge_cases.md` (.md, 4951 bytes)
- `src/docs/reference/ocr_sanitary_plumbing.txt` (.txt, 214871 bytes)
- `src/docs/reference/ocr_structural_engineering.txt` (.txt, 92834 bytes)
- `src/docs/reference/PHASE_B_SQL_DISCUSSION_BRIEF.md` (.md, 6289 bytes)
- `src/docs/reference/Refactor/00_MASTER_TEST_PLAN.md` (.md, 31782 bytes)
- `src/docs/reference/Refactor/00_REFACTOR_MASTER_PLAN.md` (.md, 36265 bytes)
- `src/docs/reference/Refactor/01_LINEAGE_AND_SCENARIO_MATRIX.md` (.md, 50334 bytes)
- `src/docs/reference/Refactor/01_WAVE1_AUTH_GUARD.md` (.md, 44783 bytes)
- `src/docs/reference/Refactor/02_DOCUMENT_SEMANTIC_TESTS.md` (.md, 79145 bytes)
- `src/docs/reference/Refactor/02_WAVE2_DATA_CONTRACT.md` (.md, 65448 bytes)
- `src/docs/reference/Refactor/03_LIVE_ACCEPTANCE_AND_ISOLATION.md` (.md, 56253 bytes)
- `src/docs/reference/Refactor/03_WAVE3_FRONTEND_REFACTOR.md` (.md, 57793 bytes)
- `src/docs/reference/Refactor/04_RAG_AND_ENCODING_TESTS.md` (.md, 51489 bytes)
- `src/docs/reference/Refactor/05_DATA_POLLUTION_AND_GOVERNANCE.md` (.md, 42385 bytes)
- `src/docs/reference/Refactor/06_REVIEW_PACKET_TEMPLATE.md` (.md, 57151 bytes)
- `src/docs/reference/Refactor/2026-05-19_REFACTOR_CODE_WIRING_CORRECTIONS.md` (.md, 16073 bytes)
- `src/docs/reference/Refactor/2026-05-20_REFACTOR_READ_ORDER_AND_SOURCE_OF_TRUTH.md` (.md, 14138 bytes)
- `src/docs/reference/Refactor/2026-05-20_WAVE2_CROSSCHECK_AND_CIPHER_PROMPT.md` (.md, 19846 bytes)
- `src/docs/reference/Refactor/File 55 Wave 4 — Semantic Tests.txt` (.txt, 34846 bytes)
- `src/docs/reference/sanitary_formulas.md` (.md, 10784 bytes)
- `src/docs/reference/SCAFFOLD_BIM_CONVENTION_ADDENDUM_v1.1.md` (.md, 18140 bytes)
- `src/docs/reference/SCAFFOLD_BIM_GEOMETRY_AND_DRAWING_CONVENTION.md` (.md, 75780 bytes)
- `src/docs/reference/SCAFFOLD_CAD_QUALITY_GATE_HARDENING.md` (.md, 53003 bytes)
- `src/docs/reference/SCAFFOLD_DEFINITION_OF_DONE.md` (.md, 35636 bytes)
- `src/docs/reference/SCAFFOLD_DEFINITION_OF_DONE_v1.1.md` (.md, 17554 bytes)
- `src/docs/reference/SCAFFOLD_DOCUMENT_CATALOG_ADDENDUM_v2.md` (.md, 33349 bytes)
- `src/docs/reference/SCAFFOLD_DOCUMENT_LAYOUT_SPECIFICATION.md` (.md, 49170 bytes)
- `src/docs/reference/SCAFFOLD_HANDOFF.md` (.md, 72006 bytes)
- `src/docs/reference/SCAFFOLD_TEST_HANDOFF_ADDENDUM_v1.1.md` (.md, 33375 bytes)
- `src/docs/reference/SCHEMA_RELATIONSHIP_DIAGRAM.md` (.md, 29127 bytes)
- `src/docs/SCAFFOLD_DOCUMENT_DETAIL_SPECIFICATION.md` (.md, 23175 bytes)
- `src/docs/SCAFFOLD_DOCUMENT_DETAIL_SPECIFICATION_PART2.md` (.md, 20286 bytes)
- `src/docs/SCAFFOLD_GENERATOR_IMPLEMENTATION_GUIDE.md` (.md, 61615 bytes)
- `src/docs/TECH_DEBT_CLOSURE_LEDGER.md` (.md, 7747 bytes)
- `src/docs/testing/LIVE_ACCEPTANCE_TEST_PROTOCOL.md` (.md, 5906 bytes)
- `src/docs/testing/LIVE_TESTING_PLAN.md` (.md, 17740 bytes)
- `src/docs/testing/LOD_AUDIT_MATRIX.md` (.md, 9476 bytes)
- `src/docs/testing/manual-test/2026-05-30-brief-mode-bugs.md` (.md, 23736 bytes)
- `src/docs/testing/manual-test/2026-05-30-brief-mode-FINDINGS-REPORT.md` (.md, 26745 bytes)
- `src/docs/testing/manual-test/2026-05-31-brief-canvas-FOLLOWUPS.md` (.md, 5761 bytes)
- `src/docs/testing/manual-test/2026-05-31-brief-mode-rca-cipher-handoff.md` (.md, 12114 bytes)
- `src/docs/testing/post-test/PHASE_23_5_HUMAN_ACCEPTANCE_POST_TEST_CASES.md` (.md, 25628 bytes)
- `src/docs/testing/RAG_TEST_ARCHITECTURE.md` (.md, 7887 bytes)
- `src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md` (.md, 55307 bytes)
- `src/docs/testing/SCAFFOLD_DXF_TEST_AND_VERDICT_CONTRACT.md` (.md, 32578 bytes)
- `src/docs/testing/SCAFFOLD_DXF_TEST_AND_VERDICT_CONTRACT_v2.md` (.md, 52023 bytes)
- `src/docs/testing/SCAFFOLD_HUMAN_ACCEPTANCE_TEST_DESIGN.md` (.md, 58213 bytes)
- `src/docs/testing/SCAFFOLD_TEST_CANONICAL_AND_COVERAGE.md` (.md, 39680 bytes)
- `src/docs/testing/SCAFFOLD_TEST_IMPLEMENTATION_PLAN.md` (.md, 34072 bytes)
- `src/docs/testing/SCAFFOLD_TEST_STRATEGY_AND_LIVE_TESTING.md` (.md, 52452 bytes)
- `src/docs/testing/SCAFFOLD_VISUAL_LIVE_GATE.md` (.md, 13009 bytes)
- `src/docs/testing/SCAFFOLD_VISUAL_QA_TEST_DESIGN.md` (.md, 45005 bytes)
- `src/docs/testing/xfail-policy.md` (.md, 3393 bytes)
