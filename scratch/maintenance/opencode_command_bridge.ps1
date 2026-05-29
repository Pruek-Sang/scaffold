param(
  [string]$RepoRoot = "D:\Linux_Work\SCAFFOLD",
  [string]$HandoffDir = "D:\Linux_Work\SCAFFOLD\scratch\opencode-handoff",
  [int]$StaleWorkingMinutes = 30,
  [int]$RepeatSendMinutes = 10,
  [switch]$DryRun,
  [switch]$NoEnter
)

$ErrorActionPreference = "Continue"

$scriptRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$logDir = Join-Path $scriptRoot "logs"
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$logPath = Join-Path $logDir ("opencode-command-bridge-" + (Get-Date -Format "yyyyMMdd") + ".log")
$statePath = Join-Path $logDir "opencode-command-bridge-state.json"

$statusPath = Join-Path $HandoffDir "STATUS.json"
$commandMdPath = Join-Path $HandoffDir "CODEX_COMMAND.md"
$commandJsonPath = Join-Path $HandoffDir "CODEX_COMMAND.json"
$readyFlagPath = Join-Path $HandoffDir "CODEX_COMMAND_READY.flag"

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

function Test-StatusAcknowledgedCommand {
  param(
    [object]$Status,
    [string]$CommandId
  )
  if (-not $Status -or [string]::IsNullOrWhiteSpace($CommandId)) {
    return $false
  }
  foreach ($name in @("command_id", "current_command_id", "last_command_id", "ack_command_id")) {
    if ($Status.PSObject.Properties.Name -contains $name) {
      if ([string]$Status.$name -eq $CommandId) {
        return $true
      }
    }
  }
  return $false
}

function New-CommandFromStatus {
  param([object]$Status)
  New-Item -ItemType Directory -Force -Path $HandoffDir | Out-Null
  $now = Get-Date
  $commandId = "bridge-opencode-" + $now.ToString("yyyyMMdd-HHmmss")
  $nowIso = $now.ToString("yyyy-MM-ddTHH:mm:sszzz")
  $deadlineIso = $now.AddMinutes(5).ToString("yyyy-MM-ddTHH:mm:sszzz")
  $next = if ($Status -and ($Status.PSObject.Properties.Name -contains "next_for_codex")) {
    [string]$Status.next_for_codex
  } else {
    "Read STATUS.json and continue the remaining SCAFFOLD live acceptance work."
  }
  $blockers = if ($Status -and ($Status.PSObject.Properties.Name -contains "blockers")) {
    @($Status.blockers)
  } else {
    @()
  }

  $blockerText = if ($blockers.Count -gt 0) {
    ($blockers | ForEach-Object { "- $_" }) -join "`n"
  } else {
    "- none listed"
  }

  $md = @"
# AUTO COMMAND FOR OPENCODE / CIPHER

command_id: $commandId
created_at: $nowIso
source_status_file: $statusPath
mode: OPENCODE_MUST_ACT

Codex bridge read STATUS.json and found stale actionable work. Continue now.

## Next Work From Handoff

$next

## Known Blockers From Handoff

$blockerText

## Required Execution Rules

- Do not wait for Codex.
- Do not mock, fake, bypass, skip, or weaken live acceptance tests.
- Keep evidence in the current post-CD acceptance run folder.
- Update REVIEW_PACKET.md and run the review packet validator before final verdict.
- READY_FOR_PHASE_24=YES only if CI + CD deploy + live sweep + review packet validator all pass.

## Mandatory Status Update

Update $statusPath by $deadlineIso with one of:

- WORKING with fresh updated_at, this command_id, current step, and evidence path
- DONE with this command_id, final evidence path, and READY_FOR_PHASE_24 verdict
- BLOCKED with this command_id, exact blocker, command attempted, and evidence path

"@
  $md | Set-Content -LiteralPath $commandMdPath -Encoding UTF8

  $payload = [ordered]@{
    command_id = $commandId
    created_at = $nowIso
    source_status_file = $statusPath
    mode = "OPENCODE_MUST_ACT"
    next_for_opencode = $next
    blockers = $blockers
    status_required_by = $deadlineIso
    required_status_values = @("WORKING", "DONE", "BLOCKED")
  }
  $payload | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $commandJsonPath -Encoding UTF8
  "$commandId`n$nowIso`n" | Set-Content -LiteralPath $readyFlagPath -Encoding ASCII
  Write-Log "Created command $commandId"
  return $payload
}

function Get-CurrentCommand {
  $command = Read-JsonFile -Path $commandJsonPath
  if ($command) {
    return $command
  }
  return $null
}

function Send-CommandToOpenCode {
  param(
    [string]$CommandId,
    [string]$CommandPath
  )

  $short = @"
OPENCODE/CIPHER: READ AND EXECUTE NOW:
$CommandPath

After reading, update:
$statusPath
with WORKING/DONE/BLOCKED and command_id=$CommandId.
"@

  Set-Clipboard -Value $short

  $openCode = Get-Process -Name "OpenCode" -ErrorAction SilentlyContinue |
    Where-Object { $_.MainWindowHandle -ne 0 } |
    Select-Object -First 1
  if (-not $openCode) {
    Write-Log "OpenCode main window not found; command copied to clipboard only."
    return $false
  }

  Add-Type @"
using System;
using System.Runtime.InteropServices;
public class OpenCodeBridgeWin32 {
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr hWnd);
  [DllImport("user32.dll")] public static extern bool ShowWindowAsync(IntPtr hWnd, int nCmdShow);
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr hWnd, out RECT rect);
  [DllImport("user32.dll")] public static extern bool SetCursorPos(int X, int Y);
  [DllImport("user32.dll")] public static extern void mouse_event(uint dwFlags, uint dx, uint dy, uint dwData, UIntPtr dwExtraInfo);
}
public struct RECT {
  public int Left;
  public int Top;
  public int Right;
  public int Bottom;
}
"@ -ErrorAction SilentlyContinue

  [OpenCodeBridgeWin32]::ShowWindowAsync($openCode.MainWindowHandle, 9) | Out-Null
  Start-Sleep -Milliseconds 300
  [OpenCodeBridgeWin32]::SetForegroundWindow($openCode.MainWindowHandle) | Out-Null
  Start-Sleep -Milliseconds 500

  $rect = New-Object RECT
  if ([OpenCodeBridgeWin32]::GetWindowRect($openCode.MainWindowHandle, [ref]$rect)) {
    $x = [int](($rect.Left + $rect.Right) / 2)
    $y = [int]($rect.Bottom - 95)
    [OpenCodeBridgeWin32]::SetCursorPos($x, $y) | Out-Null
    Start-Sleep -Milliseconds 100
    [OpenCodeBridgeWin32]::mouse_event(0x0002, 0, 0, 0, [UIntPtr]::Zero)
    [OpenCodeBridgeWin32]::mouse_event(0x0004, 0, 0, 0, [UIntPtr]::Zero)
    Start-Sleep -Milliseconds 200
  }

  $shell = New-Object -ComObject WScript.Shell
  $shell.SendKeys("^v")
  Start-Sleep -Milliseconds 300
  if (-not $NoEnter) {
    $shell.SendKeys("{ENTER}")
  }

  Write-Log "Sent command $CommandId to OpenCode UI. NoEnter=$NoEnter"
  return $true
}

Write-Log "Bridge check started. DryRun=$DryRun NoEnter=$NoEnter"

$status = Read-JsonFile -Path $statusPath
if (-not $status) {
  Write-Log "STATUS.json missing or invalid; nothing to send."
  exit 0
}

$statusItem = Get-Item -LiteralPath $statusPath
$statusAge = (New-TimeSpan -Start $statusItem.LastWriteTime -End (Get-Date)).TotalMinutes
$statusText = if ($status.PSObject.Properties.Name -contains "status") { [string]$status.status } else { "MISSING" }
Write-Log ("Status={0} age={1:N1} min" -f $statusText, $statusAge)

if ($statusText -eq "DONE") {
  Write-Log "OpenCode says DONE; no command needed."
  exit 0
}
if ($statusText -eq "BLOCKED") {
  Write-Log "OpenCode says BLOCKED; command bridge will not auto-send new work."
  exit 0
}

$hasActionable = ($status.PSObject.Properties.Name -contains "next_for_codex") -or
  ($status.PSObject.Properties.Name -contains "blockers") -or
  ($status.PSObject.Properties.Name -contains "changed_files")

if ($statusText -eq "WORKING" -and $statusAge -lt $StaleWorkingMinutes) {
  Write-Log "WORKING is fresh; no command needed."
  exit 0
}
if (-not $hasActionable) {
  Write-Log "No actionable handoff fields found; no command needed."
  exit 0
}

$command = Get-CurrentCommand
if (-not $command) {
  $command = New-CommandFromStatus -Status $status
}
$commandId = [string]$command.command_id

if (Test-StatusAcknowledgedCommand -Status $status -CommandId $commandId) {
  Write-Log "STATUS.json already acknowledged command $commandId."
  exit 0
}

$state = Read-JsonFile -Path $statePath
if ($state -and [string]$state.last_sent_command_id -eq $commandId -and $state.last_sent_at) {
  $lastSent = [datetime]$state.last_sent_at
  $minutesSinceSend = (New-TimeSpan -Start $lastSent -End (Get-Date)).TotalMinutes
  if ($minutesSinceSend -lt $RepeatSendMinutes) {
    Write-Log ("Command {0} was sent {1:N1} min ago; not repeating yet." -f $commandId, $minutesSinceSend)
    exit 0
  }
}

if ($DryRun) {
  Write-Log "DryRun: would send command $commandId to OpenCode UI."
  exit 0
}

$sent = Send-CommandToOpenCode -CommandId $commandId -CommandPath $commandMdPath
$newState = [ordered]@{
  checked_at = (Get-Date).ToString("o")
  last_sent_command_id = $commandId
  last_sent_at = (Get-Date).ToString("o")
  sent_to_ui = $sent
  command_path = $commandMdPath
}
$newState | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $statePath -Encoding UTF8
Write-Log "Bridge check finished."
