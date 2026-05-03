---
title: "Obsidian CLI Quick Reference"
created: "2026-05-01"
updated: "2026-05-01"
status: reviewed
type: llm-wiki
tags: [llm-wiki, obsidian, cli, opencode]
source: "https://github.com/kepano/obsidian-skills (obsidian-cli skill)"
author: "Cipher + DeepSeek"
version: 1
chunkable: true
importance: medium
---

# Obsidian CLI Quick Reference

> Quick reference for the `obsidian` CLI tool. Use these commands to interact with a running Obsidian instance from the terminal. All commands require the Obsidian desktop application to be **open** and the Obsidian CLI to be installed and configured on the system.

## Prerequisite Caveat

**These commands only work if both conditions are met:**
1. Obsidian desktop application is **running** (the CLI communicates via a running instance).
2. The `obsidian` CLI binary is **installed and available** on your PATH.

If either condition is false, **do not attempt to use these commands**. Instead, perform file operations directly on the vault at `src/docs/` using standard file I/O.

> *Verify against the [Obsidian CLI documentation](https://help.obsidian.md/cli) and the installed local CLI (`obsidian help`) before executing any command. The syntax documented here is sourced from the upstream repo and may differ from your installed version.*

## General Syntax

```
obsidian <command> [parameters] [flags]
```

- **Parameters** take a value with `=` (e.g., `name="My Note"`)
- **Flags** are boolean switches with no value (e.g., `silent`, `overwrite`)
- Quote values that contain spaces: `name="My Note"`
- Use `\n` for newlines, `\t` for tabs in multiline content

## Safe Operations (Read-Only)

These operations read vault content without making changes:

```powershell
# Read a note
obsidian read file="Note Name"

# Search notes
obsidian search query="search term" limit=10

# List tags sorted by count
obsidian tags sort=count counts

# List backlinks for a note
obsidian backlinks file="Note Name"

# Read today's daily note
obsidian daily:read
```

## Safe Operations (Write Within Scope)

These operations create or modify content within `src/docs/` only. The vault root is `src/docs/`.

```powershell
# Create a new note
obsidian create name="New Note" content="# Hello" template="Template" silent

# Append content to an existing note
obsidian append file="Note Name" content="New line"

# Set a property on a note
obsidian property:set name="status" value="done" file="Note Name"

# Append a task to today's daily note
obsidian daily:append content="- [ ] New task"
```

## Forbidden Operations

The following operations are **not permitted** for automated agents:

| Operation | Reason |
|-----------|--------|
| Writing outside `src/docs/` | Violates AGENTS.md file placement policy |
| Touching `.env` or config files | Would expose or modify secrets/configuration |
| Bulk delete or rename notes without explicit user approval | Destructive; no undo for automated changes |
| Installing Obsidian community plugins | Requires user consent; plugins modify Obsidian behavior |
| Running `obsidian plugin:reload` or developer commands | Plugin/theme development is out of agent scope |
| Running `obsidian eval` with custom JavaScript | Arbitrary code execution risk |

## Vault Targeting

By default, commands target the most recently focused vault. To target a specific vault, pass `vault=<name>` as the first parameter. The exact vault name is the folder name as shown in Obsidian's vault switcher. For the SCAFFOLD workspace the vault root is `src/docs/`, but the vault name in Obsidian may differ (e.g., `SCAFFOLD` or `docs`).

```powershell
obsidian vault=SCAFFOLD read file="Note Name"
obsidian vault=SCAFFOLD search query="llm-wiki" limit=5
```

> **Verify the vault name** by running `obsidian help` or checking Obsidian's vault switcher before executing. The example uses `vault=SCAFFOLD` as a convention — your installed vault name may vary.

## Copy to Clipboard

Append `--copy` to any command to copy output to clipboard (useful for piping results):

```powershell
obsidian search query="llm-wiki" --copy
```

## Full Reference

For the complete, authoritative command reference:

- Official docs: https://help.obsidian.md/cli
- Upstream skill: https://github.com/kepano/obsidian-skills/blob/main/skills/obsidian-cli/SKILL.md
- Local help: `obsidian help` (must have CLI installed)

## Related Notes

- [[obsidian-skills-crosscheck-2026-05-01]] — Crosscheck analysis of upstream obsidian-skills
- [[OBSIDIAN_OPENCODE_SECOND_BRAIN]] — SCAFFOLD Obsidian/OpenCode operational guide
