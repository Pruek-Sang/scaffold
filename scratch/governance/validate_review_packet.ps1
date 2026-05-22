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
$inferLiveAcceptance = $packet -match '(?i)(live acceptance|LIVE_ACCEPTANCE_TEST_PROTOCOL|Brief/Canvas/Documents|Brief.*Canvas.*Documents|data lineage|scenario matrix)'
$inferLiveDocuments = $inferLiveAcceptance -and ($packet -match '(?i)(\bdocuments\b|\bexports?\b|\bpackages?\b|\bdownload\b|\bpreview\b|\bxlsx\b|\bpdf\b|\bdxf\b|\bzip\b|\bfile-open\b)')
$inferLiveIsolation = $inferLiveAcceptance -and ($packet -match '(?i)(\bauth\b|\bisolation\b|account isolation|user A|user B|cross-user|ownership)')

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

if ($inferLiveAcceptance) {
    if (-not (Test-PositiveEvidenceLine $packet @('(?i)scenario', '(?i)\bcase\b', '(?i)matrix'))) {
        Add-Issue $issues "Live acceptance packet needs scenario matrix or scenario id evidence."
    }
    if (-not (Test-PositiveEvidenceLine $packet @('(?i)project_id', '(?i)project id', '(?i)/projects/'))) {
        Add-Issue $issues "Live acceptance packet needs project_id lineage evidence."
    }
    if (-not (Test-PositiveEvidenceLine $packet @('(?i)spec_id', '(?i)spec id', '(?i)project spec'))) {
        Add-Issue $issues "Live acceptance packet needs spec_id or explicit project spec lineage evidence."
    }
    if (-not (Test-PositiveEvidenceLine $packet @('(?i)design_run_id', '(?i)design run id', '(?i)design-run', '(?i)design run'))) {
        Add-Issue $issues "Live acceptance packet needs design_run_id lineage evidence."
    }
    if (-not (Test-PositiveEvidenceLine $packet @('(?i)screenshot', '(?i)\bDOM\b', '(?i)network', '(?i)\bHAR\b', '(?i)playwright'))) {
        Add-Issue $issues "Live acceptance packet needs UI screenshot, DOM, network, HAR, or Playwright evidence."
    }
    if ($inferLiveDocuments -and -not (Test-PositiveEvidenceLine $packet @('(?i)export_id', '(?i)export id'))) {
        Add-Issue $issues "Live documents/export acceptance needs export_id lineage evidence."
    }
    if ($inferLiveDocuments -and -not (Test-PositiveEvidenceLine $packet @('(?i)file-open', '(?i)opened successfully', '(?i)magic bytes', '(?i)\bhash\b', '(?i)parser', '(?i)PDF signature', '(?i)workbook opens', '(?i)archive opens'))) {
        Add-Issue $issues "Live documents/export acceptance needs file-open, parser, hash, magic-byte, or open-result evidence."
    }
    if ($inferLiveIsolation -and -not (Test-PositiveEvidenceLine $packet @('(?i)user A', '(?i)user B', '(?i)cross-user', '(?i)other user', '(?i)\b403\b', '(?i)\b401\b', '(?i)\b404\b', '(?i)forbidden', '(?i)unauthorized'))) {
        Add-Issue $issues "Live auth/isolation acceptance needs user A/user B or blocked cross-user evidence."
    }
}

# ARTIFACT FILE CHECKS (Strict mode only)
# Resolve packet directory for sibling artifact validation
$packetDir = Split-Path -Path $PacketPath -Parent

if ($Strict) {
    # Define required artifact files and their conditional predicates
    $artifactFiles = @(
        @{ Name = 'runner-evidence.json'; Required = $true }
    )

    # Check packet mentions for optional artifact files
    $packetMentionsLineage = $packet -match '(?i)\blineage\b'
    $packetMentionsVerdict = $packet -match '(?i)\bverdict\b'
    $packetMentionsFingerprint = $packet -match '(?i)\bfingerprint\b'
    $packetClaimsFileOpen = $packet -match '(?i)(file-open|file.?open|parser.?evidence|parser.?proof)'
    $packetClaimsScreenshotHar = $packet -match '(?i)(screenshot|\.png|\.har|har evidence|visual evidence)'

    # Add conditional artifacts
    if ($packetMentionsLineage) {
        $artifactFiles += @{ Name = 'lineage.json'; Required = $false }
    }
    if ($packetMentionsVerdict) {
        $artifactFiles += @{ Name = 'verdict.json'; Required = $false }
    }
    if ($packetMentionsFingerprint) {
        $artifactFiles += @{ Name = 'fingerprint.json'; Required = $false }
    }
    if ($packetClaimsFileOpen) {
        $artifactFiles += @{ Name = 'file-open-evidence.json'; Required = $false }
    }

    # Validate each artifact file
    foreach ($af in $artifactFiles) {
        $afPath = Join-Path -Path $packetDir -ChildPath $af.Name
        if (-not (Test-Path -LiteralPath $afPath)) {
            Add-Issue $issues "Artifact file missing or invalid: $($af.Name) not found in $packetDir"
        } else {
            # Check file size > 0
            $afItem = Get-Item -LiteralPath $afPath
            if ($afItem.Length -eq 0) {
                Add-Issue $issues "Artifact file missing or invalid: $($af.Name) exists but is empty (0 bytes)"
            }

            # Validate JSON files parse correctly
            if ($af.Name -match '\.json$') {
                try {
                    $null = Get-Content -LiteralPath $afPath -Raw | ConvertFrom-Json
                } catch {
                    Add-Issue $issues "Artifact file missing or invalid: $($af.Name) is not valid JSON: $($_.Exception.Message)"
                }
            }
        }
    }

    # Check for screenshot/HAR files mentioned by name in the packet
    if ($packetClaimsScreenshotHar) {
        # Extract named *.png and *.har file references from the packet
        $screenshotHarMatches = [regex]::Matches($packet, '(?i)([\w\-\.]+\.(png|har))')
        $harEvidenceFound = $false
        if ($screenshotHarMatches.Count -gt 0) {
            foreach ($match in $screenshotHarMatches) {
                $refFile = $match.Groups[1].Value
                $refPath = Join-Path -Path $packetDir -ChildPath $refFile
                if (Test-Path -LiteralPath $refPath) {
                    $harEvidenceFound = $true
                    break
                }
            }
        }
        if (-not $harEvidenceFound) {
            Add-Issue $issues "Artifact file missing or invalid: packet claims screenshot/HAR evidence but no matching .png or .har file found in $packetDir"
        }
    }

    # CROSS-CHECK: runner-evidence.json fields vs REVIEW_PACKET.md content
    $runnerEvidencePath = Join-Path -Path $packetDir -ChildPath 'runner-evidence.json'
    if (Test-Path -LiteralPath $runnerEvidencePath) {
        try {
            # Parse runner-evidence.json into a hashtable for flexible key lookup
            $runnerRaw = Get-Content -LiteralPath $runnerEvidencePath -Raw
            $runnerData = $runnerRaw | ConvertFrom-Json

            # Defensive: wrap in PSObject for property enumeration
            $runnerObj = [PSCustomObject]$runnerData

            # Extract cd_run_id: try multiple key names
            $cdRunId = $null
            foreach ($key in @('cd_run_id', 'run_id', 'cd_run', 'ci_run_id', 'workflow_run_id')) {
                try {
                    $val = $runnerObj.$key
                    if ($null -ne $val -and "$val" -ne '') {
                        $cdRunId = "$val"
                        break
                    }
                } catch {
                    continue
                }
            }
            # Also try direct property enumeration for hashtable-style objects
            if ($null -eq $cdRunId -or "$cdRunId" -eq '') {
                $props = $runnerData.PSObject.Properties
                foreach ($prop in $props) {
                    if ($prop.Name -match 'cd_run_id|run_id') {
                        $cdRunId = "$($prop.Value)"
                        break
                    }
                }
            }

            # Extract head_sha: try multiple key names
            $headSha = $null
            foreach ($key in @('head_sha', 'sha', 'commit', 'commit_sha', 'git_sha', 'deploy_sha')) {
                try {
                    $val = $runnerObj.$key
                    if ($null -ne $val -and "$val" -ne '') {
                        $headSha = "$val"
                        break
                    }
                } catch {
                    continue
                }
            }
            if ($null -eq $headSha -or "$headSha" -eq '') {
                $props = $runnerData.PSObject.Properties
                foreach ($prop in $props) {
                    if ($prop.Name -match 'head_sha|sha|commit') {
                        $headSha = "$($prop.Value)"
                        break
                    }
                }
            }

            # Cross-check cd_run_id against packet content
            if ($null -ne $cdRunId -and "$cdRunId" -ne '') {
                if ($packet -notmatch [regex]::Escape($cdRunId)) {
                    Add-Issue $issues "runner-evidence.json cd_run_id=$cdRunId does not match any value in REVIEW_PACKET.md"
                }
            }

            # Cross-check head_sha against packet content
            if ($null -ne $headSha -and "$headSha" -ne '') {
                if ($packet -notmatch [regex]::Escape($headSha)) {
                    Add-Issue $issues "runner-evidence.json head_sha=$headSha does not match any value in REVIEW_PACKET.md"
                }
            }
        } catch {
            Add-Issue $issues "runner-evidence.json could not be parsed for cross-check: $($_.Exception.Message)"
        }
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
