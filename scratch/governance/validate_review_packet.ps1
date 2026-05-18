param(
    [Parameter(Mandatory = $true)]
    [string]$PacketPath,

    [switch]$Frontend,
    [switch]$Backend,
    [switch]$Documents,
    [switch]$Strict,
    [switch]$Quiet
)

$ErrorActionPreference = 'Stop'

function Add-Issue {
    param(
        [System.Collections.Generic.List[string]]$Issues,
        [string]$Message
    )
    [void]$Issues.Add($Message)
}

function Test-AnyPattern {
    param(
        [string]$Text,
        [string[]]$Patterns
    )
    foreach ($pattern in $Patterns) {
        if ($Text -match $pattern) {
            return $true
        }
    }
    return $false
}

function Test-PositiveEvidenceLine {
    param(
        [string]$Text,
        [string[]]$Patterns
    )
    foreach ($line in ($Text -split "`r?`n")) {
        if ($line -match '(?i)\b(missing|none|not checked|not supplied|not tested|no evidence|without evidence)\b') {
            continue
        }
        foreach ($pattern in $Patterns) {
            if ($line -match $pattern) {
                return $true
            }
        }
    }
    return $false
}

if (-not (Test-Path -LiteralPath $PacketPath)) {
    Write-Error "Review packet not found: $PacketPath"
    exit 2
}

$packet = Get-Content -LiteralPath $PacketPath -Raw
$issues = [System.Collections.Generic.List[string]]::new()

$requiredSections = @(
    'Task Identity',
    'Authority References',
    'Acceptance Contract',
    'Changed Files',
    'Evidence Matrix',
    'Verification Log',
    'Visual And Runtime Evidence',
    'Known Risks',
    'Unverified Items'
)

foreach ($section in $requiredSections) {
    if ($packet -notmatch "(?m)^##\s+$([regex]::Escape($section))\s*$") {
        Add-Issue $issues "Missing required section: ## $section"
    }
}

if ($packet -notmatch '\bR[0-9]+\b') {
    Add-Issue $issues "No numbered requirement id found. Expected ids such as R1, R2."
}

if ($packet -notmatch '\bMUST\b') {
    Add-Issue $issues "No MUST requirement found. Acceptance contract must classify requirements."
}

if ($packet -notmatch '\b(PASS|FAIL|NEEDS_EVIDENCE|NOT_APPLICABLE)\b') {
    Add-Issue $issues "Evidence matrix has no recognized status value."
}

if ($packet -notmatch '(?i)\bcommand\b' -or $packet -notmatch '(?i)\bexit\s*code\b' -or $packet -notmatch '(?m)^\|.+\|\s*[^|]+\s*\|\s*\d+\s*\|') {
    Add-Issue $issues "Verification Log must include a command row with numeric exit code."
}

if ($packet -match '(?i)(api[_-]?key|secret|token|password|credential)\s*[=:]\s*["''][^"'']+["'']') {
    Add-Issue $issues "Potential secret-like value found. Redact secrets before review."
}

$inferFrontend = $Frontend -or ($packet -match '(?i)(src/frontend|\bfrontend\b|\bscreenshot\b|\bDOM\b|\bnetwork\b)')
$inferBackend = $Backend -or ($packet -match '(?i)(src/backend|\bbackend\b|\bauth\b|\bownership\b|\bisolation\b)')
$inferDocuments = $Documents -or ($packet -match '(?i)(\bdocuments\b|\bexports\b|\bdownload\b|\bpreview\b|\bxlsx\b|\bpdf\b|\bdxf\b|\bzip\b)')

if ($inferFrontend) {
    if (-not (Test-PositiveEvidenceLine $packet @('(?i)screenshot', '(?i)\bDOM\b', '(?i)network', '(?i)playwright', '(?i)browser'))) {
        Add-Issue $issues "Frontend packet needs screenshot, DOM, network, Playwright, or browser evidence."
    }
}

if ($inferBackend) {
    if (-not (Test-PositiveEvidenceLine $packet @('(?i)\b403\b', '(?i)\b401\b', '(?i)cross-user', '(?i)other user', '(?i)user A', '(?i)user B', '(?i)ownership', '(?i)isolation test', '(?i)auth failure', '(?i)unauthorized', '(?i)forbidden'))) {
        Add-Issue $issues "Backend/auth packet needs isolation, ownership, auth, 401, or 403 evidence."
    }
}

if ($inferDocuments) {
    if (-not (Test-PositiveEvidenceLine $packet @('(?i)file-open', '(?i)magic bytes', '(?i)content-type', '(?i)content-disposition', '(?i)opened successfully', '(?i)download 200', '(?i)preview modal'))) {
        Add-Issue $issues "Documents/export packet needs file-open, magic bytes, content-type, content-disposition, preview, or download evidence."
    }
}

if ($Strict -and $packet -match '\bNEEDS_EVIDENCE\b|\bNOT_RUN\b|\bNOT_VERIFIED\b') {
    Add-Issue $issues "Strict mode blocks packets with NEEDS_EVIDENCE, NOT_RUN, or NOT_VERIFIED."
}

if ($issues.Count -gt 0) {
    if (-not $Quiet) {
        Write-Host "REVIEW PACKET VALIDATION: FAIL" -ForegroundColor Red
        foreach ($issue in $issues) {
            Write-Host "- $issue"
        }
    }
    exit 1
}

if (-not $Quiet) {
    Write-Host "REVIEW PACKET VALIDATION: PASS" -ForegroundColor Green
}
exit 0
