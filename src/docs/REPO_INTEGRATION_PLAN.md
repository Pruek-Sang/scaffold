# REPO_INTEGRATION_PLAN — แผนผนวก 4 Repos เข้า SCAFFOLD

> **Version:** 1.0  
> **Date:** 2026-05-01  
> **Author:** DeepSeek Coder (Documentation Specialist)  
> **Status:** วางแผนเท่านั้น — ยังไม่ implement  
> **อ่านก่อน:** `AGENTS.md`, `DEEPSEEK_ROLE_CONTRACT.md`, `CLAUDE_ECOSYSTEM_REPOS.md`

---

## สารบัญ

1. [Executive Summary](#1-executive-summary)
2. [Repository-by-Repository Plan](#2-repository-by-repository-plan)
3. [Combined Architecture](#3-combined-architecture)
4. [GSD Recommendation](#4-gsd-recommendation)
5. [Configuration Plan](#5-configuration-plan)
6. [Guardrails](#6-guardrails)
7. [Decision Matrix](#7-decision-matrix)
8. [Next 5 Actions for Cipher](#8-next-5-actions-for-cipher)

---

## 1. Executive Summary

### สิ่งที่ควร adopt

| Repo | Priority | Decision | เหตุผล |
|------|----------|----------|--------|
| **Superpowers** | HIGH | **Adopt workflow philosophy** | 7-step methodology (brainstorm→plan→subagent→review→finish) ตรงกับ BIM workflow ที่ SCAFFOLD ต้องการ |
| **claude-mem** | HIGH | **Adopt as infra** | Persistent memory ข้าม session — crucial สำหรับ BIM project ขนาดใหญ่ที่มี spec หลายร้อยหน้า |
| **repomix** | HIGH | **Adopt as tool** | Pack codebase+specs → LLM context — หัวใจของ RAG pipeline |
| **obsidian-skills** | MEDIUM | **Pilot (docs layer only)** | 5 skills สำหรับ Obsidian markdown/bases/JSON Canvas/CLI/defuddle มีประโยชน์ในการ author knowledge docs แต่ต้องประเมิน BIM fit ก่อน |

### สิ่งที่ NOT to adopt (fully)

| Repo | Not Adopt Because |
|------|-------------------|
| Superpowers | **อย่า copy skills มา wholesale** — SCAFFOLD มี `AGENTS.md` + `DEEPSEEK_ROLE_CONTRACT.md` อยู่แล้ว ต้อง adapt เฉพาะ workflow concepts |
| claude-mem | **อย่า import dependency tree ตรงๆ** — ใช้เป็น MCP service หรือ standalone worker ตอนนี้ยัง premature สำหรับ SCAFFOLD phase 0 |
| repomix | **ใช้เป็น CLI tool เท่านั้น** — ไม่ต้อง fork หรือ vendor เข้า repo ใช้ `npx repomix` |
| obsidian-skills | **Pilot ก่อน** — ต้องดูว่า SCAFFOLD จำเป็นต้องสร้าง Obsidian vault-based knowledge base หรือไม่ ถ้าใช่ → เอาเฉพาะ `obsidian-markdown` + `defuddle` skills |

### หลักการสำคัญ

- **Don't copy repos whole** — แต่ละ repo มี dependency tree ใหญ่ ใช้ npm/bun ecosystem เฉพาะของตัวเอง
- **Adapt concepts, not code** — SCAFFOLD architecture ต่างจากทุก repo เหล่านี้
- **Progressive integration** — Phase 0 → 1 → 2 → 3 ไม่ใช่ Big Bang
- **ทุก integration ต้องผ่าน DeepSeek role boundary check** — AI code ห้ามปน backend

---

## 2. Repository-by-Repository Plan

---

### 2.1 Superpowers

| Field | Value |
|-------|-------|
| **URL** | https://github.com/obra/superpowers |
| **Stars/Lang** | 174k / Shell, JS, Python, TS |
| **License** | MIT |

#### มันคืออะไร?

Superpowers เป็น plugin/skills framework สำหรับ coding agents (Claude Code, Codex CLI, Cursor, OpenCode, Gemini CLI) ที่บังคับ workflow:

1. **brainstorming** — Socratic design refinement ก่อนเขียน code
2. **using-git-worktrees** — แยก workspace ต่อ branch
3. **writing-plans** — แบ่งงานเป็น tasks ย่อย (2-5 นาที)
4. **subagent-driven-development** — dispatch agent ย่อยต่อ task + two-stage review
5. **test-driven-development** — RED-GREEN-REFACTOR
6. **requesting-code-review** — pre-review checklist
7. **finishing-a-development-branch** — merge/PR/keep/discard decision

#### สิ่งที่ SCAFFOLD ควร borrow/adapt

| Concept | Adapt อย่างไร |
|---------|---------------|
| **Subagent-driven development** | SCAFFOLD มีอยู่แล้วผ่าน `cipher-assistant` skill + DeepSeek role dispatch แต่ไม่เป็นระบบเท่า — ควรเพิ่ม structured handoff protocol |
| **Two-stage review** (spec compliance → code quality) | ตรงกับ `DEEPSEEK_ROLE_CONTRACT.md` ข้อ 6.4 (ChatGPT reviewer gate) — ควร formalize เป็น checklist |
| **Writing-plans** (task breakdown 2-5 นาที) | SCAFFOLD ใช้ `gsd` phase system อยู่แล้ว — mapping concepts |
| **Brainstorming → Plan → Execute** | คล้าย GSD `discuss-phase` → `plan-phase` → `execute-phase` |
| **Verification-before-completion skill** | สอดคล้องกับ verification policy ใน DEEPSEEK_ROLE_CONTRACT.md |

#### สิ่งที่ NOT to borrow

- **Git worktree workflow** — SCAFFOLD ใช้ single workspace + branches ธรรมดา
- **Plugin marketplace architecture** — Overengineered สำหรับ SCAFFOLD
- **Full skills library** — มี 15+ skills แต่ needs assessment ก่อน import

#### Where it fits in SCAFFOLD

```
SCAFFOLD/
├── AGENTS.md              ← ← เพิ่ม reference ถึง Superpowers workflow
├── src/docs/
│   ├── DEEPSEEK_ROLE_CONTRACT.md    ← ← ปรับเพิ่ม subagent handoff protocol
│   └── REPO_INTEGRATION_PLAN.md     ← ← ไฟล์นี้
```

#### First safe integration step

1. **Cipher** (Documentation Specialist role) → เพิ่ม section ใน `DEEPSEEK_ROLE_CONTRACT.md`:
   - "Annex: Subagent Handoff Protocol" — รับ pattern จาก Superpowers' two-stage review
   - ปรับ `Cipher Checklist ก่อน Dispatch` (ข้อ 8) ให้รวม plan verification
2. **Verification:** markdownlint + Cipher review

#### Risks

| Risk | Mitigation |
|------|------------|
| Over-engineer workflow จนเป็นภาระ | Keep lightweight — ใช้เฉพาะ brainstorming + review patterns |
| Conflict กับ GSD workflow ที่มีอยู่ | Map Superpowers stages → GSD commands explicitly |
| Agent confusion จาก multiple workflow systems | Single source of truth = AGENTS.md |

---

### 2.2 claude-mem

| Field | Value |
|-------|-------|
| **URL** | https://github.com/thedotmack/claude-mem |
| **Stars/Lang** | 70.3k / TypeScript |
| **License** | AGPL-3.0 |

#### มันคืออะไร?

Persistent memory compression system สำหรับ Claude Code (รองรับ Gemini CLI, OpenCode ด้วย):

- **5 lifecycle hooks** — capture tool usage, generate summaries, inject context ข้าม session
- **SQLite + Chroma vector DB** — hybrid search (FTS5 + semantic)
- **MCP search tools** — 3-layer workflow (search → timeline → get_observations) ประหยัด token ~10x
- **Web viewer UI** — localhost:37777
- **Progressive disclosure** — context ถูก inject แบบค่อยเป็นค่อยไป

#### สิ่งที่ SCAFFOLD ควร borrow/adapt

| Concept | Adapt อย่างไร |
|---------|---------------|
| **Hybrid search (SQLite FTS5 + Chroma)** | SCAFFOLD ใช้ FAISS ตาม tech stack — แต่ concept ของ semantic + keyword hybrid retrieval ใช้ได้ |
| **Progressive disclosure** | Context injection แบบ layer — token-aware |
| **Observation capture → summary → inject** | Pipeline design pattern สำหรับ RAG |
| **MCP search tools design** | 3-layer workflow ประหยัด token |
| **`<private>` tag สำหรับ exclude sensitive content** | Security guardrail ที่ SCAFFOLD ควรมี |

#### สิ่งที่ NOT to borrow

- **Bun managed worker service** — SCAFFOLD ใช้ Docker compose / Python
- **AGPL-3.0 licensed code** — ไม่สามารถ fork/modify โดยตรงได้ถ้า commercial use
- **Full hook system** — 5 lifecycle hooks + pre-hook script — มากเกินไปสำหรับ SCAFFOLD phase 0
- **$CMEM token integration** — irrelevant

#### Where it fits in SCAFFOLD

```
SCAFFOLD/
├── src/ai/
│   ├── rag/                        ← ← claude-mem design pattern ใช้ที่นี่
│   │   ├── memory_service.py       ← ← (future) hybrid retrieval service
│   │   └── progressive_disclosure.py ← ← (future) layer-based context
│   └── knowledge/
│       └── session_memory.md        ← ← docs pattern (ไม่ใช่ code)
├── src/docs/
│   └── rag_knowledge/
│       └── memory_architecture.md   ← ← (future) design doc based on claude-mem
```

#### First safe integration step

1. **Cipher** (Documentation Specialist role) → สร้าง `src/docs/rag_knowledge/memory_architecture_reference.md`
   - สรุป architecture ของ claude-mem (hooks, worker, DB, search)
   - ระบุ design patterns ที่ SCAFFOLD ควร adopt
   - **ไม่ต้อง implement code ใดๆ**
2. **Verification:** markdownlint + Cipher review

#### Risks

| Risk | Mitigation |
|------|------------|
| AGPL-3.0 license → legal risk ถ้าใช้ code โดยตรง | **ห้าม copy code** — ใช้เป็น design reference เท่านั้น |
| Over-engineer memory system ก่อนมี product-market fit | Start with simple SQLite + manual context injection |
| Dependency on Chroma → infra complexity | SCAFFOLD use FAISS อยู่แล้ว — adapt concept ไม่ต้อง import Chroma |

---

### 2.3 repomix

| Field | Value |
|-------|-------|
| **URL** | https://github.com/yamadashy/repomix |
| **Stars/Lang** | 24.1k / TypeScript |
| **License** | MIT |

#### มันคืออะไร?

CLI tool ที่ pack ทั้ง repository เป็นไฟล์เดียว (XML/Markdown/JSON/Plain) สำหรับป้อน LLM:

- Token counting ต่อไฟล์
- Git-aware (.gitignore / .repomixignore)
- Code compression ด้วย Tree-sitter
- Remote repository support
- Security check (Secretlint)
- MCP server mode
- Browser extension + VSCode extension

#### สิ่งที่ SCAFFOLD ควร borrow/adapt

| Concept | Adapt อย่างไร |
|---------|---------------|
| **Pack codebase + spec → LLM context** | Core use case — `npx repomix` ใน CI/CD pipeline |
| **Token counting** | ใช้เพื่อ optimize context window |
| **Secretlint integration** | Security gate ใน CI |
| **Split output** สำหรับ large codebase | BIM project มีไฟล์ specs/document มาก — split output สำหรับ AI analysis |
| **`--skill-generate`** | สร้าง skills สำหรับ Claude จาก codebase |

#### สิ่งที่ NOT to borrow

- **Code compression (Tree-sitter)** — SCAFFOLD ยังไม่ต้องการ — ใช้ full file ไปก่อน
- **MCP server mode** — premature สำหรับ SCAFFOLD
- **Browser extension** — ไม่ relevant กับ CLI workflow

#### Where it fits in SCAFFOLD

```
SCAFFOLD/
├── scratch/
│   └── pack_repo.ps1          ← ← wrapper script เรียก npx repomix
├── .github/workflows/
│   └── repomix-pack.yml        ← ← (future) CI/CD pack pipeline
├── src/docs/
│   └── examples/
│       └── repomix_usage.md    ← ← (future) usage guide
```

#### First safe integration step

1. **Cipher** (DevOps/Infra Engineer role) → สร้าง wrapper script ใน `scratch/`
   - `scratch/pack_repo.ps1` — powershell script เรียก `npx repomix`
   - parameter: `-OutputDir`, `-Style`, `-IncludePatterns`
   - **ไม่ต้องแก้ CI/CD workflow**
2. **Verification:** `powershell -File scratch/pack_repo.ps1` (runs without error)

#### Risks

| Risk | Mitigation |
|------|------------|
| Output file มี sensitive info | ใช้ `--no-security-check` ห้ามใช้ — ต้องใช้ security check เสมอ |
| Large output → context overflow | ใช้ `--split-output` + parameter tuning |
| Dependency on npx → network required | ใช้ `npx repomix@latest` พร้อม cache |

---

### 2.4 obsidian-skills

| Field | Value |
|-------|-------|
| **URL** | https://github.com/kepano/obsidian-skills |
| **Stars/Lang** | 27.8k / Markdown |
| **License** | MIT |

#### มันคืออะไร?

Agent skills 5 ตัวสำหรับ Obsidian ecosystem:

1. **obsidian-markdown** — สร้าง/edit Obsidian Flavored Markdown (wikilinks, embeds, callouts, properties)
2. **obsidian-bases** — สร้าง/edit .base files (views, filters, formulas, summaries)
3. **json-canvas** — สร้าง/edit .canvas files (nodes, edges, groups)
4. **obsidian-cli** — interact กับ Obsidian vaults ผ่าน CLI (plugin/theme development)
5. **defuddle** — extract clean markdown จาก web pages (remove clutter, save tokens)

#### สิ่งที่ SCAFFOLD ควร borrow/adapt

| Concept | Adapt อย่างไร |
|---------|---------------|
| **obsidian-markdown skill** | มีประโยชน์ถ้า SCAFFOLD ใช้ Obsidian vault เป็น knowledge base |
| **defuddle skill** | Web → clean markdown pipeline — ตรงกับ RAG ingestion |
| **JSON Canvas (.canvas)** | อาจใช้สำหรับ BIM diagram / mind map |
| **Skill structure** (SKILL.md format) | Agentskills.io spec — reference สำหรับสร้าง skills เอง |

#### สิ่งที่ NOT to borrow

- **obsidian-bases** — .base format ยัง niche ไม่จำเป็น
- **obsidian-cli** — Obsidian plugin dev — ไม่ relevant
- **Copy whole skills** — ต้องประเมินว่า SCAFFOLD จำเป็นต้องมี Obsidian integration หรือไม่

#### Where it fits in SCAFFOLD (กรณี pilot ผ่าน)

```
SCAFFOLD/
├── src/docs/
│   └── domain/                  ← ← Obsidian vault = knowledge source
│       └── *.md                 ← (wikilinks, callouts, properties)
├── src/ai/
│   └── parsers/
│       └── defuddle_adapter.py  ← ← (future) web → clean markdown
```

#### First safe integration step

1. **Cipher** (Documentation Specialist role) → Pilot assessment:
   - สร้าง `src/docs/examples/obsidian_skill_pilot.md`
   - ทดลองใช้ `obsidian-markdown` skill สำหรับสร้าง knowledge doc
   - ทดลองใช้ `defuddle` skill สำหรับ web → markdown
   - **Output:** pilot report + recommendation (adopt/reject)
2. **Verification:** markdownlint + manual review

#### Risks

| Risk | Mitigation |
|------|------------|
| Obsidian-specific syntax → lock-in | ใช้เฉพาะ obsidian-markdown ที่ backward compatible กับ standard MD |
| defuddle dependency | ใช้เฉพาะ inline (`npx defuddle`) ไม่ต้อง vendor |
| ไม่มี BIM domain fit | ถ้า pilot fail → reject, ไม่เสียเวลามาก |

---

## 3. Combined Architecture

SCAFFOLD เป็นโปรเจกต์ที่ต้องการ layered architecture สำหรับ AI-augmented BIM workflow:

```
┌─────────────────────────────────────────────────────────────────┐
│                    🔷 Workflow Discipline Layer                  │
│                    (Superpowers philosophy)                      │
│  brainstorm → plan → subagent execute → review → finish         │
│  Mapped to: AGENTS.md + DEEPSEEK_ROLE_CONTRACT.md               │
└──────────────────────────┬──────────────────────────────────────┘
                           │
┌──────────────────────────▼──────────────────────────────────────┐
│                    🧠 Memory / Context Layer                     │
│                    (claude-mem design pattern)                   │
│  Hybrid retrieval (SQLite FTS5 + vector)                        │
│  Progressive disclosure + token-aware injection                 │
│  Session cross context persistence                              │
│  Location: src/ai/rag/memory_service.py (future)                │
└──────────────────────────┬──────────────────────────────────────┘
                           │
┌──────────────────────────▼──────────────────────────────────────┐
│                    📦 Context Packaging / RAG Input Layer        │
│                    (repomix)                                     │
│  Pack codebase + specs → LLM context                            │
│  Token counting + split output                                  │
│  Security check (Secretlint)                                    │
│  Location: scratch/pack_repo.ps1 + CI pipeline (future)         │
└──────────────────────────┬──────────────────────────────────────┘
                           │
┌──────────────────────────▼──────────────────────────────────────┐
│                    📝 Knowledge Authoring Layer                  │
│                    (obsidian-skills — pilot)                     │
│  Obsidian Flavored Markdown for docs                             │
│  Defuddle for web → clean markdown ingestion                    │
│  JSON Canvas for diagram / mind map                             │
│  Location: src/docs/domain/ (knowledge), src/ai/ (parser)       │
└──────────────────────────┬──────────────────────────────────────┘
                           │
┌──────────────────────────▼──────────────────────────────────────┐
│                    ⚖️ Implementation Governance Layer            │
│                    (DEEPSEEK_ROLE_CONTRACT.md)                   │
│  Role-based dispatch + boundary check + verification            │
│  No secrets hardcoded + folder isolation                        │
│  ChatGPT reviewer gate                                          │
└─────────────────────────────────────────────────────────────────┘
```

### Layer Interaction Flow

```
User request BIM feature
    │
    ▼
[Governance Layer] Cipher วิเคราะห์ → เลือก DeepSeek role
    │
    ▼
[Workflow Layer] brainstorm → plan → approve
    │
    ▼
[Context Layer] claude-mem inject relevant history
    │
    ▼
[Packaging Layer] repomix pack current codebase + specs
    │
    ▼
[Governance Layer] dispatch DeepSeek → implement → verify
    │
    ▼
[Knowledge Layer] obsidian-skills author docs update
    │
    ▼
[Memory Layer] claude-mem capture observation
    │
    ▼
Review gate → finish
```

### Key Integration Points

| From Layer | To Layer | Integration Point |
|-----------|----------|-------------------|
| Workflow (Superpowers) | Governance (Role Contract) | Subagent handoff protocol |
| Memory (claude-mem) | Packaging (repomix) | Context injection ก่อน packing |
| Packaging (repomix) | Governance (Role Contract) | Token budget สำหรับ agent context |
| Knowledge (obsidian-skills) | Memory (claude-mem) | Knowledge doc → vector index |
| Governance (Role Contract) | All layers | Boundary check + verification gate |

---

## 4. GSD Recommendation

### Current State Assessment

| Check | Status |
|-------|--------|
| `.planning/` directory | ❌ ไม่มี |
| `.gsd/` directory | ❌ ไม่มี |
| `ROADMAP.md` | ❌ ไม่มี |
| `PROJECT.md` | ❌ ไม่มี |
| `REQUIREMENTS.md` | ❌ ไม่มี |
| `STATE.md` | ❌ ไม่มี |
| Formal GSD phase workflow | ❌ ใช้ไม่ได้จนกว่าจะ bootstrap |

### Recommendation: **Lightweight Docs-First Approach (ไม่ bootstrap GSD ตอนนี้)**

| Approach | Pros | Cons | Verdict |
|----------|------|------|---------|
| **Bootstrap GSD now** | Full phase tracking, progress visibility | Heavy overhead สำหรับ planning-only task, SCAFFOLD ยังไม่มี product code | ❌ Too early |
| **Lightweight docs-first** | Fast, low overhead, immediate value | No automated phase tracking | ✅ Recommended |
| **Hybrid** | Best of both | Confusing for new contributors | ❌ Over-complicated |

### Staged Phases (Docs-Only — ไม่มี `.planning/`)

| Phase | Name | Description | Depends On |
|-------|------|-------------|------------|
| **Phase 0** | **Integration Plan** | ✅ กำลังทำ (ไฟล์นี้) | — |
| **Phase 1** | **Governance Enhancement** | ปรับ DEEPSEEK_ROLE_CONTRACT.md เพิ่ม subagent handoff protocol + review checklist | Phase 0 |
| **Phase 2** | **Repomix Pipeline** | สร้าง scratch script + docs usage guide | Phase 0 |
| **Phase 3** | **Memory Architecture Doc** | สร้าง memory architecture reference (based on claude-mem) | Phase 0 |
| **Phase 4** | **Obsidian Pilot** | ทดลองใช้ obsidian-markdown + defuddle — pilot report | Phase 0 |
| **Phase 5** | **Claude.md / GEMINI.md** | สร้าง root config files สำหรับ agent behavior (อิง Andrej Karpathy principles) | Phase 0 |
| **Phase 6** | **Formal GSD Bootstrap** | ถ้ามี product code แล้ว → bootstrap `.planning/`, `ROADMAP.md`, `PROJECT.md` | Phase 1-5 |

### Phase Transition Rules

| From | To | Gate |
|------|----|------|
| Phase 0 → 1 | Plan approved | Cipher reviews document ✅, markdownlint pass ✅ |
| Phase 1 → 2 | DEEPSEEK_ROLE_CONTRACT.md updated | git diff review ✅, ChatGPT reviewer gate ✅ |
| Phase 2 → 3 | scratch script works | `powershell -File scratch/pack_repo.ps1` runs ✅ |
| Phase 3 → 4 | memory doc created | markdownlint ✅, Cipher review ✅ |
| Phase 4 → 5 | pilot report complete | evidence-based decision (adopt/reject) ✅ |
| Phase 5 → 6 | CLAUDE.md + GEMINI.md created | Cipher review ✅ |
| Phase 6 → ... | GSD bootstrap complete | Full GSD workflow available |

---

## 5. Configuration Plan

### 5.1 ไฟล์ที่จะสร้าง (ตาม Phase)

⚠️ **ห้ามสร้างตอนนี้** — list นี้เป็น future reference สำหรับ Cipher

| Phase | File Path | Role | Description |
|-------|-----------|------|-------------|
| 1 | `src/docs/SUBAGENT_HANDOFF_PROTOCOL.md` | Documentation | Subagent handoff protocol (อิง Superpowers two-stage review) |
| 2 | `scratch/pack_repo.ps1` | DevOps | repomix wrapper script |
| 2 | `scratch/pack_repo.sh` | DevOps | Linux/macOS version |
| 2 | `src/docs/examples/repomix_usage.md` | Documentation | Usage guide with BIM examples |
| 3 | `src/docs/rag_knowledge/memory_architecture_reference.md` | Documentation | claude-mem architecture reference |
| 4 | `scratch/pilot_obsidian_skills.md` | Documentation | Obsidian skills pilot report |
| 5 | `CLAUDE.md` (root) | Documentation | Agent behavior rules (อิง Karpathy) |
| 5 | `GEMINI.md` (root) | Documentation | Gemini CLI config (ถ้าใช้) |
| 6 | `.planning/` + standard GSD files | Documentation | เฉพาะเมื่อมี product code |

### 5.2 Role Mapping (DeepSeek → ไฟล์)

จาก `DEEPSEEK_ROLE_CONTRACT.md` — mapping ไฟล์ที่ต้องสร้าง/แก้ไปยัง role:

| Future Task | Primary Role | Secondary Role | Verification |
|-------------|-------------|----------------|--------------|
| Governance Enhancement (Phase 1) | **Documentation Specialist** | — | markdownlint |
| Repomix Pipeline (Phase 2) | **DevOps/Infra Engineer** | Documentation Specialist | script runs + markdownlint |
| Memory Architecture Doc (Phase 3) | **AI/RAG Developer** | Documentation Specialist | markdownlint + Cipher review |
| Obsidian Pilot (Phase 4) | **Documentation Specialist** | AI/RAG Developer | markdownlint + pilot evidence |
| CLAUDE.md (Phase 5) | **Documentation Specialist** | — | markdownlint + Cipher review |
| GSD Bootstrap (Phase 6) | **Documentation Specialist** | — | GSD health check |

### 5.3 Config ที่ต้องเพิ่มใน .env (อนาคต)

| Variable | Repo Source | Phase |
|----------|-------------|-------|
| `REPOMIX_OUTPUT_DIR` | repomix | 2 |
| `REPOMIX_DEFAULT_STYLE` | repomix | 2 |
| `CLAUDE_MEM_MODE` | claude-mem | 3 |
| `MEMORY_DB_PATH` | claude-mem (pattern) | 3 |
| `OBSIDIAN_VAULT_PATH` | obsidian-skills | 4 |

---

## 6. Guardrails

### 6.1 No Secrets

- ห้าม hardcode API keys, tokens, passwords ในไฟล์ใดๆ
- `.env` + `pydantic-settings` / `os.getenv` เท่านั้น
- repomix output ต้องผ่าน `--no-security-check`**ห้ามใช้** — ต้อง security check เสมอ

### 6.2 No Repo Copied Wholesale

- ห้าม clone/fork/copy repo ทั้งหมดเข้า SCAFFOLD
- ใช้ `npx` / `npm` install แทน
- Design pattern → document, not vendor

### 6.3 No Overengineering

| Pillar | Rule |
|--------|------|
| YAGNI | ไม่เพิ่ม feature จนกว่าจะมี use case ชัดเจน |
| KISS | ไฟล์เดียว → script ง่าย → docker compose → จนกว่าจะต้องการมากกว่านี้ |
| MVP-first | Phase 0 (plan) → Phase 1 (doc) → Phase 2 (script) — ไม่ข้ามขั้น |

### 6.4 No Workflow Lock-In

- Supervisors / GSD / Superpowers — ต้อง coexist โดยไม่ conflict
- `AGENTS.md` = single source of truth
- ถ้ามี conflict → Cipher decide

### 6.5 No AI Code in Backend

- ตาม `DEEPSEEK_ROLE_CONTRACT.md` ข้อ 3.1: Backend ห้ามแก้ `src/ai/`
- ตาม `AGENTS.md`: AI code → `src/ai/` เท่านั้น
- Integration layer (เช่น memory service) → `src/ai/rag/`

### 6.6 Review Gates

| Gate | When | Who |
|------|------|-----|
| Role boundary check | ทุก commit | Cipher |
| No secrets scan | ทุก commit | Cipher + (future) Secretlint |
| markdownlint | Documentation tasks | Automation |
| ChatGPT reviewer | Code/config changes | Cipher |
| Pilot report review | Phase 4 | Cipher + User |

---

## 7. Decision Matrix

| Repo | Adopt Now | Pilot | Defer | Reject | Rationale |
|------|-----------|-------|-------|--------|-----------|
| **Superpowers** | ✅ Workflow philosophy | — | — | ❌ Skills library wholesale | 7-step workflow = BIM fit, but adapt not copy |
| **claude-mem** | — | ✅ Design pattern only | — | ❌ Full implementation (AGPL, Bun, premature) | Reference architecture ก่อน implement |
| **repomix** | ✅ CLI tool + scratch script | — | ✅ MCP server mode | — | Core RAG tool, start simple |
| **obsidian-skills** | — | ✅ obsidian-markdown + defuddle | ✅ obsidian-cli, json-canvas | ❌ obsidian-bases | Pilot docs layer only |
| **Andrej Karpathy skills** | ✅ CLAUDE.md principles | — | — | — | Lightweight 1-file, high value |
| **Anthropic skills** | ✅ Reference spec | — | — | — | Agentskills.io spec = standard |
| **Awesome Claude Code Subagents** | — | — | ✅ | — | Too many generic agents; BIM-specific missing |
| **ECC (everything-claude-code)** | — | — | — | ❌ Reject | Massive (171k stars) but overkill, selective install not worth overhead for SCAFFOLD phase 0 |
| **Prompt-Engineering-Guide** | — | — | ✅ Reference | — | Keep as reference, don't integrate into codebase |

### Decision Rules

```
Decision: ADOPT NOW
  → implement in next appropriate phase immediately
  → verification gate required

Decision: PILOT
  → limited scope experiment
  → output: evidence-based report → decide adopt or reject
  → timeline: ≤ 1 session

Decision: DEFER
  → acknowledged value but not now
  → revisit when trigger condition met
  → document trigger condition

Decision: REJECT
  → not beneficial for SCAFFOLD
  → document reason
  → revisit only if context changes significantly
```

---

## 8. Next 5 Actions for Cipher

### Action 1: ✅ FINISHED — สร้าง REPO_INTEGRATION_PLAN.md

- **File:** `src/docs/REPO_INTEGRATION_PLAN.md`
- **Role:** Documentation Specialist
- **Gate:** markdownlint + Cipher review

### Action 2: Phase 1 — Governance Enhancement

- **Task:** เพิ่ม subagent handoff protocol ใน `DEEPSEEK_ROLE_CONTRACT.md`
- **File to modify:** `src/docs/DEEPSEEK_ROLE_CONTRACT.md`
- **Content:**
  - Annex A: Subagent Handoff Protocol (อิง Superpowers' two-stage review)
  - ปรับ Cipher Checklist (ข้อ 8) ให้รวม plan verification
- **Role:** Documentation Specialist
- **Gate:** markdownlint + Cipher review + ChatGPT reviewer
- **Dependency:** Action 1 ✅

### Action 3: Phase 2 — Repomix Pipeline

- **Task:** สร้าง wrapper script + usage guide
- **Files to create:**
  - `scratch/pack_repo.ps1` (DevOps role)
  - `scratch/pack_repo.sh` (DevOps role, optional — Linux)
- **Role:** DevOps/Infra Engineer
- **Gate:** script runs without error + no secret in output
- **Dependency:** Action 1 ✅

### Action 4: Phase 3 — Memory Architecture Reference

- **Task:** สร้าง doc สรุป claude-mem architecture + design patterns ที่ควร adopt
- **File to create:** `src/docs/rag_knowledge/memory_architecture_reference.md`
- **Role:** AI/RAG Developer (primary) + Documentation Specialist (secondary)
- **Gate:** markdownlint + Cipher review
- **Dependency:** Action 1 ✅

### Action 5: Phase 4 — Obsidian Skills Pilot

- **Task:** ทดลองใช้ obsidian-markdown + defuddle skills
- **File to create:** `scratch/pilot_obsidian_skills.md`
- **Content:**
  - ทดลองสร้าง knowledge doc ด้วย obsidian-markdown
  - ทดลอง extract web → markdown ด้วย defuddle
  - สรุปว่าเหมาะสมกับ SCAFFOLD หรือไม่
- **Role:** Documentation Specialist
- **Gate:** markdownlint + Cipher review + evidence-based decision
- **Dependency:** Action 1 ✅

### Sequencing Diagram

```
Action 1 (this file) ──┬──→ Action 2 (Governance)
                       ├──→ Action 3 (Repomix)
                       ├──→ Action 4 (Memory)
                       └──→ Action 5 (Obsidian pilot)
```

Actions 2-4 are **parallel** — สามารถทำพร้อมกันได้  
Action 5 **independent** — สามารถทำเมื่อไหร่ก็ได้

---

## Appendix: Key Decisions Log

| # | Decision | Rationale | Date |
|--|----------|-----------|------|
| 1 | **Docs-first, not GSD bootstrap** | SCAFFOLD ยังไม่มี product code — GSD overhead ไม่คุ้ม | 2026-05-01 |
| 2 | **Superpowers = philosophy only** | SCAFFOLD มี AGENTS.md + Role Contract แล้ว — adapt เฉพาะ workflow | 2026-05-01 |
| 3 | **claude-mem = design reference** | AGPL license + Bun dependency = ไม่สามารถ integrate โดยตรง | 2026-05-01 |
| 4 | **repomix = CLI tool (npx)** | MIT license, zero install overhead, pure CLI | 2026-05-01 |
| 5 | **obsidian-skills = pilot** | ยังไม่ clear BIM fit — ต้อง evidence ก่อน adopt | 2026-05-01 |
| 6 | **ECC = reject** | 171k stars but massive — overkill สำหรับ SCAFFOLD phase 0 | 2026-05-01 |

---

*Plan version: 1.0 — Last updated: 2026-05-01*  
*Next review: หลังจาก Phase 1-3 เสร็จ*
