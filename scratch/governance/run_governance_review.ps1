param(
    [Parameter(Mandatory = $true)]
    [string]$PacketPath,

    [ValidateSet('gpt', 'claude', 'both', 'codex', 'all')]
    [string]$Reviewer = 'gpt',

    [switch]$Frontend,
    [switch]$Backend,
    [switch]$Documents,

    [string]$WorkDir = "D:\Linux_Work\SCAFFOLD",
    [int]$TimeoutSeconds = 300,
    [switch]$SkipGitRepoCheck,

    [switch]$CopilotAdvisor,

    # Optional override paths used by mock tests to avoid calling real wrappers.
    [string]$ValidatorPath = '',
    [string]$GptWrapperPath = '',
    [string]$ClaudeWrapperPath = '',
    [string]$CopilotWrapperPath = ''
)

$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path

# Resolve actual paths — override parameters take precedence for testability.
$validator = if ($ValidatorPath) { $ValidatorPath } else { Join-Path $PSScriptRoot 'validate_review_packet.ps1' }
$gptWrapper = if ($GptWrapperPath) { $GptWrapperPath } else { Join-Path $root 'scratch\invoke_gpt_reviewer.ps1' }
$claudeWrapper = if ($ClaudeWrapperPath) { $ClaudeWrapperPath } else { Join-Path $root 'scratch\invoke_claude_opus_advisor.ps1' }
$resolvedCopilotWrapper = if ($CopilotWrapperPath) { $CopilotWrapperPath } else { Join-Path $root 'scratch\invoke_copilot_advisor.ps1' }

# Build the base validation args once (flags are the same for every call).
$validationArgs = @('-PacketPath', $PacketPath)
if ($Frontend) { $validationArgs += '-Frontend' }
if ($Backend) { $validationArgs += '-Backend' }
if ($Documents) { $validationArgs += '-Documents' }

# Shared review prompt template loaded once from the packet.
$packet = Get-Content -LiteralPath $PacketPath -Raw
$reviewPrompt = @"
You are reviewing a SCAFFOLD deliverable using the repo-wide evidence-based review gate.

Use these contracts:
- AGENTS.md
- src/docs/governance/REVIEW_PACKET_CONTRACT.md
- src/docs/governance/FIRST_PASS_DEFINITION_OF_DONE.md
- src/docs/50_LLM_WIKI/gpt-reviewer-operating-contract.md
- src/docs/50_LLM_WIKI/claude-opus-operating-contract.md when frontend review is requested

Rules:
- Return VERDICT: PASS, FAIL, or NEEDS_EVIDENCE.
- PASS is allowed only when every MUST requirement has code evidence and verification evidence.
- Missing screenshots/network/DOM evidence blocks frontend UX PASS.
- Missing auth/ownership/isolation evidence blocks backend security/data PASS.
- Missing file-open/content evidence blocks document/export PASS.
- Treat mock-only evidence as insufficient for live-behavior claims.

Review packet:

$packet
"@

# ---------- Helper: run packet validation and exit nonzero on failure ----------
function Invoke-PacketValidation {
    & powershell -NoProfile -ExecutionPolicy Bypass -File $validator @validationArgs
    if ($LASTEXITCODE -ne 0) {
        exit $LASTEXITCODE
    }
}

# ---------- Helper: normalize captured output to a single newline-joined string ----------
# PS 5.1 & { ... } can return an array of strings when Write-Host emits multiple lines.
# Passing an array to [regex]::Match coerces via space-join, breaking line-anchored regex.
function Normalize-Output {
    param($Output)
    if ($null -eq $Output) { return '' }
    if ($Output -is [array]) {
        return ($Output -join "`n")
    }
    return [string]$Output
}

# ---------- Helper: extract VERDICT line from output ----------
# Uses line-anchored regex (?im)^\s*VERDICT:\s*(PASS|FAIL|NEEDS_EVIDENCE)\s*$ .
# Collects ALL matching verdict values. Returns the final one if all are identical.
# If conflicting values exist, returns $null (caller treats as missing/ambiguous -> exit 22).
# Accepts string or array (normalized internally).
function Get-ReviewVerdict {
    param($Output)
    $text = Normalize-Output -Output $Output
    $matches = [regex]::Matches($text, '(?im)^\s*VERDICT:\s*(PASS|FAIL|NEEDS_EVIDENCE)\s*$')
    if ($matches.Count -eq 0) {
        return $null
    }
    $values = @($matches | ForEach-Object { $_.Groups[1].Value.ToUpper() })
    $distinct = $values | Select-Object -Unique
    if ($distinct.Count -gt 1) {
        # Conflicting verdict lines — ambiguous
        return $null
    }
    # All identical -> return the final one (last line wins)
    return $values[-1]
}

# ---------- Helper: apply formal reviewer verdict (common logic for GPT and Claude) ----------
function Assert-FormalVerdict {
    param(
        $Output,
        [string]$Label
    )
    $text = Normalize-Output -Output $Output
    $verdict = Get-ReviewVerdict -Output $text
    if ($null -eq $verdict) {
        $conflicts = [regex]::Matches($text, '(?im)^\s*VERDICT:\s*(PASS|FAIL|NEEDS_EVIDENCE)\s*$')
        if ($conflicts.Count -ge 2) {
            Write-Host "[run_governance_review] $Label formal gate: conflicting VERDICT lines found -- treating as failure" -ForegroundColor Red
        } else {
            Write-Host "[run_governance_review] $Label formal gate: no VERDICT found in output -- treating as failure" -ForegroundColor Red
        }
        exit 22
    }
    if ($verdict -eq 'FAIL') {
        Write-Host "[run_governance_review] $Label formal gate: VERDICT FAIL" -ForegroundColor Red
        exit 20
    }
    if ($verdict -eq 'NEEDS_EVIDENCE') {
        Write-Host "[run_governance_review] $Label formal gate: VERDICT NEEDS_EVIDENCE" -ForegroundColor Red
        exit 21
    }
    # Verdict is PASS
}

# ---------- Resolve effective reviewer ----------
$effectiveReviewer = $Reviewer
if ($effectiveReviewer -eq 'codex') {
    $effectiveReviewer = 'gpt'
}
$callGpt = ($effectiveReviewer -eq 'gpt') -or ($effectiveReviewer -eq 'both') -or ($effectiveReviewer -eq 'all')
$callClaude = ($effectiveReviewer -eq 'claude') -or ($effectiveReviewer -eq 'both') -or ($effectiveReviewer -eq 'all')

# ========== GPT/Codex formal gate ==========
if ($callGpt) {
    Invoke-PacketValidation
    $gptOutput = & {
        $tp = New-TemporaryFile
        $tpPath = $tp.FullName
        try {
            Set-Content -LiteralPath $tpPath -Value $reviewPrompt -Encoding UTF8
            & powershell -NoProfile -ExecutionPolicy Bypass -File $gptWrapper @('-PromptFile', $tpPath, '-WorkDir', $WorkDir, '-TimeoutSeconds', $TimeoutSeconds)
            $ec = $LASTEXITCODE
            # Do not exit here (nested & block). The outer code checks.
        } finally {
            Remove-Item -LiteralPath $tpPath -Force -ErrorAction SilentlyContinue
        }
    }
    $gptExitCode = $LASTEXITCODE
    if ($gptExitCode -ne 0) {
        Write-Host "[run_governance_review] GPT/Codex formal gate FAILED with exit code $gptExitCode" -ForegroundColor Red
        exit $gptExitCode
    }

    Assert-FormalVerdict -Output $gptOutput -Label 'GPT/Codex'

    # Verdict is PASS — print output for transparency.
    Write-Host $gptOutput
}

# ========== Claude formal/frontend gate ==========
if ($callClaude) {
    Invoke-PacketValidation
    $claudeArgs = @('-Prompt', $reviewPrompt, '-TimeoutSeconds', ([Math]::Min($TimeoutSeconds, 600)))
    if ($Frontend) { $claudeArgs += '-FrontendReview' }

    $claudeOutput = & {
        & powershell -NoProfile -ExecutionPolicy Bypass -File $claudeWrapper @claudeArgs
    }
    $claudeExitCode = $LASTEXITCODE
    if ($claudeExitCode -ne 0) {
        Write-Host "[run_governance_review] Claude formal gate FAILED with exit code $claudeExitCode" -ForegroundColor Red
        exit $claudeExitCode
    }

    Assert-FormalVerdict -Output $claudeOutput -Label 'Claude'

    # Verdict is PASS — print output for transparency.
    Write-Host $claudeOutput
}

# ========== Advisory-only Copilot CLI ==========
if ($CopilotAdvisor) {
    Invoke-PacketValidation

    $copilotAdvisoryPrompt = @"
ADVISORY_ONLY — This is a non-gating second opinion. This output MUST NOT replace or override PASS/FAIL/NEEDS_EVIDENCE from formal reviewers.

You are reviewing a SCAFFOLD deliverable as an advisory-only second opinion. Your findings are informational and do not block delivery. However, if evidence is missing for any claim, report it as NEEDS_EVIDENCE as an advisory concern.

Review packet:

$packet
"@

    $copilotOutput = & {
        & powershell -NoProfile -ExecutionPolicy Bypass -File $resolvedCopilotWrapper -Prompt $copilotAdvisoryPrompt -TimeoutSeconds $TimeoutSeconds
    }
    $copilotExitCode = $LASTEXITCODE
    if ($copilotExitCode -ne 0) {
        Write-Host ("[run_governance_review] WARNING: Copilot advisory exited with code $copilotExitCode -- advisory failure does not affect formal gate status") -ForegroundColor Yellow
    } else {
        # Print advisory output when successful.
        Write-Host $copilotOutput
        # Check for advisory NEEDS_EVIDENCE (informational only).
        $copilotVerdict = Get-ReviewVerdict -Output $copilotOutput
        if ($copilotVerdict -eq 'NEEDS_EVIDENCE') {
            Write-Host ("[run_governance_review] WARNING: Copilot advisory reports NEEDS_EVIDENCE -- advisory concern, does not block delivery") -ForegroundColor Yellow
        }
    }
}

# All formal gates passed — advisory findings are non-gating.
exit 0
