# Full Test Inventory — SCAFFOLD

**Generated:** 2026-05-20
**HEAD:** 841c71a
**CI run:** 26158184643 (SUCCESS 11/11)
**CD run:** 26158774222 (SUCCESS 9/9)

---

## 1. Backend Tests (`src/backend/tests/`)

### API Tests (`api/`)
| File | Description |
|------|-------------|
| `test_auth.py` | Auth registration, login, error handling |
| `test_assumptions.py` | Assumption CRUD |
| `test_brief_rag.py` | Brief RAG integration |
| `test_catalog.py` | Catalog CRUD |
| `test_conversations.py` | Conversation management |
| `test_design_runs.py` | Design run execution |
| `test_elements.py` | BIM element CRUD |
| `test_error_codes.py` | 404/422/401 error codes |
| `test_filtering.py` | API filtering/sorting |
| `test_floors.py` | Floor CRUD |
| `test_projects.py` | Project CRUD |
| `test_project_surface.py` | Project surface API |
| `test_rbac.py` | Role-based access control |
| `test_rooms.py` | Room CRUD |
| `test_session_isolation.py` | Session isolation |
| `test_sorting.py` | Sorting behavior |
| `test_spec_versioning.py` | Spec versioning |
| `test_specs.py` | Spec management |
| `test_totp.py` | TOTP 2FA |

### Calculators (`calculators/`)
| File | Description |
|------|-------------|
| `test_architecture.py` | Architecture calculator |
| `test_boq.py` | BOQ calculator |
| `test_breaker_sizer.py` | Breaker sizing |
| `test_civil.py` | Civil/structural calculator |
| `test_conduit_sizer.py` | Conduit sizing |
| `test_demand_factor.py` | Demand factor |
| `test_earthing.py` | Earthing calculation |
| `test_hvac.py` | HVAC calculator |
| `test_orchestrator.py` | Calculator orchestrator |
| `test_parity.py` | Cross-calculator parity |
| `test_rcd_checker.py` | RCD checker |
| `test_sanitary.py` | Sanitary calculator |
| `test_solar.py` | Solar PV calculator |
| `test_voltage_drop.py` | Voltage drop |
| `test_wire_sizer.py` | Wire sizing |

### Database Tests (`db/`)
| File | Description |
|------|-------------|
| `test_bim_core_chat.py` | BIM core chat persistence |
| `test_design_brief_catalog.py` | Design brief catalog |
| `test_discipline_runtime.py` | Discipline runtime |
| `test_drawing_export_files.py` | Drawing export files |
| `test_rag_pgvector.py` | RAG pgvector |
| `test_run_results_boq.py` | Run results BOQ |
| `test_wave_0_migration.py` | Migration baseline |
| `test_wave_1_catalog_price.py` | Catalog price |

### Integration Tests (`integration/`)
| File | Description |
|------|-------------|
| `test_api_smoke.py` | API smoke tests |
| `test_brief_ab.py` | Brief A/B testing |
| `test_session_flow.py` | Session flow |

### Live Tests (`live/`)
| File | Description |
|------|-------------|
| `test_ops_security_runtime.py` | Ops security runtime |
| `test_wave1d_smoke.py` | Wave 1D smoke |
| `test_wave_2_3_live.py` | Wave 2-3 live |

### Semantic Tests (`semantic/`)
| File | Description |
|------|-------------|
| `test_pdf_content.py` | PDF content validation |
| `test_xlsx_content.py` | XLSX content validation |
| `test_dxf_content.py` | DXF content validation |
| `test_zip_manifest.py` | ZIP manifest validation |

### Services Tests (`services/`)
| File | Description |
|------|-------------|
| `test_brief_materialization.py` | Brief materialization |
| `test_runtime_spec.py` | Runtime spec adapter |

### Unit Tests (`unit/`)
| File | Description |
|------|-------------|
| `test_assumption_lifecycle.py` | Assumption lifecycle |
| `test_brief_fixes.py` | Brief fix regression |
| `test_conversation_state.py` | Conversation state |
| `test_event_bus.py` | Event bus |
| `test_nlp_e2e.py` | NLP end-to-end |
| `test_nlp_negative.py` | NLP negative cases |
| `test_nlp_pipeline.py` | NLP pipeline |
| `test_rag_auth_config.py` | RAG auth config |
| `test_rag_brief_contract.py` | RAG brief contract |
| `test_rag_client.py` | RAG client |
| `test_rag_runtime_role.py` | RAG runtime role |
| `test_spec_compiler.py` | Spec compiler |
| `test_wave_2_3_contract_helpers.py` | Wave 2-3 contract helpers |

### Root-level Backend Tests
| File | Description |
|------|-------------|
| `test_child_resource_access.py` | IDOR access tests (Wave 1) |
| `test_export_service.py` | Export service |
| `test_generators.py` | Document generators |
| `test_layout_engine.py` | Layout engine |

**Total backend test files: 73**

---

## 2. Golden/Root Tests (`tests/`)

| File | Description |
|------|-------------|
| `golden/test_golden_artifacts.py` | Golden artifact validation |
| `golden/test_cair_to_generator.py` | CAIR to generator mapping |
| `golden/test_validators.py` | Artifact validators |

**Total golden test files: 3**

---

## 3. AI Tests (`src/ai/tests/`)

| File | Description |
|------|-------------|
| `test_golden_eval_runner.py` | Golden evaluation runner |

**Total AI test files: 1**

---

## 4. Scratch Live Tests (`scratch/`)

| File | Description |
|------|-------------|
| `test_cot_range.py` | COT range testing |
| `test_neon_connection.py` | Neon DB connection |
| `test_live_artifact_smoke.py` | Live artifact smoke (BLOCKING) |
| `test_live_frontend_smoke.py` | Live frontend smoke |
| `test_post_deploy_brief.py` | Post-deploy brief pipeline |
| `test_post_deploy_integration.py` | Post-deploy integration |
| `test_post_deploy_rag_auth.py` | Post-deploy RAG auth |

**Total scratch test files: 7**

---

## 5. Frontend Unit Tests (`src/frontend/src/`)

| File | Description |
|------|-------------|
| `BriefMode/__tests__/BriefChat.test.tsx` | BriefChat component |
| `BriefMode/__tests__/BriefDynamicPreview.test.tsx` | Dynamic preview |
| `Canvas2D/CanvasPage.test.tsx` | Canvas page |
| `DocumentsPage.test.tsx` | Documents page |
| `ProjectPickerPage.test.tsx` | Project picker |
| `services/scaffoldApi.contract.test.ts` | API contract |

**Total frontend test files: 6**

---

## 6. Frontend E2E Tests (`src/frontend/e2e/`)

| File | Description |
|------|-------------|
| `frontend-smoke.spec.ts` | Frontend smoke test |
| `live-integration.spec.ts` | Live integration E2E |

**Total E2E test files: 2**

---

## Summary

| Group | Files | Runner |
|-------|-------|--------|
| Backend API/Unit/Calc | 73 | pytest |
| Golden/Root | 3 | pytest |
| AI | 1 | pytest |
| Scratch Live | 7 | pytest (live) |
| Frontend Unit | 6 | vitest |
| Frontend E2E | 2 | Playwright |
| **Total** | **92** | |

---

## Mojibake Audit

**Result: CLEAN** — no mojibake found in test files, source code, or workflow files.
Only `scratch/findstr_thai_search.bat` has garbled Thai text, which is a legacy utility script (not a test).

---

## Deployed Service URLs (CD run 26158774222)

| Service | URL |
|---------|-----|
| Gateway | `https://scaffold-gateway-rc5mtgajza-as.a.run.app` |
| Frontend | `https://scaffold-web-portal-rc5mtgajza-as.a.run.app` |
| RAG | `https://scaffold-rag-rc5mtgajza-as.a.run.app` |
