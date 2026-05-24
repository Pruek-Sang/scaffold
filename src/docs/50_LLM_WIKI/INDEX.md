# SCAFFOLD LLM Wiki Index

This folder is the agent-facing knowledge layer for SCAFFOLD. Use it with the Obsidian vault at `src/docs/`.

## Start Here

1. `CONTEXT_ROUTER.md`
2. `AGENT_CONTEXT_RECEIPT_CONTRACT.md`
3. `AGENT_GRAPH_TOOLING.md`
4. `BIM_NATIVE_CONTEXT_INDEX.md`
5. `generated/scaffold_docs_graph_index.md`

## Generated Graph Artifacts

- `generated/scaffold_docs_graph.json`
- `generated/scaffold_docs_graph.mmd`
- `generated/scaffold_docs_graph_index.md`

## Agent Graph Tooling

- `AGENT_GRAPH_TOOLING.md` explains the deterministic docs graph, CodeGraph, Graphify, MCP setup, and the required context workflow for Cipher, Antigravity, Codex, and reviewers.

Regenerate:

```powershell
py -3 scratch/context_graph/generate_scaffold_docs_graph.py
```

## Operating Contracts

- `gpt-reviewer-operating-contract.md`
- `claude-opus-operating-contract.md`
- `frontend-review-guidelines.md`
- `ecc-to-scaffold-workflows.md`
- `jcode-runtime-adapter.md`
- `repomix-context-packer.md`
- `matt-pocock-skill-selection.md`

## Rule

Agents must use `CONTEXT_ROUTER.md` and produce a receipt from `AGENT_CONTEXT_RECEIPT_CONTRACT.md` before implementation.
