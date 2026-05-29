# Antigravity Compressed Docs Summary

Generated for SCAFFOLD agent context bootstrapping.

## Outputs

| Artifact | Path | Purpose |
|---|---|---|
| Docs graph JSON | `src/docs/50_LLM_WIKI/generated/scaffold_docs_graph.json` | Deterministic docs/topic/route graph |
| Docs graph Mermaid | `src/docs/50_LLM_WIKI/generated/scaffold_docs_graph.mmd` | Visual graph for Obsidian/preview |
| Docs graph index | `src/docs/50_LLM_WIKI/generated/scaffold_docs_graph_index.md` | Human-readable graph index |
| Graphify adapter | `graphify-out/graph.json` | Graphify-compatible query/path/explain input |
| BM25 chunks | `scratch/agent_context_rag/index/bm25_index.json` | Local chunk retrieval index |
| Bootstrap prompt | `scratch/agent_context_rag/context_packs/ANTIGRAVITY_CONTEXT_BOOTSTRAP.md` | What Antigravity must read/run first |

## Build Stats

- Graph: 206 nodes, 2250 edges.
- Chunk index: 239 files, 7146 chunks, 3172465 terms.
- PDF support: enabled with capped extraction when `pypdf` is available.

## Prebuilt Context Packs

| Pack | Path | Use |
|---|---|---|
| Track B / Post-deploy | `scratch/agent_context_rag/context_packs/antigravity_track_b_post_deploy_context_pack.md` | Live/post-test/DoD/no-fake acceptance work |
| DXF / Geometry | `scratch/agent_context_rag/context_packs/antigravity_dxf_geometry_context_pack.md` | DXF composition v2, source-data, preliminary geometry guard |
| BIM Native / Documents | `scratch/agent_context_rag/context_packs/antigravity_bim_native_document_context_pack.md` | BIM native documents, generator/source-of-truth coverage |

## Required Antigravity Instruction

```text
Before planning or editing, read:
1. scratch/agent_context_rag/context_packs/ANTIGRAVITY_CONTEXT_BOOTSTRAP.md
2. The relevant prebuilt context pack(s)
3. A fresh dynamic query from:
   py -3 scratch/agent_context_rag/query_index.py "<exact task>" --top-k 16 --budget 9000
4. Graph route from:
   powershell -ExecutionPolicy Bypass -File scratch/context_graph/invoke_graphify.ps1 query "<task>" --budget 1600

Then return CONTEXT_RECEIPT with graph queries, chunk_ids, source paths, requirements extracted, CodeGraph symbols (if code changes), files planned, and regression guard.
```
