param(
    [string]$RepoRoot = "D:\Linux_Work\ACA_Mozart",
    [int]$ContextLines = 10,
    [string]$OutputFile = "D:\Linux_Work\SCAFFOLD\electrical_examples_results.txt"
)

$startTime = Get-Date
$ErrorActionPreference = "Continue"

Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host " ACA_Mozart Electrical Design Usage Example Search v2" -ForegroundColor Cyan
Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "Repo root: $RepoRoot" -ForegroundColor Gray
Write-Host ""

if (-not (Test-Path $RepoRoot)) { Write-Host "ERROR: Repo not found" -ForegroundColor Red; exit 1 }

# ─── Load C# engine ───
Add-Type @"
using System;
using System.Collections.Generic;
using System.IO;
using System.Text;
using System.Text.RegularExpressions;

public class SearchEngine
{
    public class MatchResult
    {
        public string FilePath { get; set; }
        public int LineNumber { get; set; }
        public string PatternLabel { get; set; }
        public string ContextText { get; set; }
        public string Classification { get; set; }
        public string MatchedText { get; set; }
    }

    public static List<MatchResult> SearchFiles(string[] filePaths, int contextLines)
    {
        var results = new List<MatchResult>();

        var patterns = new Tuple<string, string>[]
        {
            // Thai patterns for electrical design
            Tuple.Create("ออกแบบระบบไฟฟ้า", "THAI: aexbaeb rabbif fxaex (outline electrical system)"),
            Tuple.Create("ระบบไฟฟ้าบ้าน", "THAI: rabbiffaex ban (house electrical system)"),
            Tuple.Create("ระบบไฟสำหรับบ้าน", "THAI: rabbif samrap ban (electrical for house)"),
            Tuple.Create("ไฟฟ้าภายในบ้าน", "THAI: ffaex phayin ban (household electricity)"),
            Tuple.Create("ออกแบบไฟ", "THAI: aexbaeb fai (design lighting)"),
            Tuple.Create("บ้านพักอาศัย", "THAI: ban phak xasy (residential building)"),
            Tuple.Create("โหลดไฟฟ้า", "THAI: ohlbdffxaex (electrical load)"),
            Tuple.Create("ระบบไฟฟ้า", "THAI: rabbiffaex (electrical system)"),
            Tuple.Create("มาตรฐาน.*วสท", "THAI: matrthan wsth (EIT standard)"),
            Tuple.Create("มาตรฐาน.*NEC", "THAI: matrthan NEC (NEC standard)"),
            Tuple.Create("มาตรฐาน.*ไฟฟ้า", "THAI: matrthan ffaex (electrical standard)"),
            Tuple.Create("บ้าน.*ชั้น", "THAI: ban.*chan (house.*floor)"),
            Tuple.Create("ใช้แอร์", "THAI: chai aer (use AC)"),
            Tuple.Create("น้ำอุ่น", "THAI: nam un (water heater)"),
            Tuple.Create("NEC", "EN: NEC code"),
            // English patterns
            Tuple.Create("electrical\\s+design", "EN: electrical design"),
            Tuple.Create("electrical\\s+plan", "EN: electrical plan"),
            Tuple.Create("electrical\\s+load", "EN: electrical load"),
            Tuple.Create("wiring\\s+diagram", "EN: wiring diagram"),
            Tuple.Create("wiring\\s+house", "EN: wiring house"),
            Tuple.Create("circuit\\s+breaker", "EN: circuit breaker"),
            Tuple.Create("residential\\s+electrical", "EN: residential electrical"),
            Tuple.Create("home\\s+electrical", "EN: home electrical"),
            Tuple.Create("load\\s+calculation", "EN: load calculation"),
            Tuple.Create("Thai\\s+electrical", "EN: Thai electrical standard"),
            Tuple.Create("house\\s+electrical", "EN: house electrical"),
            Tuple.Create("electrical\\s+installation", "EN: electrical installation"),
        };

        string[] classifyPrompts = new string[] {
            "prompt", "you are", "your task", "your job",
            "as an ai", "as an assistant"
        };

        foreach (var filePath in filePaths)
        {
            string content = null;
            try
            {
                byte[] bytes = File.ReadAllBytes(filePath);
                int maxCheck = Math.Min(bytes.Length, 4096);
                int nullCount = 0;
                for (int i = 0; i < maxCheck; i++) { if (bytes[i] == 0) nullCount++; }
                if (nullCount > 10) continue;
                content = Encoding.UTF8.GetString(bytes);
            }
            catch { continue; }
            if (string.IsNullOrEmpty(content)) continue;

            // Quick pre-filter
            bool hasAny = false;
            foreach (var p in patterns)
            {
                try { if (Regex.IsMatch(content, p.Item1, RegexOptions.IgnoreCase | RegexOptions.Multiline)) { hasAny = true; break; } }
                catch { }
            }
            if (!hasAny) continue;

            string[] lines = content.Split(new[] { '\n' });
            int totalLines = lines.Length;

            foreach (var p in patterns)
            {
                Regex re = null;
                try { re = new Regex(p.Item1, RegexOptions.IgnoreCase | RegexOptions.Multiline); }
                catch { continue; }

                var matches = re.Matches(content);
                if (matches.Count == 0) continue;

                foreach (Match m in matches)
                {
                    int pos = m.Index;
                    int lineNum = 1;
                    int charCount = 0;
                    for (int li = 0; li < totalLines; li++)
                    {
                        charCount += lines[li].Length + 1;
                        if (charCount > pos) { lineNum = li + 1; break; }
                    }

                    int startLine = Math.Max(0, lineNum - 1 - contextLines);
                    int endLine = Math.Min(totalLines - 1, lineNum - 1 + contextLines);
                    var contextParts = new List<string>();
                    for (int j = startLine; j <= endLine; j++)
                    {
                        string prefix = (j == lineNum - 1) ? ">>>" : "   ";
                        contextParts.Add(prefix + " " + (j + 1) + ": " + lines[j].TrimEnd('\r'));
                    }
                    string contextStr = string.Join("\r\n", contextParts);

                    string classify = "UNKNOWN";
                    string lowerName = Path.GetFileName(filePath).ToLower();
                    string lowerPath = filePath.ToLower();
                    string lowerCtx = contextStr.ToLower();

                    if (lowerName.Contains("test") || lowerName.Contains("spec") ||
                        lowerPath.Contains("\\tests\\") || lowerPath.Contains("/tests/") ||
                        lowerPath.Contains("\\test\\") || lowerPath.Contains("/test/"))
                        classify = "TEST CASE";
                    if (lowerName.Contains("prompt") ||
                        lowerPath.Contains("\\prompts\\") || lowerPath.Contains("/prompts/") ||
                        lowerPath.Contains("\\prompt\\") || lowerPath.Contains("/prompt/"))
                        classify = (classify == "UNKNOWN") ? "PROMPT" : "TEST/PROMPT";
                    if (lowerName.Contains("fixture") ||
                        lowerPath.Contains("\\fixtures\\") || lowerPath.Contains("/fixtures/"))
                        if (classify == "UNKNOWN") classify = "FIXTURE/TEST DATA";
                    if (lowerName.Contains("example") || lowerName.Contains("sample") ||
                        lowerPath.Contains("\\examples\\") || lowerPath.Contains("/examples/"))
                        if (classify == "UNKNOWN") classify = "EXAMPLE/SAMPLE";
                    if (lowerName.Contains("detail_work") ||
                        lowerPath.Contains("\\doc\\") || lowerPath.Contains("/doc/") ||
                        lowerPath.Contains("\\docs\\") || lowerPath.Contains("/docs/"))
                        classify = "DOCUMENTATION";
                    if (lowerName.Contains("readme"))
                        classify = "README";
                    if (lowerPath.Contains("rag_knowledge"))
                        classify = "RAG KNOWLEDGE";

                    foreach (string cp in classifyPrompts)
                        if (lowerCtx.Contains(cp))
                        {
                            if (classify == "UNKNOWN") classify = "AI PROMPT";
                            break;
                        }

                    results.Add(new MatchResult
                    {
                        FilePath = filePath,
                        LineNumber = lineNum,
                        PatternLabel = p.Item2,
                        ContextText = contextStr,
                        Classification = classify,
                        MatchedText = m.Value
                    });
                }
            }
        }

        return results;
    }
}
"@ -ErrorAction SilentlyContinue

Write-Host "C# engine loaded." -ForegroundColor Green

# ─── Collect files (exclude venv, .git, .venv) ───
Write-Host "Collecting files (excluding venv/.git/.venv)..." -ForegroundColor Yellow

$excludeDirs = @("venv", ".venv", ".git", "__pycache__", "node_modules", ".git")

$extensions = @("*.md", "*.txt", "*.py", "*.json", "*.yaml", "*.yml", "*.ts", "*.tsx", "*.js")

$allFilePaths = New-Object System.Collections.ArrayList

# Walk the whole repo but exclude problematic dirs
$allItems = Get-ChildItem -Path $RepoRoot -Recurse -ErrorAction SilentlyContinue -File |
            Where-Object {
                $_.Length -gt 0 -and $_.Length -lt 5MB -and
                $_.Extension -in @(".md",".txt",".py",".json",".yaml",".yml",".ts",".tsx",".js")
            }

foreach ($f in $allItems) {
    $fullName = $f.FullName
    $skip = $false
    foreach ($ex in $excludeDirs) {
        if ($fullName -match [Regex]::Escape("\$ex\") -or $fullName -match [Regex]::Escape("/$ex/")) {
            $skip = $true
            break
        }
    }
    if (-not $skip) {
        [void]$allFilePaths.Add($fullName)
    }
}

$totalFiles = $allFilePaths.Count
Write-Host "Total files collected: $totalFiles" -ForegroundColor Green
Write-Host ""

# ─── Run search ───
Write-Host "Running search (this may take a while for $totalFiles files)..." -ForegroundColor Yellow
$allResults = [SearchEngine]::SearchFiles($allFilePaths.ToArray(), $ContextLines)

$endTime = Get-Date
$elapsed = ($endTime - $startTime).TotalSeconds

# ─── Output ───
$resultLines = New-Object System.Collections.ArrayList

[void]$resultLines.Add("")
[void]$resultLines.Add("================================================================================")
[void]$resultLines.Add(" ACA_Mozart Electrical Design Usage Example - FULL SEARCH RESULTS")
[void]$resultLines.Add("================================================================================")
[void]$resultLines.Add("Repo: $RepoRoot")
[void]$resultLines.Add("Files scanned: $totalFiles")
[void]$resultLines.Add("")

$uniqueFiles = $allResults | Select-Object -ExpandProperty FilePath -Unique
[void]$resultLines.Add("Files with matches: $($uniqueFiles.Count)")
[void]$resultLines.Add("Total matches found: $($allResults.Count)")
[void]$resultLines.Add("Elapsed time: $([math]::Round($elapsed, 2)) seconds")
[void]$resultLines.Add("")

# Classification summary
$groups = $allResults | Group-Object Classification
[void]$resultLines.Add("=== RESULTS BY CLASSIFICATION ===")
foreach ($g in $groups | Sort-Object Name) {
    [void]$resultLines.Add("  $($g.Name): $($g.Count) matches")
}
[void]$resultLines.Add("")

# Pattern summary
[void]$resultLines.Add("=== RESULTS BY PATTERN ===")
$patGroups = $allResults | Group-Object PatternLabel
foreach ($g in $patGroups | Sort-Object Name) {
    [void]$resultLines.Add("  $($g.Name): $($g.Count) matches")
}
[void]$resultLines.Add("")

# Each match
$counter = 0
foreach ($match in $allResults) {
    $counter++
    [void]$resultLines.Add("----------------------------------------------------------------------------------------")
    [void]$resultLines.Add("[$counter/$($allResults.Count)]")
    [void]$resultLines.Add("  Pattern : $($match.PatternLabel)")
    [void]$resultLines.Add("  Matched : $($match.MatchedText)")
    [void]$resultLines.Add("  File    : $($match.FilePath)")
    [void]$resultLines.Add("  Line    : $($match.LineNumber)")
    [void]$resultLines.Add("  Type    : $($match.Classification)")
    [void]$resultLines.Add("  Context:")
    [void]$resultLines.Add($match.ContextText)
    [void]$resultLines.Add("")
}

# File summary
[void]$resultLines.Add("================================================================================")
[void]$resultLines.Add("=== FILES WITH MATCHES ($($uniqueFiles.Count) files) ===")
[void]$resultLines.Add("================================================================================")

$filePatternMap = @{}
foreach ($match in $allResults) {
    if (-not $filePatternMap.ContainsKey($match.FilePath)) {
        $filePatternMap[$match.FilePath] = New-Object System.Collections.ArrayList
    }
    if ($match.PatternLabel -notin $filePatternMap[$match.FilePath]) {
        [void]$filePatternMap[$match.FilePath].Add($match.PatternLabel)
    }
}

$i = 1
foreach ($file in ($filePatternMap.Keys | Sort-Object)) {
    $patternsStr = ($filePatternMap[$file] | Sort-Object -Unique) -join ", "
    [void]$resultLines.Add("$i. $file")
    [void]$resultLines.Add("   Patterns: $patternsStr")
    $i++
}

[void]$resultLines.Add("")
[void]$resultLines.Add("=== SEARCH COMPLETE: $($allResults.Count) matches in $($uniqueFiles.Count) files ($([math]::Round($elapsed, 2))s) ===")

$finalOutput = $resultLines -join "`r`n"

# Write file (truncate to keep under 50MB)
$outDir = [System.IO.Path]::GetDirectoryName($OutputFile)
if (-not (Test-Path $outDir)) { New-Item -Path $outDir -ItemType Directory -Force | Out-Null }
$finalOutput | Out-File -FilePath $OutputFile -Encoding utf8

Write-Host $finalOutput
Write-Host ""
Write-Host "Results saved to: $OutputFile" -ForegroundColor Green
Write-Host "Total size of results: $([math]::Round(($finalOutput.Length / 1MB), 2)) MB" -ForegroundColor Gray
