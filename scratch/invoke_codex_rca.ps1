# ================================================================================
# invoke_codex_rca.ps1
# --------------------------------------------------------------------------------
# Codex CLI wrapper for SCAFFOLD root-cause analysis.
#
# This is not a generic code review wrapper. It forces evidence-first RCA before
# Cipher or a worker fixes CI/CD, Cloud Run, live acceptance, DB schema, export,
# NLP/materialization, or Brief/Canvas/Documents runtime failures.
# ================================================================================

param(
    [Parameter(ParameterSetName = "Packet", Mandatory = $true)]
    [string]$PacketPath,

    [Parameter(ParameterSetName = "Prompt")]
    [string]$Prompt,

    [Parameter(ParameterSetName = "File")]
    [string]$PromptFile,

    [Parameter(ParameterSetName = "Stdin")]
    [switch]$FromStdin,

    [string]$Model = "gpt-5.5",

    [string]$WorkDir = "D:\Linux_Work\SCAFFOLD",

    [string]$OutPath,

    [int]$TimeoutSeconds = 600,

    [switch]$SkipGitRepoCheck
)

$ErrorActionPreference = "Stop"

function Read-Body {
    if ($PSCmdlet.ParameterSetName -eq "Packet") {
        if (-not (Test-Path -LiteralPath $PacketPath)) {
            Write-Error "PacketPath not found: $PacketPath"
            exit 2
        }
        return Get-Content -LiteralPath $PacketPath -Raw
    }

    if ($PSCmdlet.ParameterSetName -eq "Prompt") {
        return $Prompt
    }

    if ($PSCmdlet.ParameterSetName -eq "File") {
        if (-not (Test-Path -LiteralPath $PromptFile)) {
            Write-Error "PromptFile not found: $PromptFile"
            exit 2
        }
        return Get-Content -LiteralPath $PromptFile -Raw
    }

    return [Console]::In.ReadToEnd()
}

function Get-RcaVerdict {
    param([string]$Text)
    $matches = [regex]::Matches($Text, '(?im)^\s*VERDICT:\s*(ROOT_CAUSE_CONFIRMED|NEEDS_MORE_EVIDENCE|WRONG_HYPOTHESIS)\s*$')
    if ($matches.Count -ne 1) {
        return $null
    }
    return $matches[0].Groups[1].Value
}

$codexPath = Get-Command codex -ErrorAction SilentlyContinue
if (-not $codexPath) {
    Write-Error "codex CLI not found on PATH. Install and login to Codex CLI before using this RCA gate."
    exit 1
}

$body = Read-Body
if ([string]::IsNullOrWhiteSpace($body)) {
    Write-Error "No RCA packet or prompt content received."
    exit 3
}

$systemPrompt = @"
You are Codex RCA, a strict senior production incident analyst for SCAFFOLD.

Your job is root-cause analysis, not generic code review and not implementation.
Use only evidence in the packet plus the repository files you inspect.

Rules:
- Do not guess from a single hypothesis.
- Distinguish proven facts from assumptions.
- Prefer direct evidence: failing log, stack trace, command output, Cloud Run log,
  GitHub Actions job log, DB schema, migration, route, API response, and actual code path.
- If evidence is insufficient, return NEEDS_MORE_EVIDENCE and name the exact missing evidence.
- If the packet hypothesis is contradicted by evidence, return WRONG_HYPOTHESIS.
- If root cause is proven, return ROOT_CAUSE_CONFIRMED with the smallest safe fix.
- Do not expose or repeat secrets.
- Do not recommend weakening tests, faking artifacts, bypassing auth, or mocking live proof.

Return ONLY this schema:

VERDICT: ROOT_CAUSE_CONFIRMED | NEEDS_MORE_EVIDENCE | WRONG_HYPOTHESIS

PROVEN_ROOT_CAUSE:
<one concise paragraph or NOT_PROVEN>

DISPROVEN_HYPOTHESES:
- <hypothesis and evidence that disproves it, or NONE>

EVIDENCE_USED:
- <file/log/command/line/path used>

FAIL_PATH:
<failing request/job/route/function/migration chain>

MINIMAL_FIX:
<smallest product/test/infrastructure fix, or NONE until more evidence>

REGRESSION_TESTS:
- <test command or scenario that must pass>

DO_NOT_TOUCH:
- <files/systems that should not be changed for this RCA>

NEXT_COMMANDS:
- <exact commands or evidence collection steps>

CONFIDENCE:
LOW | MEDIUM | HIGH

---
RCA PACKET:
"@

$fullPrompt = $systemPrompt + "`r`n" + $body
$tempFile = [System.IO.Path]::GetTempFileName()
$proc = $null

try {
    [System.IO.File]::WriteAllText($tempFile, $fullPrompt, [System.Text.Encoding]::UTF8)

    $codexExe = (Get-Command codex -ErrorAction Stop).Source
    if ($codexExe.EndsWith(".ps1", [System.StringComparison]::OrdinalIgnoreCase)) {
        $cmdShim = [System.IO.Path]::ChangeExtension($codexExe, ".cmd")
        if (Test-Path -LiteralPath $cmdShim) {
            $codexExe = $cmdShim
        }
    }
    $args = @("exec")
    if ($SkipGitRepoCheck) {
        $args += "--skip-git-repo-check"
    }
    $args += "-c"
    $args += "model=$Model"
    $args += "-"

    Write-Host "[invoke_codex_rca] calling codex exec with model=$Model ..." -ForegroundColor Cyan

    $psi = New-Object System.Diagnostics.ProcessStartInfo
    if ($codexExe.EndsWith(".ps1", [System.StringComparison]::OrdinalIgnoreCase)) {
        $psi.FileName = "powershell.exe"
        $quotedCodex = '"' + $codexExe.Replace('"', '\"') + '"'
        $psi.Arguments = "-NoProfile -ExecutionPolicy Bypass -File $quotedCodex " + ($args -join " ")
    }
    else {
        $psi.FileName = $codexExe
        $psi.Arguments = $args -join " "
    }
    $psi.RedirectStandardInput = $true
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $psi.UseShellExecute = $false
    $psi.CreateNoWindow = $true
    $psi.WorkingDirectory = $WorkDir

    $proc = New-Object System.Diagnostics.Process
    $proc.StartInfo = $psi
    $proc.Start() | Out-Null

    $proc.StandardInput.Write((Get-Content -LiteralPath $tempFile -Raw))
    $proc.StandardInput.Close()

    $stdoutTask = $proc.StandardOutput.ReadToEndAsync()
    $stderrTask = $proc.StandardError.ReadToEndAsync()

    $sw = [Diagnostics.Stopwatch]::StartNew()
    $exited = $proc.WaitForExit($TimeoutSeconds * 1000)
    $sw.Stop()

    if (-not $exited) {
        Write-Host "[invoke_codex_rca] codex timed out after ${TimeoutSeconds}s -- killing process" -ForegroundColor Red
        $proc.Kill()
        $proc.WaitForExit(5000) | Out-Null
        exit 124
    }

    $stdout = $stdoutTask.Result
    $stderr = $stderrTask.Result

    if ($proc.ExitCode -ne 0) {
        if (-not [string]::IsNullOrWhiteSpace($stderr)) {
            Write-Host $stderr -ForegroundColor Red
        }
        Write-Error "codex exec failed with exit code $($proc.ExitCode)"
        exit $proc.ExitCode
    }

    $cleanOutput = $stdout -replace "^OpenAI Codex.*\r?\n?", ""
    if ($OutPath) {
        $outDir = Split-Path -Parent $OutPath
        if ($outDir) {
            New-Item -ItemType Directory -Force -Path $outDir | Out-Null
        }
        [System.IO.File]::WriteAllText($OutPath, $cleanOutput, [System.Text.Encoding]::UTF8)
    }

    Write-Output $cleanOutput
    Write-Host "[invoke_codex_rca] completed in $([math]::Round($sw.Elapsed.TotalSeconds, 1))s" -ForegroundColor Green

    $verdict = Get-RcaVerdict -Text $cleanOutput
    if (-not $verdict) {
        Write-Error "No single valid RCA VERDICT found. Expected ROOT_CAUSE_CONFIRMED, NEEDS_MORE_EVIDENCE, or WRONG_HYPOTHESIS."
        exit 20
    }

    if ($verdict -eq "ROOT_CAUSE_CONFIRMED") {
        exit 0
    }
    if ($verdict -eq "NEEDS_MORE_EVIDENCE") {
        exit 21
    }
    if ($verdict -eq "WRONG_HYPOTHESIS") {
        exit 22
    }
}
catch {
    Write-Error "invoke_codex_rca failed: $_"
    exit 4
}
finally {
    if ($proc) {
        try {
            if (-not $proc.HasExited) {
                $proc.Kill()
            }
        }
        catch {
            # Process may never have been associated with a native process if launch failed.
        }
    }
    if ($proc) {
        $proc.Dispose()
    }
    if (Test-Path -LiteralPath $tempFile) {
        Remove-Item -LiteralPath $tempFile -Force -ErrorAction SilentlyContinue
    }
}
