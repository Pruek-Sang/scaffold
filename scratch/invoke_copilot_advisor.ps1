<#
.SYNOPSIS
    Invoke GitHub Copilot CLI as a read-only second-opinion advisor for SCAFFOLD.

.DESCRIPTION
    Wraps `gh copilot` with safety guarantees:
    - Default: read-only advisory mode (no write, no shell, no built-in MCPs, no remote control)
    - Optional: -AllowTools switches to full tool access for non-interactive scripting
    - Token obtained via gh auth token, set in environment only for the call, then restored.
    - No token ever written to stdout/stderr.
    - Structured JSON or plain-text output.
    - Idle timeout: if temp output files stop growing for IdleTimeoutSeconds, stops job.

.PARAMETER Prompt
    The prompt text to send to Copilot. Mandatory. Never mutated by this wrapper.

.PARAMETER Model
    Optional model override (e.g. "gpt-5.2"). Empty string = omit flag.

.PARAMETER GhPath
    Full path to gh.exe. Default: "C:\Program Files\GitHub CLI\gh.exe".

.PARAMETER TimeoutSeconds
    Hard total timeout for the Copilot call (10..1800). Default 90.

.PARAMETER IdleTimeoutSeconds
    If output files have no size growth for this many seconds, treat as idle timeout (10..1800). Default 60.

.PARAMETER Json
    Switch. Request JSON output format from Copilot CLI.

.PARAMETER AllowTools
    Switch. Allow all tools (write, shell, etc.). Default is advisory/read-only only.

.PARAMETER RecoverPowerShellFileQuoting
    Switch. If set, attempts to recover known PowerShell -File parameter leakage
    (-TimeoutSeconds, -GhPath, -Model, -Json, -AllowTools) from the end of the
    Prompt string. Default OFF - Prompt passed verbatim.

.EXAMPLE
    .\invoke_copilot_advisor.ps1 -Prompt "Review this error: ..."

.EXAMPLE
    .\invoke_copilot_advisor.ps1 -Prompt "Explain this function" -Json

.EXAMPLE
    .\invoke_copilot_advisor.ps1 -Prompt "Run git status" -AllowTools -Model "gpt-5.2"
#>

param(
    [Parameter(Mandatory = $true)]
    [string]$Prompt,

    [Parameter(Mandatory = $false)]
    [string]$Model = '',

    [Parameter(Mandatory = $false)]
    [string]$GhPath = 'C:\Program Files\GitHub CLI\gh.exe',

    [Parameter(Mandatory = $false)]
    [ValidateRange(10, 1800)]
    [int]$TimeoutSeconds = 90,

    [Parameter(Mandatory = $false)]
    [ValidateRange(10, 1800)]
    [int]$IdleTimeoutSeconds = 60,

    [Parameter(Mandatory = $false)]
    [switch]$Json,

    [Parameter(Mandatory = $false)]
    [switch]$AllowTools,

    [Parameter(Mandatory = $false)]
    [switch]$RecoverPowerShellFileQuoting
)

# ---------- Preliminaries ----------
$ErrorActionPreference = 'Stop'

# ---------- Helper functions (must be defined before any call site) ----------
# Recovery-mode parameter tracking (populated by RecoverPowerShellFileQuoting)
$script:recoverySwitches = @{
    GhPathRecovered       = ''
    ModelRecovered        = $null
    TimeoutSecondsRecovered = $null
    JsonDetected          = $false
    AllowToolsDetected    = $false
}

function Sanitize-Output {
    param([string]$Text, [string]$Token)
    if ([string]::IsNullOrEmpty($Text)) { return $Text }
    if (-not [string]::IsNullOrEmpty($Token)) {
        $escaped = [regex]::Escape($Token)
        $Text = $Text -replace $escaped, '***'
    }
    $Text = $Text -replace '(?i)(token|bearer)\s+\S+', '${1} ***'
    return $Text
}

function Write-ErrorBlock {
    param(
        [string]$Reason,
        [int]$ExitCode,
        [bool]$TimedOut,
        [bool]$IdleTimedOut,
        [string]$StdErr,
        [string]$StdOut
    )
    Write-Host 'COPILOT ADVISOR ERROR'
    Write-Host "Reason: $Reason"
    Write-Host "ExitCode: $ExitCode"
    Write-Host "TimedOut: $TimedOut"
    Write-Host "IdleTimedOut: $IdleTimedOut"
    Write-Host 'StdErr:'
    if (-not [string]::IsNullOrEmpty($StdErr)) {
        Write-Host $StdErr
    }
    Write-Host 'StdOut:'
    if (-not [string]::IsNullOrEmpty($StdOut)) {
        Write-Host $StdOut
    }
}

# ---------- Prompt mutation (opt-in only) ----------
if ($RecoverPowerShellFileQuoting) {
    Write-Verbose 'RecoverPowerShellFileQuoting enabled - attempting parameter recovery from Prompt end.'
    $recoveredPrompt = $Prompt

    # Continuously strip supported parameters from the END of the prompt (each extraction
    # may expose the next parameter as the new end-of-string). Supported only:
    # -TimeoutSeconds <int>, -GhPath <path>, -Model <string>, -Json, -AllowTools, -RecoverPowerShellFileQuoting.
    # No generic -anything stripping.
    $anyStripped = $true
    while ($anyStripped) {
        $anyStripped = $false
        $trimmed = $recoveredPrompt.TrimEnd()

        # Try -TimeoutSeconds <digits>
        $tsMatch = [regex]::Match($trimmed, '\s+-TimeoutSeconds\s+(\d+)\s*$')
        if ($tsMatch.Success) {
            $leakedVal = [int]$tsMatch.Groups[1].Value
            if ($leakedVal -ge 10 -and $leakedVal -le 1800) {
                $script:recoverySwitches.TimeoutSecondsRecovered = $leakedVal
                $TimeoutSeconds = $leakedVal
            }
            $recoveredPrompt = $trimmed.Substring(0, $tsMatch.Index).TrimEnd()
            $anyStripped = $true
            continue
        }

        # Try -GhPath with double quotes, single quotes, or bare
        $dblQ = [regex]::Match($trimmed, '\s+-GhPath\s+"([^"]*)"\s*$')
        $sngQ = [regex]::Match($trimmed, "\s+-GhPath\s+'([^']*)'\s*$")
        $bare = [regex]::Match($trimmed, '\s+-GhPath\s+(\S+)\s*$')
        if ($dblQ.Success) {
            $script:recoverySwitches.GhPathRecovered = $dblQ.Groups[1].Value
            $recoveredPrompt = $trimmed.Substring(0, $dblQ.Index).TrimEnd()
            $anyStripped = $true
            continue
        }
        if ($sngQ.Success) {
            $script:recoverySwitches.GhPathRecovered = $sngQ.Groups[1].Value
            $recoveredPrompt = $trimmed.Substring(0, $sngQ.Index).TrimEnd()
            $anyStripped = $true
            continue
        }
        if ($bare.Success) {
            $script:recoverySwitches.GhPathRecovered = $bare.Groups[1].Value
            $recoveredPrompt = $trimmed.Substring(0, $bare.Index).TrimEnd()
            $anyStripped = $true
            continue
        }

        # Try -Model <word>
        $mdMatch = [regex]::Match($trimmed, '\s+-Model\s+(\S+)\s*$')
        if ($mdMatch.Success) {
            $script:recoverySwitches.ModelRecovered = $mdMatch.Groups[1].Value
            $recoveredPrompt = $trimmed.Substring(0, $mdMatch.Index).TrimEnd()
            $anyStripped = $true
            continue
        }

        # Try -Json switch
        if ($trimmed -match '\s*-Json\s*$') {
            $script:recoverySwitches.JsonDetected = $true
            $recoveredPrompt = $trimmed -replace '\s*-Json\s*$', ''
            $recoveredPrompt = $recoveredPrompt.TrimEnd()
            $anyStripped = $true
            continue
        }

        # Try -AllowTools switch
        if ($trimmed -match '\s*-AllowTools\s*$') {
            $script:recoverySwitches.AllowToolsDetected = $true
            $recoveredPrompt = $trimmed -replace '\s*-AllowTools\s*$', ''
            $recoveredPrompt = $recoveredPrompt.TrimEnd()
            $anyStripped = $true
            continue
        }

        # Try -RecoverPowerShellFileQuoting (self-reference, no effect)
        if ($trimmed -match '\s*-RecoverPowerShellFileQuoting\s*$') {
            $recoveredPrompt = $trimmed -replace '\s*-RecoverPowerShellFileQuoting\s*$', ''
            $recoveredPrompt = $recoveredPrompt.TrimEnd()
            $anyStripped = $true
            continue
        }
    }

    # Apply recovered values to active parameters (overrides explicit params if leaked)
    if ($script:recoverySwitches.GhPathRecovered) {
        $GhPath = $script:recoverySwitches.GhPathRecovered
    }
    if ($script:recoverySwitches.ModelRecovered) {
        $Model = $script:recoverySwitches.ModelRecovered
    }
    if ($script:recoverySwitches.TimeoutSecondsRecovered) {
        $TimeoutSeconds = $script:recoverySwitches.TimeoutSecondsRecovered
    }
    if ($script:recoverySwitches.JsonDetected) {
        $Json = $true
    }
    if ($script:recoverySwitches.AllowToolsDetected) {
        $AllowTools = $true
    }

    $Prompt = $recoveredPrompt
    # Only length in verbose - never the actual prompt
    Write-Verbose "Recovery complete. PromptLength=$($Prompt.Length) chars, switches applied: detected Json=$($recoverySwitches.JsonDetected) AllowTools=$($recoverySwitches.AllowToolsDetected) GhPath=$($recoverySwitches.GhPathRecovered -ne '') Model=$($recoverySwitches.ModelRecovered -ne $null) TimeoutSeconds=$($recoverySwitches.TimeoutSecondsRecovered)"
}
else {
    Write-Verbose 'RecoverPowerShellFileQuoting disabled - Prompt passed verbatim.'
}

# Validate GhPath
if (-not (Test-Path -LiteralPath $GhPath -PathType Leaf)) {
    Write-ErrorBlock -Reason "GitHub CLI not found at: $GhPath" -ExitCode 1 -TimedOut $false -IdleTimedOut $false -StdErr '' -StdOut ''
    exit 1
}

# ---------- Token handling ----------
Write-Verbose 'Obtaining auth token from gh auth token...'
$token = & $GhPath auth token 2>$null
if ($LASTEXITCODE -ne 0 -or [string]::IsNullOrEmpty($token)) {
    Write-ErrorBlock -Reason 'gh auth token failed. Run gh auth login first.' -ExitCode 1 -TimedOut $false -IdleTimedOut $false -StdErr '' -StdOut ''
    exit 1
}

# ---------- Derive output format ----------
$fmt = if ($Json) { 'json' } else { 'text' }

# ---------- Verbose summary (no secrets) ----------
$modeLabel = if ($AllowTools) { '--allow-all-tools' } else { '--disable-builtin-mcps --deny-tool=write --deny-tool=shell(*) --no-remote' }
$modelLabel = if ($Model) { $Model } else { 'default' }
Write-Verbose "Invoking: $GhPath copilot -p '...' --silent --output-format $fmt $modeLabel [model=$modelLabel]"
Write-Verbose "Hard timeout: ${TimeoutSeconds}s, Idle timeout: ${IdleTimeoutSeconds}s"

# ---------- Build argument list ----------
$ghArgs = @(
    'copilot'
    '-p'
    $Prompt
    '--silent'
    '--output-format'
    $fmt
)

if (-not [string]::IsNullOrEmpty($Model)) {
    $ghArgs += '--model'
    $ghArgs += $Model
}

if ($AllowTools) {
    $ghArgs += '--allow-all-tools'
}
else {
    # Use exact joined form: --deny-tool=write and --deny-tool=shell(*)
    $ghArgs += @(
        '--disable-builtin-mcps'
        '--deny-tool=write'
        '--deny-tool=shell(*)'
        '--no-remote'
    )
}

$ghArgs += '--no-auto-update'

# ---------- Invocation ----------
$previousToken = $env:GH_TOKEN
$env:GH_TOKEN = $token

$stdout = ''
$stderr = ''
$exitCode = -1
$outFile = ''
$errFile = ''
$exitFile = ''
$job = $null
$timedOut = $false
$idleTimedOut = $false

try {
    $outFile = [System.IO.Path]::GetTempFileName()
    $errFile = [System.IO.Path]::GetTempFileName()
    $exitFile = [System.IO.Path]::GetTempFileName()
    Set-Content -LiteralPath $exitFile -Value '-1' -NoNewline -Encoding UTF8 -ErrorAction SilentlyContinue

    Write-Verbose "Out: $outFile"
    Write-Verbose "Err: $errFile"
    Write-Verbose "ExitSentinel: $exitFile"

    $job = Start-Job -ScriptBlock {
        param($exe, $argsArr, $outF, $errF, $exitF, $tok)
        $env:GH_TOKEN = $tok
        & $exe @argsArr 1> $outF 2> $errF
        $ec = $LASTEXITCODE
        Set-Content -LiteralPath $exitF -Value $ec.ToString() -NoNewline -Encoding UTF8 -Force
    } -ArgumentList $GhPath, $ghArgs, $outFile, $errFile, $exitFile, $token

    # ---------- Idle timeout monitoring loop ----------
    $totalElapsed = 0
    $idleStart = [datetime]::UtcNow
    $lastOutSize = 0
    $lastErrSize = 0
    $monitorInterval = 5

    while ($totalElapsed -lt $TimeoutSeconds) {
        $remaining = $TimeoutSeconds - $totalElapsed
        $waitFor = [math]::Min($monitorInterval, $remaining)
        $jobCompleted = Wait-Job -Job $job -Timeout $waitFor
        $totalElapsed += $waitFor

        if ($jobCompleted -ne $null) {
            break
        }

        # Check idle timeout: has file size grown?
        $currOutSize = 0
        $currErrSize = 0
        if (Test-Path -LiteralPath $outFile) {
            $currOutSize = (Get-Item -LiteralPath $outFile).Length
        }
        if (Test-Path -LiteralPath $errFile) {
            $currErrSize = (Get-Item -LiteralPath $errFile).Length
        }

        if ($currOutSize -gt $lastOutSize -or $currErrSize -gt $lastErrSize) {
            # Activity detected - reset idle timer
            $idleStart = [datetime]::UtcNow
            $lastOutSize = $currOutSize
            $lastErrSize = $currErrSize
            Write-Verbose "Activity detected at ${totalElapsed}s (out=${currOutSize}B err=${currErrSize}B)"
        }
        else {
            # No growth - check if idle threshold exceeded
            $idleDuration = [datetime]::UtcNow - $idleStart
            if ($idleDuration.TotalSeconds -ge $IdleTimeoutSeconds) {
                $idleTimedOut = $true
                Write-Verbose "Idle timeout triggered: no output growth for $IdleTimeoutSeconds seconds"
                break
            }
            Write-Verbose "No activity for $([int]$idleDuration.TotalSeconds)s / ${IdleTimeoutSeconds}s"
        }
    }

    if ($jobCompleted -eq $null) {
        $timedOut = (-not $idleTimedOut)
        Stop-Job -Job $job -ErrorAction SilentlyContinue
        Remove-Job -Job $job -Force -ErrorAction SilentlyContinue
        $job = $null

        # Read partial output for diagnostics
        if (Test-Path -LiteralPath $outFile) {
            $stdout = Get-Content -LiteralPath $outFile -Raw -ErrorAction SilentlyContinue
        }
        if (Test-Path -LiteralPath $errFile) {
            $stderr = Get-Content -LiteralPath $errFile -Raw -ErrorAction SilentlyContinue
        }
        $stderr = Sanitize-Output -Text $stderr -Token $token
        $stdout = Sanitize-Output -Text $stdout -Token $token

        $reason = if ($idleTimedOut) {
            "Copilot CLI idle timeout: no output growth for ${IdleTimeoutSeconds}s (total ${totalElapsed}s elapsed)"
        } else {
            "Copilot CLI hard timeout after ${TimeoutSeconds}s"
        }
        Write-ErrorBlock -Reason $reason -ExitCode 1 -TimedOut $timedOut -IdleTimedOut $idleTimedOut -StdErr $stderr -StdOut $stdout
        exit 1
    }

    # Job completed cleanly
    Receive-Job -Job $job -ErrorAction SilentlyContinue | Out-Null
    Remove-Job -Job $job -Force -ErrorAction SilentlyContinue
    $job = $null

    # Read exit code from sentinel file
    if (Test-Path -LiteralPath $exitFile) {
        $ecString = Get-Content -LiteralPath $exitFile -Raw -ErrorAction SilentlyContinue
        if ($ecString -match '^(-?\d+)$') {
            $exitCode = [int]$Matches[1]
        }
    }

    # Read output from temp files
    if (Test-Path -LiteralPath $outFile) {
        $stdout = Get-Content -LiteralPath $outFile -Raw -ErrorAction SilentlyContinue
    }
    if (Test-Path -LiteralPath $errFile) {
        $stderr = Get-Content -LiteralPath $errFile -Raw -ErrorAction SilentlyContinue
    }
}
finally {
    if ($previousToken) {
        $env:GH_TOKEN = $previousToken
    }
    else {
        Remove-Item Env:GH_TOKEN -ErrorAction SilentlyContinue
    }

    if ($outFile -and (Test-Path -LiteralPath $outFile)) {
        Remove-Item -LiteralPath $outFile -Force -ErrorAction SilentlyContinue
    }
    if ($errFile -and (Test-Path -LiteralPath $errFile)) {
        Remove-Item -LiteralPath $errFile -Force -ErrorAction SilentlyContinue
    }
    if ($exitFile -and (Test-Path -LiteralPath $exitFile)) {
        Remove-Item -LiteralPath $exitFile -Force -ErrorAction SilentlyContinue
    }
    if ($job) {
        Remove-Job -Job $job -Force -ErrorAction SilentlyContinue
    }
}

# ---------- Output / Error handling ----------
if ($exitCode -ne 0) {
    $sanitizedStderr = Sanitize-Output -Text $stderr -Token $token
    $sanitizedStdout = Sanitize-Output -Text $stdout -Token $token

    Write-ErrorBlock -Reason "Copilot CLI exited with code $exitCode" -ExitCode $exitCode -TimedOut $false -IdleTimedOut $false -StdErr $sanitizedStderr -StdOut $sanitizedStdout
    exit $exitCode
}

# Success - sanitize output before writing to stdout
$sanitizedStdout = Sanitize-Output -Text $stdout -Token $token
$sanitizedStdout.Trim()
exit 0
