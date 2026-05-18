<#
.SYNOPSIS
    Mock test harness for run_governance_review.ps1 — verifies verdict parsing,
    exit codes, packet validation gating, and advisory isolation without calling
    any real external reviewer wrappers.

    Exits 0 on all tests passing, nonzero on any failure.
#>

$ErrorActionPreference = 'Stop'
$testRoot = Join-Path $env:TEMP ('scaffold_governance_test_' + [System.IO.Path]::GetRandomFileName())
New-Item -ItemType Directory -Path $testRoot -Force | Out-Null

$passed = 0
$failed = 0
$results = @()

function Assert-ExitCode {
    param(
        [scriptblock]$TestBlock,
        [int]$ExpectedExitCode,
        [string]$TestName,
        [string]$MustNotExistPath = ''
    )
    $tempOut = Join-Path $testRoot ('out_' + ($TestName -replace ' ', '_') + '.txt')
    # Invoke the scriptblock and merge all output streams
    . $TestBlock 2>&1 | Out-File -LiteralPath $tempOut -Encoding UTF8
    $actual = $LASTEXITCODE

    # Check marker file absence if specified
    if ($MustNotExistPath -and (Test-Path -LiteralPath $MustNotExistPath)) {
        $script:failed++
        Write-Host "[FAIL] $TestName -- marker file $MustNotExistPath was created (wrapper was invoked despite expected gate)" -ForegroundColor Red
        $script:results += @{ Name = $TestName; Status = 'FAIL'; Expected = $ExpectedExitCode; Actual = $actual; Marker = 'FOUND' }
        return
    }

    if ($actual -eq $ExpectedExitCode) {
        $script:passed++
        Write-Host "[PASS] $TestName (exit $actual)" -ForegroundColor Green
        $script:results += @{ Name = $TestName; Status = 'PASS'; Expected = $ExpectedExitCode; Actual = $actual }
    } else {
        $script:failed++
        Write-Host "[FAIL] $TestName -- expected exit $ExpectedExitCode, got $actual" -ForegroundColor Red
        $script:results += @{ Name = $TestName; Status = 'FAIL'; Expected = $ExpectedExitCode; Actual = $actual }
    }
}

# ---------------------------------------------------------------------------
# Helper: create a mock validator that exits with the given code.
# ---------------------------------------------------------------------------
function New-MockValidator {
    param([int]$ExitCode = 0)
    $path = Join-Path $testRoot ('mock_validator_' + $ExitCode + '.ps1')
@"
param(`$PacketPath, [switch]`$Frontend, [switch]`$Backend, [switch]`$Documents)
exit $ExitCode
"@ | Set-Content -LiteralPath $path -Encoding UTF8
    return $path
}

# ---------------------------------------------------------------------------
# Helper: create a mock GPT/Codex wrapper that writes a verdict and exits.
# When -MarkerPath is set, creates a sentinel file on invocation so callers
# can detect whether the wrapper was actually invoked.
# ---------------------------------------------------------------------------
function New-MockGptWrapper {
    param([string]$VerdictLine = "VERDICT: PASS", [int]$ExitCode = 0, [string]$MarkerPath = '')
    $path = Join-Path $testRoot ('mock_gpt_' + [System.IO.Path]::GetRandomFileName() + '.ps1')
    $markerLine = if ($MarkerPath) { "Write-Host 'MARKER: $MarkerPath'; New-Item -ItemType File -Path '$MarkerPath' -Force | Out-Null" } else { '' }
@"
param([string]`$PromptFile, [string]`$WorkDir, [int]`$TimeoutSeconds, [switch]`$SkipGitRepoCheck)
$markerLine
Write-Host '$VerdictLine'
exit $ExitCode
"@ | Set-Content -LiteralPath $path -Encoding UTF8
    return $path
}

# ---------------------------------------------------------------------------
# Helper: create a mock Claude wrapper that writes a verdict and exits.
# When -MarkerPath is set, creates a sentinel file on invocation.
# ---------------------------------------------------------------------------
function New-MockClaudeWrapper {
    param([string]$VerdictLine = "VERDICT: PASS", [int]$ExitCode = 0, [string]$MarkerPath = '')
    $path = Join-Path $testRoot ('mock_claude_' + [System.IO.Path]::GetRandomFileName() + '.ps1')
    $markerLine = if ($MarkerPath) { "New-Item -ItemType File -Path '$MarkerPath' -Force | Out-Null" } else { '' }
@"
param([string]`$Prompt, [int]`$TimeoutSeconds, [switch]`$FrontendReview)
$markerLine
Write-Host '$VerdictLine'
exit $ExitCode
"@ | Set-Content -LiteralPath $path -Encoding UTF8
    return $path
}

# ---------------------------------------------------------------------------
# Helper: create a mock Copilot advisor wrapper.
# When -MarkerPath is set, creates a sentinel file on invocation.
# ---------------------------------------------------------------------------
function New-MockCopilotWrapper {
    param([string]$OutputLine = "VERDICT: PASS", [int]$ExitCode = 0, [string]$MarkerPath = '')
    $path = Join-Path $testRoot ('mock_copilot_' + [System.IO.Path]::GetRandomFileName() + '.ps1')
    $markerLine = if ($MarkerPath) { "New-Item -ItemType File -Path '$MarkerPath' -Force | Out-Null" } else { '' }
@"
param([string]`$Prompt, [int]`$TimeoutSeconds)
$markerLine
Write-Host '$OutputLine'
exit $ExitCode
"@ | Set-Content -LiteralPath $path -Encoding UTF8
    return $path
}

# ---------------------------------------------------------------------------
# Helper: create a minimal valid review packet.
# ---------------------------------------------------------------------------
function New-MinimalPacket {
    param([string]$Extra = '')
    $path = Join-Path $testRoot ('packet_' + [System.IO.Path]::GetRandomFileName() + '.md')
@"
# Review Packet
Task Identity: mock test
Acceptance Contract: R1 MUST be true
Evidence Matrix: none
Verification Log: none
$Extra
"@ | Set-Content -LiteralPath $path -Encoding UTF8
    return $path
}

# ---------------------------------------------------------------------------
# Helper: path to the script under test.
# ---------------------------------------------------------------------------
$runner = Join-Path $PSScriptRoot 'run_governance_review.ps1'

# ===========================================================================
# TEST 1: Formal GPT PASS exits 0
# ===========================================================================
$p1 = New-MinimalPacket
$v1 = New-MockValidator -ExitCode 0
$g1 = New-MockGptWrapper -VerdictLine "VERDICT: PASS" -ExitCode 0
Assert-ExitCode -TestName 'GPT PASS exits 0' -ExpectedExitCode 0 -TestBlock {
    & powershell -NoProfile -ExecutionPolicy Bypass -File $runner -PacketPath $p1 -Reviewer gpt `
        -ValidatorPath $v1 -GptWrapperPath $g1 -TimeoutSeconds 30
}

# ===========================================================================
# TEST 2: Formal GPT FAIL exits 20
# ===========================================================================
$p2 = New-MinimalPacket
$v2 = New-MockValidator -ExitCode 0
$g2 = New-MockGptWrapper -VerdictLine "VERDICT: FAIL" -ExitCode 0
Assert-ExitCode -TestName 'GPT FAIL exits 20' -ExpectedExitCode 20 -TestBlock {
    & powershell -NoProfile -ExecutionPolicy Bypass -File $runner -PacketPath $p2 -Reviewer gpt `
        -ValidatorPath $v2 -GptWrapperPath $g2 -TimeoutSeconds 30
}

# ===========================================================================
# TEST 3: Formal GPT NEEDS_EVIDENCE exits 21
# ===========================================================================
$p3 = New-MinimalPacket
$v3 = New-MockValidator -ExitCode 0
$g3 = New-MockGptWrapper -VerdictLine "VERDICT: NEEDS_EVIDENCE" -ExitCode 0
Assert-ExitCode -TestName 'GPT NEEDS_EVIDENCE exits 21' -ExpectedExitCode 21 -TestBlock {
    & powershell -NoProfile -ExecutionPolicy Bypass -File $runner -PacketPath $p3 -Reviewer gpt `
        -ValidatorPath $v3 -GptWrapperPath $g3 -TimeoutSeconds 30
}

# ===========================================================================
# TEST 4: Formal GPT missing verdict exits 22
# ===========================================================================
$p4 = New-MinimalPacket
$v4 = New-MockValidator -ExitCode 0
$g4 = New-MockGptWrapper -VerdictLine "Some other output" -ExitCode 0
Assert-ExitCode -TestName 'GPT missing verdict exits 22' -ExpectedExitCode 22 -TestBlock {
    & powershell -NoProfile -ExecutionPolicy Bypass -File $runner -PacketPath $p4 -Reviewer gpt `
        -ValidatorPath $v4 -GptWrapperPath $g4 -TimeoutSeconds 30
}

# ===========================================================================
# TEST 5: Formal GPT wrapper nonzero exits that code
# ===========================================================================
$p5 = New-MinimalPacket
$v5 = New-MockValidator -ExitCode 0
$g5 = New-MockGptWrapper -VerdictLine "" -ExitCode 17
Assert-ExitCode -TestName 'GPT wrapper nonzero exits 17' -ExpectedExitCode 17 -TestBlock {
    & powershell -NoProfile -ExecutionPolicy Bypass -File $runner -PacketPath $p5 -Reviewer gpt `
        -ValidatorPath $v5 -GptWrapperPath $g5 -TimeoutSeconds 30
}

# ===========================================================================
# TEST 6: Conflicting verdict lines exits 22
# ===========================================================================
$p6 = New-MinimalPacket
$v6 = New-MockValidator -ExitCode 0
$g6 = New-MockGptWrapper -VerdictLine "VERDICT: PASS`nVERDICT: FAIL" -ExitCode 0
Assert-ExitCode -TestName 'GPT conflicting verdicts exits 22' -ExpectedExitCode 22 -TestBlock {
    & powershell -NoProfile -ExecutionPolicy Bypass -File $runner -PacketPath $p6 -Reviewer gpt `
        -ValidatorPath $v6 -GptWrapperPath $g6 -TimeoutSeconds 30
}

# ===========================================================================
# TEST 7: Validator nonzero before GPT prevents GPT call and exits validator code
# Writes a marker file; assertion confirms marker does NOT exist (GPT was not invoked).
# ===========================================================================
$p7 = New-MinimalPacket
$v7 = New-MockValidator -ExitCode 99
$gpt7Marker = Join-Path $testRoot 'gpt_invoked_marker_test7.txt'
$g7 = New-MockGptWrapper -VerdictLine "VERDICT: PASS" -ExitCode 0 -MarkerPath $gpt7Marker
Assert-ExitCode -TestName 'Validator nonzero exits 99 before GPT' -ExpectedExitCode 99 -MustNotExistPath $gpt7Marker -TestBlock {
    & powershell -NoProfile -ExecutionPolicy Bypass -File $runner -PacketPath $p7 -Reviewer gpt `
        -ValidatorPath $v7 -GptWrapperPath $g7 -TimeoutSeconds 30
}

# ===========================================================================
# TEST 8: Copilot advisory nonzero with GPT PASS still exits 0
# ===========================================================================
$p8 = New-MinimalPacket
$v8 = New-MockValidator -ExitCode 0
$g8 = New-MockGptWrapper -VerdictLine "VERDICT: PASS" -ExitCode 0
$c8 = New-MockCopilotWrapper -OutputLine "" -ExitCode 55
Assert-ExitCode -TestName 'Copilot advisory nonzero still exits 0' -ExpectedExitCode 0 -TestBlock {
    & powershell -NoProfile -ExecutionPolicy Bypass -File $runner -PacketPath $p8 -Reviewer gpt `
        -ValidatorPath $v8 -GptWrapperPath $g8 -CopilotWrapperPath $c8 -CopilotAdvisor -TimeoutSeconds 30
}

# ===========================================================================
# TEST 9: -Reviewer codex maps to GPT wrapper and exits 0 on PASS
# ===========================================================================
$p9 = New-MinimalPacket
$v9 = New-MockValidator -ExitCode 0
$g9 = New-MockGptWrapper -VerdictLine "VERDICT: PASS" -ExitCode 0
Assert-ExitCode -TestName 'Reviewer codex exits 0' -ExpectedExitCode 0 -TestBlock {
    & powershell -NoProfile -ExecutionPolicy Bypass -File $runner -PacketPath $p9 -Reviewer codex `
        -ValidatorPath $v9 -GptWrapperPath $g9 -TimeoutSeconds 30
}

# ===========================================================================
# TEST 10: -Reviewer claude exits 0 on PASS
# ===========================================================================
$p10 = New-MinimalPacket
$v10 = New-MockValidator -ExitCode 0
$c10 = New-MockClaudeWrapper -VerdictLine "VERDICT: PASS" -ExitCode 0
Assert-ExitCode -TestName 'Reviewer claude exits 0' -ExpectedExitCode 0 -TestBlock {
    & powershell -NoProfile -ExecutionPolicy Bypass -File $runner -PacketPath $p10 -Reviewer claude `
        -ValidatorPath $v10 -ClaudeWrapperPath $c10 -TimeoutSeconds 30
}

# ===========================================================================
# TEST 11: -Reviewer both invokes GPT + Claude, both PASS => exit 0
# GPT marker included to confirm both are called; Claude marker included too.
# ===========================================================================
$p11 = New-MinimalPacket
$v11 = New-MockValidator -ExitCode 0
$gpt11Marker = Join-Path $testRoot 'gpt_invoked_marker_test11.txt'
$claude11Marker = Join-Path $testRoot 'claude_invoked_marker_test11.txt'
$g11 = New-MockGptWrapper -VerdictLine "VERDICT: PASS" -ExitCode 0 -MarkerPath $gpt11Marker
$cl11 = New-MockClaudeWrapper -VerdictLine "VERDICT: PASS" -ExitCode 0 -MarkerPath $claude11Marker
Assert-ExitCode -TestName 'Reviewer both exits 0' -ExpectedExitCode 0 -TestBlock {
    & powershell -NoProfile -ExecutionPolicy Bypass -File $runner -PacketPath $p11 -Reviewer both `
        -ValidatorPath $v11 -GptWrapperPath $g11 -ClaudeWrapperPath $cl11 -TimeoutSeconds 30
}
# Both markers must exist (both were invoked)
if (-not (Test-Path -LiteralPath $gpt11Marker)) {
    $failed++
    Write-Host "[FAIL] Reviewer both -- GPT marker missing (GPT was not invoked)" -ForegroundColor Red
}
if (-not (Test-Path -LiteralPath $claude11Marker)) {
    $failed++
    Write-Host "[FAIL] Reviewer both -- Claude marker missing (Claude was not invoked)" -ForegroundColor Red
}
if ((Test-Path -LiteralPath $gpt11Marker) -and (Test-Path -LiteralPath $claude11Marker)) {
    $passed++
    Write-Host "[PASS] Reviewer both invoked both GPT and Claude" -ForegroundColor Green
}

# ===========================================================================
# TEST 12: -Reviewer all invokes GPT + Claude, both PASS => exit 0
# ===========================================================================
$p12 = New-MinimalPacket
$v12 = New-MockValidator -ExitCode 0
$gpt12Marker = Join-Path $testRoot 'gpt_invoked_marker_test12.txt'
$claude12Marker = Join-Path $testRoot 'claude_invoked_marker_test12.txt'
$g12 = New-MockGptWrapper -VerdictLine "VERDICT: PASS" -ExitCode 0 -MarkerPath $gpt12Marker
$cl12 = New-MockClaudeWrapper -VerdictLine "VERDICT: PASS" -ExitCode 0 -MarkerPath $claude12Marker
Assert-ExitCode -TestName 'Reviewer all exits 0' -ExpectedExitCode 0 -TestBlock {
    & powershell -NoProfile -ExecutionPolicy Bypass -File $runner -PacketPath $p12 -Reviewer all `
        -ValidatorPath $v12 -GptWrapperPath $g12 -ClaudeWrapperPath $cl12 -TimeoutSeconds 30
}
if (-not (Test-Path -LiteralPath $gpt12Marker)) {
    $failed++
    Write-Host "[FAIL] Reviewer all -- GPT marker missing" -ForegroundColor Red
}
if (-not (Test-Path -LiteralPath $claude12Marker)) {
    $failed++
    Write-Host "[FAIL] Reviewer all -- Claude marker missing" -ForegroundColor Red
}
if ((Test-Path -LiteralPath $gpt12Marker) -and (Test-Path -LiteralPath $claude12Marker)) {
    $passed++
    Write-Host "[PASS] Reviewer all invoked both GPT and Claude" -ForegroundColor Green
}

# ===========================================================================
# SUMMARY
# ===========================================================================
Write-Host ""
Write-Host "=== TEST RESULTS ===" -ForegroundColor Cyan
Write-Host "Passed: $passed" -ForegroundColor Green
Write-Host "Failed: $failed" -ForegroundColor $(if ($failed -gt 0) { 'Red' } else { 'Green' })

# Cleanup
Remove-Item -LiteralPath $testRoot -Recurse -Force -ErrorAction SilentlyContinue

if ($failed -gt 0) {
    exit 1
}
exit 0
