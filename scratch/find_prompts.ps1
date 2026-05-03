Add-Type @'
using System;
using System.Collections.Generic;
using System.IO;
using System.Text;
using System.Text.RegularExpressions;

public class PromptFinder
{
    public static List<string> FindPrompts(string rootDir)
    {
        var results = new List<string>();
        string[] dirs = { 
            rootDir + "/tests",
            rootDir + "/Copilot-Mozart/ACA_Mozart-copilot[RAG]/tests",
            rootDir + "/mcp_core_v2/tests",
            rootDir + "/mcp_core_v2/Test_MCP",
            rootDir + "/Copilot-Mozart/DAta",
            rootDir + "/Doc",
            rootDir + "/Doc/MCP-tool+Auto_lisp_GEN"
        };

        string[] promptPats = { 
            "prompt", "test_case", "test_cases",
            "ground_truth", "layer0", "layer1", "layer2",
            "one_shot", "golden", "assertions", "rules"
        };
        
        string[] elecPats = {
            "electrical", "circuit", "wiring", "breaker",
            "load_calc", "load calculation", "watt", "volt"
        };

        foreach (var dir in dirs)
        {
            if (!Directory.Exists(dir)) continue;
            foreach (var file in Directory.EnumerateFiles(dir, "*.*", SearchOption.AllDirectories))
            {
                string name = Path.GetFileName(file).ToLower();
                bool isRelevant = false;
                foreach (var pp in promptPats)
                    if (name.Contains(pp.ToLower())) { isRelevant = true; break; }
                
                if (!isRelevant) continue;
                
                try
                {
                    byte[] bytes = File.ReadAllBytes(file);
                    string content = Encoding.UTF8.GetString(bytes);
                    foreach (var ep in elecPats)
                    {
                        if (content.ToLower().Contains(ep.ToLower()))
                        {
                            results.Add(file);
                            break;
                        }
                    }
                }
                catch {}
            }
        }
        return results;
    }
}
'@ -ErrorAction SilentlyContinue

$prompts = [PromptFinder]::FindPrompts("D:\Linux_Work\ACA_Mozart")
Write-Host "Prompt/Test files with electrical content:"
Write-Host "Found $($prompts.Count) files"
Write-Host ""
foreach ($p in ($prompts | Sort-Object)) {
    $rel = $p -replace "^D:\\Linux_Work\\ACA_Mozart\\",""
    Write-Host "  $rel"
}
