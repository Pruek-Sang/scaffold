# Context Router

## RF05 · MUJI · คำสั่งและมติปัจจุบัน

- เริ่ม [บอร์ดกลาง](../outputs/ACTIVE_RELAY_BOARD.md#muji-relay) และ `owner_handoff.implementation_review` ใน [JSON](../outputs/ACTIVE_RELAY_BOARD.json) อ่าน [Implement Plan](../outputs/muji-relay/IMPLEMENT_PLAN.md) กับ [Handoff](../outputs/muji-relay/HANDOFF.md) ก่อนเปิดผลเก่า
- ทวน [คำสั่ง E01–E17](../outputs/muji-relay/CHAT_EVIDENCE.md) และ [มติ](../outputs/muji-relay/DECISIONS.md) แยกคำสั่งเจ้าของ ข้อมูลสำรวจ และผลรับจริง อ่าน [วิธีตรวจแยกคน](../outputs/muji-relay/REVIEW_GUIDE.md) ก่อนลงผล
- ก่อนแก้ไฟล์เปิด [แยกโค้ดตามสาขา](../outputs/muji-relay/IMPLEMENT_PLAN.md#discipline-map) ก่อนส่งผลงานบ้านตรวจ [รูปทรงสีพื้น](../outputs/muji-relay/IMPLEMENT_PLAN.md#house-review) และแยกการดูร่างจาก [การรับ CP](../outputs/muji-relay/REVIEW_GUIDE.md#intake) กับ [การปิดใบ](../outputs/muji-relay/IMPLEMENT_PLAN.md#first-close)
- ราคา #140 และ #131 C045–C046 เปิด [CP5](../outputs/muji-relay/cp5/CP5_PRICE_REVIEW.md) และ [P1–P7](../outputs/muji-relay/BOQ_PRICE_TRACE.md) ใช้ Run และรุ่นเล่มกำกับตัวเลข ห้ามปะปนยอดจากสำเนา Neon กับ Fast หรือทะเบียนเดิม
- ใบเสริมปัจจุบัน [#139 จัดห้อง](../outputs/muji-relay/IMPLEMENT_PLAN.md#cp2) · [#140 เส้นทางราคา](../outputs/muji-relay/IMPLEMENT_PLAN.md#cp5) · [#141 ทดลองกับบริษัท](../outputs/muji-relay/IMPLEMENT_PLAN.md#cp11) ดู [D11](../outputs/muji-relay/DECISIONS.md) และข้อกำหนด CircleCI ก่อนส่งต่อ

Purpose: route SCAFFOLD work to the right docs, code, tests, and evidence before implementation.

Agents must produce a context receipt using `AGENT_CONTEXT_RECEIPT_CONTRACT.md` before editing product code, tests, workflows, or acceptance packets.

Graph artifacts:

- `generated/scaffold_docs_graph.json`
- `generated/scaffold_docs_graph.mmd`
- `generated/scaffold_docs_graph_index.md`

## Route Matrix

| Task Type | Must Read | Code Paths To Inspect | Tests / Evidence To Inspect | Forbidden Shortcut |
|---|---|---|---|---|
| Brief / NLP extraction | `src/docs/BIM native Series/SCAFFOLD_AI_SERVICE_SPEC.md`, `src/docs/BIM native Series/SCAFFOLD_BIM_NATIVE_AI_COMMAND_GUIDE.md`, `src/docs/BIM native Series/AI_DOCUMENT_TEST_HANDOFF/2026-05-20_LIVE_BRIEF_NLP_MATERIALIZATION_RCA_HANDOFF.md` | `src/backend/app/api/brief.py`, `src/backend/app/services/brief_materialization.py`, `src/ai/` | `src/backend/tests/unit/test_rag_brief_contract.py`, live Brief evidence, citation/source metadata | Do not silently default invalid user data into a wrong house. |
| Brief materialization | `src/docs/BIM native Series/AI_DOCUMENT_TEST_HANDOFF/2026-05-20_PIPELINE_CODE_VS_BIM_NATIVE_HANDOFF.md`, `src/docs/reference/SCAFFOLD_DEFINITION_OF_DONE_v1.1.md` | `src/backend/app/services/brief_materialization.py`, `src/backend/app/models/` | service tests, DB migration tests, lineage evidence | Do not claim DB-backed source truth unless rows are persisted and queried. |
| Type/design/price catalog | `src/docs/BIM native Series/SCAFFOLD_DOCUMENT_CATALOG.md`, `src/docs/reference/SCAFFOLD_DOCUMENT_CATALOG_ADDENDUM_v2.md`, `src/docs/BIM native Series/SCAFFOLD_01_formula_registry.txt` | catalog models, seeds, pricing/calculator services | catalog guard, semantic XLSX/BOQ tests | Do not invent prices/formulas without catalog or formula source. |
| Geometry runtime / BIM source data | `src/docs/BIM native Series/SCAFFOLD_03_text_to_2d_cad_plugin_spec.txt`, `src/docs/BIM native Series/SCAFFOLD_BIM_NATIVE_ENGINEER_HANDOFF.md`, `src/docs/reference/SCAFFOLD_BIM_CONVENTION_ADDENDUM_v1.1.md` | geometry models, migrations, layout engine, generator input mapping | geometry semantic tests, DXF parser tests, live artifact evidence | Do not use preview row-packing as construction-grade source data. |
| Document generator | `src/docs/BIM native Series/SCAFFOLD_DOCUMENT_GENERATOR_SPEC.md`, `src/docs/BIM native Series/SCAFFOLD_02_document_engine_spec.txt`, `src/docs/reference/SCAFFOLD_DOCUMENT_LAYOUT_SPECIFICATION.md` | `src/backend/app/services/generators/`, `src/backend/app/services/exports.py` | PDF/XLSX/DXF/ZIP parser tests, semantic current tests | Do not pass with magic bytes only. |
| Export/package pipeline | `src/docs/BIM native Series/SCAFFOLD_STORAGE_STRATEGY_SPEC.md`, `src/docs/BIM native Series/SCAFFOLD_DOCUMENT_GENERATOR_SPEC.md`, `src/docs/testing/LIVE_ACCEPTANCE_TEST_PROTOCOL.md` | export APIs, package services, artifact storage | live file-open proof, package ZIP manifest/hash evidence | Do not accept 404/empty downloads as success for current requirements. |
| RAG / citations / encoding | `src/docs/BIM native Series/SCAFFOLD_AI_SERVICE_SPEC.md`, `src/docs/testing/RAG_TEST_ARCHITECTURE.md`, `src/docs/testing/SCAFFOLD_HUMAN_ACCEPTANCE_TEST_DESIGN.md` | RAG service, brief API, corpus loaders | citation relevance, corpus boundary, mojibake tests | Do not fake citations or hide missing source paths. |
| Frontend Brief -> Canvas -> Documents | `src/docs/BIM native Series/SCAFFOLD_FRONTEND_HANDOFF.md`, `src/docs/BIM native Series/SCAFFOLD_COMPONENT_LIBRARY.md`, `src/docs/testing/SCAFFOLD_HUMAN_ACCEPTANCE_TEST_DESIGN.md` | `src/frontend/src/`, API client, Playwright specs | live E2E screenshots, network evidence, canvas pixel proof | Do not use mocked `page.route` for live acceptance. |
| Live acceptance / post-deploy evidence | `src/docs/testing/LIVE_ACCEPTANCE_TEST_PROTOCOL.md`, `src/docs/testing/post-test/PHASE_23_5_HUMAN_ACCEPTANCE_POST_TEST_CASES.md`, `src/docs/governance/REVIEW_PACKET_CONTRACT.md` | CD workflow, scratch post-test scripts, frontend E2E | deployed post-deploy job logs, artifact-index, coverage-matrix, db-contract, verdict | Do not claim PASS from CI green only. |
| Review packet / governance | `src/docs/governance/REVIEW_PACKET_CONTRACT.md`, `src/docs/BIM native Series/07_FAILURE_MODES.md`, `src/docs/reference/SCAFFOLD_DEFINITION_OF_DONE_v1.1.md` | review packet builder/validator, acceptance run directories | strict validator, claimed artifact existence, lineage/fingerprint/verdict | Do not claim evidence that is not backed by files. |
| CI/CD runner / deploy failure | `src/docs/BIM native Series/SCAFFOLD_OBSERVABILITY_SPEC.md`, `src/docs/BIM native Series/07_FAILURE_MODES.md`, `.github/workflows/` | workflow files, runner scripts, deploy scripts | run id, job name, runner_name, head_sha, exact logs | Do not diagnose from old logs after runner/environment changes. |
| Visual QA | `src/docs/testing/SCAFFOLD_VISUAL_QA_TEST_DESIGN.md`, `src/docs/BIM native Series/SCAFFOLD_DESIGN.md`, `src/docs/BIM native Series/SCAFFOLD_COMPONENT_LIBRARY.md` | frontend components, styles, Playwright screenshots | visual diff, overflow/overlap, responsive matrix, Thai rendering evidence | Do not treat API 200 as UI acceptance. |

## Third-Party 2D Reference Route

Before using IngeTrazo drafting patterns, read
`src/docs/policies/THIRD_PARTY_2D_REFERENCE_POLICY.md` and the pinned
`src/shared/third_party/ingetrazo_2d/UPSTREAM_MANIFEST.json`. Query its separate
CodeGraph with `-p src/shared/third_party/ingetrazo_2d/upstream`; then query the
SCAFFOLD root graph for integration impact. Mixed shared files are reference
context, not activated 3D capabilities. Never substitute upstream metres,
sample geometry or license assumptions for SCAFFOLD source truth.

## Usage Rule

Before implementation, an agent must:

1. Pick a route from this matrix.
2. Read every `Must Read` file for that route.
3. Inspect the code paths and test/evidence paths.
4. Produce a context receipt.
5. Only then propose or implement changes.

If a route has missing docs or missing tests, the correct verdict is `NEEDS_EVIDENCE`, not PASS.
