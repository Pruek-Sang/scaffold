<#
.SYNOPSIS
    Invoke Repomix as a context-packaging layer for SCAFFOLD Agent OS.
.PARAMETER NpxCommand
    The npx executable to use (default: 'npx'). Can be a full path or bare command name.
.PARAMETER TargetPath
    Root directory to pack.
.PARAMETER OutputPath
    File path for the output (ignored if -Stdout).
.PARAMETER Style
    Output format: xml, markdown, json, plain.
.PARAMETER Include
    Glob-style inclusion filter.
.PARAMETER Ignore
    Glob-style exclusion filter.
.PARAMETER Compress
    Enable repomix compression.
.PARAMETER Stdout
    Write packed output to stdout instead of file.
.PARAMETER TimeoutSeconds
    Maximum execution time.
#>
param(
    [Parameter(Mandatory = $false)]
    [string]$NpxCommand = 'npx',
    [Parameter(Mandatory = $false)]
    [string]$TargetPath = 'D:\Linux_Work\SCAFFOLD',
    [Parameter(Mandatory = $false)]
    [string]$OutputPath = 'D:\Linux_Work\SCAFFOLD\scratch\repomix-output.xml',
    [Parameter(Mandatory = $false)]
    [ValidateSet('xml', 'markdown', 'json', 'plain')]
    [string]$Style = 'xml',
    [Parameter(Mandatory = $false)]
    [string]$Include = '',
    [Parameter(Mandatory = $false)]
    [string]$Ignore = '',
    [Parameter(Mandatory = $false)]
    [switch]$Compress = $true,
    [Parameter(Mandatory = $false)]
    [switch]$Stdout,
    [Parameter(Mandatory = $false)]
    [ValidateRange(10, 1800)]
    [int]$TimeoutSeconds = 180
)
$ErrorActionPreference = 'Stop'

function Write-ErrorBlock {
    param([string]$Reason,[int]$ExitCode,[bool]$TimedOut,[string]$StdErr,[string]$StdOut)
    Write-Host ''
    Write-Host 'REPOMIX CONTEXT ERROR'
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
        Follows the escaping rules used by .NET's Environment.GetCommandLineArgs.
    #>
    param([string]$Arg)
    if ([string]::IsNullOrEmpty($Arg)) {
        return '""'
    }
    # If the argument contains space, tab, or quote, wrap it in double quotes
    # and escape internal double quotes and backslashes before quotes.
    if ($Arg -match '[ \t"]') {
        $escaped = $Arg -replace '([\\]*)"', '$1$1\"' -replace '([\\]*)\z', '$1$1'
        return '"' + $escaped + '"'
    }
    return $Arg
}

if (-not (Test-Path $TargetPath -PathType Container)) {
    Write-ErrorBlock -Reason ('TargetPath does not exist: ' + $TargetPath) -ExitCode 1 -TimedOut $false -StdErr '' -StdOut ''
    exit 1
}
if (-not $Stdout) {
    $parentDir = Split-Path $OutputPath -Parent
    if (-not (Test-Path $parentDir -PathType Container)) {
        Write-ErrorBlock -Reason ('Parent dir not found: ' + $parentDir) -ExitCode 1 -TimedOut $false -StdErr '' -StdOut ''
        exit 1
    }
}

# Build argument array for repomix
$rmxArgs = @('repomix@latest', '--style', $Style)
if ($Compress) { $rmxArgs += '--compress' }
if ($Include) { $rmxArgs += '--include'; $rmxArgs += $Include }
if ($Ignore) { $rmxArgs += '--ignore'; $rmxArgs += $Ignore }
if ($Stdout) { $rmxArgs += '--stdout' } else { $rmxArgs += '--output'; $rmxArgs += $OutputPath }

Write-Host ('REPOMIX CONTEXT PACK -- Target: ' + $TargetPath) -ForegroundColor Cyan
Write-Host ('NpxCommand: ' + $NpxCommand + ' | Style: ' + $Style + ' | Compress: ' + $Compress + ' | Stdout: ' + $Stdout + ' | Timeout: ' + $TimeoutSeconds + 's') -ForegroundColor Cyan

# Resolve the npx executable, preferring .cmd over .ps1 over extensionless scripts
$resolvedExe = $null
$rawNpxCommand = $NpxCommand

# Strategy: first try the command name with .cmd appended (most reliable for Process.Start on Windows)
$cmdExplicit = $rawNpxCommand + '.cmd'
$cmdCheck = Get-Command $cmdExplicit -ErrorAction SilentlyContinue
if ($cmdCheck -ne $null) {
    $resolvedExe = $cmdCheck.Source
    Write-Host ('Resolved via .cmd suffix: ' + $resolvedExe) -ForegroundColor DarkGray
} else {
    # Use where.exe to enumerate all matches, pick .cmd or .exe
    $whereResult = & "where.exe" $rawNpxCommand 2>$null
    if ($LASTEXITCODE -eq 0 -and $whereResult) {
        # Prefer .cmd files (works with Process.Start), then .exe, skip .ps1 and extensionless
        $allResults = @($whereResult) | ForEach-Object { $_.Trim() }
        $cmdCandidates = $allResults | Where-Object { $_ -like '*.cmd' }
        if (-not $cmdCandidates) { $cmdCandidates = $allResults | Where-Object { $_ -like '*.exe' } }
        if (-not $cmdCandidates) { $cmdCandidates = $allResults | Where-Object { $_ -notlike '*.ps1' } }
        if (-not $cmdCandidates) { $cmdCandidates = $allResults }
        $resolvedExe = ($cmdCandidates | Select-Object -First 1).Trim()
        Write-Host ('Resolved via where.exe: ' + $resolvedExe) -ForegroundColor DarkGray
    } else {
        # Try Get-Command as final fallback
        $resolveCmd = Get-Command $rawNpxCommand -ErrorAction SilentlyContinue
        if ($resolveCmd -ne $null) {
            $resolvedExe = $resolveCmd.Source
            Write-Host ('Resolved via Get-Command: ' + $resolvedExe) -ForegroundColor DarkGray
        } else {
            $resolvedExe = $rawNpxCommand
            Write-Host ('Using raw: ' + $resolvedExe) -ForegroundColor DarkGray
        }
    }
}

# If resolved to a .ps1, we need special handling: launch via powershell.exe
$isPowershellScript = $resolvedExe -like '*.ps1'

if ($isPowershellScript) {
    Write-Host ('Detected .ps1 executable; will invoke via powershell.exe') -ForegroundColor DarkGray
    $actualExe = 'powershell.exe'
    $actualArgs = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $resolvedExe) + $rmxArgs
} else {
    $actualExe = $resolvedExe
    $actualArgs = $rmxArgs
}

Write-Host ('Using executable: ' + $actualExe) -ForegroundColor DarkGray

# Build safe argument list — use per-argument quoting via ConvertTo-CliArgument
# to avoid cmd.exe /c joined-argument issues.
# PS5.1 ProcessStartInfo.ArgumentList may not be available, so we use a safe
# CLI string method that quotes each argument individually.
$so = ''; $se = ''; $ec = -1; $to = $false
try {
    $pi = New-Object System.Diagnostics.ProcessStartInfo
    $pi.FileName = $actualExe
    # Build a safe command-line string where each arg is individually quoted
    $quotedArgs = @()
    foreach ($arg in $actualArgs) {
        $quotedArgs += ConvertTo-CliArgument -Arg $arg
    }
    $pi.Arguments = [string]::Join(' ', $quotedArgs)
    $pi.RedirectStandardOutput = $true
    $pi.RedirectStandardError = $true
    $pi.UseShellExecute = $false
    $pi.CreateNoWindow = $true
    $pi.WorkingDirectory = $TargetPath
    $p = New-Object System.Diagnostics.Process
    $p.StartInfo = $pi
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
    Write-ErrorBlock -Reason ('Repomix exit code: ' + $ec) -ExitCode $ec -TimedOut $to -StdErr $se -StdOut $so
    exit $ec
}
if ($to) {
    Write-ErrorBlock -Reason 'Repomix timed out' -ExitCode 1 -TimedOut $true -StdErr $se -StdOut $so
    exit 1
}
if ($Stdout) {
    Write-Host $so
}
else {
    if (Test-Path $OutputPath -PathType Leaf) {
        $fi = Get-Item $OutputPath
        Write-Host 'REPOMIX CONTEXT PACK SUCCESS' -ForegroundColor Green
        Write-Host ('Output: ' + $OutputPath + ' (' + [math]::Round($fi.Length / 1024, 1) + ' KB)') -ForegroundColor Green
    }
    else {
        Write-ErrorBlock -Reason 'Output file missing after success' -ExitCode 1 -TimedOut $false -StdErr $se -StdOut $so
        exit 1
    }
}
exit 0
