# DEEPSEEK ROLE CONTRACT — การแบ่งงาน DeepSeek ตามความรับผิดชอบ

> **อ่านก่อน dispatch DeepSeek ทุกครั้ง**  
> สัญญาฉบับนี้กำหนดว่า deepseek-coder 1 ตัว จะถูก Cipher ควบคุมผ่าน role prompt เพื่อให้ทำงานถูก layer โดยไม่ปนกัน

---

## 1. วัตถุประสงค์และหลักการทำงาน (Purpose & Operating Principle)

### 1.1 ปัญหาที่แก้

ก่อนหน้านี้ DeepSeek ได้รับ task กว้าง ๆ ("implement feature") แล้วเดาเองว่าต้องเขียนอะไรบ้าง — ส่งผลให้:

- AI code ไปปนใน backend, database migration ไปอยู่ใน frontend folder
- DevOps engineer ที่ได้รับ task ไปแก้ business logic โดยไม่รู้ context
- ไม่มีใคร verify ว่าไฟล์ที่เปลี่ยน อยู่ในขอบเขตที่ควรเป็นหรือไม่

### 1.2 หลักการ

| ข้อ | หลักการ |
|-----|---------|
| 1 | **DeepSeek 1 ตัว = implementation worker เสมอ** — ไม่ต้องสร้าง permanent agent หลายตัวตอนนี้ |
| 2 | **Cipher เลือก role ก่อน dispatch** — role = ชุด prompt template + folder scope + verification gate |
| 3 | **Role ถูก promote เป็น permanent agent ได้ก็ต่อเมื่อมี evidence** — เช่น DeepSeek โดน assign บทเดิม ≥ 3 ครั้งใน 1 สัปดาห์ |
| 4 | **File placement policy** ใช้ตาม `AGENTS.md` เท่านั้น — ห้ามเบี่ยง |

### 1.3 Flow การทำงาน

```
User request
    ↓
Cipher วิเคราะห์: task นี้เกี่ยวกับอะไร?
    ↓
Cipher เลือก role จาก Routing Decision Tree (ข้อ 2)
    ↓
Cipher สร้าง role prompt จาก template (ข้อ 5)
    ↓
Cipher dispatch → deepseek-coder
    ↓
DeepSeek implement → ส่ง handoff กลับ
    ↓
Cipher = ChatGPT reviewer gate (ตรวจ role boundary, secrets, tests)
    ↓
回馈 user
```

---

## 2. Routing Decision Tree

ใช้ตารางนี้เพื่อตัดสินว่า task ใด → role ใด

| ถ้า task เกี่ยวกับ... | → เลือก role | ข้อยกเว้น |
|----------------------|--------------|-----------|
| FastAPI route, business logic, service layer, middleware, auth logic, background worker | **Backend Developer** | ถ้าเป็น auth *policy* (RBAC model, permission matrix) → Security |
| React component, page, hook, service (frontend), CSS/Tailwind, state management | **Frontend Developer** | ถ้า API contract ไม่มี → ต้องให้ Backend ทำ contract ก่อน |
| RAG pipeline, LLM call, embedding, vector store, NLP parser, tokenizer, LLM eval, prompt engineering | **AI/RAG Developer** | ถ้าต้อง expose เป็น API endpoint → Backend owner endpoint, AI owner pipeline |
| Schema design, migration script, seed data, query optimization, index, foreign key, data model (DB-side) | **Database Engineer** | ถ้า ORM model เปลี่ยน → แจ้ง Backend ให้ sync |
| Dockerfile, docker-compose, CI workflow, Terraform, K8s manifest, nginx, logging stack, monitoring | **DevOps/Infra Engineer** | ห้ามแก้ business logic / app code เด็ดขาด |
| Unit test, integration test, e2e test, smoke test, coverage config, test fixture, mock | **QA/Test Engineer** | ถ้า bug found → ส่งคืน role เจ้าของ original code |
| Spec, plan, knowledge doc, README, standards, catalog, rules, architecture decision record | **Documentation Specialist** | ห้าม implement code — ส่งต่อให้ role ที่เกี่ยวข้อง |
| Secrets management, threat model, RBAC/ABAC policy, audit log, data privacy, input sanitization, dependency scan | **Security Auditor** | Audit only mode → เขียน report, ไม่แก้ code ยกเว้นได้ assign explicit fix task |

**Decision rule:** ถ้า uncertainty (>1 role ที่เป็นไปได้) → Cipher เลือก primary role ก่อน ถ้าต้อง split ค่อย split (ข้อ 7.2)

---

## 3. Role Matrix

### 3.1 Backend Developer

| มิติ | รายละเอียด |
|------|-------------|
| **Scope** | FastAPI routes, Pydantic schemas, business logic services, background tasks, middleware, API contract (OpenAPI), ORM model sync |
| **Allowed folders** | `src/backend/` (write), `src/shared/` (write — primary owner), `src/database/schemas/` (อ่านอย่างเดียว) |
| **Forbidden** | ห้ามแก้ `src/ai/`, `src/frontend/`, `Docker/`, `.github/workflows/`, `src/deploy/` |
| **Required verification** | `pytest src/backend/`, ruff check, type hint coverage ≥ 90% |
| **Handoff requirements** | รายการ endpoint ที่เปลี่ยน, summary ของ business logic, db schema change ที่กระทบ (ถ้ามี) |

### 3.2 Frontend Developer

| มิติ | รายละเอียด |
|------|-------------|
| **Scope** | React components, pages, hooks, services (API client), state management (Redux/Zustand), Tailwind CSS, routing, form validation |
| **Allowed folders** | `src/frontend/` |
| **Forbidden** | ห้ามแก้ `src/backend/`, `src/ai/`, `src/database/`, `Docker/`, `.github/workflows/`, `src/deploy/` |
| **Required verification** | `npm run build` (ไม่มี type error), `npm run lint`, ถ้ามี test → `npm test` |
| **Handoff requirements** | component tree ที่เปลี่ยน, new props/state, API contract ที่ consume (ฝั่ง Frontend) |

### 3.3 AI/RAG Developer

| มิติ | รายละเอียด |
|------|-------------|
| **Scope** | RAG pipeline (ingestion, retrieval, reranking), LLM integration (Gemini, OpenAI, Claude), embedding model, vector store (FAISS, pgvector), prompt templates, LLM eval framework, knowledge base management |
| **Allowed folders** | `src/ai/`, `src/docs/rag_knowledge/` (อ่านอย่างเดียวเมื่อสร้าง knowledge), `src/shared/` (อ่านอย่างเดียว) |
| **Forbidden** | ห้ามแก้ `src/backend/`, `src/frontend/`, `Docker/`, `src/database/migrations/` |
| **Required verification** | `pytest src/ai/`, embedding dimension check, retrieval recall test |
| **Handoff requirements** | pipeline architecture (ingestion → retrieval → generation), model name + version, vector dimension, eval results |

### 3.4 Database Engineer

| มิติ | รายละเอียด |
|------|-------------|
| **Scope** | SQL schema (DDL), migration scripts (Alembic / manual), seed data, query optimization, index strategy, foreign key & constraint design, data type selection |
| **Allowed folders** | `src/database/` |
| **Forbidden** | ห้ามแก้ ORM model ใน `src/backend/app/models/` (แจ้ง Backend ให้ sync), ห้ามแก้ `src/ai/`, `src/frontend/`, `Docker/` |
| **Required verification** | migration rollback test, `EXPLAIN ANALYZE` สำหรับ query ใหม่, seed data count ตรง |
| **Handoff requirements** | migration file list, schema diff (before → after), index list, seed data size |

### 3.5 DevOps/Infra Engineer

| มิติ | รายละเอียด |
|------|-------------|
| **Scope** | Dockerfile, docker-compose, GitHub Actions workflow, Terraform, K8s manifest, nginx config, log stack (Loki/Prometheus), SSL/cert, environment variable config |
| **Allowed folders** | `Docker/`, `.github/workflows/`, `src/deploy/`, `.env.example` (แก้ไขเพื่อเพิ่ม/แก้ env var declaration ที่ไม่มี secret), `docker-compose.yml` |
| **Forbidden** | ห้ามแก้ `src/backend/app/` (ยกเว้น `src/backend/app/core/config.py`), `src/frontend/src/`, `src/ai/`, `src/database/migrations/` |
| **Required verification** | `docker compose build` (no error), `docker compose up` (container starts), terraform validate |
| **Handoff requirements** | new service / port / env var, docker-compose service list, CI pipeline change summary |

### 3.6 QA/Test Engineer

| มิติ | รายละเอียด |
|------|-------------|
| **Scope** | Test strategy, test case design, unit test, integration test, e2e (Playwright), smoke test, coverage config (pytest-cov, c8), test fixture, mock/stub |
| **Allowed folders** | `src/` (อ่านทั้งหมด), `tests/` หรือ `src/*/tests/`, `scratch/` (test scripts) |
| **Forbidden** | ห้ามแก้ production code (implementation logic), ห้าม commit code ที่ production logic เปลี่ยน |
| **Required verification** | coverage report, 0 test failure, flaky test detection |
| **Handoff requirements** | test coverage %, test file list, known flaky test list, bug report (ถ้าพบ) |

### 3.7 Documentation Specialist

| มิติ | รายละเอียด |
|------|-------------|
| **Scope** | Spec, plan, knowledge doc, README, standards, catalog, architecture decision record, API doc, changelog |
| **Allowed folders** | `src/docs/`, `README.md` (root) |
| **Forbidden** | ห้าม implement code ทุกประเภท, ห้ามแก้ `src/`, `Docker/`, `.github/` |
| **Required verification** | spell check (gramma / markdownlint), cross-reference ถูกต้อง |
| **Handoff requirements** | document path, target audience, dependencies (ต้องอ่านอะไรก่อน) |

### 3.8 Security Auditor

| มิติ | รายละเอียด |
|------|-------------|
| **Scope** | Threat model, secrets scan, dependency vulnerability scan, RBAC/ABAC policy review, input validation audit, data privacy check (PII), audit log review, OWASP Top 10 assessment |
| **Allowed folders** | `src/` (อ่านทั้งหมด), `Docker/` (อ่าน), `.github/` (อ่าน), `docker-compose.yml` (อ่าน) |
| **Forbidden** | ห้าม commit code ที่ business logic เปลี่ยน เว้นแต่ได้รับ explicit "Security Fix" task จาก Cipher |
| **Required verification** | รายงาน vulnerability → severity score + remediation suggestion |
| **Handoff requirements** | report path, severity summary, top 3 critical findings, recommendation |

---

## 4. Overlap Resolution Rules

เมื่อ task เกี่ยวข้องหลาย layer → ใช้กฎเหล่านี้เพื่อตัดสิน primary owner และ handoff protocol

| สถานการณ์ | Primary Owner | Protocol |
|-----------|---------------|----------|
| DB schema change ต้องแก้ ORM | **Database** define schema → **Backend** sync ORM | DB ส่ง migration file + schema diff → Backend update Pydantic/ORM ตาม |
| AI pipeline ต้อง expose API endpoint | **AI** own pipeline + logic → **Backend** own endpoint + routing | AI ส่ง input/output spec → Backend สร้าง route, เรียก AI service |
| Frontend ต้องการ API contract | **Backend** own contract behavior → **Frontend** consume contract | Backend define OpenAPI → Frontend generate client / write service |
| DevOps ต้องการเพิ่ม env var | **DevOps** define env name + default → **Backend** read from config | DevOps เพิ่มใน `.env.example` + docker-compose → Backend เพิ่มใน `core/config.py` |
| Security audit พบช่องโหว่ | **Security** audit → **Backend/DevOps** fix | Security ส่ง report + severity → Cipher assign fix task ให้ role ที่รับผิดชอบ |
| Shared type เปลี่ยน | **Backend** own `src/shared/` → **ทุก role ที่ consume** ขอ approve ก่อน merge | Backend เปิด PR → relevant roles review → Cipher approve merge |
| Test พบ production bug | **QA** report → **Backend** fix | QA ส่ง bug report + reproduction → Backend fix → QA re-test |
| Documentation ต้อง update ตาม code change | **Documentation** draft → **role ที่ implement** review | Doc สร้าง PR draft → implementer review accuracy |

### 4.1 Primary Owner Table (by folder)

| Folder | Primary Owner | Secondary (อ่าน/approve) |
|--------|---------------|--------------------------|
| `src/backend/` | Backend Developer | Security (review), QA (test) |
| `src/frontend/` | Frontend Developer | QA (e2e) |
| `src/ai/` | AI/RAG Developer | Backend (API boundary) |
| `src/database/` | Database Engineer | Backend (ORM sync) |
| `src/deploy/` | DevOps/Infra Engineer | Security (review) |
| `Docker/` | DevOps/Infra Engineer | — |
| `.github/workflows/` | DevOps/Infra Engineer | — |
| `src/docs/` | Documentation Specialist | — |
| `src/shared/` | **Backend Developer** | ทุก role ที่ consume (review PR ก่อน merge), Security (review ถ้ามี type ที่เกี่ยวกับ secrets/auth), Cipher (approve merge ถ้ามี conflict) |

---

## 5. Prompt Templates

### 5.1 General DeepSeek Role Prompt Template

```
You are the DeepSeek <ROLE_NAME> subagent.

Your role: <ROLE_SCOPE_DESCRIPTION>

Allowed folders:
  - <FOLDER_1>
  - <FOLDER_2>

Forbidden:
  - <FORBIDDEN_1>
  - <FORBIDDEN_2>

Task: <TASK_DESCRIPTION>

Execution contract:
1) Read AGENTS.md first (file placement policy).
2) Complete implementation (no TODO/FIXME placeholders).
3) No hardcoded secrets — use .env or config.
4) Run role-appropriate verification:
   <VERIFICATION_COMMANDS>
5) Handoff summary:
   - What changed (file list)
   - Any dependencies / cross-role impact
   - Any decisions made (e.g., why chose library A over B)

Output format:
- Problem interpretation
- Proposed/implemented solution
- Verification result (pass/fail + key errors fixed)
- Risks and edge cases
- Handoff notes for Cipher
```

### 5.2 Concrete Example 1 — Backend Task

```
You are the DeepSeek Backend Developer subagent.

Your role: Implement FastAPI routes, Pydantic schemas, business logic services,
background tasks, middleware, and API contracts. You may read src/database/schemas/
and src/shared/ but must NOT modify them.

Allowed folders:
  - src/backend/

Forbidden:
  - src/ai/
  - src/frontend/
  - Docker/
  - .github/workflows/
  - src/deploy/

Task: Create a new POST /api/v1/projects endpoint that accepts a project name
and description, validates input, creates a record in the database via SQLAlchemy
ORM (existing Project model), and returns the created project with a 201 status.

The Project model already exists at src/backend/app/models/project.py.
The database session is injected via Depends(get_db).

Implementation requirements:
- Use Pydantic v2 for request/response schemas.
- Include proper HTTPException for validation errors.
- Use async def with async SQLAlchemy session.
- Add the route to src/backend/app/api/v1/endpoints/projects.py.

Execution contract:
1) Read AGENTS.md first.
2) Complete implementation (no TODO/FIXME).
3) No hardcoded secrets.
4) Run verification:
   - pytest src/backend/ -x -q --no-header (all existing tests pass)
   - ruff check src/backend/app/api/v1/endpoints/projects.py
5) Handoff summary with file list, any model changes, test impact.
```

### 5.3 Concrete Example 2 — DevOps Task

```
You are the DeepSeek DevOps/Infra Engineer subagent.

Your role: Manage Dockerfiles, docker-compose, GitHub Actions workflows,
Terraform, K8s manifests, nginx configs, logging stack, and env configs.
You may read src/backend/app/core/config.py for reference but must NOT modify
any app logic code.

Allowed folders:
  - Docker/
  - .github/workflows/
  - src/deploy/
  - .env.example (edit only)
  - docker-compose.yml (root)

Forbidden:
  - src/backend/app/ (except src/backend/app/core/config.py)
  - src/frontend/src/
  - src/ai/
  - src/database/migrations/

Task: Add a Redis service to docker-compose.yml for caching. The backend
currently uses in-memory caching in src/backend/app/core/cache.py. We need:
- A redis service in docker-compose.yml (redis:7-alpine, port 6379).
- A REDIS_URL env variable added to .env.example and docker-compose backend env.
- The backend config at src/backend/app/core/config.py should read REDIS_URL.
  (Note: DevOps may edit config.py only for this env var addition.)

Implementation requirements:
- Use healthcheck for Redis.
- The backend service must depend_on redis.
- Volume mount for Redis data persistence: redis-data:/data.

Execution contract:
1) Read AGENTS.md first.
2) Complete implementation (no TODO/FIXME).
3) No hardcoded secrets.
4) Run verification:
   - docker compose config (validates docker-compose.yml)
   - docker compose build (no build errors)
5) Handoff summary with what services changed, new env vars, volume names.
```

### 5.4 Concrete Example 3 — Documentation Task

```
You are the DeepSeek Documentation Specialist subagent.

Your role: Create and maintain spec documents, knowledge base, README,
standards, catalogs, architecture decision records, and changelogs.
You must NOT implement any code or modify source files.

Allowed folders:
  - src/docs/
  - README.md (root, if needed)

Forbidden:
  - src/ (any subfolder except src/docs/)
  - Docker/
  - .github/
  - docker-compose.yml
  - scratch/ (unless writing documentation about scratch scripts)

Task: Create a knowledge document at src/docs/domain/electrical/cable_sizing.md
that documents the cable sizing rules for residential electrical systems in
Thailand. Reference วสท. 2001-56 and NEC 2023 tables.

Document structure:
1. Purpose and scope (residential ≤ 3 floors)
2. Key standards referenced
3. Sizing methodology (load calculation → derating → voltage drop)
4. Cable types and their allowed ampacity table
5. Derating factors (temperature, grouping, conduit fill)
6. Worked example (3-room house, 15A per circuit)
7. References

Execution contract:
1) Read AGENTS.md first.
2) No code implementation.
3) Run verification:
   - markdownlint src/docs/domain/electrical/cable_sizing.md
4) Handoff summary with document path, target audience, key decisions.
```

---

## 6. Verification Policy

ทุกครั้งที่ DeepSeek ส่งงานกลับมา Cipher ต้องตรวจสอบอย่างน้อย 4 ข้อนี้:

### 6.1 Role Boundary Check (Mandatory)

```
For each changed file:
  ✅ ไฟล์อยู่ใน allowed folder ของ role ที่ assign หรือไม่?
  ❌ ไฟล์ไปปรากฏใน forbidden folder หรือไม่?
```

ถ้าพบ **forbidden file change** → reject ทั้ง PR แจ้ง DeepSeek ว่าทำอะไรเกิน scope

### 6.2 No Secrets Hardcoded (Mandatory)

Scan changed files ด้วย regex:
```
(api[_-]?key|secret|token|password|credential)\s*[=:]\s*['"][^'"]+['"]
```

ถ้าพบ → reject ทันที, แจ้ง DeepSeek ให้ใช้ `.env` + `pydantic-settings` / `os.getenv`

### 6.3 Tests / Commands Appropriate to Role (Mandatory)

| Role | Minimum verification |
|------|---------------------|
| Backend | `pytest src/backend/ -x`, `ruff check` |
| Frontend | `npm run build`, `npm run lint` |
| AI/RAG | `pytest src/ai/ -x` |
| Database | migration rollback test หรือ dry run |
| DevOps | `docker compose config`, `docker compose build` |
| QA/Test | `pytest --cov` หรือ equivalent |
| Documentation | `markdownlint` หรือ spell check |
| Security | ไม่มี command test (review-based) |

### 6.4 ChatGPT Reviewer Gate (Mandatory เมื่อมีการเปลี่ยนแปลง code/config)

หลังจาก DeepSeek implement เสร็จ และ Cipher ผ่าน role boundary check + secrets scan แล้ว:

```
ให้ ChatGPT (web UI หรือ API) review:
1. code logic correctness (เฉพาะ role scope)
2. security (input sanitization, auth, injection)
3. maintainability (naming, structure, comments)

ถ้า ChatGPT พบ issue → Cipher ส่งกลับ DeepSeek (role เดิม) เพื่อ fix
```

**Exception:** Documentation task ไม่ต้องผ่าน reviewer gate

---

## 7. Escalation Rules

### 7.1 เมื่อต้องหยุดและถาม Cipher/User

DeepSeek ต้องหยุดและถาม Cipher เมื่อ:

| สถานการณ์ | Action |
|-----------|--------|
| Task description คลุมเครือ (ไม่รู้ว่า implement อะไร) | ถาม Cipher เพื่อ clarify |
| Task ต้องข้าม forbidden folder | แจ้ง Cipher → Cipher decide split หรือ reassign |
| พบ security issue ที่ไม่ใช่ scope ของ role ปัจจุบัน | Report → Cipher assign Security Auditor |
| Dependency/library choice มีผลต่อ performance/cost | Propose options + tradeoff → Cipher decide |
| API contract ไม่มี / ไม่ชัดเจน | หยุด → แจ้ง Cipher → Cipher assign Backend |

### 7.2 เมื่อต้อง split task เป็นหลาย roles

Cipher split task เมื่อ:

| เงื่อนไข | Action |
|----------|--------|
| Task ต้องแก้ ≥ 3 folders ที่ primary owner ต่างกัน | Split เป็น subtask → dispatch sequential หรือ parallel |
| Task มี AI pipeline + Frontend UI | AI role → pipeline → Backend → endpoint → Frontend → UI |
| Task มี DB schema + Backend logic + API contract | DB → schema + migration → Backend → ORM + endpoint |
| Task มี Security audit + fix | Security → audit report → Cipher → assign fix role |

**Split flow:**

```
Task: "เพิ่ม RAG search ในหน้า project dashboard"
    ↓
Cipher split:
  Wave 1: AI/RAG → สร้าง pipeline (src/ai/)
  Wave 2: Backend → สร้าง endpoint จาก pipeline (src/backend/)
  Wave 3: Frontend → เพิ่ม UI component (src/frontend/)
```

### 7.3 เมื่อต้อง promote role เป็น permanent agent

Promote เมื่อ **evidence ทั้ง 3 ข้อ** ครบ:

1. DeepSeek ถูก assign บทบาทเดิม ≥ 3 ครั้งใน 1 สัปดาห์
2. แต่ละครั้งผ่าน role boundary check (0 violation)
3. มี productivity gain ชัดเจน (จบ task เร็วกว่าการ dispatch ทุกครั้ง)

**Process:**
1. Cipher สร้าง OpenCode agent config สำหรับ role นั้น (specify model, allowed folders, prompt template)
2. ทดลองใช้ 1 สัปดาห์ → ถ้า violation rate < 10% → permanent
3. Update `AGENTS.md` section "Permanent Agents"

---

## 8. Cipher Checklist ก่อน Dispatch DeepSeek

ใช้ checklist นี้ทุกครั้ง ก่อนส่ง prompt ไป DeepSeek:

```
[ ] 1. วิเคราะห์ task → เลือก role จาก Routing Decision Tree (ข้อ 2)
[ ] 2. ตรวจสอบว่า task นี้ 1 role พอ หรือต้อง split (ข้อ 7.2)
[ ] 3. เลือก prompt template (ข้อ 5.1) → กรอก role name + scope + allowed/forbidden + task
[ ] 4. ตรวจสอบว่า prompt มี:
       - allowed folders (ตรงตาม Role Matrix ข้อ 3)
       - forbidden folders (ตรงตาม Role Matrix ข้อ 3)
       - verification command (ตรงตาม Verification Policy ข้อ 6.3)
       - handoff requirement (ตรงตาม Role Matrix ข้อ 3)
[ ] 5. ตรวจสอบว่าไม่มี secrets/tokens ใน prompt
[ ] 6. ถ้า task เกี่ยวข้อง >1 folder → confirm primary owner (ข้อ 4.1)
[ ] 7. dispatch → รอ DeepSeek ตอบกลับ
[ ] 8. เมื่อได้ handoff → ตรวจ:
       - Role boundary check (6.1) ✅
       - No secrets hardcoded (6.2) ✅
       - Tests pass (6.3) ✅
       - ChatGPT reviewer gate (6.4) ✅ (skip ถ้า doc only)
[ ] 9. สรุปให้ user
```

---

## 9. Appendix: Quick Reference Cards

### 9.1 File → Role Quick Mapping

| ไฟล์/ folder | Role |
|-------------|------|
| `src/backend/app/api/` | Backend |
| `src/backend/app/services/` | Backend |
| `src/backend/app/models/` | Backend (sync จาก DB) |
| `src/frontend/src/components/` | Frontend |
| `src/frontend/src/pages/` | Frontend |
| `src/ai/rag/` | AI/RAG |
| `src/ai/pipelines/` | AI/RAG |
| `src/database/migrations/` | Database |
| `src/database/schemas/` | Database |
| `Docker/Dockerfile.*` | DevOps |
| `.github/workflows/` | DevOps |
| `src/deploy/terraform/` | DevOps |
| `src/docs/` | Documentation |
| `tests/` หรือ `src/*/tests/` | QA/Test |
| Security review → ทุก folder | Security (audit only) |

### 9.2 Common Anti-Patterns

| Anti-Pattern | ปัญหา | วิธีแก้ |
|-------------|-------|--------|
| ให้ role เดียวทำ DB + Backend + Frontend | ไม่มี boundary check → code กระจัดกระจาย | Split ตามข้อ 7.2 |
| DevOps แก้ business logic ใน config | Config injection + unintended behavior | DevOps เปลี่ยนได้เฉพาะ config entrypoint |
| AI role เขียน endpoint | Endpoint ไม่มี auth, error handling, rate limit | AI → pipeline, Backend → endpoint |
| Security audit แล้วแก้ code ทันที | อาจแตกระบบโดยไม่ตั้งใจ | Security = audit only → Cipher assign fix |
| Documentation role เขียน code | Waste of time, อาจผิด spec | Documentation = doc only |

---

---

## Annex B: ECC + Matt Pocock Ritual Mapping for DeepSeek (MANDATORY)

> This annex defines how DeepSeek MUST incorporate ECC (everything-claude-code) and Matt Pocock skills into the implementation workflow. These are NOT optional — they are binding ritual requirements.

### B.1 Brain / Clarify / Grill (Before Any Code)

**Rule:** Before writing any code, DeepSeek MUST:

1. **Read AGENTS.md** (mandatory — execution contract step 1)
2. **Read relevant docs** from `src/docs/` if the task description references them
3. **Use repomix context** if Cipher provides one — treat it as read-only input for understanding codebase patterns
4. **Clarify ambiguity**: If the task description has >1 possible interpretation, stop and ask Cipher for clarification — do NOT guess
5. **List assumptions**: In the output, include an "Assumptions" section that enumerates:
   - What you assume about the codebase structure
   - What you assume about the intended behavior
   - What edge cases you considered
6. **Grill the requirements** (Matt Pocock `grill-me`): Stress-test the task from multiple angles before implementing

### B.2 Plan Before Edit

**Rule:** For any change involving >1 file or >50 lines of code:

1. Propose a plan structure (what files, what changes, what order)
2. Wait for Cipher acknowledgment before proceeding
3. If the plan reveals complexity, suggest splitting into sub-tasks

### B.3 Execute with Discipline

**Rule:** Follow `tdd` (Matt Pocock) and `improve-codebase-architecture` patterns:

1. **typed clean code**: explicit typing when the language supports it
2. **no placeholders**: NO TODO, FIXME, HACK, pass, NotImplementedError, stub
3. **minimal scope**: only what was requested — no scope creep
4. **TDD when applicable**: write test → implement → refactor cycle
5. **diagnose for bugs**: reproduce → isolate → fix → verify

### B.4 Review Self Before Delivery

Before returning to Cipher, DeepSeek MUST:

1. Run the Syntax Gate and Review Gate (per execution contract)
2. Check: did I follow Brain → Plan → Execute → Review?
3. Check: are all my assumptions still valid?
4. Include handoff evidence: what changed, why, what was decided

### B.5 Handoff Evidence Requirements

Every handoff MUST include:

```
PROBLEM INTERPRETATION:
- What was asked
- What was clarified/assumed

APPROACH:
- Plan before code
- Why this approach over alternatives

IMPLEMENTATION:
- Files created/modified
- Key decisions (library choice, pattern, etc.)

QUALITY GATE RESULT:
- Syntax gate: PASS/FAIL + fixes
- Review gate: PASS/FAIL + fixes

RISKS AND EDGE CASES:
- Known limitations
- Potential regressions

HANDOFF NOTES FOR CIPHER:
- Next steps needed
- Any dependencies / cross-role impact
```

### B.6 Reference Documents

- `src/docs/50_LLM_WIKI/ecc-to-scaffold-workflows.md` — Full ECC ritual mapping
- `src/docs/50_LLM_WIKI/matt-pocock-skill-selection.md` — Matt Pocock skill selection
- `src/docs/50_LLM_WIKI/repomix-context-packer.md` — Repomix usage policy
- `src/docs/50_LLM_WIKI/gpt-reviewer-operating-contract.md` — GPT Reviewer rituals

---

*Contract version: 1.1 — Last updated: 2026-05-01*  
*Annex B added: ECC + Matt Pocock Ritual Mapping*  
*Author: Cipher (AI Operations)*
