# Agent Context RAG Lite

Local context retrieval for Cipher, Antigravity, and Codex when working on
SCAFFOLD. This is not product RAG and does not touch Neon, Cloud Run, backend
runtime code, or `src/ai`.

## Purpose

Use this tool to retrieve the most relevant documentation chunks before an
agent plans or edits. It complements the existing tools:

| Tool | Use |
|---|---|
| Graphify | Route through document/topic relationships. |
| Agent Context RAG Lite | Retrieve task-specific doc excerpts. |
| CodeGraph | Inspect source-code symbols, callers, and impact radius. |

## Build

```powershell
py -3 scratch/agent_context_rag/build_index.py
```

Generated files are written to `scratch/agent_context_rag/index/` and should
not be committed.

## Query

```powershell
py -3 scratch/agent_context_rag/query_index.py "post deploy live file open no fake regression"
```

Useful options:

```powershell
py -3 scratch/agent_context_rag/query_index.py "A6 A7 C4 X3 geometry source data" --top-k 12 --budget 5000
py -3 scratch/agent_context_rag/query_index.py "RAG google embedding pgvector citation" --json
```

## Required Agent Prompt

```text
Before planning/editing:
1. Run Graphify for graph routing.
2. Run py -3 scratch/agent_context_rag/query_index.py "<task>" for context chunks.
3. Run CodeGraph for code impact if code will change.
4. Produce CONTEXT_RECEIPT:
   - Graphify queries run
   - Agent Context RAG chunk_ids/source paths read
   - CodeGraph symbols inspected
   - requirements extracted
   - files planned to edit
If CONTEXT_RECEIPT is missing, do not proceed.
```

## Corpus

Configured in `sources.json`. Current default includes:

- `AGENTS.md`
- `.planning/**/*.md|json|yaml|yml`
- `src/docs/**/*.md|txt|json|yaml|yml`

Generated graph output, acceptance-run artifacts, binary docs, and archives are
excluded to keep retrieval focused and fast.

## Notes

- This is a pure-Python BM25-style retriever with Thai character n-gram support.
- It is designed to be small and safe for the local workstation.
- It does not embed secrets and does not call external APIs.
