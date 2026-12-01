param([Parameter(Mandatory = $true)][string]$PackageZip)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$expectedHash = '901383e5ef4bf4be0a8a0e374535e89fea35413ea75da4c02df64a834b348143'
if ((Get-FileHash -LiteralPath $PackageZip -Algorithm SHA256).Hash.ToLowerInvariant() -ne $expectedHash) {
    throw 'Actual regression package SHA256 changed'
}
$harness = Join-Path $PSScriptRoot 'run_native_autocad_gate.ps1'
$tokens = $null
$parseErrors = $null
$ast = [Management.Automation.Language.Parser]::ParseFile($harness, [ref]$tokens, [ref]$parseErrors)
if ($parseErrors.Count) { throw 'Native harness parse error' }
$definition = @($ast.EndBlock.Statements | Where-Object {
    $_ -is [Management.Automation.Language.FunctionDefinitionAst] -and $_.Name -eq 'Get-ExpectedNativePlotMedia'
})
if ($definition.Count -ne 1) { throw 'Native plot media reader missing or duplicated' }
. ([scriptblock]::Create($definition[0].Extent.Text))

$archive = [System.IO.Compression.ZipFile]::OpenRead((Resolve-Path -LiteralPath $PackageZip).Path)
try {
    $entry = $archive.GetEntry('manifest.json')
    if ($null -eq $entry) { throw 'Actual package manifest missing' }
    $reader = [System.IO.StreamReader]::new($entry.Open())
    try { $manifest = $reader.ReadToEnd() | ConvertFrom-Json }
    finally { $reader.Dispose() }
} finally { $archive.Dispose() }

$sanitary = @($manifest.cad_package_contract.discipline_files | Where-Object discipline -eq 'sanitary')
$electrical = @($manifest.cad_package_contract.discipline_files | Where-Object discipline -eq 'electrical')
if ($sanitary.Count -ne 1 -or $electrical.Count -ne 1) { throw 'Actual discipline inventory differs' }
$wet = @($sanitary[0].sheets | Where-Object sheet_id -eq 'P-701')
$small = @($sanitary[0].sheets | Where-Object sheet_id -eq 'P-702')
$power = @($electrical[0].sheets | Where-Object sheet_id -eq 'E-201')
if ($wet.Count -ne 1 -or $small.Count -ne 1 -or $power.Count -ne 1) { throw 'Actual sheet inventory differs' }
$a2 = 'ISO_full_bleed_A2_(594.00_x_420.00_MM)'
$a3 = 'ISO_full_bleed_A3_(420.00_x_297.00_MM)'
$media = Get-ExpectedNativePlotMedia @($wet[0], $small[0], $power[0])
if ($media['P-701'] -ne $a2 -or $media['P-702'] -ne $a3 -or $media['E-201'] -ne $a2) {
    throw 'Actual wet/A3/power standard media mismatch'
}

foreach ($mutation in @('scope', 'scale', 'source', 'crop', 'scales', 'fallback', 'format')) {
    $sheet = $wet[0] | ConvertTo-Json -Depth 30 | ConvertFrom-Json
    switch ($mutation) {
        'scope' { $sheet.model_kind = 'panel_load_schedule' }
        'scale' { $sheet.viewport_scale = '1:50' }
        'source' { $sheet.viewport_crop_source_id = '' }
        'crop' { $sheet.viewport_crop_bounds_mm = @(0, 0, 1000, 1000) }
        'scales' { $sheet.viewport_policy.allowed_scales = @(25, 50) }
        'fallback' { $sheet.viewport_policy.oversize_fallback = 'fixture_coordination_zones' }
        'format' { $sheet.viewport_policy.paper_format = 'A4' }
    }
    $rejected = $false
    try { $null = Get-ExpectedNativePlotMedia @($sheet) }
    catch {
        if ($_.Exception.Message -notmatch 'Unapproved A2|Unsupported native paper format') { throw }
        $rejected = $true
    }
    if (-not $rejected) { throw "Unapproved native media mutation accepted: $mutation" }
}
Write-Output 'NATIVE_MEDIA_READER actual wet A2, small A3, power A2 and 7 mutations PASS; NOT AutoCAD plot proof'
