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

    # A live claim needs evidence files. Markdown labels alone cannot attest to a run.
    if ($inferLiveAcceptance) {
        $packetMentionsLineage = $true
        $packetMentionsFingerprint = $true
        $packetMentionsVerdict = $true
        $packetClaimsScreenshotHar = $true
        $packetClaimsFileOpen = $packetClaimsFileOpen -or $inferLiveDocuments
        if ($inferLiveIsolation) {
            $artifactFiles += @{ Name = 'isolation_proof/cross_access_attempts.json'; Required = $true }
        }
    }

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
                    $data = Get-Content -LiteralPath $afPath -Raw | ConvertFrom-Json -ErrorAction Stop
                    if ($inferLiveAcceptance) {
                        switch ($af.Name) {
                            'lineage.json' {
                                $fields = @('project_id', 'spec_id', 'design_run_id')
                                if ($inferLiveDocuments) { $fields += 'export_id' }
                                foreach ($field in $fields) {
                                    $value = $data.$field
                                    if ($value -isnot [string] -or [string]::IsNullOrWhiteSpace($value)) {
                                        Add-Issue $issues "Live lineage requires $field."
                                        continue
                                    }
                                    # Compare each named ID, including repeated claims. A matching
                                    # value elsewhere in the report cannot establish its role.
                                    $claims = [regex]::Matches($packet, ('\b' + $field + '[ \t]*=[ \t]*([A-Za-z0-9_.:-]+)'))
                                    if ($claims.Count -eq 0 -or @($claims | Where-Object { $_.Groups[1].Value -cne $value }).Count) {
                                        Add-Issue $issues "REVIEW_PACKET.md and lineage.json must agree on $field."
                                    }
                                }
                            }
                            'runner-evidence.json' {
                                if (-not ($data.cd_run_id -or $data.run_id -or $data.workflow_run_id -or $data.ci_run_id -or $data.cd_run) -or
                                    -not ($data.head_sha -or $data.sha -or $data.commit -or $data.commit_sha -or $data.git_sha -or $data.deploy_sha)) {
                                    Add-Issue $issues 'Live runner requires a run ID and revision.'
                                }
                            }
                            'verdict.json' {
                                if ($data.verdict -ne 'PASS' -or $data.failures -or $data.needs_evidence_items) {
                                    Add-Issue $issues 'Live verdict must pass without outstanding failures or evidence gaps.'
                                }
                            }
                            'fingerprint.json' {
                                if (-not $data.code_version.commit_sha -or -not $data.scenario_id) {
                                    Add-Issue $issues 'Live fingerprint requires a commit and scenario.'
                                }
                            }
                            'file-open-evidence.json' {
                                if (-not $data -or @($data | Where-Object { ($_.opened -isnot [bool]) -or $_.opened -ne $true -or -not $_.export_id }).Count) {
                                    Add-Issue $issues 'File-open proof requires opened exports with IDs.'
                                }
                            }
                            'isolation_proof/cross_access_attempts.json' {
                                if (-not $data -or @($data | Where-Object { $_.status -notin @(401, 403, 404) -or -not $_.route }).Count) {
                                    Add-Issue $issues 'Isolation requires denied cross-account requests with routes.'
                                }
                            }
                        }
                    }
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
                if ((Test-Path -LiteralPath $refPath -PathType Leaf) -and (Get-Item -LiteralPath $refPath).Length -gt 0) {
                    $harEvidenceFound = $true
                    break
                }
            }
        }
        if (-not $harEvidenceFound) {
            Add-Issue $issues "Artifact file missing or invalid: packet claims screenshot/HAR evidence but no matching nonempty .png or .har file found in $packetDir ($($screenshotHarMatches.Value -join ', '))"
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

if ($Strict -and $inferLiveAcceptance) {
    try {
        $chain = Get-Content -LiteralPath (Join-Path $packetDir 'lineage.json') -Raw | ConvertFrom-Json
        $fingerprint = Get-Content -LiteralPath (Join-Path $packetDir 'fingerprint.json') -Raw | ConvertFrom-Json
        $decision = Get-Content -LiteralPath (Join-Path $packetDir 'verdict.json') -Raw | ConvertFrom-Json
        if (-not $decision.scenario_id -or $decision.scenario_id -cne $fingerprint.scenario_id) {
            Add-Issue $issues 'Live verdict and fingerprint must identify the same scenario.'
        }
        if (-not $headSha -or $fingerprint.code_version.commit_sha -ne $headSha) {
            Add-Issue $issues 'Fingerprint and live runner must identify the same commit.'
        }
        if ($inferLiveDocuments) {
            $opened = Get-Content -LiteralPath (Join-Path $packetDir 'file-open-evidence.json') -Raw | ConvertFrom-Json
            if ($chain.export_id -notin @($opened.export_id)) {
                Add-Issue $issues 'Live lineage export_id has no matching file-open proof.'
            }
        }
    } catch {
        Add-Issue $issues 'Cannot match live lineage, fingerprint and export evidence.'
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
