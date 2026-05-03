# คลังรีพอ GitHub ที่เกี่ยวข้องกับ Claude Code Ecosystem

> สรุปจาก `Repo.txt` — วันที่ 30 เมษายน 2026
> ใช้ `webfetch` อ่าน README ของแต่ละรีพอโดยตรง

---

## 1. claude-mem
- **URL:** https://github.com/thedotmack/claude-mem
- **Stars:** 70.1k | **Forks:** 6k | **Language:** TypeScript
- **เกี่ยวกับอะไร:** ระบบ persistent memory สำหรับ Claude Code ที่จับทุกสิ่งที่ Claude ทำระหว่าง coding sessions, บีบอัดด้วย AI, และ inject กลับเข้าไปใน sessions ต่อไปโดยอัตโนมัติ
- **จุดเด่น:**
  - 5 lifecycle hooks + SQLite + Chroma vector DB สำหรับ hybrid search
  - MCP search tools แบบ 3-layer workflow (search → timeline → get_observations), ประหยัด token ~10x
  - Web viewer UI ที่ localhost:37777
  - Progressive disclosure — ค่อยๆแสดง context ตามความจำเป็น
  - ใช้ Bun managed worker service
- **เหมาะกับ SCAFFOLD?** **ใช่** — สำหรับ BIM Project ที่ต้องรักษา context ข้าม session ยาวๆ (codebase ใหญ่, spec หลายไฟล์), claude-mem จะช่วยให้ agent ไม่ลืม context เก่า

---

## 2. repomix
- **URL:** https://github.com/yamadashy/repomix
- **Stars:** 24.1k | **Forks:** 1.2k | **Language:** TypeScript
- **เกี่ยวกับอะไร:** เครื่องมือ pack repository ทั้งหมดเป็นไฟล์เดียวที่ AI อ่านง่าย (XML/Markdown/JSON/Plain) สำหรับส่งให้ LLM เช่น Claude, ChatGPT, DeepSeek
- **จุดเด่น:**
  - Token counting — รู้ว่าแต่ละไฟล์ใช้ token เท่าไหร่
  - Git-aware — เคารพ .gitignore
  - Code compression ด้วย Tree-sitter (ลด token โดยคง structure)
  - รองรับ remote repository, MCP server, browser extension
  - Security check ด้วย Secretlint
- **เหมาะกับ SCAFFOLD?** **ใช่มาก** — เป็นเครื่องมือสำคัญสำหรับ RAG pipeline: pack codebase + design specs ส่งให้ LLM วิเคราะห์ โดยเฉพาะเมื่อต้องอธิบายโครงสร้าง BIM ทั้งระบบให้ agent เข้าใจ

---

## 3. everything-claude-code (ECC)
- **URL:** https://github.com/affaan-m/everything-claude-code
- **Stars:** 171k | **Forks:** 26.5k | **Language:** Multi (TS, Python, Go, Shell, Java, Perl)
- **เกี่ยวกับอะไร:** ระบบ optimization ขนาดใหญ่สำหรับ AI agent harnesses — ประกอบด้วย skills, instincts, memory optimization, security scanning, continuous learning ทำงานได้กับ Claude Code, Codex, Cursor, OpenCode, Gemini
- **จุดเด่น:**
  - 48 agents + 182 skills + 68 legacy command shims
  - AgentShield security integration (1282 tests)
  - ECC Dashboard GUI (Tkinter)
  - Multi-language rules architecture
  - Selective install, PM2 orchestration
  - Anthropic Hackathon Winner
- **เหมาะกับ SCAFFOLD?** **บางส่วน** — มีขนาดใหญ่เกินไปถ้าต้องการทุกอย่าง แต่สามารถเลือก install เฉพาะ components ที่จำเป็น (เช่น security skills, language-specific rules) ECC มี agent และ skill จำนวนมากที่สามารถ reuse สำหรับ domain-specific workflows ใน BIM

---

## 4. andrej-karpathy-skills
- **URL:** https://github.com/forrestchang/andrej-karpathy-skills
- **Stars:** 102k | **Forks:** 10k | **Language:** Markdown
- **เกี่ยวกับอะไร:** ไฟล์ CLAUDE.md เดียวที่ปรับพฤติกรรม Claude Code ตามหลัก 4 ข้อจาก Andrej Karpathy: Think Before Coding, Simplicity First, Surgical Changes, Goal-Driven Execution
- **จุดเด่น:**
  - Extremely lightweight (1 file)
  - Plugin + manual install
  - มี CURSOR.md สำหรับ Cursor users
  - หลักการที่ใช้ได้กับทุกโปรเจกต์
- **เหมาะกับ SCAFFOLD?** **ใช่** — ควรมี CLAUDE.md ในโปรเจกต์ SCAFFOLD เพื่อให้ agent ไม่ overengineer, ไม่แก้ไข code ที่ไม่เกี่ยวข้อง, และทำงานแบบ goal-driven โดยเฉพาะกับงาน BIM ที่มีความซับซ้อน

---

## 5. Superpowers
- **URL:** https://github.com/obra/superpowers
- **Stars:** 174k | **Forks:** 15.4k | **Language:** Shell, JavaScript, Python, TypeScript
- **เกี่ยวกับอะไร:** Software development methodology + composable skills framework สำหรับ coding agents มีขั้นตอน brainstorming → plan → subagent-driven development → review → finish
- **จุดเด่น:**
  - 7-step workflow ที่บังคับใช้: brainstorming, git-worktrees, writing-plans, subagent-driven-dev, TDD, requesting-code-review, finishing-branch
  - Composable skills ที่ trigger อัตโนมัติ
  - Subagent-driven development — dispatch fresh agent per task
  - TDD-first, systematic approach
- **เหมาะกับ SCAFFOLD?** **ใช่มาก** — workflow ของ Superpowers (brainstorm → plan → execute → review) เข้ากับ BIM workflow ได้ดี โดยเฉพาะ subagent-driven development ที่ให้ agent ย่อยๆทำงานแต่ละส่วน

---

## 6. awesome-claude-code-subagents
- **URL:** https://github.com/VoltAgent/awesome-claude-code-subagents
- **Stars:** 18.8k | **Forks:** 2.2k | **Language:** Markdown
- **เกี่ยวกับอะไร:** คลัง subagents แบบ categorized 131+ ตัว สำหรับ Claude Code — ครอบคลุม core dev, language specialists, infrastructure, QA/security, data/AI, dev experience, specialized domains, business/product, orchestration, research
- **จุดเด่น:**
  - 10 categories แยกตาม plugin (voltagent-core-dev, voltagent-lang, voltagent-infra ฯลฯ)
  - Independent context windows ต่อ agent
  - Interactive installer
  - มี orchestration agents (multi-agent-coordinator, codebase-orchestrator)
- **เหมาะกับ SCAFFOLD?** **บางส่วน** — มี subagents ที่ relevant เช่น `ai-engineer`, `llm-architect`, `data-engineer`, `fastapi-developer`, `python-pro`, `documentation-engineer` แต่ไม่มี BIM-specific agents ต้องสร้างเพิ่มเอง

---

## 7. anthropics/skills
- **URL:** https://github.com/anthropics/skills
- **Stars:** 127k | **Forks:** 14.8k | **Language:** Python, HTML, Shell, JavaScript
- **เกี่ยวกับอะไร:** Official Agent Skills repository จาก Anthropic — มี reference skills, spec (agentskills.io), template พร้อมทั้ง document creation skills (docx, pdf, pptx, xlsx)
- **จุดเด่น:**
- Official source จาก Anthropic (เจ้าของ Claude)
  - มี spec มาตรฐานสำหรับ Agent Skills
  - Document creation skills (PDF, DOCX, PPTX, XLSX) — source-available
  - Template skill สำหรับสร้าง skill ใหม่
- **เหมาะกับ SCAFFOLD?** **ใช่** — เป็น reference ที่ดีสำหรับการสร้าง skills ใหม่ในโปรเจกต์ โดยเฉพาะ PDF/docx skills ที่อาจใช้ในการ generate BIM documents, และ spec ที่เป็นมาตรฐานสำหรับทุก agent

---

## 8. awesome-design-md
- **URL:** https://github.com/voltagent/awesome-design-md
- **Stars:** 68.6k | **Forks:** 8.4k | **Language:** Markdown
- **เกี่ยวกับอะไร:** คอลเลกชัน DESIGN.md files ที่ inspired by brand design systems ชื่อดัง (69+ แบบ) ใช้กับ AI agent เพื่อสร้าง UI ที่ตรงตาม design system
- **จุดเด่น:**
  - 69+ DESIGN.md files ครอบคลุม Claude, Vercel, Stripe, Apple, Tesla, etc.
  - ใช้ Google Stitch format — 8 sections (theme, colors, typography, components, layout, depth, do/don't, responsive)
  - มี preview.html ให้ดูตัวอย่าง
  - Drop-in — แค่คัดลอก DESIGN.md เข้า project root
- **เหมาะกับ SCAFFOLD?** **บางส่วน** — SCAFFOLD ต้องการ frontend สำหรับ BIM interface แต่ DESIGN.md จาก repo นี้เป็น general-purpose ถ้าต้องการ design system เฉพาะสำหรับ BIM ต้องสร้าง DESIGN.md เอง โดยใช้โครงสร้างจาก repo นี้เป็น template

---

## 9. Prompt-Engineering-Guide
- **URL:** https://github.com/dair-ai/Prompt-Engineering-Guide
- **Stars:** 74k | **Forks:** 8k | **Language:** MDX, Jupyter Notebook
- **เกี่ยวกับอะไร:** คู่มือ comprehensive สำหรับ prompt engineering — ครอบคลุมเทคนิค (zero-shot, few-shot, CoT, RAG, ReAct, Tree-of-Thoughts), applications, models, risks, papers, tools
- **จุดเด่น:**
  - เนื้อหาครบถ้วน: techniques, applications, models, risks
  - มี lecture video + Jupyter notebooks
  - DAIR.AI Academy courses
  - Web version ที่ promptingguide.ai
  - รองรับ 13 ภาษา
- **เหมาะกับ SCAFFOLD?** **ใช่** — เป็น reference ที่ดีสำหรับการออกแบบ prompts ในระบบ RAG/Agentic workflow โดยเฉพาะเทคนิค Chain-of-Thought, RAG, ReAct ที่จำเป็นสำหรับ BIM AI system

---

## สรุปภาพรวม

| # | Repo | Stars | Relevant? | ความสำคัญกับ SCAFFOLD |
|---|------|-------|-----------|----------------------|
| 1 | claude-mem | 70.1k | ✅ High | Persist context ข้าม session สำหรับโปรเจกต์ BIM ขนาดใหญ่ |
| 2 | repomix | 24.1k | ✅ High | Pack codebase+specs ส่งให้ LLM — หัวใจของ RAG pipeline |
| 3 | everything-claude-code | 171k | ⚠️ Medium | มี resources มากมาย แต่ต้อง selective install |
| 4 | andrej-karpathy-skills | 102k | ✅ High | CLAUDE.md หลักการทรงคุณค่าสำหรับทุกโปรเจกต์ |
| 5 | superpowers | 174k | ✅ High | Methodology ที่เข้าถังกับ BIM workflow โดยตรง |
| 6 | awesome-claude-code-subagents | 18.8k | ⚠️ Medium | มี subagents ทั่วไป แต่ไม่มี BIM-specific ต้องสร้างเพิ่ม |
| 7 | anthropics/skills | 127k | ✅ High | Official reference + spec สำหรับสร้าง skills เอง |
| 8 | awesome-design-md | 68.6k | ⚠️ Medium | DESIGN.md template ที่ใช้เป็นต้นแบบได้ |
| 9 | Prompt-Engineering-Guide | 74k | ✅ High | Reference สำหรับ RAG/CoT/ReAct techniques |

### Top 3 Repos ที่ Relevant ที่สุดสำหรับ SCAFFOLD BIM Project

1. **Superpowers (obra/superpowers)** — Workflow methodology ที่ตรงกับความต้องการของ BIM development มากที่สุด: brainstorming design → plan → subagent execution → review loop เข้ากับ architect-engineer workflow ใน BIM

2. **claude-mem (thedotmack/claude-mem)** — ปัญหาใหญ่ที่สุดของ AI agent ในโปรเจกต์ใหญ่คือการรักษา context ข้าม session claude-mem แก้ปัญหานี้โดยตรง โดยมี SQLite + Vector DB ที่เหมาะกับ codebase + document knowledge

3. **repomix (yamadashy/repomix)** — เครื่องมือที่จำเป็นสำหรับการป้อน codebase + specs ให้ LLM เพื่อวิเคราะห์ โดยเฉพาะเมื่อโปรเจกต์ SCAFFOLD มีทั้ง backend, frontend, AI, database, deploy, docs

### ข้อเสนอแนะสำหรับ SCAFFOLD

- **ควรมี CLAUDE.md** โดยใช้หลักการจาก Andrej Karpathy Skills + ปรับแต่งให้เข้ากับ BIM domain
- **ใช้ repomix** เป็นส่วนหนึ่งของ CI pipeline เพื่อ pack codebase สำหรับ AI analysis
- **พิจารณา integrate Superpowers workflow** หรือปรับ methodology มาใช้กับ GSD system ที่มีอยู่
- **ศึกษาจาก anthropics/skills** เพื่อสร้าง skill set เฉพาะสำหรับ BIM (คำนวณ load, ตรวจสอบ building code, generate drawings)
