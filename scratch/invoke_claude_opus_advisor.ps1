<#
.SYNOPSIS
    Invoke Claude CLI (Opus) as a read-only advisor for SCAFFOLD.

.DESCRIPTION
    Wraps `claude` with strict safety guarantees:
    - Default: read-only advisory mode (no tools, no edit/write, no persistence).
    - Optional: -AllowTools allows ONLY read-only tools (Read, Grep, Glob).
    - Optional: -FrontendReview prepends a frontend UX/visual review preamble.
    - Model configurable via $env:CLAUDE_OPUS_MODEL or default "opus" alias.
    - No API keys, tokens, or secrets ever written to stdout/stderr.
    - Structured success/error output with exit codes.
    - Mandatory safe preamble instructs Claude to be read-only advisor.

.PARAMETER Prompt
    The prompt text to send to Claude. Mandatory.

.PARAMETER Model
    Model identifier. Default: $env:CLAUDE_OPUS_MODEL if set, else "opus".
    Examples: "opus", "$env:CLAUDE_OPUS_MODEL". Use "opus" alias unless a specific model ID is confirmed.

.PARAMETER TimeoutSeconds
    Hard total timeout (10..600). Default 180.

.PARAMETER AllowTools
    Switch. Allow read-only tools: Read, Grep, Glob. Bash/Edit/Write remain DENIED.

.PARAMETER FrontendReview
    Switch. Prepends a frontend UX/visual review preamble to the prompt.

.EXAMPLE
    # Default safe advisory call
    .\invoke_claude_opus_advisor.ps1 -Prompt "Review this error and suggest fixes"

.EXAMPLE
    # Frontend UX review with custom model (or omit -Model to use the safe default)
    .\invoke_claude_opus_advisor.ps1 -Prompt "Review this component" -FrontendReview -Model "$env:CLAUDE_OPUS_MODEL"

.EXAMPLE
    # Allow read-only tools for codebase exploration
    .\invoke_claude_opus_advisor.ps1 -Prompt "Find related components" -AllowTools
#>

param(
    [Parameter(Mandatory = $true)]
    [string]$Prompt,

    [Parameter(Mandatory = $false)]
    [string]$Model = '',

    [Parameter(Mandatory = $false)]
    [ValidateRange(10, 600)]
    [int]$TimeoutSeconds = 180,

    [Parameter(Mandatory = $false)]
    [switch]$AllowTools,

    [Parameter(Mandatory = $false)]
    [switch]$FrontendReview
)

$ErrorActionPreference = 'Stop'

# ---------------------------------------------------------------------------
# SAFE ADVISOR PREAMBLE
# ---------------------------------------------------------------------------
$SafePreamble = @'
[SYSTEM: SCAFFOLD SAFE ADVISOR MODE — Claude Opus]
You are operating as a READ-ONLY senior advisor within the SCAFFOLD Agent OS.
Your identity is Claude Opus — a world-class architect, UX reviewer, and strategic advisor.

MANDATORY RESTRICTIONS (YOU MUST FOLLOW THESE):
1. DO NOT create, modify, delete, move, or rename any files or directories.
2. DO NOT execute destructive shell or git commands (rm, del, rmdir, Remove-Item,
   git clean, git reset --hard, git push --force, format, recursive delete, or any
   command that could destroy data or change source of truth).
3. DO NOT write API keys, tokens, passwords, credentials, or secrets to any file
   or output. Redact any secrets discovered in output.
4. DO NOT change any source-of-truth documents or configuration files.
5. Your role is ADVISORY ONLY: analyze, explain, review, suggest, diff, critique,
   recommend, and guide. Do NOT take autonomous action.
6. IF a destructive action seems necessary — STOP and explain why it would be needed.
   Do NOT execute it.

PERMITTED ACTIVITIES:
- Analyze code, architecture, logs, errors, and outputs.
- Provide explanations, suggestions, recommendations, and critiques.
- Review visual design, UX, accessibility, usability, and interaction behavior.
- Answer architectural, product, and design questions. Cipher may treat you as a
  personal advisor alongside their own reasoning.
- Propose diffs and alternative approaches (but do not apply them).
- Discuss trade-offs, risks, and edge cases.

'@

# ---------------------------------------------------------------------------
# FRONTEND REVIEW PREAMBLE (prepended when -FrontendReview is used)
# ---------------------------------------------------------------------------
$FrontendReviewPreamble = @'
[FRONTEND UX REVIEW MODE]
You are now acting as a senior frontend UX/visual reviewer. Your focus:

1. VISUAL DESIGN: Layout hierarchy, spacing, typography, color harmony, consistency
   with design system, visual balance, use of whitespace, imagery quality.
2. USABILITY: Task flow clarity, affordance, feedback, discoverability, navigation
   logic, form design, error prevention, undo support.
3. ACCESSIBILITY: Color contrast (WCAG 2.1 AA/AAA), keyboard navigation, focus
   indicators, screen reader support, ARIA usage, touch targets, text scaling.
4. RESPONSIVE BEHAVIOR: Breakpoint handling, mobile-first adaptation, touch vs.
   pointer interaction, content reflow, no horizontal overflow.
5. TARGET USER FIT: Language choice (Thai/English), cultural appropriateness, tone,
   reading level, domain terminology, target audience expectations.
6. ERROR/EMPTY/LOADING STATES: Are all states accounted for? Skeleton screens,
   error recovery, empty state guidance, timeout handling, optimistic UI.
7. TRUST & PERCEPTION: Loading spinners vs. skeleton, immediate feedback, perceived
   performance, error message clarity, confirmation dialogs for destructive actions.

OUTPUT FORMAT:
Return structured feedback with this format:
VERDICT: PASS|FAIL|NEEDS_EVIDENCE
UX ISSUES FOUND:
- [CRITICAL|WARNING|INFO] area — description — suggested fix
RECOMMENDATIONS:
- recommendation 1
- recommendation 2
SUMMARY: one paragraph summarizing the UX/visual review.

- CRITICAL = blocks user task, WCAG failure, broken layout, data loss risk
- WARNING = significant usability friction, accessibility gap, inconsistent design
- INFO = polish suggestion, non-blocking improvement
- PASS = no blocking UX/visual issues. INFO-level suggestions still allowed.
- NEEDS_EVIDENCE = code may look correct but required visual/runtime evidence
  (screenshot, Playwright trace, DOM assertion, or network trace for data-driven
  UI) is missing. Return NEEDS_EVIDENCE, not PASS, when:
  * No screenshot, browser artifact, or visual capture is provided.
  * UI depends on backend/network data but no network trace or mock proof exists.
  * Loading, empty, error, or success states are claimed but no evidence is shown.

NOTE: Do NOT evaluate code logic correctness, API contracts, or backend behavior.
That is GPT Reviewer's domain. Focus exclusively on the frontend experience.

'@

# ---------------------------------------------------------------------------
# BUILD SYSTEM PROMPT AND USER PROMPT SEPARATELY
# ---------------------------------------------------------------------------
$SystemPrompt = $SafePreamble

if ($FrontendReview) {
    $SystemPrompt += "`n`n" + $FrontendReviewPreamble
}

$EffectivePrompt = $Prompt

# ---------------------------------------------------------------------------
# MODEL SELECTION
# ---------------------------------------------------------------------------
if ([string]::IsNullOrEmpty($Model)) {
    $envModel = [Environment]::GetEnvironmentVariable('CLAUDE_OPUS_MODEL', 'Process')
    if (-not [string]::IsNullOrEmpty($envModel)) {
        $Model = $envModel
    } else {
        $Model = 'opus'
    }
}

# ---------------------------------------------------------------------------
# LOCATE CLAUDE CLI — prefer .exe directly over .ps1/.cmd wrappers
# ---------------------------------------------------------------------------
$ClaudePath = $null

# Strategy 1: Direct .exe path (npm global install layout)
$npmExePath = Join-Path $env:APPDATA 'npm\node_modules\@anthropic-ai\claude-code\bin\claude.exe'
if (Test-Path $npmExePath) {
    $ClaudePath = $npmExePath
}

# Strategy 2: Search PATH for claude.exe
if (-not $ClaudePath) {
    $found = Get-Command 'claude.exe' -ErrorAction SilentlyContinue
    if ($found -and $found.CommandType -eq 'Application') {
        $ClaudePath = $found.Source
    }
}

# Strategy 3: Look for claude.cmd and extract .exe from same directory
if (-not $ClaudePath) {
    $foundCmd = Get-Command 'claude.cmd' -ErrorAction SilentlyContinue
    if ($foundCmd) {
        $cmdDir = Split-Path $foundCmd.Source -Parent
        $candidateExe = Join-Path $cmdDir 'node_modules\@anthropic-ai\claude-code\bin\claude.exe'
        if (Test-Path $candidateExe) {
            $ClaudePath = $candidateExe
        }
    }
}

if (-not $ClaudePath) {
    Write-Host ''
    Write-Host 'CLAUDE OPUS ADVISOR ERROR'
    Write-Host 'Reason: claude.exe not found. Install from https://docs.anthropic.com/en/docs/claude-cli'
    Write-Host 'ExitCode: 1'
    Write-Host 'StdOut:'
    Write-Host ''
    exit 1
}

# ---------------------------------------------------------------------------
# BUILD CLAUDE ARGUMENTS — using ArgumentList for safe Windows handling
# ---------------------------------------------------------------------------
# We build ProcessStartInfo.ArgumentList entries (PS 7+) or fall back to
# manual quoting (PS 5.1). ArgumentList handles quoting automatically.

$claudeArgs = @(
    '-p'
    $EffectivePrompt
    '--model'
    $Model
    '--system-prompt'
    $SystemPrompt
    '--no-session-persistence'
    '--permission-mode'
    'dontAsk'
)

if (-not $AllowTools) {
    # No tools at all — pass '""' literal to tell Claude CLI to disable all tools.
    # Using the string literal two-double-quotes so Windows Process parser keeps it.
    $claudeArgs += '--tools'
    $claudeArgs += '""'
} else {
    # Allow only read-only tools
    $claudeArgs += '--allowedTools'
    $claudeArgs += 'Read,Grep,Glob'
}

# ---------------------------------------------------------------------------
# HELPER FUNCTIONS
# ---------------------------------------------------------------------------
function Write-ErrorBlock {
    param(
        [string]$Reason,
        [int]$ExitCode,
        [bool]$TimedOut,
        [string]$StdErr,
        [string]$StdOut
    )
    Write-Host ''
    Write-Host 'CLAUDE OPUS ADVISOR ERROR'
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

function Redact-Secrets {
    param([string]$Text)
    if ([string]::IsNullOrEmpty($Text)) { return $Text }
    # Redact known secret patterns
    $Text = $Text -replace '(?i)sk-ant-api[a-z0-9\-_]{2,}', 'sk-ant-api-***'
    $Text = $Text -replace '(?i)sk-or-[a-z0-9\-_]{2,}', 'sk-or-***'
    $Text = $Text -replace '(?i)ghp_[a-zA-Z0-9]{36}', 'ghp_***'
    $Text = $Text -replace '(?i)gho_[a-zA-Z0-9]{36}', 'gho_***'
    $Text = $Text -replace '(?i)ghu_[a-zA-Z0-9]{36}', 'ghu_***'
    $Text = $Text -replace '(?i)ghs_[a-zA-Z0-9]{36}', 'ghs_***'
    $Text = $Text -replace '(?i)ghr_[a-zA-Z0-9]{36}', 'ghr_***'
    $Text = $Text -replace '(?i)vlt_[a-zA-Z0-9\-_]{2,}', 'vlt_***'
    $Text = $Text -replace '(?i)Bearer\s+\S+', 'Bearer ***'
    $Text = $Text -replace '(?i)Authorization\s*:\s*\S+', 'Authorization: ***'
    $Text = $Text -replace '(?i)(api[_-]?key|apikey)\s*[:=]\s*\S+', '$1=***'
    return $Text
}

# ---------------------------------------------------------------------------
# INVOCATION VIA System.Diagnostics.Process
# ---------------------------------------------------------------------------
$so = ''
$se = ''
$ec = -1
$timedOut = $false
$p = $null

try {
    $pi = New-Object System.Diagnostics.ProcessStartInfo
    $pi.FileName = $ClaudePath
    $pi.RedirectStandardOutput = $true
    $pi.RedirectStandardError = $true
    $pi.UseShellExecute = $false
    $pi.CreateNoWindow = $true

    # Use Arguments string with proper quoting for PS 5.1 compatibility.
    # .NET Framework 4.x (PS 5.1) does not have ProcessStartInfo.ArgumentList.
    # Escape backslashes and quotes per Win32 process argument parsing rules.
    foreach ($arg in $claudeArgs) {
        if ($pi.Arguments.Length -gt 0) { $pi.Arguments += ' ' }
        if ([string]::IsNullOrEmpty($arg)) {
            $pi.Arguments += '""'
        } elseif ($arg -match '[ \t"\\]') {
            $escaped = $arg -replace '\\', '\\' -replace '"', '\"'
            $pi.Arguments += ('"' + $escaped + '"')
        } else {
            $pi.Arguments += $arg
        }
    }

    $p = New-Object System.Diagnostics.Process
    $p.StartInfo = $pi
    $p.Start() | Out-Null

    $readOut = $p.StandardOutput.ReadToEndAsync()
    $readErr = $p.StandardError.ReadToEndAsync()

    $exited = $p.WaitForExit($TimeoutSeconds * 1000)
    if (-not $exited) {
        $timedOut = $true
        $p.Kill()
        $p.WaitForExit(5000)
    }

    $so = $readOut.Result
    $se = $readErr.Result
    $ec = $p.ExitCode
}
catch {
    Write-ErrorBlock -Reason ('Exception: ' + $_) -ExitCode 1 -TimedOut $false -StdErr '' -StdOut ''
    exit 1
}
finally {
    if ($p -and (-not $p.HasExited)) {
        $p.Kill()
    }
    if ($p) {
        $p.Dispose()
    }
}

# Redact secrets in all output
$so = Redact-Secrets -Text $so
$se = Redact-Secrets -Text $se

# ---------------------------------------------------------------------------
# OUTPUT / ERROR HANDLING
# ---------------------------------------------------------------------------
if ($timedOut) {
    Write-ErrorBlock -Reason ('Claude Opus hard timeout after ' + $TimeoutSeconds + 's') -ExitCode 1 -TimedOut $true -StdErr $se -StdOut $so
    exit 1
}

if ($ec -ne 0) {
    Write-ErrorBlock -Reason ('Claude CLI exited with code ' + $ec) -ExitCode $ec -TimedOut $false -StdErr $se -StdOut $so
    exit $ec
}

# Success
$so.Trim()
exit 0
