# Obsidian + OpenCode Second Brain — Operational Guide

> **Vault path:** `D:\Linux_Work\SCAFFOLD\src\docs`
> **Last updated:** 2026-05-01

---

## 1. What This Is

This vault turns `src/docs/` (the SCAFFOLD document directory) into a full **Second Brain** workspace that is shared between:
- **You (human)** — authoring, linking, reviewing via Obsidian GUI
- **OpenCode agents (Cipher, DeepSeek, etc.)** — reading, writing, and organizing Markdown files following `AGENTS.md`

Both sides read and write the **same Markdown files**. No symlinks, no sync scripts, no duplication.

---

## 2. How to Open the Vault

### Option A: Open Folder as Vault (recommended)
Open Obsidian, click **Open folder as vault**, and select:
```
D:\Linux_Work\SCAFFOLD\src\docs
```

### Option B: From PowerShell (one-liner)
```powershell
Start-Process "obsidian://open?path=D%3A%5CLinux_Work%5CSCAFFOLD%5Csrc%5Cdocs"
```

### Option C: From a Run dialog
```
Win+R → obsidian://open?path=D%3A%5CLinux_Work%5CSCAFFOLD%5Csrc%5Cdocs
```

---

## 3. How OpenCode Connects

OpenCode agents (Cipher, DeepSeek, Gemini Reader) operate under the rules in `AGENTS.md`:

| Aspect | Human (Obsidian) | OpenCode Agent |
|--------|------------------|----------------|
| Tool | Obsidian GUI | OpenCode CLI + file I/O |
| Works with | `.md` files in `src/docs/` | `.md` files in `src/docs/` |
| Creates notes in | any folder | correct folder per AGENTS.md |
| Follows | PARA structure | AGENTS.md + this guide |
| Links | `[[wikilinks]]` | `[[wikilinks]]` or relative paths |
| YAML frontmatter | Supported | Read/write for LLM Wiki |

**Key rule:** Agents must put documents in the correct folder (see `AGENTS.md` § File Placement Policy). The Second Brain folders are additive — they do **not** replace the existing `domain/`, `reference/`, `rag_knowledge/`, etc.

---

## 4. Folder Structure (PARA-inspired)

```
src/docs/
├── 00_INBOX/           ← Capture zone. Dump raw ideas, screenshots, quick notes here.
├── 10_PROJECTS/        ← Active projects (short-term, outcome-focused).
├── 20_AREAS/           ← Ongoing areas of responsibility (long-term, standard-driven).
├── 30_RESOURCES/       ← Reference materials, standards, links, external docs.
├── 40_ARCHIVES/        ← Completed or cold projects moved here.
├── 50_LLM_WIKI/        ← Curation zone. Atomic LLM-ready knowledge notes.
├── 90_TEMPLATES/       ← Note templates with YAML frontmatter.
│
├── domain/             ← (existing) BIM domain knowledge
├── models/             ← (existing) Data models
├── pipelines/          ← (existing) NLP→BIM pipelines
├── outputs/            ← (existing) Output templates
├── examples/           ← (existing) Usage examples
├── rag_knowledge/      ← (existing) RAG knowledge base
├── reference/          ← (existing) Reference formulas, handoffs, OCR
└── .obsidian/          ← Obsidian vault configuration (auto-generated)
```

### What each folder is for

#### `00_INBOX/` — Quick Capture
- Brain dumps, voice memos (transcribed), screenshots, bookmarks.
- **Process rule:** Every inbox item must be reviewed within 7 days. Either promote to a project/area/wiki or delete.
- File naming: `YYYY-MM-DD_brief-topic.md`

#### `10_PROJECTS/` — Active Projects
- Outcome-focused with a deadline. Examples: "BIM Schema v2", "RAG Pipeline Integration".
- Each project gets a folder with a `README.md` index note.
- File naming: `PROJECT_NAME/README.md`, `PROJECT_NAME/note-about-X.md`

#### `20_AREAS/` — Areas of Responsibility
- Ongoing standards without a finish line. Examples: "CAD Standards", "Thai Building Codes", "Electrical Design Reference".
- File naming: `AREA_NAME/note-about-X.md`

#### `30_RESOURCES/` — Reference & External
- Links, PDFs, articles, tools, API docs, glossaries.
- Existing `reference/`, `domain/`, `rag_knowledge/` folders serve this purpose already.
- **Duplication rule:** If a resource already exists in `reference/` or `rag_knowledge/`, do **not** duplicate it here. Link instead.
- File naming: `topic-resource.md`

#### `40_ARCHIVES/` — Cold Storage
- Completed projects, superseded decisions, old drafts.
- Move folders here from `10_PROJECTS/` and `20_AREAS/` when no longer active.
- Add an `ARCHIVE_INDEX.md` at the top level if many items accumulate.

#### `50_LLM_WIKI/` — Curation for AI Consumption
- **This is the most important folder for agent integration.**
- Contains atomic, well-structured, verified knowledge notes that LLMs can reliably ingest.
- Each note is **chunkable** — short enough to fit in a context window section.
- See §5 for detailed rules.

#### `90_TEMPLATES/` — Note Templates
- Pre-built YAML frontmatter templates for consistent note creation.
- Current templates: `NOTE_TEMPLATE.md`, `LLM_WIKI_TEMPLATE.md`, `DECISION_TEMPLATE.md`.

---

## 5. LLM Wiki Rules (`50_LLM_WIKI/`)

These rules ensure notes are maximally useful to LLM-based agents (RAG, Cipher, DeepSeek).

### 5.1 Atomic Notes
- One note = one concept. If a note covers more than one concept, split it.
- **Good:** `minimum-clearance-distance.md` (one regulation)
- **Bad:** `all-code-rules.md` (everything mixed)

### 5.2 Source Citation
Every claim must cite a source. Use this format in the YAML frontmatter:
```yaml
source: "Authoritative Standard Title § Section Number — Topic Description"
retrieved: "2026-04-15"
```
And also in the body:
```markdown
> *Source:* Authoritative Standard Title § Section Number — Topic Description
```

### 5.3 YAML Frontmatter
Every LLM Wiki note **must** have complete frontmatter:
```yaml
---
title: "A Short Descriptive Note Title"
created: "2026-04-15"
updated: "2026-04-15"
status: reviewed
tags: [llm-wiki, domain, topic-category]
source: "Authoritative Standard Title § Section Number — Topic Description"
type: llm-wiki
author: ""
aliases: ["alt-name-one", "alt-name-two"]
version: 1
chunkable: true
importance: core
---
```

### 5.4 Tags
Use hierarchical tags consistently:
- `#llm-wiki` — marks it as curated knowledge
- `#domain/structural`, `#domain/mechanical`, `#domain/architectural` — domain tags
- `#standard/local`, `#standard/international`, `#standard/supplier` — standard tags
- `#status/draft`, `#status/reviewed`, `#status/stable` — lifecycle

### 5.5 No Secrets
Never put API keys, tokens, passwords, or private paths in LLM Wiki notes. If a note needs to reference a config, use `{{SECRET_REF}}` or link to a secure vault.

### 5.6 Chunkable Sections
Structure notes so that any section can stand alone in an LLM context window:
```markdown
## Definition
A single, precise statement of what this concept means, including the scope and unit of measurement where applicable.

## Formula
The mathematical expression or calculation rule, with each variable and its unit explicitly defined.

## Localization Notes
Region-specific variations, deviations from the base rule, or local authority requirements.

## Source
Title of the standard, manual, or paper; section number; retrieval date.
```

### 5.7 Stable Filenames
Once a note is promoted to `50_LLM_WIKI/`, the filename **must not change** without updating all `[[wikilinks]]` that point to it. Use `aliases` in frontmatter to track alternate names.

### 5.8 Versioning
Increment the `version` field in frontmatter when content changes materially. Old versions can be archived to `40_ARCHIVES/llm-wiki-v1/`.

---

## 6. CAD / BIM Notes Workflow

1. **Capture** — While testing in Windows/CAD environment, write notes in `00_INBOX/` (fast, rough).
2. **Curate** — When a note proves useful (used in a second session or agent needed the info), move to the appropriate folder:
   - If it's stable, well-sourced knowledge → `50_LLM_WIKI/`
   - If it belongs to a reference standard → `reference/` or `rag_knowledge/`
3. **Review** — Periodically review `00_INBOX/` for stale notes. Archive or delete.

---

## 7. Agent Workflow

### When Cipher / DeepSeek creates docs
1. Determine the correct folder per `AGENTS.md`.
2. Write the `.md` file with proper frontmatter.
3. If the doc is **stable, well-sourced knowledge** for agent reuse, also add a condensed version to `50_LLM_WIKI/`.
4. Never write to `00_INBOX/` (that's the human's capture zone).

### When the user writes notes in Obsidian
1. Notes start in `00_INBOX/`.
2. After review, promote useful knowledge to `50_LLM_WIKI/` or `rag_knowledge/`.
3. Delete or archive what is no longer needed.
4. Update `[[wikilinks]]` if filenames change.

---

## 8. Daily / Weekly Workflow

### Daily (5-10 min)
1. Open vault → check `00_INBOX/` for new items.
2. Quick-triage: what needs immediate action?
3. Update today's daily note if using daily notes plugin.

### Weekly (30 min)
1. **Inbox zero** — process all items in `00_INBOX/`.
2. **Promote** — move useful raw notes to the correct folder or `50_LLM_WIKI/`.
3. **Review projects** — update `10_PROJECTS/` status.
4. **Archive** — move completed items to `40_ARCHIVES/`.

### Monthly (1 hour)
1. **LLM Wiki audit** — check `50_LLM_WIKI/` for outdated content, bump versions.
2. **Clean up** `40_ARCHIVES/` — if it's been archived >6 months and untouched, consider deleting.
3. **Graph review** — open Obsidian graph view, look for orphan notes (no links).

---

## 9. Linking Conventions

| Use Case | Syntax | Example |
|----------|--------|---------|
| Wiki link (Obsidian-friendly) | `[[filename]]` | `[[minimum-clearance-distance]]` |
| Link with display text | `[[filename|display]]` | `[[minimum-clearance-distance|Clearance Distance Rules]]` |
| External URL | `[text](url)` | `[Standard Title](https://example.com/section)` |
| Relative to project root | `../../AGENTS.md` | For referencing root documents |
| Tag | `#tag` | `#llm-wiki` |

Agents should prefer `[[wikilinks]]` since they render in Obsidian graph view.

---

## 10. Important Links

- [AGENTS.md](../../AGENTS.md) — Agent Constitution (project root)
- [[README_OBSIDIAN_VAULT.md]] — Vault entry point
- [[SCAFFOLD_BIM_DOCUMENTS.md]] — BIM document index
- [[CLAUDE_ECOSYSTEM_REPOS.md]] — Related repositories
- [[DEEPSEEK_ROLE_CONTRACT.md]] — Agent role definitions
- [[REPO_INTEGRATION_PLAN.md]] — Repository integration plan
