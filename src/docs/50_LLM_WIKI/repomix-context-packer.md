---
title: "Repomix Context Packer — SCAFFOLD Policy"
created: "2026-05-01"
updated: "2026-05-01"
status: reviewed
type: llm-wiki
tags: [llm-wiki, repomix, context, pipeline, opencode]
source: "https://github.com/yamadashy/repomix (README, CLI docs as of 2026-05-01)"
author: "DeepSeek Coder (Documentation Specialist)"
version: 1
chunkable: true
importance: core
---

# Repomix Context Packer — SCAFFOLD Policy

> Repomix packs a repository (or subset) into a single file for LLM consumption.
> SCAFFOLD uses it as the **primary context-packaging layer** — before dispatching complex tasks to DeepSeek or other agents.

## Source Repository

| Attribute | Value |
|-----------|-------|
| Repository | https://github.com/yamadashy/repomix |
| License | MIT |
| Current version | 1.14.0 (verified 2026-05-01) |
| Invocation | `npx repomix@latest` (no install needed if Node.js + npx on PATH) |

## SCAFFOLD Policy

### 1. Default Output Location

All repomix outputs go to `scratch/` by default. This preserves separation between generated context files and permanent source/docs.

| Parameter | Default |
|-----------|---------|
| Output path | `scratch/repomix-output.xml` |
| Style | `xml` (best for LLM ingestion) |

### 2. Security Checks — MANDATORY

**NEVER use `--no-security-check`.** Repomix has built-in Secretlint-based security scanning. Always allow it to run. If files trigger security warnings, investigate manually — do not bypass.

### 3. Compression

Use `--compress` by default for token saving. This uses Tree-sitter-based code compression (removes whitespace, shortens identifiers where safe). Output token count is reported in the footer.

### 4. Output Styles

| Style | Use Case | Default |
|-------|----------|---------|
| `xml` | Best for LLM structured ingestion | ✅ Default |
| `markdown` | Human readability, documentation | When human review needed |
| `json` | Programmatic consumption, pipelines | For CI/CD pipelines |
| `plain` | Minimal token usage | Debug only |

### 5. Stdout Mode

Use `--stdout` for piping into another command or capturing without a file:

```powershell
npx repomix@latest --stdout --style markdown | Set-Content scratch/pipe-output.md
```

### 6. MCP Mode (Future Path)

Repomix supports `--mcp` mode for running as an MCP server. This is **NOT yet SCAFFOLD's standard** — revisit when `src/ai/mcp/` is operational.

## Verified Commands

### Basic: Pack whole repo

```powershell
npx repomix@latest --style xml --compress
```

### With specific output path

```powershell
npx repomix@latest --style xml --compress --output scratch/repomix-context.xml
```

### Include only specific paths (comma-separated)

```powershell
npx repomix@latest --include "src/**,AGENTS.md" --style xml --compress --output scratch/repomix-context.xml
```

### Exclude patterns

```powershell
npx repomix@latest --ignore "**/*.log,**/node_modules" --style xml --output scratch/repomix-context.xml
```

### Split output for large repos (max lines per file)

```powershell
npx repomix@latest --style xml --compress --split-output 1000
```

### Pipe to stdout (no file)

```powershell
npx repomix@latest --stdout --style markdown
```

## SCAFFOLD Wrapper

SCAFFOLD provides a callable wrapper at `scratch/invoke_repomix_context.ps1`:

```powershell
# Basic usage
.\scratch\invoke_repomix_context.ps1

# Custom target and output
.\scratch\invoke_repomix_context.ps1 -TargetPath D:\Linux_Work\SCAFFOLD -OutputPath scratch\repomix-context.xml -Compress

# Piped to stdout
.\scratch\invoke_repomix_context.ps1 -Stdout
```

## Integration with Agent OS

The repomix context packer is the **L3 Runtime Adapter** in the Agent OS 3-layer model:

1. **Cipher** detects a complex task
2. **Cipher** invokes `invoke_repomix_context.ps1` (or manually runs npx repomix)
3. **Output file** is passed as read-only context to DeepSeek
4. **DeepSeek** uses packed context for implementation
5. **ChatGPT Reviewer** receives the same context for review

## Source

- *Source:* https://github.com/yamadashy/repomix (README, CLI docs)
- *License:* MIT
- *Date retrieved:* 2026-05-01

## Related Notes

- [[SECOND_BRAIN_AGENT_OS]] — Agent OS master operating model
- [[jcode-runtime-adapter]] — jcode callable workflow
