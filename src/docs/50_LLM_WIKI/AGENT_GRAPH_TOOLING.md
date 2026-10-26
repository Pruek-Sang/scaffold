# Agent Graph Tooling

## Canonical Phase28I Refresh - 2026-10-13

Use D:/Linux_Work/SCAFFOLD_canvas_detail for current work. The latest indices
replace older caches at the same canonical paths; there is only one current
graph entry point per tool. Historical reports are not alternate current graphs.
Read CAD_DOCUMENT_SKILL_ROUTING.md from AGENTS.
Run codegraph status/sync after edits; build docs graph/Graphify/BM25 after
final document edits, and check source hashes rather than timestamps alone.
Local agent BM25 is scratch/agent_context_rag/index/bm25_index.json; it is not
the deployed product RAG. Do not synchronize production embeddings/DB here.

IngeCAD v0.6.6 has a separate pinned source-only reference and policy;
no runtime imports and no automatic LOD350 or CAD acceptance claim.

Purpose: give Cipher, Antigravity, Codex, and reviewers the same local context map before they answer, plan, or edit. This is agent accuracy infrastructure, not a SCAFFOLD product feature.

## Installed Layers

| Layer | Current Status | Main Use |
|---|---|---|
| Deterministic docs graph | Active | Fast routing across BIM Native, reference, testing, governance, and LLM Wiki docs without LLM cost. |
| Context Router + Receipt | Active | Forces agents to state what they read, what code they inspected, and what evidence supports their answer. |
| CodeGraph CLI | Active | Code impact, affected tests, callers/callees, and task context before code edits. |
| CodeGraph MCP for Codex | Configured | Lets Codex use CodeGraph after Codex reloads the MCP config. |
| CodeGraph MCP for Cipher / OpenCode | Configured | Lets Cipher query CodeGraph through OpenCode after OpenCode reloads config. |
| Graphify for Antigravity | Installed and seeded | Richer Markdown/wiki graph workflow when Antigravity needs semantic graph navigation. |
| GitNexus | Not active | Keep as future option; do not rely on it until local CLI/MCP behavior is stable. |

## Generated Docs Graph

Files:

- `src/docs/50_LLM_WIKI/generated/scaffold_docs_graph.json`
- `src/docs/50_LLM_WIKI/generated/scaffold_docs_graph.mmd`
- `src/docs/50_LLM_WIKI/generated/scaffold_docs_graph_index.md`

Source script:

- `scratch/context_graph/generate_scaffold_docs_graph.py`

Regenerate:

```powershell
py -3 scratch/context_graph/generate_scaffold_docs_graph.py
```

The graph is deterministic and does not call any model or external API. It scans `src/docs/` recursively for:

- `.md`
- `.txt`
- `.pdf`

Markdown and text files are indexed by headings, filenames, references, and keyword topics. PDF files are indexed as metadata nodes by filename/path/size only, so large price-list PDFs do not slow down the bootstrap by text extraction.

Generated files under `src/docs/50_LLM_WIKI/generated/` are skipped to avoid self-referential graph noise.

## CodeGraph

### Current Checkout - Authoritative Root

Current source is D:/Linux_Work/SCAFFOLD_canvas_detail, including dirty files,
not HEAD alone. D:/Linux_Work/SCAFFOLD is a different checkout: its old index
must not answer current Phase28I questions. Do not copy a SQLite CodeGraph
database or document graph between different roots and relabel it current.
The root index can include vendor references and destination-only preserved
files. Git ignore rules exclude `.tmp/`, `scratch/local-tools/`, raw temporary
upstream clones and `scratch/checkout-sync-*/` backups so package/backup sources
do not inflate the root graph.

2026-10-27 discovery: incremental sync reported up-to-date but could not find
the new CI helper `audit_reports`. Full index then exposed4418generated
dependency/cache files under scratch/tooling in the graph. Root .gitignore
now excludes scratch/tooling/ only; scratch/ci/ remains included. Full re-index
is required after this correction; verify the symbol AND zero indexed tooling
files,not just the status message. The first polluted index was stopped as an
owned process and is not an accepted current graph. No tooling files deleted.

Use the separate pinned IngeTrazo index for upstream-only queries:

```powershell
Set-Location -LiteralPath D:\Linux_Work\SCAFFOLD_canvas_detail
codegraph index . --force --quiet
codegraph status .
codegraph index src/shared/third_party/ingetrazo_2d/upstream --force --quiet
codegraph query Composicion -p src/shared/third_party/ingetrazo_2d/upstream
```

See `src/docs/policies/THIRD_PARTY_2D_REFERENCE_POLICY.md` for scope/license.
The2026-10-04 repository-sync report is historical evidence only.
CodeGraph and deterministic Graphify seed generation are navigation aids,
not CAD, formula, live or native acceptance verdicts.

CLI install:

```powershell
npm install -g @colbymchenry/codegraph
```

Local repo index:

```powershell
Set-Location -LiteralPath D:\Linux_Work\SCAFFOLD_canvas_detail
codegraph init .
codegraph status .
codegraph sync .
```

Useful commands:

```powershell
codegraph context "Brief to document export pipeline" -p D:\Linux_Work\SCAFFOLD_canvas_detail -n 30 -c 5
codegraph affected src/backend/app/services/exports.py -p D:\Linux_Work\SCAFFOLD_canvas_detail --json
codegraph query "ExportService" -p D:\Linux_Work\SCAFFOLD_canvas_detail
```

Codex MCP config:

```toml
[mcp_servers.codegraph]
command = "codegraph"
args = ["serve", "--mcp"]
```

This is written in `C:\Users\Welcome\.codex\config.toml`. Restart or reload Codex before expecting the MCP server to appear as a callable tool.

Cipher / OpenCode MCP config:

```json
{
  "mcp": {
    "codegraph": {
      "type": "local",
      "command": ["codegraph", "serve", "--mcp"],
      "enabled": true
    }
  }
}
```

This is written in `C:\Users\Welcome\.config\opencode\opencode.json`. Restart or reload OpenCode/Cipher before expecting the MCP server to appear.

## Graphify

Antigravity integration was installed with:

```powershell
graphify antigravity install
```

Repo files:

- `.agents/rules/graphify.md`
- `.agents/workflows/graphify.md`

Global skill:

- `C:\Users\Welcome\.agents\skills\graphify\SKILL.md`

Antigravity can use the `/graphify .` workflow. If a model-backed Graphify run is enabled, keep cost and local model quality in mind. For normal SCAFFOLD routing, prefer the deterministic graph first because it is complete, cheap, and repeatable.

Seeded no-LLM Graphify files:

- `graphify-out/graph.json`
- `graphify-out/GRAPH_REPORT.md`
- `graphify-out/wiki/index.md`

These are generated from `src/docs/50_LLM_WIKI/generated/scaffold_docs_graph.json` by:

```powershell
py -3 scratch/context_graph/generate_graphify_out_from_docs_graph.py
```

Windows wrapper if `graphify` is not in PATH:

```powershell
powershell -ExecutionPolicy Bypass -File scratch/context_graph/invoke_graphify.ps1 --help
powershell -ExecutionPolicy Bypass -File scratch/context_graph/invoke_graphify.ps1 query "post deploy evidence"
```

Installed Python package:

```powershell
py -3 -m pip show graphifyy
```

## Required Agent Flow

First verify the tool's project/root equals the canonical worktree. If an MCP
server is attached to another checkout, use the explicit-root CLI instead.
The docs graph JSON root and BM25 root/source hashes must agree with the task.
Regenerate in place; do not retain old graphs as an equal-priority entry point.

Before answering or implementing non-trivial SCAFFOLD work:

1. Read `src/docs/50_LLM_WIKI/INDEX.md`.
2. Pick the relevant route from `src/docs/50_LLM_WIKI/CONTEXT_ROUTER.md`.
3. Inspect the generated graph index for related docs.
4. Use CodeGraph for code impact if runtime code may be touched.
5. Produce a context receipt using `src/docs/50_LLM_WIKI/AGENT_CONTEXT_RECEIPT_CONTRACT.md`.
6. Only then answer, plan, or edit.

## Bootstrap Command

Run this when the graph or index may be stale:

```powershell
powershell -ExecutionPolicy Bypass -File scratch/context_graph/run_agent_context_bootstrap.ps1
```

The script regenerates the deterministic docs graph, verifies Track B acceptance-contract docs are included, syncs CodeGraph if available, and prints the start files agents should read.

## Local Cache Policy

These are local graph caches and should not be staged:

- `.codegraph/`
- `.gitnexus/`
- `graphify-out/`

They are ignored by `.gitignore`.

## Truthfulness Boundary

Graph tools improve retrieval and impact analysis, but they are not acceptance proof. For product claims, agents still need real tests, live evidence, file-open artifacts, review packets, or CI/CD run logs as required by the relevant contract.
