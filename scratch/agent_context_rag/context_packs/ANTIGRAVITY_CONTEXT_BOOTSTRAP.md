# Antigravity Context Bootstrap

Use this before planning, editing, reviewing, or reporting SCAFFOLD work.

## Required Reads

1. Graph route:

```powershell
powershell -ExecutionPolicy Bypass -File scratch/context_graph/invoke_graphify.ps1 query "post deploy evidence live file open Track B" --budget 1600
powershell -ExecutionPolicy Bypass -File scratch/context_graph/invoke_graphify.ps1 query "DXF composition v2 geometry source data" --budget 1600
```

2. Prebuilt context packs:

```text
scratch/agent_context_rag/context_packs/antigravity_track_b_post_deploy_context_pack.md
scratch/agent_context_rag/context_packs/antigravity_dxf_geometry_context_pack.md
scratch/agent_context_rag/context_packs/antigravity_bim_native_document_context_pack.md
```

3. Dynamic chunks for the task:

```powershell
py -3 scratch/agent_context_rag/query_index.py "<exact current task>" --top-k 16 --budget 9000
```

4. If code will change, also inspect code impact:

```text
Use CodeGraph for relevant symbols/files before editing.
```

## Context Receipt Contract

Return this before any plan or code change:

```text
CONTEXT_RECEIPT
Graphify queries run:
- ...

Context packs read:
- path + key requirements

Dynamic chunks read:
- chunk_id, source path, requirement extracted

CodeGraph inspected:
- symbol/file, finding

Files planned to edit:
- ...

Regression guard:
- existing behavior that must stay unchanged
```

## Non-Negotiable Guardrails

- Do not claim PASS from CI/CD green alone.
- Post-deploy/live acceptance must prove real artifacts and evidence.
- Do not use mock/fake acceptance.
- Do not weaken tests or skip current requirements.
- Do not use row-packed/default geometry as construction-grade proof.
- If source data is missing, record `NEEDS_DATA` / `PRELIMINARY` with owner, rationale, and unblock condition.
