$ErrorActionPreference = "Continue"

$tasks = @(
  "SCAFFOLD Codex OpenCode Shutdown Watchdog",
  "SCAFFOLD OpenCode Command Bridge",
  "SCAFFOLD Delete Shutdown Watchdog Today"
)

foreach ($task in $tasks) {
  schtasks.exe /Delete /TN $task /F | Out-Null
}
