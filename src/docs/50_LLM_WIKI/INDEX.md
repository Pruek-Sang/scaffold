# SCAFFOLD LLM Wiki Index

This folder is the agent-facing knowledge layer for SCAFFOLD. Use it with the Obsidian vault at `src/docs/`.

## Start Here

**RF05 / MUJI** · [บอร์ดปัจจุบัน](../outputs/ACTIVE_RELAY_BOARD.md#muji-relay) → [แผน CP0–CP13](../outputs/muji-relay/IMPLEMENT_PLAN.md) → [แชทและมติ](../outputs/muji-relay/CHAT_EVIDENCE.md) → [หลักฐานราคา CP5](../outputs/muji-relay/cp5/CP5_PRICE_REVIEW.md) · [วิธีสร้างดัชนีปัจจุบัน](AGENT_GRAPH_TOOLING.md#rf05-refresh)

- `CAD_DOCUMENT_SKILL_ROUTING.md`: links from AGENTS to relevant skills, self-review
  and canonical-worktree graph/RAG refresh requirements.
- `../policies/INGECAD_066_REFERENCE_POLICY.md`: pinned source-only follow-up,
  separate from current IngeTrazo/CAD closure and LOD350 proof.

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

## Third-Party CAD Reference

- `src/docs/policies/THIRD_PARTY_2D_REFERENCE_POLICY.md`: pinned IngeTrazo 2D source, sheets, license and unit boundaries.
- `src/docs/outputs/REPOSITORY_SYNC_AND_INGETRAZO_20261004.md`: primary/worktree synchronization evidence and current acceptance limits.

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
