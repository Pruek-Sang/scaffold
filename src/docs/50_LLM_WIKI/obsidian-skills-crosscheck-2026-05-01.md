---
title: "obsidian-skills Crosscheck 2026-05-01"
created: "2026-05-01"
updated: "2026-05-01"
status: reviewed
type: llm-wiki
tags: [llm-wiki, obsidian, opencode, second-brain, crosscheck]
source: "https://github.com/kepano/obsidian-skills"
author: "Cipher + DeepSeek"
version: 1
chunkable: true
importance: high
---

# obsidian-skills Crosscheck 2026-05-01

> Crosscheck note comparing the existing SCAFFOLD Obsidian/OpenCode Second Brain setup against the upstream `kepano/obsidian-skills` repository. This document records what is aligned, what is missing, and what should be adopted, piloted, deferred, or rejected. It does **not** install or clone the upstream repo.

## Summary

SCAFFOLD's Second Brain implementation (via `src/docs/` as an Obsidian vault with PARA structure and LLM Wiki curation zone) is **mostly aligned** with what `kepano/obsidian-skills` teaches. The upstream repository provides agent skills (`SKILL.md` files) for Obsidian Flavored Markdown, CLI interaction, JSON Canvas, Bases, and Defuddle — SCAFFOLD already covers the core Obsidian Markdown patterns in its `OBSIDIAN_OPENCODE_SECOND_BRAIN.md` guide and template files. The primary gap is the absence of formal agent-installable skills (SKILL.md files), which SCAFFOLD does not need in the same form because its agents operate via AGENTS.md and direct documentation, not via the OpenCode skills auto-discovery path.

## Upstream Repository Facts

| Attribute | Value |
|-----------|-------|
| Owner/Author | kepano (Obsidian CEO) |
| Repository | https://github.com/kepano/obsidian-skills |
| License | MIT |
| Stars (approx) | 27.8k |
| Last commit | ~37 commits on main (no release tags) |
| Install targets | Claude Code, Codex CLI, OpenCode (skills auto-discovery) |
| Skill format | SKILL.md files per [Agent Skills spec](https://agentskills.io/specification) |

### Upstream Skills Inventory

| Skill | Filename | Teaches | Relevance to SCAFFOLD |
|-------|----------|---------|-----------------------|
| obsidian-markdown | `skills/obsidian-markdown/SKILL.md` | Wikilinks, embeds, callouts, properties, tags, comments, math, Mermaid, footnotes | **High** — SCAFFOLD already uses most of these |
| obsidian-cli | `skills/obsidian-cli/SKILL.md` | `obsidian` CLI commands: read, create, search, append, property set, tags, backlinks, plugin dev | **Medium** — useful if Obsidian CLI is installed |
| json-canvas | `skills/json-canvas/SKILL.md` | JSON Canvas format (.canvas files): nodes, edges, groups, colors, validation | **Low** — not currently used in BIM workflow |
| obsidian-bases | `skills/obsidian-bases/SKILL.md` | Obsidian Bases (.base files): YAML schemas, filters, formulas, views (table/cards/list/map) | **Low** — not currently used; BIM uses SQL/FastAPI |
| defuddle | `skills/defuddle/SKILL.md` | `defuddle` CLI to extract clean markdown from web pages | **Low** — SCAFFOLD uses webfetch tool instead |

## Crosscheck Acceptance Criteria

| Criterion | Status | Notes |
|-----------|--------|-------|
| Wikilinks (`[[Note]]`) documented | PASS | Covered in OBSIDIAN_OPENCODE_SECOND_BRAIN.md §9 |
| Embeds (`![[Note]]`) documented | PARTIAL | Not explicitly documented but implied by Markdown knowledge |
| Callouts (`> [!type]`) documented | PARTIAL | Not explicitly documented; agents rely on general Markdown knowledge |
| YAML frontmatter / properties documented | PASS | LLM_WIKI_TEMPLATE.md has complete template |
| Tags documented | PASS | OBSIDIAN_OPENCODE_SECOND_BRAIN.md §5.4 covers tags |
| Comments, highlights, math, Mermaid documented | FAIL | Not documented; considered standard Markdown extensions |
| Obsidian CLI command reference | FAIL | No quickref exists yet (addressed by companion note) |
| JSON Canvas / Bases / Defuddle documented | FAIL | Out of scope for current SCAFFOLD BIM focus |
| Agent installable skills (SKILL.md files) | PARTIAL | SCAFFOLD does not use SKILL.md; uses AGENTS.md + docs |
| Chunkable atomic notes | PASS | 50_LLM_WIKI/ rules mandate atomic, chunkable notes |
| Source citation standard | PASS | LLM_WIKI_TEMPLATE.md requires source citation |
| OpenCode vault path as workspace | PASS | src/docs/ is configured as Obsidian vault root |
| PARA folder structure | PASS | OBSIDIAN_OPENCODE_SECOND_BRAIN.md §4 defines PARA folders |
| Agent workflow rules | PASS | OBSIDIAN_OPENCODE_SECOND_BRAIN.md §7 defines agent workflow |

## Adoption Decision Matrix

### Adopt Now (no changes to existing setup needed)

- **Wikilinks** — SCAFFOLD guide covers wikilinks in OBSIDIAN_OPENCODE_SECOND_BRAIN.md §9. No action needed.
- **YAML frontmatter / properties** — Template exists and is used consistently.
- **Tags and hierarchical tagging** — Already documented and practiced.
- **Atomic note structure** — Already mandated by 50_LLM_WIKI/ rules.
- **Source citation** — Already required by LLM_WIKI_TEMPLATE.md.

### Pilot (try in limited scope)

- **Obsidian CLI quick reference** — Document as a companion note for agents that may have CLI access. Addressed by `obsidian-cli-quickref.md`.
- **Callout syntax promotion** — Consider adding a brief callout reference to the existing guide if agents need to produce rendered callouts in Obsidian.

### Defer (not needed now, revisit if scope changes)

- **Full SKILL.md installation** — SCAFFOLD agents rely on AGENTS.md and direct documentation, not OpenCode skill auto-discovery. Defer unless OpenCode skills become the primary agent interface.
- **JSON Canvas** — Canvas files are not part of BIM workflows. Defer until a use case appears.
- **Obsidian Bases** — BIM data is managed via PostgreSQL/FastAPI, not Obsidian Bases. Defer indefinitely.
- **Defuddle** — SCAFFOLD uses webfetch tool which serves the same purpose. Defer unless webfetch is unavailable.

### Reject

- **Copying the `.claude-plugin/` directory** — Not applicable; SCAFFOLD uses OpenCode, not Claude Code. Would create clutter.
- **Full skills hierarchy copy** — Not applicable; SCAFFOLD's agent model is guide-based, not skill-file-based.
- **Community plugin installation** — Not applicable; plugins are user-managed, not agent-managed.

## File Placement Mapping

The upstream repo places skills in `.claude-plugin/skills/` or `~/.opencode/skills/obsidian-skills/skills/`. SCAFFOLD instead places documentation in `src/docs/` per AGENTS.md:

| Upstream Path | SCAFFOLD Equivalent | Notes |
|---------------|---------------------|-------|
| `.claude-plugin/skills/` | Not used | SCAFFOLD does not use Claude Code |
| `~/.opencode/skills/` | Not used | Agents are guided by `src/docs/` + AGENTS.md |
| SKILL.md files | `src/docs/50_LLM_WIKI/` | Knowledge notes replace SKILL.md files |
| README.md | `src/docs/OBSIDIAN_OPENCODE_SECOND_BRAIN.md` | Operational guide |

## Risks and Mitigations

| Risk | Likelihood | Mitigation |
|------|------------|------------|
| Upstream adds/changes CLI syntax | Low | CLI quickref will be manually updated on next crosscheck |
| SCAFFOLD guide diverges from upstream best practices | Medium | Periodic crosschecks (quarterly) as documented in this note |
| Agent hallucinates CLI commands not installed | Low | CLI quickref contains explicit prerequisite caveats |
| Upstream repo becomes unmaintained | Very low | Repo is by Obsidian CEO, high-profile, actively maintained |

## Important Note

This is a **crosscheck note**, not an installation of the upstream repo. SCAFFOLD does not clone or copy `kepano/obsidian-skills` into its workspace. The purpose is to compare practices and adopt knowledge selectively. The upstream repository is referenced as a source and may be consulted for authoritative syntax details.

## Source

- *Source:* https://github.com/kepano/obsidian-skills (README and skill files as of 2026-05-01)
- *License:* MIT
- *Date retrieved:* 2026-05-01

## Related Notes

- [[OBSIDIAN_OPENCODE_SECOND_BRAIN]] — SCAFFOLD Obsidian/OpenCode Second Brain operational guide
- [[obsidian-cli-quickref]] — Companion quick reference for Obsidian CLI commands
- [[LLM_WIKI_TEMPLATE]] — Template for creating LLM Wiki notes
