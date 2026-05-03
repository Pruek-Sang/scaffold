---
title: "In-House Code Muncher Design — jcodemunch Replacement"
created: "2026-05-01"
updated: "2026-05-01"
status: draft
type: llm-wiki
tags: [llm-wiki, code-muncher, ast, mcp, design, future]
source: "SCAFFOLD internal design — no external repo reference"
author: "DeepSeek Coder (Documentation Specialist)"
version: 1
chunkable: true
importance: medium
---

# In-House Code Muncher Design — jcodemunch Replacement

> Design document for a lightweight, SCAFFOLD-native code muncher to replace external jcodemunch-MCP.
> This is a **docs-first design** — placement in `src/ai/mcp/` will only happen after document approval.

## Background

The jcodemunch-MCP tool provides AST-level code indexing for LLMs: symbol lookup, import graph, blast radius analysis, and token-saver context. Direct integration was rejected because:

1. Dependency on external MCP server (extra process, config, maintenance)
2. SCAFFOLD-specific needs (BIM domain, Python/FastAPI focus) not addressed
3. Wholesale import violates AGENTS.md file placement policy

Instead, SCAFFOLD will build an **in-house code muncher** as a lightweight, docs-first module.

## System Architecture (Future)

```
┌─────────────────────────────────────────────────────────────┐
│                     MCP Client (LLM Agent)                    │
│  sends query: "find all usages of BeamModel"                │
└────────────────────────────┬────────────────────────────────┘
                             │
                             ▼
┌─────────────────────────────────────────────────────────────┐
│               src/ai/mcp/code_muncher_server.py               │
│  MCP server exposing tools:                                  │
│  - munch_index(path) → build AST index                      │
│  - munch_symbol(name) → symbol definition + usages          │
│  - munch_import_graph(name) → imports/exports tree          │
│  - munch_blast_radius(name) → what breaks if I change this  │
│  - munch_token_saver(query) → minimal context for a task    │
└────────────────────────────┬────────────────────────────────┘
                             │
                             ▼
┌─────────────────────────────────────────────────────────────┐
│               src/ai/mcp/code_muncher_index/                  │
│  - index_cache/        → JSON-based symbol index            │
│  - import_graph.json   → serialized dependency graph        │
│  - token_contexts/     → pre-computed minimal contexts      │
└─────────────────────────────────────────────────────────────┘
```

## Component Design (Docs Only — No Code Yet)

### 1. AST Indexer (`munch_index`)

**Purpose:** Parse source files into a queryable symbol index.

| Property | Specification |
|----------|---------------|
| Parser | Python `ast` module for `.py`; Tree-sitter for `.ts`/`.js` (future) |
| Index format | JSON — one entry per symbol |
| Symbol types | Function, class, method, variable, import, export |
| Location | File path + line number + column |
| Docstring | Captured as-is for LLM context |
| Update strategy | Incremental: re-index only changed files |

**JSON index schema (v1):**

```json
{
  "symbols": {
    "BeamModel": {
      "type": "class",
      "file": "src/backend/app/models/beam.py",
      "line": 42,
      "docstring": "Represents a reinforced concrete beam section.",
      "methods": ["calculate_moment_capacity", "check_shear"],
      "imported_by": ["src/backend/app/services/beam_service.py"],
      "imports": ["BaseModel", "Field"]
    }
  }
}
```

### 2. Symbol Lookup (`munch_symbol`)

**Purpose:** Given a symbol name, return its definition + all usages.

| Input | Output |
|-------|--------|
| `symbol_name: str` | Definition block + usage locations |

**Behavior:**
- Exact match first, fuzzy fallback (case-insensitive prefix)
- Include docstring, type annotation, signature
- List all files + lines that reference this symbol

### 3. Import Graph (`munch_import_graph`)

**Purpose:** Return the dependency tree for a module or symbol.

| Input | Output |
|-------|--------|
| `file_path: str` or `symbol: str` | JSON tree of imports (inbound + outbound) |

**Behavior:**
- Depth-limited (default 2 levels) to avoid explosion
- Internal imports (within SCAFFOLD) vs external (stdlib, pip)
- Circular dependency detection

### 4. Blast Radius (`munch_blast_radius`)

**Purpose:** Answer "what breaks if I change X?"

| Input | Output |
|-------|--------|
| `symbol_or_file: str` | Report of all dependents |

**Behavior:**
- Walk import graph outward from symbol
- Show each dependent file + how it uses the symbol
- Estimate: direct dependents vs transitive dependents
- Group by impact severity (direct import → test failure → docs)

### 5. Token-Saver Query (`munch_token_saver`)

**Purpose:** Return the minimal context needed for an LLM to work on a task.

| Input | Output |
|-------|--------|
| `task_description: str` + `relevant_symbols: list[str]` | Condensed context block |

**Behavior:**
- Only include: definition + immediate imports + local usages
- Omit: docstring boilerplate, full file contents, unrelated symbols
- Token budget: target < 2000 tokens per query
- Compression: strip comments, shorten identifiers where safe

## Future Placement

After this design is approved in docs, the implementation will go to:

| Component | Path | Role |
|-----------|------|------|
| MCP server | `src/ai/mcp/code_muncher_server.py` | AI/RAG Developer |
| Index files | `src/ai/mcp/code_muncher_index/` | Generated, not committed |
| Tests | `src/ai/mcp/tests/` | QA/Test Engineer |

## Current Alternative (Before Implementation)

Until the code muncher is built, use the following as alternatives:

| Need | Alternative |
|------|-------------|
| Symbol lookup | `grep -rn "symbol_name" src/` |
| Import graph | Manual review of `import` statements |
| Blast radius | Manual + `git grep` |
| Token saver | Manual context selection + repomix with `--include` |

## Source

- *Source:* SCAFFOLD internal design — not derived from any external repo
- *Author:* DeepSeek Coder (Documentation Specialist)
- *Date created:* 2026-05-01

## Related Notes

- [[SECOND_BRAIN_AGENT_OS]] — Agent OS master operating model
- [[repomix-context-packer]] — Repomix context packer (current alternative)
