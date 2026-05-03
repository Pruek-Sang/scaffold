---
title: "jcode Runtime Adapter — SCAFFOLD Policy"
created: "2026-05-01"
updated: "2026-05-01"
status: reviewed
type: llm-wiki
tags: [llm-wiki, jcode, advisor, opencode, runtime]
source: "https://github.com/1jehuang/jcode (README as of 2026-05-01, branch master)"
author: "DeepSeek Coder (Documentation Specialist)"
version: 1
chunkable: true
importance: core
---

# jcode Runtime Adapter — SCAFFOLD Policy

> jcode is a second-opinion advisor for code queries and semantic memory.
> SCAFFOLD uses it as an **optional L3 advisor** — NOT as a replacement for GSD, review gates, or DeepSeek implementation.

## Source Repository

| Attribute | Value |
|-----------|-------|
| Repository | https://github.com/1jehuang/jcode |
| License | MIT |
| Branch | `master` |
| Command names | `jcode`, `jcode run`, `jcode serve`, `jcode connect` |

## Installation

### Windows (PowerShell)

```powershell
# Run in an elevated PowerShell (Admin) or user scope
irm https://raw.githubusercontent.com/1jehuang/jcode/master/scripts/install.ps1 | iex
```

### macOS / Linux

```bash
curl -fsSL https://raw.githubusercontent.com/1jehuang/jcode/master/scripts/install.sh | sh
```

## Prerequisite Caveat

**jcode is NOT currently installed on this machine (verified 2026-05-01).** The SCAFFOLD wrapper (`scratch/invoke_jcode_advisor.ps1`) gracefully reports the missing prerequisite and exits with the install command. It does NOT auto-install.

> If you install jcode in the future, all commands below become usable. Run `jcode --help` after install for the authoritative syntax — this doc is sourced from the upstream README and may age.

## Verified Commands (from upstream README, master branch)

### Check if installed

```powershell
Get-Command jcode -ErrorAction SilentlyContinue
```

### Run a prompt

```powershell
jcode run "Your prompt here"
```

### Serve (web UI mode)

```powershell
jcode serve
```

### Connect to a running agent session

```powershell
jcode connect
```

### Provider login

```powershell
jcode login --provider copilot    # GitHub Copilot
jcode login --provider gemini     # Google Gemini
jcode login --provider openai     # OpenAI
jcode login --provider claude     # Anthropic Claude
```

### Browser capabilities

```powershell
jcode browser status
jcode browser setup
```

## MCP Configuration

jcode supports MCP servers via config files. These are checked in order:

1. `~/.jcode/mcp.json` (user-global)
2. `.jcode/mcp.json` (project-local)

## SCAFFOLD Wrapper

`scratch/invoke_jcode_advisor.ps1` wraps `jcode run` with:

- **Mandatory `-Prompt`** parameter — the query to send
- **Automatic detection** of jcode on PATH
- **Non-zero exit** with readable error if jcode is missing
- **Timeout** control (default 180s, range 10..1800)
- **`-InstallHint`** switch to print the install command without attempting invocation

### Usage examples

```powershell
# Standard call (fails gracefully if jcode missing)
.\scratch\invoke_jcode_advisor.ps1 -Prompt "Review this architecture for ..."

# Dry-run to see the install hint only
.\scratch\invoke_jcode_advisor.ps1 -Prompt "" -InstallHint
```

## Integration with Agent OS

The jcode adapter is the **L3 Runtime Adapter** for second-opinion code queries:

1. **Cipher** is uncertain about an approach
2. **Cipher** invokes `invoke_jcode_advisor.ps1`
3. **jcode** returns analysis as advisor
4. **Cipher** treats result as second opinion, NOT authoritative
5. **GSD + review gates** still apply

## Security Notes

- jcode requires provider login tokens stored locally — SCAFFOLD does NOT manage these
- The wrapper does NOT capture or transmit tokens
- If jcode is not installed, the wrapper exits cleanly with no side effects

## Source

- *Source:* https://github.com/1jehuang/jcode (README, branch master)
- *License:* MIT
- *Date retrieved:* 2026-05-01

## Related Notes

- [[SECOND_BRAIN_AGENT_OS]] — Agent OS master operating model
- [[repomix-context-packer]] — Repomix context packer policy
