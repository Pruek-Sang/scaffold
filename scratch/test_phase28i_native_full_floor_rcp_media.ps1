param([Parameter(Mandatory = $true)][string]$PackageZip)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$tokens = $null
$parseErrors = $null
$ast = [Management.Automation.Language.Parser]::ParseFile(
    (Join-Path $PSScriptRoot 'run_native_autocad_gate.ps1'), [ref]$tokens, [ref]$parseErrors)
if ($parseErrors.Count) { throw 'Native harness parse error' }
$definition = @($ast.EndBlock.Statements | Where-Object {
    $_ -is [Management.Automation.Language.FunctionDefinitionAst] -and $_.Name -eq 'Get-ExpectedNativePlotMedia'
})
if ($definition.Count -ne 1) { throw 'Native media reader missing/duplicated' }
. ([scriptblock]::Create($definition[0].Extent.Text))
$archive = [System.IO.Compression.ZipFile]::OpenRead((Resolve-Path -LiteralPath $PackageZip).Path)
try {
    $reader = [System.IO.StreamReader]::new($archive.GetEntry('manifest.json').Open())
    try { $manifest = $reader.ReadToEnd() | ConvertFrom-Json }
    finally { $reader.Dispose() }
} finally { $archive.Dispose() }
$details = @($manifest.cad_package_contract.discipline_files | ForEach-Object sheets | Where-Object {
    $_.model_kind -eq 'lighting_rcp' -and $_.rcp_annotation_mode -eq 'full_detail' -and
    $_.viewport_policy.oversize_fallback -eq 'full_floor_rcp_detail'
})
if (-not $details.Count) { throw 'No actual full-floor RCP detail in source package' }
foreach ($detail in $details) {
    foreach ($format in @('A2', 'A1', 'A0')) {
        $sheet = $detail | ConvertTo-Json -Depth 30 | ConvertFrom-Json
        $sheet.viewport_policy.paper_format = $format
        $expected = switch ($format) {
            'A2' { 'ISO_full_bleed_A2_(594.00_x_420.00_MM)' }
            'A1' { 'ISO_full_bleed_A1_(841.00_x_594.00_MM)' }
            'A0' { 'ISO_full_bleed_A0_(1189.00_x_841.00_MM)' }
        }
        $media = Get-ExpectedNativePlotMedia @($sheet)
        if ($media[$sheet.sheet_id] -ne $expected) { throw "Wrong RCP $format media" }
        foreach ($mutation in @('model','mode','crop','source','bounds','scale','printed_scale','preferred',
                               'scales','fallback','floor','missing_crop')) {
            $invalid = $sheet | ConvertTo-Json -Depth 30 | ConvertFrom-Json
            switch ($mutation) {
                'model' { $invalid.model_kind = 'panel_load_schedule' }
                'mode' { $invalid.rcp_annotation_mode = 'linked_overview' }
                'crop' { $invalid.viewport_crop_mode = 'source_rcp_room' }
                'source' { $invalid.viewport_crop_source_id = 'invented-room' }
                'bounds' { $invalid.viewport_crop_bounds_mm = @(0,0,1000,1000) }
                'scale' { $invalid.viewport_scale = '1:100' }
                'printed_scale' { $invalid.display_scale = '1:100' }
                'preferred' { $invalid.viewport_policy.preferred_scale = 100 }
                'scales' { $invalid.viewport_policy.allowed_scales = @(50,100) }
                'fallback' { $invalid.viewport_policy.oversize_fallback = 'fail_closed' }
                'floor' { $invalid.floor_number = $null }
                'missing_crop' { $invalid.PSObject.Properties.Remove('viewport_crop_bounds_mm') }
            }
            $rejected = $false
            try { $null = Get-ExpectedNativePlotMedia @($invalid) }
            catch {
                if ($_.Exception.Message -notmatch 'Unapproved .* native sheet contract|Unsupported native paper format') { throw }
                $rejected = $true
            }
            if (-not $rejected) { throw "Native reader accepted $format/$mutation" }
        }
    }
}
Write-Output "NATIVE_RCP_MEDIA $($details.Count) actual scopes, A2/A1/A0 and 36 mutations each PASS; NOT AutoCAD plot proof"
