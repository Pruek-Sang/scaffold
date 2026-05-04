# ================================================================================
# invoke_gpt_reviewer.ps1
# --------------------------------------------------------------------------------
# Wrapper for OpenAI Codex CLI (GPT-5.5) as fallback reviewer.
# Used when chatgpt-reviewer subagent is unavailable.
#
# Model: gpt-5.5 (configured in ~/.codex/config.toml)
# CLI:   codex exec (non-interactive)
#
# Depends: @openai/codex (npm global) — `codex` must be on PATH
#          codex must be logged in (`codex login` completed)
# ================================================================================

param(
    [Parameter(ParameterSetName="Prompt", Position=0)]
    [string]$Prompt,

    [Parameter(ParameterSetName="File")]
    [string]$PromptFile,

    [Parameter(ParameterSetName="Stdin")]
    [switch]$FromStdin,

    [string]$Model = "gpt-5.5",

    [string]$WorkDir = "D:\Linux_Work\SCAFFOLD",

    [int]$TimeoutSeconds = 300,

    [switch]$ReviewMode,

    [switch]$SkipGitRepoCheck
)

# --------------------------------------------------------------------------------
# Guard: codex must be available
# --------------------------------------------------------------------------------
$codexPath = Get-Command codex -ErrorAction SilentlyContinue
if (-not $codexPath) {
    Write-Error "codex CLI not found on PATH. Install: npm install -g @openai/codex"
    exit 1
}

# --------------------------------------------------------------------------------
# Build the prompt
# --------------------------------------------------------------------------------
$body = ""
if ($PSCmdlet.ParameterSetName -eq "Prompt") {
    $body = $Prompt
}
elseif ($PSCmdlet.ParameterSetName -eq "File") {
    if (-not (Test-Path -LiteralPath $PromptFile)) {
        Write-Error "PromptFile not found: $PromptFile"
        exit 2
    }
    $body = Get-Content -LiteralPath $PromptFile -Raw
}
elseif ($PSCmdlet.ParameterSetName -eq "Stdin") {
    $body = [Console]::In.ReadToEnd()
}
else {
    # no parameter set → read from stdin by default
    $body = [Console]::In.ReadToEnd()
}

if ([string]::IsNullOrWhiteSpace($body)) {
    Write-Error "No prompt received. Provide -Prompt, -PromptFile, or pipe text via stdin."
    exit 3
}

# --------------------------------------------------------------------------------
# Prepare the codex command
# --------------------------------------------------------------------------------
$cmd = if ($ReviewMode) { "review" } else { "exec" }
# --skip-git-repo-check only valid for 'exec', not 'review'
$skipGit = if ((-not $ReviewMode) -and $SkipGitRepoCheck) { "--skip-git-repo-check" } else { "" }

# Wrap prompt as system instruction for reviewer behavior
$systemPrefix = @"
You are a senior code reviewer. Your job is to rigorously review code against its original requirements.
Return ONLY a structured verdict in this format:

VERDICT: PASS|FAIL
ISSUES FOUND:
- [CRITICAL|WARNING|INFO] description
RECOMMENDATIONS:
- recommendation
SUMMARY: one-paragraph summary

---
REVIEW TASK:
"@

$fullPrompt = $systemPrefix + $body

# --------------------------------------------------------------------------------
# Execute codex
# --------------------------------------------------------------------------------
$tempFile = [System.IO.Path]::GetTempFileName()
try {
    # Write prompt to temp file to avoid stdin/encoding issues
    [System.IO.File]::WriteAllText($tempFile, $fullPrompt, [System.Text.Encoding]::UTF8)

    Write-Host "[invoke_gpt_reviewer] calling codex $cmd with model=$Model ..." -ForegroundColor Cyan

    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    $output = Get-Content -LiteralPath $tempFile -Raw | & codex $cmd $skipGit -c model="$Model" -
    $sw.Stop()

    Write-Host "[invoke_gpt_reviewer] completed in $([math]::Round($sw.Elapsed.TotalSeconds,1))s" -ForegroundColor Green

    # clean up stderr pollution from codex (it prints version info to stderr)
    return $output -replace "^OpenAI Codex.*\r?\n?", ""
}
catch {
    Write-Error "codex $cmd failed: $_"
    exit 4
}
finally {
    if (Test-Path $tempFile) {
        Remove-Item $tempFile -Force -ErrorAction SilentlyContinue
    }
}
