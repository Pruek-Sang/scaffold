# phase11_validate_wrapper.ps1 — calls Claude Opus + GPT Copilot with prompt from file
$ErrorActionPreference = "Stop"
$promptFile = "D:\Linux_Work\SCAFFOLD\scratch\phase11_validation_prompt.md"
$prompt = [System.IO.File]::ReadAllText($promptFile)

Write-Host "=== CLAUDE OPUS VALIDATION ===" -ForegroundColor Cyan
& powershell -NoProfile -ExecutionPolicy Bypass -File "D:\Linux_Work\SCAFFOLD\scratch\invoke_claude_opus_advisor.ps1" -Prompt $prompt -AllowTools -TimeoutSeconds 300 2>&1

Write-Host ""
Write-Host "=== GPT COPILOT VALIDATION ===" -ForegroundColor Cyan
& powershell -NoProfile -ExecutionPolicy Bypass -File "D:\Linux_Work\SCAFFOLD\scratch\invoke_copilot_advisor.ps1" -Prompt $prompt -TimeoutSeconds 300 2>&1
