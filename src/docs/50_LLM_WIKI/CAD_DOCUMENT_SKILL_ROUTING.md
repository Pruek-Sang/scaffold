# CAD And Document Skill Routing

Entry point: [AGENTS.md](../../../AGENTS.md). Read its current authority and
the active Phase28I plan before loading a skill. Skill defaults do not override
SCAFFOLD source models, business formulas, file placement or acceptance contracts.

Canonical worktree: D:/Linux_Work/SCAFFOLD_canvas_detail. Do not mistake an
index of D:/Linux_Work/SCAFFOLD for an index of this dirty worktree.

Verify the actual graph target before trusting symbol results. On2026-11-06,
MCP returned a949file index/stale line4030 while canonical CLI status showed
2599files and current cad_truth_gate.py function line5815. A successful CLI
sync does not retarget an already running MCP server. Use
`codegraph status D:/Linux_Work/SCAFFOLD_canvas_detail` and an explicit
`--path D:/Linux_Work/SCAFFOLD_canvas_detail` for CLI query/context. Exact
symbol queries can rank historical scratch copies first:retain only the
intended src/backend path and confirm against the current file before editing.
Do not delete historical evidence or relabel an old graph as current.

## Required Skills By Task

| Task | Skill entry point | Required application |
|---|---|---|
|CAD/DXF/scale/native quality|[scaffold-cad-quality-gate](C:/Users/Welcome/.config/opencode/skills/scaffold-cad-quality-gate/SKILL.md)|25-row evidence matrix; actual dimensions/viewport/scale-bar; no parser-only PASS|
|Code/document relationships|[graphify-windows](C:/Users/Welcome/.agents/skills/graphify/SKILL.md)|Use local deterministic graph and canonical CodeGraph; topology is navigation, not runtime proof|
|Canvas/frontend/domain|[aether-scaffold](C:/Users/Welcome/.codex/skills/aether-scaffold/SKILL.md)|Frozen BIM objects and run identity; verify repo stack instead of stale skill defaults|
|PDF inspection/rendering|[pdf](C:/Users/Welcome/.codex/plugins/cache/openai-primary-runtime/pdf/26.1112.11217/skills/pdf/SKILL.md)|Read logical values AND inspect plotted pages, physical scale, clipping and glyphs|
|XLSX/formula inspection|[spreadsheets](C:/Users/Welcome/.codex/plugins/cache/openai-primary-runtime/spreadsheets/26.1112.11217/skills/spreadsheets/SKILL.md)|Distinguish formulas/cached results; source totals, rounding, phase cells and print layout; do not replace existing generator framework|
|UI/live verification|[webapp-testing](C:/Users/Welcome/.agents/skills/webapp-testing/SKILL.md)|Use existing Playwright/live contracts; same downloaded bytes and user isolation, no mocked live acceptance|
|Native AutoCAD UI|[computer-use](C:/Users/Welcome/.codex/plugins/cache/openai-bundled/computer-use/26.1106.51428/skills/computer-use/SKILL.md)|Read runtime guidance before UI control; native open/plot alone is not engineering acceptance|
|New UI visual direction only|[awesome-design-md](C:/Users/Welcome/.codex/skills/awesome-design-md/SKILL.md)|Conditional, no unrelated redesign during CAD closure; domain rules above inspiration|

Read the applicable SKILL.md and its required references, not only its name.
PDF/XLSX links re-resolved to installed26.1112.11217versions2026-11-13.
Computer-use re-resolved to installed26.1106.51428.
Earlier26.1025/26.1023versions are historical.After plugin version changes
re-resolve them and verify every required file, not only a version string.
Unavailable skills must be reported, not silently claimed as read.

## Continuation And Review

For the17Oct web PDF incident, read
`src/docs/outputs/PHASE28I_WEB_PDF_INCIDENT_20261018.md`: fresh local all-PDF
paint/download controls are not historical incident or Cloud acceptance.
The actual post-deploy command guards remain RED. Use real production-built
assets, measured canvas repaint and same-byte download, not Blob readiness alone.

Latest human instruction2026-10-13: Artesia runs tests and self-review; no
Claude, GLM, separate ChatGPT reviewer or subagent dispatch. This supersedes
older external-review routing for this work, not acceptance evidence itself.
Retain the review packet and strict local/cloud/native/live/human gates.

1. Read AGENTS, active SPEC/CONTEXT/PLAN, ROADMAP/STATE and current human decisions.
2. Read [Context Router](CONTEXT_ROUTER.md) and [graph instructions](AGENT_GRAPH_TOOLING.md).
3. Refresh stale CodeGraph, docs graph and agent BM25; inspect impact and exact source.
4. Read applicable skills and linked IngeTrazo/IngeCAD policies before adapting patterns.
5. Bind test and image evidence to exact code/source/export hashes. Never relabel
   older snapshots as current or missing source as verified.

Vault checkpoints are append-only: capture current byte length and SHA256 before
editing, anchor on unique complete EOF context rather than a repeated closing
sentence, then verify the entire old-byte prefix exactly. If the guard fails,
inspect the diff and move ONLY the agent's new section; restore the captured
preimage hash before reappending. Never overwrite or reconstruct user comments.

## Second Brain And Local Retrieval

Canonical knowledge lives in src/docs, linked from AGENTS and this index.
The human review vault is C:/Users/Welcome/Documents/Obsidian Vault; its comments
and embedded reference images still need direct rereading before planning.
Local BM25 indexes agent documents, not production RAG or image interpretation.
External vault backlinks are navigation only; they do not ingest all comments.

Refresh with the existing scripts, on this canonical worktree:

```powershell
codegraph sync .
.\scratch\tooling\phase28i-checks\Scripts\python.exe scratch/context_graph/generate_scaffold_docs_graph.py
.\scratch\tooling\phase28i-checks\Scripts\python.exe scratch/context_graph/generate_graphify_out_from_docs_graph.py
.\scratch\tooling\phase28i-checks\Scripts\python.exe scratch/agent_context_rag/build_index.py
.\scratch\tooling\phase28i-checks\Scripts\python.exe scratch/agent_context_rag/verify_freshness.py
```

Check codegraph status for zero pending changes, verify BM25 source hashes,
and query a newly added requirement. Regeneration is not a CAD regression PASS.
