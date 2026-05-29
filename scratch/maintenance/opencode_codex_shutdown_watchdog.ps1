param(
  [string]$RepoRoot = "D:\Linux_Work\SCAFFOLD",
  [string]$SplitRoot = "D:\Linux_Work\SCAFFOLD-cd-split-build-push",
  [string]$HeartbeatPath = "D:\Linux_Work\SCAFFOLD\scratch\opencode-handoff\CODEX_HEARTBEAT.json",
  [string]$HandoffPath = "D:\Linux_Work\SCAFFOLD\scratch\opencode-handoff\STATUS.json",
  [string]$CommandPath = "D:\Linux_Work\SCAFFOLD\scratch\opencode-handoff\CODEX_COMMAND.json",
  [int]$CodexStaleMinutes = 25,
  [int]$HandoffStaleMinutes = 30,
  [int]$CommandGraceMinutes = 20,
  [int]$OpenCodeIdleMinutes = 15,
  [int]$ShutdownDelaySeconds = 60,
  [switch]$DryRun
)

$ErrorActionPreference = "Continue"

$scriptRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$logDir = Join-Path $scriptRoot "logs"
$statePath = Join-Path $logDir "opencode-codex-watchdog-state.json"
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$logPath = Join-Path $logDir ("opencode-codex-watchdog-" + (Get-Date -Format "yyyyMMdd") + ".log")

function Write-Log {
  param([string]$Message)
  $line = "[{0}] {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $Message
  Add-Content -LiteralPath $logPath -Value $line
  Write-Host $line
}

function Read-JsonFile {
  param([string]$Path)
  if (-not (Test-Path -LiteralPath $Path)) {
    return $null
  }
  try {
    return Get-Content -LiteralPath $Path -Raw | ConvertFrom-Json
  } catch {
    Write-Log "Invalid JSON at $Path :: $($_.Exception.Message)"
    return $null
  }
}

function Test-CodexHeartbeatStale {
  if (-not (Test-Path -LiteralPath $HeartbeatPath)) {
    Write-Log "Codex heartbeat marker missing; refusing to treat Codex as stale."
    return $false
  }
  $age = (New-TimeSpan -Start (Get-Item -LiteralPath $HeartbeatPath).LastWriteTime -End (Get-Date)).TotalMinutes
  Write-Log ("Codex heartbeat age: {0:N1} min" -f $age)
  return ($age -ge $CodexStaleMinutes)
}

function Test-HandoffWorkingStale {
  $handoff = Read-JsonFile -Path $HandoffPath
  $handoffStatus = if ($handoff -and $handoff.status) { [string]$handoff.status } else { "MISSING" }
  if ($handoffStatus -ne "WORKING") {
    Write-Log "OpenCode handoff is not WORKING; stale-WORKING trigger is false."
    return $false
  }
  if (-not (Test-Path -LiteralPath $HandoffPath)) {
    Write-Log "OpenCode handoff marker missing; stale-WORKING trigger is false."
    return $false
  }
  $age = (New-TimeSpan -Start (Get-Item -LiteralPath $HandoffPath).LastWriteTime -End (Get-Date)).TotalMinutes
  Write-Log ("OpenCode WORKING handoff age: {0:N1} min" -f $age)
  return ($age -ge $HandoffStaleMinutes)
}

function Test-CommandGraceActive {
  if (-not (Test-Path -LiteralPath $CommandPath)) {
    return $false
  }
  $age = (New-TimeSpan -Start (Get-Item -LiteralPath $CommandPath).LastWriteTime -End (Get-Date)).TotalMinutes
  Write-Log ("Codex command age: {0:N1} min" -f $age)
  if ($age -lt $CommandGraceMinutes) {
    Write-Log "A fresh Codex command was sent to OpenCode; refusing shutdown during command grace window."
    return $true
  }
  return $false
}

function Test-GitHubAndRunnersIdle {
  try {
    $runsJson = gh run list --repo Pruek-Sang/scaffold --limit 10 --json status,headBranch,workflowName,databaseId 2>$null
    if ($LASTEXITCODE -ne 0 -or [string]::IsNullOrWhiteSpace($runsJson)) {
      Write-Log "gh run list failed; refusing shutdown."
      return $false
    }
    $runs = $runsJson | ConvertFrom-Json
    $activeRuns = @($runs | Where-Object {
      $_.headBranch -eq "main" -and ($_.status -eq "queued" -or $_.status -eq "in_progress")
    })
    if ($activeRuns.Count -gt 0) {
      $ids = ($activeRuns | ForEach-Object { "$($_.workflowName):$($_.databaseId):$($_.status)" }) -join ", "
      Write-Log "GitHub Actions active; refusing shutdown. $ids"
      return $false
    }

    $runnerJson = gh api repos/Pruek-Sang/scaffold/actions/runners 2>$null
    if ($LASTEXITCODE -ne 0 -or [string]::IsNullOrWhiteSpace($runnerJson)) {
      Write-Log "gh runners check failed; refusing shutdown."
      return $false
    }
    $runners = ($runnerJson | ConvertFrom-Json).runners
    $busy = @($runners | Where-Object { $_.busy -eq $true })
    if ($busy.Count -gt 0) {
      $names = ($busy | ForEach-Object { $_.name }) -join ", "
      Write-Log "Self-hosted runners busy; refusing shutdown. $names"
      return $false
    }
    Write-Log "GitHub Actions and runners are idle."
    return $true
  } catch {
    Write-Log "GitHub/runners check threw; refusing shutdown. $($_.Exception.Message)"
    return $false
  }
}

function Test-LocalWorkerIdle {
  try {
    $busy = wsl.exe -d Ubuntu --exec sh -lc "ps -ef | grep -E 'Runner\.Worker|docker build|buildx build|playwright|pytest|npm run|vite' | grep -v grep || true" 2>$null
    if (-not [string]::IsNullOrWhiteSpace($busy)) {
      Write-Log "Local worker/test/build process active; refusing shutdown."
      return $false
    }
  } catch {
    Write-Log "WSL process check failed; refusing shutdown. $($_.Exception.Message)"
    return $false
  }
  Write-Log "No local worker/test/build process found."
  return $true
}

function Get-RepoTrackedFingerprint {
  param([string]$Path)
  if (-not (Test-Path -LiteralPath $Path)) {
    return "missing"
  }
  try {
    $status = git -C $Path status --porcelain=v1 2>$null
    $head = git -C $Path rev-parse HEAD 2>$null
    return (($head -join "`n") + "`n" + ($status -join "`n"))
  } catch {
    return "error:$($_.Exception.Message)"
  }
}

function Test-OpenCodeIdle {
  $handoff = Read-JsonFile -Path $HandoffPath
  $handoffStatus = if ($handoff -and $handoff.status) { [string]$handoff.status } else { "MISSING" }
  Write-Log "OpenCode handoff status: $handoffStatus"

  $repoFingerprint = Get-RepoTrackedFingerprint -Path $RepoRoot
  $splitFingerprint = Get-RepoTrackedFingerprint -Path $SplitRoot
  $openCodeCpu = 0.0
  $openCodeProcs = @(Get-Process -Name "OpenCode" -ErrorAction SilentlyContinue)
  foreach ($proc in $openCodeProcs) {
    if ($null -ne $proc.CPU) {
      $openCodeCpu += [double]$proc.CPU
    }
  }

  $previous = Read-JsonFile -Path $statePath
  $now = Get-Date
  $state = [ordered]@{
    checked_at = $now.ToString("o")
    opencode_cpu = $openCodeCpu
    repo_fingerprint = $repoFingerprint
    split_fingerprint = $splitFingerprint
    handoff_status = $handoffStatus
  }
  $state | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $statePath -Encoding ASCII

  if ($handoffStatus -eq "DONE" -or $handoffStatus -eq "BLOCKED") {
    Write-Log "Handoff says $handoffStatus; OpenCode can be treated as idle if no external work is active."
    return $true
  }

  if (-not $previous) {
    Write-Log "No previous watchdog state; refusing to infer OpenCode idle on first sample."
    return $false
  }

  $prevTime = [datetime]$previous.checked_at
  $sampleMinutes = (New-TimeSpan -Start $prevTime -End $now).TotalMinutes
  $cpuDelta = [math]::Abs($openCodeCpu - [double]$previous.opencode_cpu)
  $repoSame = ($repoFingerprint -eq [string]$previous.repo_fingerprint)
  $splitSame = ($splitFingerprint -eq [string]$previous.split_fingerprint)
  $handoffAge = if (Test-Path -LiteralPath $HandoffPath) {
    (New-TimeSpan -Start (Get-Item -LiteralPath $HandoffPath).LastWriteTime -End $now).TotalMinutes
  } else {
    0
  }

  Write-Log ("OpenCode sample age={0:N1} min cpuDelta={1:N2} repoSame={2} splitSame={3}" -f $sampleMinutes, $cpuDelta, $repoSame, $splitSame)

  if ($handoffStatus -eq "WORKING" -and $handoffAge -ge $HandoffStaleMinutes -and $repoSame -and $splitSame) {
    Write-Log "OpenCode WORKING handoff is stale and git fingerprints are stable; treating OpenCode as idle."
    return $true
  }

  if ($sampleMinutes -ge $OpenCodeIdleMinutes -and $cpuDelta -lt 1.0 -and $repoSame -and $splitSame) {
    Write-Log "OpenCode appears idle from process/git fingerprints."
    return $true
  }

  Write-Log "OpenCode still appears active or inconclusive."
  return $false
}

Write-Log "Watchdog check started. DryRun=$DryRun"

$codexStale = Test-CodexHeartbeatStale
$handoffWorkingStale = Test-HandoffWorkingStale
$commandGraceActive = Test-CommandGraceActive
$githubIdle = Test-GitHubAndRunnersIdle
$localIdle = Test-LocalWorkerIdle
$openCodeIdle = Test-OpenCodeIdle

if (($codexStale -or $handoffWorkingStale) -and -not $commandGraceActive -and $githubIdle -and $localIdle -and $openCodeIdle) {
  Write-Log "Shutdown conditions met."
  if ($DryRun) {
    Write-Log "DryRun enabled; not shutting down."
  } else {
    shutdown.exe /s /t $ShutdownDelaySeconds /c "SCAFFOLD watchdog: Codex stale or OpenCode WORKING stale, local/cloud work idle."
  }
} else {
  Write-Log "Shutdown conditions not met. codexStale=$codexStale handoffWorkingStale=$handoffWorkingStale commandGraceActive=$commandGraceActive githubIdle=$githubIdle localIdle=$localIdle openCodeIdle=$openCodeIdle"
}

Write-Log "Watchdog check finished."
