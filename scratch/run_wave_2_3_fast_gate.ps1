$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest

$RepoRoot = Split-Path -Parent $PSScriptRoot

function Invoke-GateStep {
    param(
        [Parameter(Mandatory = $true)]
        [string] $Name,
        [Parameter(Mandatory = $true)]
        [string] $Executable,
        [Parameter()]
        [string[]] $Arguments = @()
    )

    Write-Host ""
    Write-Host "==> $Name"
    & $Executable @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "$Name failed with exit code $LASTEXITCODE"
    }
}

Push-Location $RepoRoot
try {
    Invoke-GateStep "Wave 2/3 protected contract checker" "py" @(
        "-3",
        "scratch\review_wave_2_3_contract.py",
        "--strict",
        "--check-protected-diff"
    )

    Invoke-GateStep "Backend ruff" "py" @(
        "-3",
        "-m",
        "ruff",
        "check",
        "src\backend\app\api\exports.py",
        "src\backend\app\api\sign_offs.py",
        "src\backend\app\schemas\sign_off.py",
        "src\backend\app\services\engineer_signoff.py",
        "src\backend\app\services\package_bundles.py",
        "src\backend\app\services\generators\audit_pack_generator.py",
        "src\backend\tests\unit\test_wave_2_3_contract_helpers.py",
        "src\backend\tests\live\test_wave_2_3_live.py"
    )

    Invoke-GateStep "Backend unit contract tests" "py" @(
        "-3",
        "-m",
        "pytest",
        "src\backend\tests\unit\test_wave_2_3_contract_helpers.py",
        "-q"
    )

    Invoke-GateStep "Backend live guard import/skip check" "py" @(
        "-3",
        "-m",
        "pytest",
        "src\backend\tests\live\test_wave_2_3_live.py",
        "-q"
    )

    Push-Location src\frontend
    try {
        Invoke-GateStep "Frontend lint" "npm.cmd" @("run", "lint")
        Invoke-GateStep "Frontend type-check" "npm.cmd" @("run", "type-check")
        Invoke-GateStep "Frontend tests" "npm.cmd" @("run", "test")
    }
    finally {
        Pop-Location
    }
}
finally {
    Pop-Location
}
