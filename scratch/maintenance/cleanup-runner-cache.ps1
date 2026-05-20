param(
  [datetimeoffset]$ExpiresAt,
  [switch]$DoCompact,
  [switch]$DryRun
)

$ErrorActionPreference = "Continue"

$scriptRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$logDir = Join-Path $scriptRoot "logs"
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$logPath = Join-Path $logDir ("cleanup-" + (Get-Date -Format "yyyyMMdd-HHmmss") + ".log")

function Write-Log {
  param([string]$Message)
  $line = "[{0}] {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $Message
  $line | Tee-Object -FilePath $logPath -Append
}

function Invoke-Logged {
  param(
    [string]$Label,
    [scriptblock]$Command
  )
  Write-Log "START $Label"
  if ($DryRun) {
    Write-Log "DRYRUN skip $Label"
    return
  }
  try {
    & $Command 2>&1 | ForEach-Object { Write-Log $_.ToString() }
  } catch {
    Write-Log "ERROR $Label :: $($_.Exception.Message)"
  }
  Write-Log "END $Label"
}

function Get-FreeGB {
  $disk = Get-CimInstance Win32_LogicalDisk -Filter "DeviceID='C:'"
  [math]::Round($disk.FreeSpace / 1GB, 2)
}

function Test-IsElevated {
  $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
  $principal = [Security.Principal.WindowsPrincipal]::new($identity)
  $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}

function Test-WslRunnerBusy {
  $busy = & wsl.exe -d Ubuntu --exec sh -lc "ps -ef | grep -E 'Runner\.Worker|Runner\.Listener|docker build|buildx build' | grep -v grep >/dev/null && echo busy || true" 2>$null
  return ($busy -match "busy")
}

if (-not $ExpiresAt) {
  Write-Log "No ExpiresAt supplied; refusing to run."
  exit 2
}

Write-Log "SCAFFOLD cleanup started. ExpiresAt=$ExpiresAt DoCompact=$DoCompact DryRun=$DryRun"
Write-Log "C: free before: $(Get-FreeGB) GB"

if ([datetimeoffset]::Now -gt $ExpiresAt) {
  Write-Log "Expired; no cleanup performed."
  exit 0
}

$runnerBusy = Test-WslRunnerBusy
Write-Log "WSL runner/build busy: $runnerBusy"

if (-not $runnerBusy) {
  Invoke-Logged "WSL Docker prune bounded cache" {
    @'
set -u
if ! docker info >/dev/null 2>&1; then
  sudo service docker start >/tmp/scaffold-cleanup-docker-start.log 2>&1 || true
  sleep 3
fi
if docker info >/dev/null 2>&1; then
  docker builder prune -af --filter "until=24h" || true
  docker container prune -f --filter "until=24h" || true
  docker image prune -af --filter "until=72h" || true
  docker system df || true
else
  echo "Docker daemon unavailable; skipped docker prune."
  cat /tmp/scaffold-cleanup-docker-start.log 2>/dev/null || true
fi
'@ | wsl.exe -d Ubuntu --exec sh
  }

  Invoke-Logged "WSL runner temp/work cleanup" {
    @'
rm -rf /home/elcomemaster/actions-runner/_work/_temp/* 2>/dev/null || true
find /home/elcomemaster/actions-runner/_work -maxdepth 1 -mindepth 1 -type d -name 'scaffold' -mtime +1 -exec rm -rf {} + 2>/dev/null || true
find /home/elcomemaster/actions-runner/_work/_tool -mindepth 1 -maxdepth 1 -mtime +7 -exec rm -rf {} + 2>/dev/null || true
find /tmp -mindepth 1 -maxdepth 1 -mtime +2 -exec rm -rf {} + 2>/dev/null || true
du -sh /var/lib/docker /home/elcomemaster/actions-runner /tmp 2>/dev/null || true
'@ | wsl.exe -d Ubuntu --exec sh
  }
} else {
  Write-Log "Runner/build appears active; skipped Docker and runner workspace cleanup."
}

Invoke-Logged "Windows temp/cache cleanup older than 7 days" {
  $cutoff = (Get-Date).AddDays(-7)
  $paths = @(
    "$env:LOCALAPPDATA\Temp",
    "$env:LOCALAPPDATA\NVIDIA\DXCache",
    "$env:LOCALAPPDATA\NVIDIA\GLCache",
    "$env:LOCALAPPDATA\D3DSCache"
  )
  foreach ($path in $paths) {
    if (Test-Path -LiteralPath $path) {
      Get-ChildItem -LiteralPath $path -Force -ErrorAction SilentlyContinue |
        Where-Object { $_.LastWriteTime -lt $cutoff } |
        Remove-Item -Recurse -Force -ErrorAction SilentlyContinue
    }
  }
}

Invoke-Logged "WSL fstrim" {
  wsl.exe -d Ubuntu --exec sh -lc "sudo fstrim -av || true"
}

if ($DoCompact) {
  if (-not (Test-IsElevated)) {
    Write-Log "DoCompact requested but process is not elevated; skipped VHD compact."
  } elseif ($runnerBusy) {
    Write-Log "DoCompact requested but runner/build is busy; skipped VHD compact."
  } else {
    Invoke-Logged "WSL shutdown before compact" {
      wsl.exe --shutdown
      Start-Sleep -Seconds 3
    }

    $vhdPaths = @(
      "C:\Users\Welcome\AppData\Local\wsl\{9a627410-a952-46c2-8de8-8cc606cbf04e}\ext4.vhdx",
      "C:\Users\Welcome\AppData\Local\Docker\wsl\disk\docker_data.vhdx",
      "C:\Users\Welcome\AppData\Local\Docker\wsl\main\ext4.vhdx"
    ) | Where-Object { Test-Path -LiteralPath $_ }

    foreach ($vhd in $vhdPaths) {
      Invoke-Logged "Compact VHD $vhd" {
        $script = @"
select vdisk file="$vhd"
attach vdisk readonly
compact vdisk
detach vdisk
exit
"@
        $tmp = Join-Path $env:TEMP ("compact-vhd-" + [guid]::NewGuid().ToString("N") + ".txt")
        Set-Content -LiteralPath $tmp -Value $script -Encoding ASCII
        try {
          diskpart.exe /s $tmp
        } finally {
          Remove-Item -LiteralPath $tmp -Force -ErrorAction SilentlyContinue
        }
      }
    }
  }
}

Write-Log "C: free after: $(Get-FreeGB) GB"
Write-Log "SCAFFOLD cleanup finished."
