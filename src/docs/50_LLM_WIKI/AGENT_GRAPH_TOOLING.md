# Agent Graph Tooling

## RF05 · 18 December 2026

Use `S:\Linux_Work\SCAFFOLD_canvas_detail` and the files in this checkout. Start with the [relay board](../outputs/ACTIVE_RELAY_BOARD.md#muji-relay), [owner statements](../outputs/muji-relay/CHAT_EVIDENCE.md), [decisions](../outputs/muji-relay/DECISIONS.md) and [implementation plan](../outputs/muji-relay/IMPLEMENT_PLAN.md). Read [CP5 evidence](../outputs/muji-relay/cp5/CP5_PRICE_REVIEW.md) with its saved Run IDs and source hashes. Keep the active checkpoint in `owner_handoff.implementation_review`.

Read CAD_DOCUMENT_SKILL_ROUTING.md from AGENTS. Use CodeGraph for changes to source code. For document edits refresh Docs Graph, Graphify and the local BM25 index after editing. Check the root and source hashes. Keep production embeddings and databases separate. IngeCAD v0.6.6 remains a pinned source-only reference with no automatic LOD350 or CAD acceptance.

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

<a id="rf05-refresh"></a>
### RF05 refresh

The [source list](../../../scratch/agent_context_rag/sources.json) contains three ordered routes for owner decisions, CP5 evidence and the original plans. The command below loads the project generator with those routes. Run the entire block from this checkout. It replaces the three document indexes locally and calls no model. Stop on an error.

- Keep Markdown and text under `src/docs` and include the root and CP0 files named by the routes. Use metadata for PDFs and the named JSON and CSV files in the graph. Search the price extract and fixed Run rows in BM25. Open the historical CSV directly so its old prices do not compete in text search.
- Exclude generated files and ten superseded October–November 2026 native CAD, DXF and GCS review notes listed by pattern in `exclude_name_patterns`. The exclusions apply only to discovery. Preserve source reports, referenced checkpoints, root-cause analyses, DXF export references and December RF05 evidence. Match whole filenames to prevent unrelated handoffs from linking to `HANDOFF.md`.
- Keep one copy of each of seven byte-identical legacy specifications under `BIM native Series`. The discovery list suppresses nine alternate names verified by SHA-256 on 18 December 2026. Recompare the files and remove the exclusion for any copy that becomes distinct. Original paths remain available for citations.
- A standalone run of the legacy generator or bootstrap uses the unfiltered defaults. Reapply this block after any such run. Check the active routes and the exact file paths in the [index](generated/scaffold_docs_graph_index.md).

```powershell
Set-Location -LiteralPath 'S:\Linux_Work\SCAFFOLD_canvas_detail'
@'
import json, re, sys
sys.path.insert(0, 'scratch/context_graph')
import generate_scaffold_docs_graph as g
cfg = json.loads((g.ROOT/'scratch/agent_context_rag/sources.json').read_text(encoding='utf-8'))
routes = cfg['docs_graph_routes']
g.ROUTE_SEEDS.update(routes)
skip = re.compile('|'.join(cfg['exclude_name_patterns']), re.I)
docs = {d.rel: d for d in g.iter_docs() if not skip.search(d.rel)}
extra = sorted({p for paths in routes.values() for p in paths} - docs.keys())
for rel in extra:
    p = g.ROOT / rel
    text = p.read_text(encoding='utf-8-sig') if p.suffix == '.md' else ''
    heads = g.extract_headings(text)[:30]
    docs[rel] = g.DocFile(p, rel, 'rf05', 'RF05', next(iter(heads), p.name), heads, text)
g.iter_docs = docs.values
graph = g.build_graph()
by_id = {g.node_id('doc', d.rel): d for d in docs.values()}
def relevant(e):
    if e['relation'] != 'references':
        return True
    name = by_id[e['target']].path.name
    return re.search(r'(?<![a-zA-Z0-9_-])'+re.escape(name)+r'(?![a-zA-Z0-9_-])', by_id[e['source']].text, re.I)
graph['edges'] = list(filter(relevant, graph['edges']))
graph['edge_count'] = len(graph['edges'])
g.write_json(graph)
g.write_mermaid(graph)
g.write_index(graph)
index = g.OUT/'scaffold_docs_graph_index.md'
md = index.read_text(encoding='utf-8')
for rel in extra:
    if not rel.startswith('src/docs/'):
        md = md.replace('(../../'+rel+')', '(../../../../'+rel+')')
index.write_text(md, encoding='utf-8')
print(len(docs), graph['node_count'], graph['edge_count'])
'@ | py -3.11 -X utf8 -
if ($LASTEXITCODE) { throw 'Docs Graph update failed' }
py -3.11 -X utf8 scratch/context_graph/generate_graphify_out_from_docs_graph.py
if ($LASTEXITCODE) { throw 'Graphify update failed' }
$env:PYTHONPATH = (Resolve-Path 'scratch/tooling/phase28i-pypdf-7.2.0').Path
py -3.11 -X utf8 scratch/agent_context_rag/build_index.py
```

Find an example with `py -3.11 -X utf8 scratch/agent_context_rag/query_index.py "0401020203000000" --top-k 3`. Inspect [the graph](generated/scaffold_docs_graph.json) under `route_cp5_boq_price_sources_and_four_fixed_runs`. The local BM25 file is `scratch/agent_context_rag/index/bm25_index.json`.

## CodeGraph

### Current Checkout - Authoritative Root

Use the working tree at `S:/Linux_Work/SCAFFOLD_canvas_detail`, including uncommitted files. Build each index from its own checkout. Never copy an index from another drive and relabel it current.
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
Set-Location -LiteralPath S:\Linux_Work\SCAFFOLD_canvas_detail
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
Set-Location -LiteralPath S:\Linux_Work\SCAFFOLD_canvas_detail
codegraph init .
codegraph status .
codegraph sync .
```

Useful commands:

```powershell
codegraph context "Brief to document export pipeline" -p S:\Linux_Work\SCAFFOLD_canvas_detail -n 30 -c 5
codegraph affected src/backend/app/services/exports.py -p S:\Linux_Work\SCAFFOLD_canvas_detail --json
codegraph query "ExportService" -p S:\Linux_Work\SCAFFOLD_canvas_detail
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

## Refresh after documentation changes

Use the [RF05 refresh](#rf05-refresh) above. The generated Docs Graph in this checkout is the source for the Graphify adapter. Older raw extraction manifests are outside this path.

## Local Cache Policy

These are local graph caches and should not be staged:

- `.codegraph/`
- `.gitnexus/`
- `graphify-out/`

They are ignored by `.gitignore`.

## Truthfulness Boundary

Graph tools improve retrieval and impact analysis, but they are not acceptance proof. For product claims, agents still need real tests, live evidence, file-open artifacts, review packets, or CI/CD run logs as required by the relevant contract.
