param(
    [string]$ResultsFile = "D:\Linux_Work\SCAFFOLD\electrical_examples_results.txt",
    [string]$OutputFile = "D:\Linux_Work\SCAFFOLD\electrical_examples_summary.md",
    [string]$RepoRoot = "D:\Linux_Work\ACA_Mozart"
)

$ErrorActionPreference = "Continue"

Write-Host "=== Processing Search Results ===" -ForegroundColor Cyan
$content = Get-Content -Path $ResultsFile -Raw -Encoding UTF8
$lines = $content -split "`r?`n"

# Parse match blocks
$matches = @()
$current = $null
$inContext = $false
$ctxLines = @()
$lineIdx = 0

foreach ($line in $lines) {
    $lineIdx++
    
    # Match start: [number/total]
    if ($line -match '^\[(\d+)/(\d+)\]$') {
        # Save previous
        if ($current -ne $null) {
            if ($inContext -and $ctxLines.Count -gt 0) {
                $current.Context = $ctxLines -join "`n"
            }
            $matches += $current
        }
        $current = @{
            Number = [int]$Matches[1]
            Pattern = ""
            Matched = ""
            File = ""
            Line = 0
            Type = ""
            Context = ""
        }
        $inContext = $false
        $ctxLines = @()
        continue
    }
    
    if ($current -eq $null) { continue }
    
    if ($line -match '^  Pattern\s*:\s*(.+)$') { $current.Pattern = $Matches[1].Trim() }
    elseif ($line -match '^  Matched\s*:\s*(.+)$') { $current.Matched = $Matches[1].Trim() }
    elseif ($line -match '^  File\s*:\s*(.+)$') { $current.File = $Matches[1].Trim() }
    elseif ($line -match '^  Line\s*:\s*(\d+)$') { $current.Line = [int]$Matches[1] }
    elseif ($line -match '^  Type\s*:\s*(.+)$') { $current.Type = $Matches[1].Trim() }
    elseif ($line -match '^  Context:') { $inContext = $true }
    elseif ($inContext) {
        if ($line -match '^---' -and $line.Length -gt 70) {
            # End of this match block
            if ($ctxLines.Count -gt 0) {
                $current.Context = $ctxLines -join "`n"
            }
            $matches += $current
            $current = $null
            $inContext = $false
            $ctxLines = @()
        }
        else {
            $ctxLines += $line
        }
    }
}

# Save last
if ($current -ne $null) {
    if ($inContext -and $ctxLines.Count -gt 0) {
        $current.Context = $ctxLines -join "`n"
    }
    $matches += $current
}

Write-Host "Parsed $($matches.Count) matches" -ForegroundColor Green

# Filter
$realMatches = @()
$elecPats = '(electrical|circuit|wiring|load|breaker|panel|conduit|wire|voltage|amp|residential)'
$thaiPats = '(บ้าน|ไฟฟ้า|ระบบไฟ|โหลด|เซอร์กิต|เบรกเกอร์)'

foreach ($m in $matches) {
    $ctx = if ($m.Context) { $m.Context.ToLower() } else { "" }
    $pat = if ($m.Pattern) { $m.Pattern } else { "" }
    $type = if ($m.Type) { $m.Type } else { "" }
    
    if ($pat -match '^THAI:') { $realMatches += $m; continue }
    if ($pat -notmatch 'NEC' -and $pat -match '^EN:') { $realMatches += $m; continue }
    if ($pat -match 'NEC') {
        $hasElec = ($ctx -match $elecPats) -or ($ctx -match $thaiPats)
        $isRel = ($type -match 'DOC|PROMPT|TEST|EXAMPLE|README|RAG')
        if ($hasElec -or $isRel) { $realMatches += $m }
    }
}

Write-Host "Filtered to $($realMatches.Count) real examples" -ForegroundColor Yellow

# Build markdown
$sb = New-Object System.Text.StringBuilder

$sb.AppendLine("# ACA_Mozart - Electrical Design Usage Examples Report")
$sb.AppendLine("")
$sb.AppendLine("**Generated:** $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')")
$sb.AppendLine("**Repo:** $RepoRoot")
$sb.AppendLine("**Total raw matches:** $($matches.Count)")
$sb.AppendLine("**Filtered (real electrical):** $($realMatches.Count)")
$sb.AppendLine("")
$sb.AppendLine("---")
$sb.AppendLine("")

# Classifications
$groups = $realMatches | Group-Object Type
$sb.AppendLine("## Classification Summary")
$sb.AppendLine("")
$sb.AppendLine("| Classification | Count |")
$sb.AppendLine("|---|---|")
foreach ($g in $groups | Sort-Object Name) {
    $sb.AppendLine("| $($g.Name) | $($g.Count) |")
}
$sb.AppendLine("")

# Patterns
$sb.AppendLine("## Pattern Summary")
$sb.AppendLine("")
$sb.AppendLine("| Pattern | Count |")
$sb.AppendLine("|---|---|")
$patGroups = $realMatches | Group-Object Pattern
foreach ($g in $patGroups | Sort-Object Name) {
    $sb.AppendLine("| $($g.Name) | $($g.Count) |")
}
$sb.AppendLine("")

# Files
$sb.AppendLine("## Files with Electrical Design Examples")
$sb.AppendLine("")
$fileGroups = $realMatches | Group-Object File | Sort-Object Count -Descending
$sb.AppendLine("| # | File | Count | Types |")
$sb.AppendLine("|---|---|---|---|")
$i = 1
foreach ($fg in $fileGroups) {
    $types = ($fg.Group | Select-Object -ExpandProperty Type -Unique) -join ", "
    $relPath = $fg.Name
    if ($relPath.StartsWith($RepoRoot)) { $relPath = $relPath.Substring($RepoRoot.Length).TrimStart('\') }
    $sb.AppendLine("| $i | $relPath | $($fg.Count) | $types |")
    $i++
}
$sb.AppendLine("")

# Detail
$sb.AppendLine("---")
$sb.AppendLine("## Detailed Match Results")
$sb.AppendLine("")

$currentFile = ""
$codeFence = '```'
foreach ($m in $realMatches) {
    $relPath = $m.File
    if ($relPath.StartsWith($RepoRoot)) { $relPath = $relPath.Substring($RepoRoot.Length).TrimStart('\') }
    
    if ($relPath -ne $currentFile) {
        $sb.AppendLine("### $relPath")
        $sb.AppendLine("")
        $currentFile = $relPath
    }
    
    $sb.AppendLine("**Pattern:** $($m.Pattern)")
    $sb.AppendLine("")
    $sb.AppendLine("**Line:** $($m.Line)  ")
    $sb.AppendLine("**Type:** $($m.Type)  ")
    $sb.AppendLine("**Matched text:** $($m.Matched)  ")
    $sb.AppendLine("")
    $sb.AppendLine($codeFence)
    if ($m.Context) {
        $sb.AppendLine($m.Context)
    }
    $sb.AppendLine($codeFence)
    $sb.AppendLine("")
}

$sb.AppendLine("---")
$sb.AppendLine("## Search Metadata")
$sb.AppendLine("")
$sb.AppendLine("- Raw match count: $($matches.Count)")
$sb.AppendLine("- Filtered match count: $($realMatches.Count)")
$sb.AppendLine("")

[System.IO.File]::WriteAllText($OutputFile, $sb.ToString(), [System.Text.Encoding]::UTF8)

Write-Host ""
Write-Host "Summary written to: $OutputFile" -ForegroundColor Green
Write-Host ""

Write-Host "=== QUICK STATS ===" -ForegroundColor Cyan
$fileGroups | Select-Object -First 10 | ForEach-Object {
    $rel = $_.Name
    if ($rel.StartsWith($RepoRoot)) { $rel = $rel.Substring($RepoRoot.Length).TrimStart('\') }
    Write-Host "  $($_.Count) - $rel"
}
Write-Host ""
Write-Host "Classifications:"
$groups | Sort-Object Count -Descending | ForEach-Object {
    Write-Host "  $($_.Name): $($_.Count)"
}
