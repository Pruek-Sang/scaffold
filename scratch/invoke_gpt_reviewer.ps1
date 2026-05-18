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

VERDICT: PASS|FAIL|NEEDS_EVIDENCE
ISSUES FOUND:
- [CRITICAL|WARNING|INFO] description
RECOMMENDATIONS:
- recommendation
SUMMARY: one-paragraph summary

Evidence gate rule: Before issuing PASS, verify that every MUST requirement in the
acceptance contract is backed by code evidence AND verification evidence (test log,
screenshot, network trace, runtime log, etc.). If any MUST requirement lacks the
required proof, return NEEDS_EVIDENCE — even if the code appears correct. Do not
infer missing evidence. Do not treat mock-only tests as proof of live behavior.

---
REVIEW TASK:
"@

$fullPrompt = $systemPrefix + $body

# --------------------------------------------------------------------------------
# Execute codex with timeout enforcement via System.Diagnostics.Process
# --------------------------------------------------------------------------------
$tempFile = [System.IO.Path]::GetTempFileName()
try {
    # Write prompt to temp file to avoid stdin/encoding issues
    [System.IO.File]::WriteAllText($tempFile, $fullPrompt, [System.Text.Encoding]::UTF8)

    Write-Host "[invoke_gpt_reviewer] calling codex $cmd with model=$Model ..." -ForegroundColor Cyan

    $codexExe = (Get-Command codex -ErrorAction SilentlyContinue).Source
    if (-not $codexExe) {
        Write-Error "codex CLI not found on PATH."
        exit 1
    }

    # Build argument list for codex
    $codexArgsList = @($cmd)
    if ($skipGit) { $codexArgsList += $skipGit }
    $codexArgsList += '-c', "model=$Model", '-'

    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = $codexExe
    $psi.Arguments = $codexArgsList -join ' '
    $psi.RedirectStandardInput = $true
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $psi.UseShellExecute = $false
    $psi.CreateNoWindow = $true
    $psi.WorkingDirectory = $WorkDir

    $proc = New-Object System.Diagnostics.Process
    $proc.StartInfo = $psi
    $proc.Start() | Out-Null

    # Write prompt content to stdin and close
    $stdinWriter = $proc.StandardInput
    $fullPromptContent = Get-Content -LiteralPath $tempFile -Raw
    $stdinWriter.Write($fullPromptContent)
    $stdinWriter.Close()

    # Read stdout/stderr asynchronously
    $stdoutTask = $proc.StandardOutput.ReadToEndAsync()
    $stderrTask = $proc.StandardError.ReadToEndAsync()

    # Wait with timeout
    $swElapsed = [Diagnostics.Stopwatch]::StartNew()
    $exited = $proc.WaitForExit($TimeoutSeconds * 1000)
    $swElapsed.Stop()

    if (-not $exited) {
        # Timed out — kill and exit 124
        Write-Host "[invoke_gpt_reviewer] codex $cmd timed out after ${TimeoutSeconds}s -- killing process" -ForegroundColor Red
        $proc.Kill()
        $proc.WaitForExit(5000)
        $stdoutTask.Wait(1000) | Out-Null
        $stderrTask.Wait(1000) | Out-Null
        exit 124
    }

    $output = $stdoutTask.Result
    $stderrOutput = $stderrTask.Result
    $codexExitCode = $proc.ExitCode

    if ($codexExitCode -ne 0) {
        Write-Host "[invoke_gpt_reviewer] codex $cmd FAILED with exit code $codexExitCode" -ForegroundColor Red
        exit $codexExitCode
    }

    Write-Host "[invoke_gpt_reviewer] completed in $([math]::Round($swElapsed.Elapsed.TotalSeconds,1))s" -ForegroundColor Green

    # clean up stderr pollution from codex (it prints version info to stderr)
    return $output -replace "^OpenAI Codex.*\r?\n?", ""
}
catch {
    Write-Error "codex $cmd failed: $_"
    exit 4
}
finally {
    if ($proc -and (-not $proc.HasExited)) {
        $proc.Kill()
    }
    if ($proc) { $proc.Dispose() }
    if (Test-Path $tempFile) {
        Remove-Item $tempFile -Force -ErrorAction SilentlyContinue
    }
}
