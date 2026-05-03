<#
.SYNOPSIS
    Invoke jcode as a safe read-only second-opinion advisor for SCAFFOLD Agent OS.

.DESCRIPTION
    Wraps 'jcode run' with strict safety hardening:
    - By default, a SAFE ADVISOR preamble is prepended to every prompt.
      The preamble instructs jcode to act as a read-only advisor that does not
      delete/modify files, run destructive shell/git commands, or take any
      action without explicit user confirmation.
    - Optional -UnsafeNoPreamble switch DISABLES the preamble (with warning).
    - jcode is auto-detected in this order: explicit -JcodePath → Get-Command →
      default installed path.
    - Environment variable JCODE_NO_TELEMETRY=1 is set in the child process
      environment (never mutates the parent).
    - -Model and -ProviderProfile are accepted as reserved documentation
      parameters but are NOT forwarded (jcode run does not support them).

.PARAMETER Prompt
    The prompt/question to send to jcode. Forwarded as a single argument.
    The safety preamble is prepended unless -UnsafeNoPreamble is used.

.PARAMETER JcodePath
    Explicit path to the jcode executable. If empty, discovered from PATH,
    then from the default install path.

.PARAMETER TimeoutSeconds
    Maximum execution time (10..1800). Default 180.

.PARAMETER Model
    Reserved/not-forwarded: accepted for compatibility but NOT passed to jcode.
    jcode 'run' does not support --model. Reported in verbose notes.

.PARAMETER ProviderProfile
    Reserved/not-forwarded: accepted for compatibility but NOT passed to jcode.
    jcode 'run' does not support --provider-profile. Reported in verbose notes.

.PARAMETER InstallHint
    If set, prints install guidance and exits without running jcode.

.PARAMETER UnsafeNoPreamble
    DISABLES the safety preamble. Use only for manual override when you
    explicitly need jcode to act without restrictions. Prints a warning to
    both stdout and stderr when used.

.EXAMPLE
    # Default safe invocation
    .\invoke_jcode_advisor.ps1 -Prompt "Review this error log and suggest fixes"

.EXAMPLE
    # Explicit path with longer timeout
    .\invoke_jcode_advisor.ps1 -JcodePath "C:\Users\Welcome\AppData\Local\jcode\bin\jcode.exe" -Prompt "Analyze this code" -TimeoutSeconds 60

.EXAMPLE
    # Unrestricted mode (with warning)
    .\invoke_jcode_advisor.ps1 -Prompt "Run git status" -UnsafeNoPreamble
#>

param(
    [Parameter(Mandatory = $true)]
    [string]$Prompt,

    [Parameter(Mandatory = $false)]
    [string]$JcodePath = '',

    [Parameter(Mandatory = $false)]
    [ValidateRange(10, 1800)]
    [int]$TimeoutSeconds = 180,

    [Parameter(Mandatory = $false)]
    [string]$Model = '',

    [Parameter(Mandatory = $false)]
    [string]$ProviderProfile = '',

    [Parameter(Mandatory = $false)]
    [switch]$InstallHint,

    [Parameter(Mandatory = $false)]
    [switch]$UnsafeNoPreamble
)

$ErrorActionPreference = 'Stop'

# ---------- Constants ----------
$DefaultInstallPath = 'C:\Users\Welcome\AppData\Local\jcode\bin\jcode.exe'

# ---------------------------------------------------------------------------
# SAFE ADVISOR PREAMBLE
# ---------------------------------------------------------------------------
$SafeAdvisorPreamble = @'
[SYSTEM: SCAFFOLD SAFE ADVISOR MODE]
You are operating as a READ-ONLY advisor within the SCAFFOLD Agent OS.
RESTRICTIONS (MANDATORY — YOU MUST FOLLOW THESE):
1. DO NOT delete, move, rename, or modify any files or directories.
2. DO NOT execute destructive shell or git commands including but not limited to:
   rm, del, rmdir, Remove-Item, rmdir /s, del /f, git clean, git reset --hard,
   git push --force, format, recursive delete, or any command that could destroy data.
3. DO NOT modify files on disk unless the user explicitly requests editing through
   a controlled SCAFFOLD workflow with confirmed user intent.
4. IF a destructive action seems necessary — STOP and ask the user for explicit
   confirmation including the exact path and command to be executed.
5. PREFER to provide analysis, plans, diff suggestions, and test recommendations
   rather than direct modification.

You may review, analyze, explain, suggest, diff, and propose tests.
'@

# ---------------------------------------------------------------------------
# PREAMBLE APPLICATION
# ---------------------------------------------------------------------------
$EffectivePrompt = $Prompt
if ($UnsafeNoPreamble) {
    $warningMsg = 'WARNING: -UnsafeNoPreamble is active. Safety preamble is DISABLED. jcode may execute destructive actions.'
    Write-Warning $warningMsg
    # Also write to stderr so callers capturing stderr can detect the override
    [Console.Error]::WriteLine($warningMsg)
} else {
    $EffectivePrompt = $SafeAdvisorPreamble + "`n`n" + $Prompt
}

# ---------- Helper functions ----------
function Write-ErrorBlock {
    param([string]$Reason, [int]$ExitCode, [bool]$TimedOut, [string]$StdErr, [string]$StdOut)
    Write-Host ''
    Write-Host 'JCODE ADVISOR ERROR'
    Write-Host ('Reason: ' + $Reason)
    Write-Host ('ExitCode: ' + $ExitCode)
    Write-Host ('TimedOut: ' + $TimedOut)
    Write-Host 'StdErr:'
    if (-not [string]::IsNullOrEmpty($StdErr)) { Write-Host $StdErr }
    Write-Host 'StdOut:'
    if (-not [string]::IsNullOrEmpty($StdOut)) { Write-Host $StdOut }
    Write-Host ''
}

function ConvertTo-CliArgument {
    <#
    .SYNOPSIS
        Safely quotes a single argument for the Windows command line.
        Compatible with PowerShell 5.1+ and PowerShell 7+.
    #>
    param([string]$Arg)
    if ([string]::IsNullOrEmpty($Arg)) {
        return '""'
    }
    if ($Arg -match '[ \t"]') {
        $escaped = $Arg -replace '([\\]*)"', '$1$1\"' -replace '([\\]*)\z', '$1$1'
        return '"' + $escaped + '"'
    }
    return $Arg
}

# ---------- Install hint ----------
$installCmd = 'irm https://raw.githubusercontent.com/1jehuang/jcode/master/scripts/install.ps1 | iex'

if ($InstallHint) {
    Write-Host 'JCODE ADVISOR -- INSTALL HINT'
    Write-Host 'jcode is not currently installed on this system.'
    Write-Host 'To install, run this command in an elevated PowerShell (Admin):'
    Write-Host $installCmd
    Write-Host ''
    Write-Host 'After install, run: Get-Command jcode -ErrorAction SilentlyContinue'
    Write-Host 'to verify jcode is available on PATH.'
    exit 0
}

# ---------- Auto-detect jcode ----------
if ([string]::IsNullOrEmpty($JcodePath)) {
    # Attempt 1: Get-Command from PATH
    $jcodeExe = Get-Command 'jcode' -ErrorAction SilentlyContinue
    if ($jcodeExe -ne $null) {
        $JcodePath = $jcodeExe.Source
        Write-Host ('[DETECT] jcode found on PATH: ' + $JcodePath) -ForegroundColor DarkGray
    } else {
        # Attempt 2: Default install path
        if (Test-Path -LiteralPath $DefaultInstallPath -PathType Leaf) {
            $JcodePath = $DefaultInstallPath
            Write-Host ('[DETECT] jcode found at default install path: ' + $DefaultInstallPath) -ForegroundColor DarkGray
        } else {
            Write-ErrorBlock -Reason ('jcode not found. Searched: PATH, then default path "' + $DefaultInstallPath + '". Use -InstallHint to see install instructions.') -ExitCode 1 -TimedOut $false -StdErr '' -StdOut ''
            exit 1
        }
    }
}

if (-not (Test-Path -LiteralPath $JcodePath -PathType Leaf)) {
    Write-ErrorBlock -Reason ('jcode path does not exist: ' + $JcodePath) -ExitCode 1 -TimedOut $false -StdErr '' -StdOut ''
    exit 1
}

# ---------- Log reserved parameters that are NOT forwarded ----------
if (-not [string]::IsNullOrEmpty($Model)) {
    Write-Host ('[NOTE] -Model "' + $Model + '" is reserved/not forwarded: jcode run does not support --model.') -ForegroundColor DarkGray
}
if (-not [string]::IsNullOrEmpty($ProviderProfile)) {
    Write-Host ('[NOTE] -ProviderProfile "' + $ProviderProfile + '" is reserved/not forwarded: jcode run does not support --provider-profile.') -ForegroundColor DarkGray
}

if (-not $UnsafeNoPreamble) {
    Write-Host '[SAFE] Safety preamble prepended to prompt.' -ForegroundColor DarkGray
}

# ---------- Build jcode arguments ----------
# jcode args: only 'run' and the effective prompt (with or without preamble)
$jcArgs = @('run', $EffectivePrompt)

Write-Host ('JCODE ADVISOR -- Invoking: ' + $JcodePath + ' run ...') -ForegroundColor Cyan
Write-Host ('Timeout: ' + $TimeoutSeconds + 's') -ForegroundColor Cyan

$so = ''; $se = ''; $ec = -1; $to = $false
$p = $null

# Helper to build process with safe Arguments string (works on PS 5.1 and PS 7+)
function Start-JcodeProcess {
    param(
        [string]$FilePath,
        [string[]]$Arguments,
        [int]$TimeoutMs
    )
    $pi = New-Object System.Diagnostics.ProcessStartInfo
    $pi.FileName = $FilePath
    # Build safe quoted CLI string (works on all PowerShell versions)
    $quotedArgs = @()
    foreach ($arg in $Arguments) {
        $quotedArgs += ConvertTo-CliArgument -Arg $arg
    }
    $pi.Arguments = [string]::Join(' ', $quotedArgs)
    $pi.RedirectStandardOutput = $true
    $pi.RedirectStandardError = $true
    $pi.UseShellExecute = $false
    $pi.CreateNoWindow = $true
    # Set JCODE_NO_TELEMETRY=1 in child process environment only (never mutates parent)
    $pi.EnvironmentVariables['JCODE_NO_TELEMETRY'] = '1'
    $p = New-Object System.Diagnostics.Process
    $p.StartInfo = $pi
    return $p
}

try {
    $p = Start-JcodeProcess -FilePath $JcodePath -Arguments $jcArgs -TimeoutMs ($TimeoutSeconds * 1000)
    $p.Start() | Out-Null
    $ot = $p.StandardOutput.ReadToEndAsync()
    $et = $p.StandardError.ReadToEndAsync()
    $px = $p.WaitForExit($TimeoutSeconds * 1000)
    if (-not $px) { $to = $true; $p.Kill(); $p.WaitForExit(5000) }
    $so = $ot.Result; $se = $et.Result; $ec = $p.ExitCode
}
catch {
    Write-ErrorBlock -Reason ('Exception: ' + $_) -ExitCode 1 -TimedOut $false -StdErr '' -StdOut ''
    exit 1
}
finally {
    if ($p -and (-not $p.HasExited)) { $p.Kill() }
    if ($p) { $p.Dispose() }
}

if ($ec -ne 0) {
    Write-ErrorBlock -Reason ('jcode exit code: ' + $ec) -ExitCode $ec -TimedOut $to -StdErr $se -StdOut $so
    exit $ec
}
if ($to) {
    Write-ErrorBlock -Reason 'jcode timed out' -ExitCode 1 -TimedOut $true -StdErr $se -StdOut $so
    exit 1
}
Write-Host 'JCODE ADVISOR SUCCESS' -ForegroundColor Green
Write-Host $so
exit 0
