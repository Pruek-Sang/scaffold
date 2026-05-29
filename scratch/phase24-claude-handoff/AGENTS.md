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
7. **Continuous Context Crosscheck** — ก่อนวางแผน/แก้โค้ด/รีวิว/ส่งมอบทุกครั้ง ต้อง crosscheck งานปัจจุบันกับ active GSD phase artifacts (`SPEC.md`, `CONTEXT.md`, `PLAN.md` ถ้ามี), `.planning/ROADMAP.md`, `.planning/STATE.md`, `src/docs/SECOND_BRAIN_AGENT_OS.md`, operating contracts/workflows ที่เกี่ยวข้องใน `src/docs/50_LLM_WIKI/`, และเอกสาร BIM Native ที่เกี่ยวข้องใน `src/docs/BIM native Series/` รวมถึง `src/docs/SCAFFOLD_BIM_NATIVE*.md` หาก scope แตะ BIM/domain behavior
8. **Post-Compaction Re-read** — หลัง session compaction หรือ context reset ทุกครั้ง ต้องอ่านไฟล์ critical context ใหม่ก่อนทำงานต่อ: `AGENTS.md`, active GSD `SPEC.md`/`CONTEXT.md`/`PLAN.md`, `src/docs/SECOND_BRAIN_AGENT_OS.md`, `src/docs/DEEPSEEK_ROLE_CONTRACT.md`, `src/docs/OBSIDIAN_OPENCODE_SECOND_BRAIN.md`, `src/docs/REPO_INTEGRATION_PLAN.md`, operating contracts/workflows ที่เกี่ยวข้องใน `src/docs/50_LLM_WIKI/` (เช่น `ecc-to-scaffold-workflows.md`, `matt-pocock-skill-selection.md`, `gpt-reviewer-operating-contract.md`, `claude-opus-operating-contract.md`, `repomix-context-packer.md`, `jcode-runtime-adapter.md`), `C:\Users\Welcome\.config\opencode\skills\cipher-assistant\SKILL.md`, `C:\Users\Welcome\.config\opencode\skills\ecc-coding-core\SKILL.md`, `C:\Users\Welcome\.config\opencode\skills\deepseek-tui-integration\SKILL.md`, และเอกสารของ external coding skill อื่นที่ติดตั้งใช้งานอยู่ในขณะนั้น
9. **Subagent Prompt Quality Gate** — ก่อนส่งงานให้ SubAgent ทุกครั้ง Cipher ต้องสร้าง prompt ที่มีอย่างน้อย: objective, current GSD phase + canonical refs, exact files/dirs to read, allowed folders, forbidden folders, constraints/guardrails, expected output schema, verification commands หรือ verification evidence, confidence flag, และ explicit instruction ว่า `AGENTS.md` ต้องอ่านก่อนเสมอ; สำหรับ DeepSeek ให้ยึด `src/docs/DEEPSEEK_ROLE_CONTRACT.md` §5 และ §8 เป็น prompt contract ห้ามส่ง prompt สั้นๆ คลุมเครือแบบ bare “review this” หรือ “fix this”
10. **Review Packet Evidence Gate** — ทุก code/config deliverable ต้องมี acceptance contract + review packet ตาม `src/docs/governance/REVIEW_PACKET_CONTRACT.md` ก่อน reviewer PASS; ถ้าหลักฐานไม่พอ reviewer ต้องตอบ `NEEDS_EVIDENCE` ไม่ใช่ PASS
11. **Live Acceptance Trigger** — If work touches Brief, Canvas, Documents, export/package, or auth/account-isolation pipeline acceptance, the worker and reviewers must read `src/docs/testing/LIVE_ACCEPTANCE_TEST_PROTOCOL.md` and `src/docs/governance/REVIEW_PACKET_CONTRACT.md`; `200 OK` alone is not acceptance without data-lineage, UI, file-open, and isolation evidence.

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

## 🧭 GSD Orchestration (MANDATORY — ทุก Agent ต้องรู้)

> **เมื่อใดก็ตามที่นายท่านบอก "ถาม GSD", "ใช้ GSD", "ให้ GSD ตัดสิน", "run GSD", หรืออ้างอิง `/gsd-*` workflow — Agent ทุกตัวต้องปฏิบัติตาม procedure นี้**

### คืออะไร?

**GSD (Get Shit Done)** = formal workflow engine สำหรับ planning → execution → verification ของแต่ละ phase
- Skills อยู่ที่ `gsd:*` (เช่น `gsd:plan-phase`, `gsd:execute-phase`, `gsd:discuss-phase`)
- Artifacts เก็บที่ `.planning/phases/<phase-number>-<slug>/`
- ไฟล์หลัก: `ROADMAP.md`, `STATE.md`, `PROJECT.md`, `REQUIREMENTS.md`

### การ routing — Agent ทุกตัวต้องทำตามนี้

```
นายท่านพูด: "ถาม GSD", "ใช้ GSD", "run GSD", "/gsd-*"
                    │
                    ▼
        ┌──────────────────────┐
        │  มี .planning/ หรือไม่?  │
        └─────┬────────────────┘
              │
     YES ─────┴───── NO
      │               │
      ▼               ▼
 ดูว่านายท่าน    บอกนายท่านว่า
 ต้องการอะไร:   ต้องรัน GSD
      │          init ก่อน:
      ▼          /gsd-new-project
 ┌─────────────────────────────┐
 │  Intent Detection:          │
 │                             │
 │  "plan" / "วางแผน"          │
 │    → gsd:plan-phase <N>     │
 │                             │
 │  "execute" / "ทำ"           │
 │    → gsd:execute-phase <N>  │
 │                             │
 │  "discuss" / "คุยก่อน"      │
 │    → gsd:discuss-phase <N>  │
 │                             │
 │  "progress" / "สถานะ"       │
 │    → gsd:progress           │
 │                             │
 │  "review" / "ตรวจ"          │
 │    → gsd:code-review        │
 │                             │
 │  ไม่แน่ใจ                    │
 │    → gsd:do "<freeform>"    │
 └─────────────────────────────┘
```

### สิ่งที่ห้ามทำ (FORBIDDEN)

| ❌ ห้าม | เหตุผล |
|--------|--------|
| ตอบเองว่า "GSD บอกว่า..." โดยไม่ได้รัน skill จริง | นี่คือ hallucination — นายท่านต้องการ output จาก GSD workflow จริง |
| ใช้ "GSD-style reasoning" แทน GSD จริง | ถ้าไม่ได้รัน `gsd:*` skill = ไม่ใช่ GSD |
| สร้าง PLAN.md เองโดยไม่ผ่าน planner agent | GSD plan ต้องมาจาก planner workflow |
| Fabricate phase number, ROADMAP, STATE | ต้องอ่านจาก `.planning/` จริงเท่านั้น |

### สิ่งที่ต้องทำ (MANDATORY)

| ✅ ต้อง | วิธี |
|--------|------|
| รัน GSD skill จริง | `skill(name="gsd:plan-phase")` หรือ skill ที่ตรงกับ intent |
| ตรวจ prerequisites ก่อน | `.planning/ROADMAP.md`, `STATE.md`, `PROJECT.md` — ถ้าขาดให้แจ้งนายท่าน |
| เขียน artifacts ที่ถูกที่ | `.planning/phases/<N>-<slug>/` — ไม่ใช่ `scratch/` หรือ `src/docs/` |
| Commit หลังสร้าง artifacts | `git add .planning/ && git commit` พร้อมข้อความ `docs(phase-N): <action>` |
| รายงานผลให้นายท่าน | บอกว่า GSD รันแล้ว/ผลเป็นยังไง/มีปัญหาอะไร |

### Manual GSD Procedure (กรณี gsd-sdk ไม่พร้อมใช้)

เมื่อ `gsd-sdk` CLI ไม่มีในสภาพแวดล้อม (เช่น OpenCode session), Cipher จะรัน GSD workflow แบบ manual ตามโครงสร้างนี้:

```
Step 1: Read prerequisites
  → .planning/ROADMAP.md (phase definition + UAT)
  → .planning/STATE.md (current state)
  → .planning/PROJECT.md (locked decisions)

Step 2: Create phase directory (if not exists)
  → .planning/phases/<NN>-<slug>/

Step 3: Research (gsd:plan-phase step 5)
  → Delegate to deepseek-coder as researcher
  → Output: <NN>-RESEARCH.md

Step 4: Plan (gsd:plan-phase step 8)
  → Delegate to deepseek-coder as planner
  → Output: <NN>-PLAN.md (or multiple PLAN files)

Step 5: Verify (gsd:plan-phase step 10)
  → Cipher reviews plan quality against ROADMAP UAT criteria
  → If issues → revision loop (max 3)

Step 6: Commit artifacts
  → git add .planning/phases/<NN>-*/
  → git commit -m "docs(phase-<N>): GSD <action>"

Step 7: Report to นายท่าน
  → Summary of plan + architecture + recommendations
```

### GSD Skill Quick Reference

| Command | ใช้เมื่อ |
|---------|---------|
| `gsd:plan-phase <N>` | สร้าง PLAN.md สำหรับ phase N |
| `gsd:execute-phase <N>` | รัน plan ทั้งหมดใน phase N |
| `gsd:discuss-phase <N>` | ถามคำถามก่อนวางแผน phase N |
| `gsd:code-review` | ตรวจ code ที่เปลี่ยนใน phase |
| `gsd:progress` | ดูสถานะโปรเจกต์ |
| `gsd:verify-work` | UAT validation หลัง execute |
| `gsd:next` | ไปขั้นตอนถัดไปอัตโนมัติ |
| `gsd:do "<text>"` | Route freeform text ไป GSD command ที่เหมาะสม |
| `gsd:spec-phase <N>` | สร้าง SPEC.md ก่อน discuss |
| `gsd:help` | ดูคำสั่งทั้งหมด |

---

*Constitution version: 1.3 — Last updated: 2026-05-04*
