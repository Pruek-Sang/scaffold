# SCAFFOLD — Agent Constitution

> **อ่านไฟล์นี้ก่อนเริ่มทำงานใดๆ** — Cipher + SubAgents ต้องปฏิบัติตามกฎทุกข้อ

---

## 📁 File Placement Policy

```
ไฟล์ประเภทใด → วางที่ใด (ห้ามผิดที่)
```

| File Type | Destination | Example |
|-----------|-------------|---------|
| **Documents, Specs, Plans, Knowledge** | `src/docs/` | `BIM_EXECUTION_PLAN.md`, `standards.md` |
| **Scratch, Test Scripts, Search Results** | `scratch/` | `find_prompts.ps1`, `*_results.txt` |
| **Frontend (React/TS/CSS)** | `src/frontend/` | `.tsx`, `.ts`, `.css`, `package.json` |
| **Backend API (FastAPI/Go/Rust)** | `src/backend/` | `.py`, `.go`, `.rs`, `main.py` |
| **AI / RAG / Agentic / COT / NLP** | `src/ai/` | `rag_service.py`, `llm_parser.py`, `mcp_spec` |
| **Database (Schema, Migrations, Seeds)** | `src/database/` | `.sql`, `migrations/`, `seeds/` |
| **Infrastructure / CI/CD / Terraform / K8s** | `src/deploy/` | `terraform/`, `k8s/` |
| **Docker (Build Configs)** | `Docker/` | `Dockerfile.*`, `nginx.conf` |
| **Docker Compose (Dev Orchestration)** | Project root | `docker-compose.yml` |
| **Shared Libraries / Utils** | `src/shared/` | Common types, helpers, constants |

---

## 🏗️ Full Project Layout

```
D:\Linux_Work\SCAFFOLD\
│
├── AGENTS.md                    ← 📖 นี่คือไฟล์นี้ — อ่านก่อนเสมอ
├── README.md                    ← Project intro (human-facing)
├── docker-compose.yml
├── .env.example
├── .gitignore
├── .dockerignore
│
├── Docker/                     ← 🐳 Docker Build Configs (Dockerfile, nginx)
│
├── .github/                    ← 🔄 CI/CD Workflows (GitHub Actions)
│   └── workflows/
│
├── src/
│   ├── frontend/                ← 🎨 React / TypeScript / Tailwind
│   │   ├── src/components/
│   │   ├── src/pages/
│   │   ├── src/hooks/
│   │   ├── src/services/
│   │   └── src/types/
│   │
│   ├── backend/                 ← ⚙️ API Server (FastAPI / Go / Rust)
│   │   ├── app/api/
│   │   ├── app/core/
│   │   ├── app/models/
│   │   ├── app/services/
│   │   └── app/middleware/
│   │
│   ├── ai/                      ← 🧠 AI / RAG / Agentic / COT / NLP
│   │   ├── rag/
│   │   ├── mcp/
│   │   ├── parsers/
│   │   ├── knowledge/
│   │   └── pipelines/
│   │
│   ├── database/                ← 🗄️ Schema / Migrations / Seeds
│   │   ├── migrations/
│   │   ├── seeds/
│   │   └── schemas/
│   │
│   ├── deploy/                  ← 🚀 Infrastructure Code (Terraform, K8s)
│   │   └── infra/
│   │
│   ├── shared/                  ← 📦 Shared Libraries / Types / Utils
│   │   ├── types/
│   │   ├── utils/
│   │   └── constants/
│   │
│   └── docs/                    ← 📚 เอกสารทั้งหมด (Specs, Plans, Knowledge)
│       ├── domain/              ← Domain Knowledge (standards, catalogs, rules)
│       ├── models/              ← Data Models
│       ├── pipelines/           ← NLP → BIM Pipelines
│       ├── outputs/             ← Output Templates
│       ├── examples/            ← Usage Examples
│       └── rag_knowledge/       ← RAG Knowledge Base
│
└── scratch/                     ← 🧪 Test Scripts, Search Results, Temporary
    ├── *.ps1
    ├── *.bat
    ├── *_results.txt
    └── Makefile
```

---

## 🔧 Tech Stack (by folder)

| Folder | Default Tech | Alternatives |
|--------|-------------|--------------|
| `src/frontend/` | React + TypeScript + Tailwind | Vue, Svelte |
| `src/backend/` | Python FastAPI | Go, Rust |
| `src/ai/` | Python + Gemini + FAISS | LangChain, LlamaIndex |
| `src/database/` | PostgreSQL (Supabase) | SQLite (dev) |
| `src/deploy/` | Terraform + K8s | Infrastructure scripts |

---

## 📏 Naming Conventions

| Type | Convention | Example |
|------|-----------|---------|
| Files | `snake_case.md` | `load_calculator.py` |
| Folders | `kebab-case/` or `snake_case/` | `rag-knowledge/` |
| Docs | `UPPER_SNAKE_CASE.md` for specs | `BIM_EXECUTION_PLAN.md` |
| Components | `PascalCase.tsx` | `ChatBubble.tsx` |

---

## 🚫 Forbidden

- ❌ ห้ามสร้างเอกสารนอก `src/docs/`
- ❌ ห้ามสร้าง test/utility scripts นอก `scratch/`
- ❌ ห้ามปน AI code กับ backend code — AI ต้องอยู่ใน `src/ai/`
- ❌ ห้าม hardcode secrets (API keys, tokens) — ใช้ `.env` เท่านั้น
- ❌ ห้ามใช้ placeholder / TODO / stub — ต้อง complete implementation

---

## 🤖 Agent Execution Rules

1. **อ่าน `AGENTS.md` ก่อนเริ่มงานทุกครั้ง**
2. **Cipher** = orchestrator — delegate reading → gemini-reader, coding → deepseek-coder
3. **SubAgents** = specialist — ทำงานตาม task ที่ได้รับเท่านั้น ห้ามออกนอก scope
4. **Documents → `src/docs/`** — ทุกไฟล์ spec/plan/knowledge
5. **Code → `src/<folder>/`** — ตาม file placement policy ด้านบน
6. **Scratch → `scratch/`** — test scripts, search results, temporary files

---

## 🔍 3-Layer Code Review Gate (MANDATORY)

> **ทุกครั้งที่ `deepseek-coder` ส่งมอบโค้ด — ต้องผ่าน review gate นี้**

```
deepseek-coder → [GLM 5.1 — ตรวจหนัก] → [GPT — ยืนยัน] → Cipher
                      ↓ FAIL                    ↓ FAIL
              back to deepseek-coder    back to deepseek-coder
```

### Layer 1: GLM 5.1 — Primary Strict Reviewer
- **Wrapper:** `scratch/invoke_glm_reviewer.ps1`
- **API:** ZhipuAI Open Platform (bigmodel.cn)
- **Model:** GLM-4 / GLM 5.1 Coding Plan
- **Role:** จับปัญหาให้หมด — completeness, logic, standards, robustness, performance
- **Behavior:** ห้ามเขียนโค้ด ห้ามแก้ ห้ามแนะนำนอก scope → review only
- **If FAIL:** Cipher ส่งกลับไป `deepseek-coder` ทันที (ไม่ต้องรอ GPT)
- **If PASS:** ส่งต่อให้ GPT verify

### Review Gate Invariant — GLM PASS Is Not Final
- **Scope:** ใช้เฉพาะ code deliverable จาก `deepseek-coder` เท่านั้น ไม่แตะ `gemini-reader`, OCR, GSD planning, docs-only, หรือ advisor loops
- **Ownership:** GLM เป็น reviewer เท่านั้น; **Cipher เป็น orchestrator ที่ต้อง route ต่อเอง**
- **Invariant:** `GLM PASS` หมายถึง "อนุญาตให้ไป GPT" เท่านั้น — **ห้ามถือว่าเป็น final delivery**
- **Delivery Blocker:** ถ้าไม่มีหลักฐาน `GPT PASS` ใน review gate log → Cipher ห้ามส่งมอบ code deliverable ให้นายท่าน
- **Required Final Checklist:** ทุกงาน code ต้องรายงาน `GLM primary review`, `GPT secondary verification`, `Opus UX review` (ถ้าเป็น frontend), และ `Delivery` status

### Layer 2: GPT Reviewer — Verification Gate
- **Agent:** `chatgpt-reviewer` (OpenAI GPT-5.5)
- **Fallback:** `scratch/invoke_gpt_reviewer.ps1` (Codex CLI)
- **Role:** ตรวจซ้ำเฉพาะจุดที่ GLM อาจพลาด — security, compliance, edge cases, business logic
- **If FAIL:** Cipher ส่งกลับไป `deepseek-coder`
- **If PASS:** Final verdict → Cipher presents result

### Layer 3: Cipher — Final Integration
- Cipher ตรวจสอบผล review ทั้งสองชั้น
- ถ้าทั้งคู่ PASS → ส่งมอบให้นายท่าน
- ถ้า fail 2 รอบ → รายงานนายท่านพร้อมเหตุผล

### Retry Policy
- สูงสุด 2 revision cycles ต่อ reviewer
- ถ้าหลัง 2 รอบยัง FAIL → รายงานนายท่านพร้อม issues ที่เหลือ

### Special Domain Review
- **Frontend/UI:** เพิ่ม Claude Opus UX review (Layer 2B — visual/usability) ตาม Frontend Review Split Gate
- **Engineering Domain:** (electrical, civil, BIM, structural) → Cipher load domain context เข้า review prompt

---

*Constitution version: 1.2 — Last updated: 2026-05-03*
