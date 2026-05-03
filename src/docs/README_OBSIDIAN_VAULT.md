---
title: "SCAFFOLD Obsidian Vault"
created: "2026-05-01"
updated: "2026-05-01"
status: stable
tags: [docs, vault, entry-point]
type: index
---
# 🏗️ SCAFFOLD — Obsidian Vault (Entry Point)

> **Open this vault:** `D:\Linux_Work\SCAFFOLD\src\docs`
> **Last updated:** 2026-05-01

---

## Quick Start

Welcome to the SCAFFOLD Second Brain. This vault is the shared source of truth for both **you** and **OpenCode agents** (Cipher, DeepSeek, Gemini Reader).

### How agents interact with this vault
- Agents read `AGENTS.md` (at project root) for file placement rules.
- Agents write documents only to `src/docs/` and its subfolders.
- Agents never modify `00_INBOX/` — that's your personal capture zone.
- Agents can read and link to any `.md` file in this vault.

### How to open (if not already open)
```powershell
Start-Process "obsidian://open?path=D%3A%5CLinux_Work%5CSCAFFOLD%5Csrc%5Cdocs"
```

---

## Vault Map

```
src/docs/
├── 00_INBOX/                    ← Your raw captures go here
├── 10_PROJECTS/                 ← Active projects
├── 20_AREAS/                    ← Ongoing responsibilities
├── 30_RESOURCES/                ← External references (existing reference/ also serves this)
├── 40_ARCHIVES/                 ← Cold storage
├── 50_LLM_WIKI/                 ← Curated knowledge for AI agents
├── 90_TEMPLATES/                ← Note templates
│
├── domain/                      ← BIM domain knowledge (existing)
├── models/                      ← Data models (existing)
├── pipelines/                   ← NLP→BIM pipelines (existing)
├── outputs/                     ← Output templates (existing)
├── examples/                    ← Usage examples (existing)
├── rag_knowledge/               ← RAG knowledge base (existing)
└── reference/                   ← Reference formulas & handoffs (existing)
```

---

## Important Documents

| Document | Description | Location |
|----------|-------------|----------|
| [AGENTS.md](../../AGENTS.md) | Agent Constitution — rules for all agents | Project root |
| [[OBSIDIAN_OPENCODE_SECOND_BRAIN.md]] | Full operational guide for this vault | `src/docs/` |
| [[SCAFFOLD_BIM_DOCUMENTS.md]] | BIM document index & standards | `src/docs/` |
| [[CLAUDE_ECOSYSTEM_REPOS.md]] | Related Claude Code ecosystem repos | `src/docs/` |
| [[DEEPSEEK_ROLE_CONTRACT.md]] | DeepSeek role definitions | `src/docs/` |
| [[REPO_INTEGRATION_PLAN.md]] | Repository integration plan | `src/docs/` |
| [[ACA_Mozart_UseCase.pdf]] | ACA Mozart use case (PDF) | `src/docs/` |
| [[ACA_Mozart_KNOWHOW.md]] | Mozart knowledge cache | `src/docs/` |
| [[reference/BIM_DB_DESIGN.md]] | BIM database & document design reference | `src/docs/reference/` |
| [[reference/SCAFFOLD_HANDOFF.md]] | Complete session handoff document | `src/docs/reference/` |
| [[reference/civil_formulas.md]] | Civil/structural formula reference | `src/docs/reference/` |
| [[reference/sanitary_formulas.md]] | Sanitary/plumbing formula reference | `src/docs/reference/` |
| [[reference/combined_edge_cases.md]] | BIM edge case scenarios | `src/docs/reference/` |
| [[90_TEMPLATES/NOTE_TEMPLATE.md]] | General note template | `90_TEMPLATES/` |
| [[90_TEMPLATES/LLM_WIKI_TEMPLATE.md]] | LLM Wiki note template | `90_TEMPLATES/` |
| [[90_TEMPLATES/DECISION_TEMPLATE.md]] | Decision record template | `90_TEMPLATES/` |

---

## Tips & Shortcuts

- **New note from template:** `Ctrl/Cmd + P` → "Templates: Insert template"
- **Quick switcher:** `Ctrl/Cmd + O` to jump between files
- **Graph view:** Open graph to see all connections between your notes
- **Backlinks:** Every note shows all incoming links in the right sidebar

---

## Related

- [[OBSIDIAN_OPENCODE_SECOND_BRAIN.md]] — Full second brain operational guide
- [[90_TEMPLATES/NOTE_TEMPLATE.md]] — Start new notes from this template
