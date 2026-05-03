param(
    [string]$RepoRoot = "D:\Linux_Work\ACA_Mozart"
)

$startTime = Get-Date

Write-Host "========================================================================" -ForegroundColor Cyan
Write-Host " ACA_Mozart - KEY FINDINGS: Electrical Design Usage Examples" -ForegroundColor Cyan
Write-Host "========================================================================" -ForegroundColor Cyan
Write-Host ""

# ─── 1. KEY DOCUMENT FILES ───
Write-Host "=== 1. KEY DOCUMENT FILES ===" -ForegroundColor Green
$keyDocs = @(
    "$RepoRoot\Detail_work.md",
    "$RepoRoot\Doc\PROJECT_UNIVERSAL_CONTEXT.md",
    "$RepoRoot\Doc\PROJECT_GOD_CONTEXT.md",
    "$RepoRoot\Doc\plan.md",
    "$RepoRoot\Doc\PRODUCTION_OUTPUT.md",
    "$RepoRoot\Doc\COMPLETE_DOCUMENTATION.md",
    "$RepoRoot\Doc\IMPLEMENTATION_SUMMARY.md",
    "$RepoRoot\Doc\HANDOVER_DOCUMENT.md",
    "$RepoRoot\Doc\Resource-Inventory.md",
    "$RepoRoot\README.md",
    "$RepoRoot\ARCHITECTURE.md",
    "$RepoRoot\.github\copilot-instructions.md"
)

foreach ($doc in $keyDocs) {
    if (Test-Path $doc) {
        $rel = $doc.Substring($RepoRoot.Length).TrimStart('\')
        $len = (Get-Item $doc).Length
        Write-Host "  [OK] $rel ($([math]::Round($len/1KB,1)) KB)" -ForegroundColor Gray
    } else {
        $rel = $doc.Substring($RepoRoot.Length).TrimStart('\')
        Write-Host "  [--] $rel (not found)" -ForegroundColor DarkGray
    }
}
Write-Host ""

# ─── 2. THAI PATTERN SEARCH using findstr via cmd ───
Write-Host "=== 2. THAI SEARCH PATTERNS (findstr on critical dirs) ===" -ForegroundColor Green

# Use C# to do the search properly for Thai text
Add-Type @"
using System;
using System.Collections.Generic;
using System.IO;
using System.Text;
using System.Text.RegularExpressions;

public class ThaiSearcher
{
    public static List<string> FindThaiElectricalFiles(string rootDir)
    {
        var results = new List<string>();
        var patterns = new string[] {
            "ออกแบบระบบไฟฟ้า",
            "ระบบไฟฟ้าบ้าน",
            "ระบบไฟสำหรับบ้าน",
            "ไฟฟ้าภายในบ้าน",
            "ออกแบบไฟ",
            "บ้านพักอาศัย",
            "โหลดไฟฟ้า",
            "บ้าน.*ชั้น",
            "ใช้แอร์",
            "น้ำอุ่น",
            "มาตรฐาน",
            "วสท"
        };
        
        string[] exts = { "*.md", "*.txt", "*.py", "*.json", "*.yaml", "*.yml" };
        string[] excludeDirs = { "venv", ".venv", ".git", "__pycache__", "node_modules" };
        
        foreach (var ext in exts)
        {
            foreach (var file in Directory.EnumerateFiles(rootDir, ext, SearchOption.AllDirectories))
            {
                bool skip = false;
                string lower = file.ToLower();
                foreach (var ex in excludeDirs)
                    if (lower.Contains("\\" + ex + "\\") || lower.Contains("/" + ex + "/"))
                    { skip = true; break; }
                if (skip) continue;
                
                try
                {
                    byte[] bytes = File.ReadAllBytes(file);
                    string content = Encoding.UTF8.GetString(bytes);
                    
                    foreach (var pat in patterns)
                    {
                        try {
                            var re = new Regex(pat, RegexOptions.IgnoreCase | RegexOptions.Multiline);
                            if (re.IsMatch(content))
                            {
                                // Find the first match context
                                var m = re.Match(content);
                                int pos = m.Index;
                                string[] lines = content.Split('\n');
                                int lineNum = 1, charCount = 0;
                                for (int i = 0; i < lines.Length; i++)
                                {
                                    charCount += lines[i].Length + 1;
                                    if (charCount > pos) { lineNum = i + 1; break; }
                                }
                                results.Add(file + "|" + lineNum + "|" + pat + "|" + m.Value);
                                goto NextFile;
                            }
                        } catch {}
                    }
                } catch {}
                NextFile:;
            }
        }
        return results;
    }
}
"@ -ErrorAction SilentlyContinue

Write-Host "  Searching for Thai patterns in repo (excl. venv)..." -ForegroundColor Yellow

$thaiResults = [ThaiSearcher]::FindThaiElectricalFiles($RepoRoot)
Write-Host "  Found $($thaiResults.Count) Thai-pattern matches" -ForegroundColor Yellow

if ($thaiResults.Count -gt 0) {
    Write-Host ""
    Write-Host "  Thai Pattern Matches:" -ForegroundColor Cyan
    foreach ($r in $thaiResults) {
        $parts = $r -split '\|'
        $file = $parts[0]
        $line = $parts[1]
        $pat = $parts[2]
        $matched = $parts[3]
        $rel = $file
        if ($rel.StartsWith($RepoRoot)) { $rel = $rel.Substring($RepoRoot.Length).TrimStart('\') }
        Write-Host "    $rel (line $line): pattern='$pat' matched='$matched'" -ForegroundColor White
    }
} else {
    Write-Host "  (No Thai pattern matches found - likely encoding issue)" -ForegroundColor DarkGray
}
Write-Host ""

# ─── 3. ENGLISH ELECTRICAL PATTERNS IN SOURCE CODE ───
Write-Host "=== 3. ENGLISH ELECTRICAL PATTERNS IN SOURCE CODE ===" -ForegroundColor Green

# Count patterns in key source files
Add-Type @"
using System;
using System.Collections.Generic;
using System.IO;
using System.Text;
using System.Text.RegularExpressions;

public class EngSearch
{
    public class CountResult {
        public string File { get; set; }
        public string Pattern { get; set; }
        public int Count { get; set; }
    }

    public static List<CountResult> SearchPatterns(string rootDir, string[] patterns)
    {
        var results = new List<CountResult>();
        string[] exts = { "*.py", "*.ts", "*.tsx", "*.js", "*.md" };
        string[] excludeDirs = { "venv", ".venv", ".git", "__pycache__", "node_modules", "dist", ".vscode" };
        var compiled = new Regex[patterns.Length];
        for (int i = 0; i < patterns.Length; i++)
            compiled[i] = new Regex(patterns[i], RegexOptions.IgnoreCase);

        foreach (var ext in exts)
        {
            foreach (var file in Directory.EnumerateFiles(rootDir, ext, SearchOption.AllDirectories))
            {
                string lower = file.ToLower();
                bool skip = false;
                foreach (var ex in excludeDirs)
                    if (lower.Contains("\\" + ex + "\\") || lower.Contains("/" + ex + "/"))
                    { skip = true; break; }
                if (skip) continue;

                try
                {
                    byte[] bytes = File.ReadAllBytes(file);
                    string content = Encoding.UTF8.GetString(bytes);
                    for (int i = 0; i < patterns.Length; i++)
                    {
                        var matches = compiled[i].Matches(content);
                        if (matches.Count > 0)
                        {
                            results.Add(new CountResult {
                                File = file,
                                Pattern = patterns[i],
                                Count = matches.Count
                            });
                        }
                    }
                }
                catch {}
            }
        }
        return results;
    }
}
"@ -ErrorAction SilentlyContinue

$engPatterns = @(
    "circuit.?breaker",
    "electrical.?design",
    "load.?calculation",
    "wiring.?diagram",
    "electrical.?load",
    "electrical.?plan"
)

$engResults = [EngSearch]::SearchPatterns($RepoRoot, $engPatterns)

$patSummary = @{}
foreach ($r in $engResults) {
    if (-not $patSummary.ContainsKey($r.Pattern)) { $patSummary[$r.Pattern] = 0 }
    $patSummary[$r.Pattern] += $r.Count
}

Write-Host "  Pattern Counts:" -ForegroundColor Cyan
foreach ($key in ($patSummary.Keys | Sort-Object)) {
    Write-Host "    $key : $($patSummary[$key]) occurrences" -ForegroundColor White
}
Write-Host ""
Write-Host "  Top 20 source files by electrical pattern density:" -ForegroundColor Cyan

$fileCounts = @{}
foreach ($r in $engResults) {
    $rel = $r.File
    if ($rel.StartsWith($RepoRoot)) { $rel = $rel.Substring($RepoRoot.Length).TrimStart('\') }
    if (-not $fileCounts.ContainsKey($rel)) { $fileCounts[$rel] = 0 }
    $fileCounts[$rel] += $r.Count
}

$sortedFiles = $fileCounts.GetEnumerator() | Sort-Object Value -Descending | Select-Object -First 20
foreach ($f in $sortedFiles) {
    Write-Host "    $($f.Value) - $($f.Key)" -ForegroundColor Gray
}

$endTime = Get-Date
$elapsed = ($endTime - $startTime).TotalSeconds

Write-Host ""
Write-Host "=== SEARCH COMPLETE ($([math]::Round($elapsed, 2))s) ===" -ForegroundColor Cyan
