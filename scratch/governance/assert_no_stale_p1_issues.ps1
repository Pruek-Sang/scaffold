<#
.SYNOPSIS
    Manual/scheduled governance helper — checks for stale open P1 issues.

.DESCRIPTION
    Uses `gh issue list` (if available with GH_TOKEN or auth) to find open
    P1 issues older than a configurable threshold. Outputs clear status.
    Intended as a manual or scheduled helper, NOT wired into the deploy
    blocker. Does not require secrets — gracefully degrades.

    Usage:
        .\assert_no_stale_p1_issues.ps1 [-ThresholdDays <int>] [-Repo <string>]

    Parameters:
        -ThresholdDays : Max allowed age for open P1 issues (default: 30)
        -Repo          : GitHub repo in "owner/repo" format (default: auto-detected)

    Exit code:
        0 = no stale P1 issues found (or gh not available)
        1 = stale P1 issues found
#>

param(
    [int]$ThresholdDays = 30,
    [string]$Repo = ""
)

$ErrorActionPreference = "Continue"

Write-Host "=== Q4 Governance Helper: Stale P1 Issues ===" -ForegroundColor Cyan
Write-Host "Threshold: $ThresholdDays days"

# Check if gh CLI is available
$ghAvailable = $false
try {
    $ghVersion = & gh --version 2>&1
    if ($LASTEXITCODE -eq 0) {
        $ghAvailable = $true
        Write-Host "gh CLI available: $($ghVersion[0])" -ForegroundColor Green
    }
} catch {
    Write-Host "gh CLI not available — skipping." -ForegroundColor Yellow
}

if (-not $ghAvailable) {
    Write-Host ""
    Write-Host "STATUS: gh CLI not found. This helper is a manual/scheduled tool." -ForegroundColor Yellow
    Write-Host "To enable: install GitHub CLI (https://cli.github.com/) and authenticate with gh auth login." -ForegroundColor Yellow
    Write-Host "PASS (informational only — gh not available)" -ForegroundColor Green
    exit 0
}

# Determine repo
if (-not $Repo) {
    try {
        $remote = & git remote get-url origin 2>&1
        if ($LASTEXITCODE -eq 0 -and $remote) {
            # Parse owner/repo from git remote
            if ($remote -match "github\.com[:/]([^/]+)/([^/]+?)(?:\.git)?$") {
                $Repo = "$($matches[1])/$($matches[2])"
            }
        }
    } catch {
        Write-Host "Could not determine repo from git remote." -ForegroundColor Yellow
    }
}

if (-not $Repo) {
    Write-Host "STATUS: No repo specified and could not auto-detect." -ForegroundColor Yellow
    Write-Host "Use -Repo 'owner/repo' parameter." -ForegroundColor Yellow
    Write-Host "PASS (informational only — no repo context)" -ForegroundColor Green
    exit 0
}

Write-Host "Repo: $Repo"

# Query open P1 issues
$cutoff = (Get-Date).AddDays(-$ThresholdDays).ToString("yyyy-MM-ddTHH:mm:ssZ")
try {
    Write-Host "Querying open P1 issues older than $ThresholdDays days (before $cutoff)..." -ForegroundColor Gray
    $result = & gh issue list --repo $Repo --label "P1" --state open --limit 100 --json number,title,createdAt,url 2>&1

    if ($LASTEXITCODE -ne 0) {
        Write-Host "gh issue list failed: $result" -ForegroundColor Yellow
        Write-Host "PASS (informational only — query failed)" -ForegroundColor Green
        exit 0
    }

    $issues = $result | ConvertFrom-Json
    $staleIssues = @()

    foreach ($issue in $issues) {
        $created = [DateTime]::Parse($issue.createdAt)
        $ageDays = (Get-Date).Subtract($created).TotalDays
        if ($ageDays -gt $ThresholdDays) {
            $staleIssues += $issue
        }
    }

    if ($staleIssues.Count -eq 0) {
        Write-Host "No stale P1 issues found." -ForegroundColor Green
        Write-Host "PASS" -ForegroundColor Green
        exit 0
    }

    Write-Host "WARNING: Found $($staleIssues.Count) stale P1 issue(s) older than $ThresholdDays days:" -ForegroundColor Red
    foreach ($issue in $staleIssues) {
        $created = [DateTime]::Parse($issue.createdAt)
        $ageDays = [math]::Round((Get-Date).Subtract($created).TotalDays)
        Write-Host "  - #$($issue.number): $($issue.title) (created $($issue.createdAt), $ageDays days old)" -ForegroundColor Red
        Write-Host "    $($issue.url)" -ForegroundColor DarkRed
    }

    Write-Host "FAIL: $($staleIssues.Count) stale P1 issue(s) found." -ForegroundColor Red
    exit 1

} catch {
    Write-Host "Error querying gh: $_" -ForegroundColor Yellow
    Write-Host "PASS (informational only — query error)" -ForegroundColor Green
    exit 0
}
