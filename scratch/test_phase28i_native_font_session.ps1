param([Parameter(Mandatory=$true)][string]$OutputDir)
$ErrorActionPreference='Stop'
Set-StrictMode -Version Latest
$root=Split-Path $PSScriptRoot -Parent
$script:OutputDir=[IO.Path]::GetFullPath($OutputDir,$root)
$owned=[IO.Path]::GetFullPath((Join-Path $root 'scratch')).TrimEnd('\')+'\'
if (-not $script:OutputDir.StartsWith($owned,[StringComparison]::OrdinalIgnoreCase) -or
    (Test-Path -LiteralPath $script:OutputDir)) { throw 'Require fresh owned lifecycle-test output' }
New-Item -ItemType Directory $script:OutputDir | Out-Null
$tokens=$null
$parseErrors=$null
$harness=Join-Path $PSScriptRoot 'run_native_autocad_gate.ps1'
$ast=[Management.Automation.Language.Parser]::ParseFile($harness,[ref]$tokens,[ref]$parseErrors)
if ($parseErrors.Count) { throw 'Native harness parse error' }
foreach ($node in $ast.EndBlock.Statements) {
    if ($node -is [Management.Automation.Language.FunctionDefinitionAst]) {
        . ([scriptblock]::Create($node.Extent.Text))
    }
}
if (-not (Get-Command Invoke-WithNativeRegularFont -ErrorAction SilentlyContinue)) {
    throw 'NATIVE_FONT_SESSION_BOUNDARY_MISSING'
}
$successPath=Join-Path $script:OutputDir 'success.json'
$failurePath=Join-Path $script:OutputDir 'failure.json'
$before=Get-NativeFontRegistryDigest
Invoke-WithNativeRegularFont -ReceiptPath $successPath -Operation {
    if ((Get-NativeFontRegistryDigest) -ne $before) { throw 'Registry changed during font loading' }
}
$caught=$false
try {
    Invoke-WithNativeRegularFont -ReceiptPath $failurePath -Operation {
        throw 'NATIVE_FONT_LIFECYCLE_EXPECTED_OPERATION_ERROR'
    }
} catch {
    if ($_.Exception.Message -ne 'NATIVE_FONT_LIFECYCLE_EXPECTED_OPERATION_ERROR') { throw }
    $caught=$true
}
if (-not $caught) { throw 'Operation failure was swallowed' }
foreach ($path in @($successPath,$failurePath)) {
    $record=Get-Content -LiteralPath $path -Raw | ConvertFrom-Json
    if ($record.schema -ne 'scaffold.native_font_session/1' -or $record.added -le 0 -or
        -not $record.removed_exact_added_resource -or -not $record.font_file_and_registry_unchanged -or
        $record.registry_before_sha256 -ne $before -or $record.registry_after_sha256 -ne $before -or
        $record.font_sha256 -ne (Get-Sha256 (Join-Path $env:WINDIR 'Fonts/arial.ttf')) -or
        $record.session_id -ne [Diagnostics.Process]::GetCurrentProcess().SessionId -or
        $record.user -ne [Security.Principal.WindowsIdentity]::GetCurrent().Name -or
        $record.operation_completed -ne ($path -eq $successPath)) { throw "Bad lifecycle receipt: $path" }
}
if ((Get-NativeFontRegistryDigest) -ne $before) { throw 'Registry changed after lifecycle tests' }
Write-Output 'PASS real Win32 resource lifecycle: success and propagated-error cleanup; no native/cloud claim'
