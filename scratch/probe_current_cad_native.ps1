param(
    [Parameter(Mandatory = $true)][string]$PackageZip,
    [Parameter(Mandatory = $true)][string]$OutputDir,
    [ValidateSet('LOCAL_ONLY_CANONICAL_FIXTURE', 'LOCAL_ONLY_SOURCE_JOINERY_FIXTURE',
                 'LOCAL_ONLY_STAIR_HANDOFF_FIXTURE', 'LOCAL_ONLY_API_DB_DOWNLOAD',
                 'LOCAL_ONLY_FROZEN_API_SOURCE_REPLAY', 'LOCAL_ONLY_REGRESSION_SOURCE_REPLAY',
                 'LOCAL_PROBE_OF_PRIVATE_CLOUD_RUN_DOWNLOAD')]
    [string]$ScopeTag = 'LOCAL_ONLY_CANONICAL_FIXTURE'
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$root = Split-Path $PSScriptRoot -Parent
$ownedRoot = [IO.Path]::GetFullPath((Join-Path $root 'scratch/acceptance-runs')).TrimEnd('\') + '\'
$script:OutputDir = [IO.Path]::GetFullPath($OutputDir)
if (-not $script:OutputDir.StartsWith($ownedRoot, [StringComparison]::OrdinalIgnoreCase) -or
    (Test-Path -LiteralPath $script:OutputDir)) { throw 'Require a fresh owned acceptance-runs directory' }
$tokens = $null
$parseErrors = $null
$harness = Join-Path $PSScriptRoot 'run_native_autocad_gate.ps1'
$ast = [Management.Automation.Language.Parser]::ParseFile($harness, [ref]$tokens, [ref]$parseErrors)
if ($parseErrors.Count) { throw 'Native harness parse errors' }
# Reuse its native operations without executing the mandatory four-scenario gate.
foreach ($definition in $ast.EndBlock.Statements) {
    if ($definition -is [Management.Automation.Language.FunctionDefinitionAst]) {
        . ([scriptblock]::Create($definition.Extent.Text))
    }
}
$script:AccoreConsolePath = 'C:\Program Files\Autodesk\AutoCAD 2026\accoreconsole.exe'
$script:PdfInfoPath = (Get-Command pdfinfo.exe).Source
$script:PdfToPpmPath = (Get-Command pdftoppm.exe).Source
New-Item -ItemType Directory -Path $script:OutputDir | Out-Null
$sourceDir = Join-Path $script:OutputDir 'source'
Expand-Archive -LiteralPath $PackageZip -DestinationPath $sourceDir
$manifest = Get-Content (Join-Path $sourceDir 'manifest.json') -Raw | ConvertFrom-Json
$script:NativeCadFontResource = Get-NativeCadFontResource $sourceDir
$names = @($manifest.cad_package_contract.discipline_files | ForEach-Object file_name)
$allowed = @('A-ARCH.dxf', 'E-ELECTRICAL.dxf', 'P-SANITARY.dxf', 'S-STRUCTURAL-PRELIM.dxf')
if ($names.Count -eq 0 -or @($names | Select-Object -Unique).Count -ne $names.Count -or
    @($names | Where-Object { $_ -notin $allowed }).Count) { throw 'Unsupported/duplicate diagnostic inventory' }
if ($ScopeTag -eq 'LOCAL_ONLY_CANONICAL_FIXTURE' -and
    ($names.Count -ne 3 -or @($allowed[0..2] | Where-Object { $_ -notin $names }).Count)) {
    throw 'Canonical fixture requires complete A/E/P inventory'
}
$proofs = @()
foreach ($name in $names) {
    $rows = @($manifest.cad_package_contract.discipline_files | Where-Object file_name -eq $name)
    if ($rows.Count -ne 1) { throw "Missing/duplicate discipline $name" }
    $source = Join-Path $sourceDir $name
    if ((Get-Sha256 $source) -ne $rows[0].sha256) { throw "Source manifest hash differs: $name" }
    $prefix = $name.Replace('.dxf', '').ToLowerInvariant()
    $expectedPlotMedia = Get-ExpectedNativePlotMedia @($rows[0].sheets)
    $native = Invoke-NativeDrawingRoundTrip -SourceDrawing $source -Prefix $prefix -StageLabel "LOCAL $name" `
        -ExpectedPlotMedia $expectedPlotMedia
    $plot = Invoke-NativeDrawingPlot -SourceDrawing (Join-Path $script:OutputDir $native.output_dwg) `
        -ExpectedDwgSha256 $native.output_dwg_sha256 -Prefix $prefix `
        -LayoutNames @($rows[0].sheets | ForEach-Object sheet_id) -RenderLayoutImages $true `
        -PublisherToolsDir $PSScriptRoot -ExpectedPlotMedia $expectedPlotMedia
    $proofs += [ordered]@{ dxf_file = $name; native = $native; plot = $plot }
    [ordered]@{ scope = $ScopeTag; native_operations = $proofs;
        source_zip_sha256 = Get-Sha256 $PackageZip; source_manifest = 'source/manifest.json';
        project_id = $manifest.project_id; spec_id = $manifest.spec_id;
        design_run_id = $manifest.design_run_id; export_id = $manifest.export_id;
        harness_sha256 = Get-Sha256 $harness; full_gate = 'NEEDS_EVIDENCE'; human_review = 'NEEDS_EVIDENCE' } |
        ConvertTo-Json -Depth 30 | Set-Content (Join-Path $script:OutputDir 'local-native-probe.json') -Encoding UTF8
    Write-Output "Native AUDIT/roundtrip/plot completed: $name; pages=$($plot.page_count)"
}
