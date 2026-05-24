Param(
    [switch]$SkipCodeGraphSync,
    [switch]$SkipCodeGraphProbe,
    [switch]$SkipGraphifyProbe
)

$ErrorActionPreference = "Stop"

$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..\..")
Set-Location $RepoRoot

Write-Host "=== SCAFFOLD Agent Context Bootstrap ==="
Write-Host "Repo: $RepoRoot"

Write-Host ""
Write-Host "=== 1. Regenerate deterministic docs graph ==="
py -3 scratch/context_graph/generate_scaffold_docs_graph.py

$GraphPath = Join-Path $RepoRoot "src/docs/50_LLM_WIKI/generated/scaffold_docs_graph.json"
if (-not (Test-Path $GraphPath)) {
    throw "Missing docs graph: $GraphPath"
}

$Graph = Get-Content -Path $GraphPath -Raw -Encoding UTF8 | ConvertFrom-Json
Write-Host ("Docs graph OK: schema={0} nodes={1} edges={2}" -f $Graph.schema, $Graph.node_count, $Graph.edge_count)

$TrackBRequired = @(
    "src/docs/reference/SCAFFOLD_DEFINITION_OF_DONE.md",
    "src/docs/reference/SCAFFOLD_DEFINITION_OF_DONE_v1.1.md",
    "src/docs/reference/SCAFFOLD_TEST_HANDOFF_ADDENDUM_v1.1.md",
    "src/docs/reference/Refactor/00_MASTER_TEST_PLAN.md",
    "src/docs/reference/Refactor/01_LINEAGE_AND_SCENARIO_MATRIX.md",
    "src/docs/reference/Refactor/02_DOCUMENT_SEMANTIC_TESTS.md",
    "src/docs/reference/Refactor/03_LIVE_ACCEPTANCE_AND_ISOLATION.md",
    "src/docs/reference/Refactor/04_RAG_AND_ENCODING_TESTS.md",
    "src/docs/reference/Refactor/05_DATA_POLLUTION_AND_GOVERNANCE.md",
    "src/docs/reference/Refactor/06_REVIEW_PACKET_TEMPLATE.md",
    "src/docs/testing/SCAFFOLD_HUMAN_ACCEPTANCE_TEST_DESIGN.md",
    "src/docs/testing/post-test/PHASE_23_5_HUMAN_ACCEPTANCE_POST_TEST_CASES.md",
    "src/docs/testing/SCAFFOLD_VISUAL_QA_TEST_DESIGN.md",
    "src/docs/testing/SCAFFOLD_TEST_STRATEGY_AND_LIVE_TESTING.md"
)

$DocNodePaths = @{}
foreach ($Node in $Graph.nodes) {
    if ($Node.kind -eq "document" -and $Node.path) {
        $DocNodePaths[$Node.path] = $true
    }
}

$MissingTrackB = @($TrackBRequired | Where-Object { -not $DocNodePaths.ContainsKey($_) })
if ($MissingTrackB.Count -gt 0) {
    throw "Docs graph missing Track B required docs: $($MissingTrackB -join ', ')"
}
Write-Host "Track B docs OK: all required Test / Acceptance / DoD contract docs are in the graph."

Write-Host ""
Write-Host "=== 1b. Export Graphify-compatible docs graph ==="
py -3 scratch/context_graph/generate_graphify_out_from_docs_graph.py
if (-not (Test-Path (Join-Path $RepoRoot "graphify-out/graph.json"))) {
    throw "Missing Graphify graph: graphify-out/graph.json"
}

Write-Host ""
Write-Host "=== 2. CodeGraph code index ==="
$CodeGraphCommand = Get-Command codegraph -ErrorAction SilentlyContinue
if (-not $CodeGraphCommand) {
    Write-Warning "codegraph CLI not found. Install with: npm install -g @colbymchenry/codegraph"
}
else {
    if (-not $SkipCodeGraphSync) {
        if (Test-Path (Join-Path $RepoRoot ".codegraph/codegraph.db")) {
            codegraph sync .
        }
        else {
            codegraph init .
        }
    }

    codegraph status .

    if (-not $SkipCodeGraphProbe) {
        Write-Host ""
        Write-Host "=== 3. CodeGraph probe context ==="
        codegraph context "Brief to document export pipeline" -p . -n 12 -c 2 --no-code
    }
}

Write-Host ""
Write-Host "=== 4. Graphify availability ==="
$GraphifyPathCommand = Get-Command graphify -ErrorAction SilentlyContinue
$UserGraphify = Join-Path $env:APPDATA "Python\Python311\Scripts\graphify.exe"
if ($GraphifyPathCommand) {
    Write-Host "graphify CLI OK: $($GraphifyPathCommand.Source)"
}
elseif (Test-Path $UserGraphify) {
    Write-Host "graphify CLI OK via wrapper: $UserGraphify"
    Write-Host "Use: powershell -ExecutionPolicy Bypass -File scratch/context_graph/invoke_graphify.ps1 <args>"
}
else {
    Write-Warning "graphify CLI not found. Install with: py -3 -m pip install --user --upgrade graphifyy"
}

if (-not $SkipGraphifyProbe -and (Test-Path (Join-Path $RepoRoot "graphify-out/graph.json"))) {
    Write-Host ""
    Write-Host "=== 5. Graphify probe query ==="
    powershell -ExecutionPolicy Bypass -File scratch/context_graph/invoke_graphify.ps1 query "post deploy evidence" --budget 600
}

Write-Host ""
Write-Host "=== Agent start files ==="
Write-Host "1. src/docs/50_LLM_WIKI/INDEX.md"
Write-Host "2. src/docs/50_LLM_WIKI/CONTEXT_ROUTER.md"
Write-Host "3. src/docs/50_LLM_WIKI/AGENT_CONTEXT_RECEIPT_CONTRACT.md"
Write-Host "4. src/docs/50_LLM_WIKI/AGENT_GRAPH_TOOLING.md"
Write-Host "5. src/docs/50_LLM_WIKI/generated/scaffold_docs_graph_index.md"

Write-Host ""
Write-Host "Bootstrap complete."
