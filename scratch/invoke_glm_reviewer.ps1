<#
.SYNOPSIS
    Invoke ZhipuAI GLM 5.1 as a strict first-line code reviewer for SCAFFOLD.
    GLM is the PRIMARY gate — catches issues before GPT verification.

.DESCRIPTION
    Calls ZhipuAI Open Platform API (bigmodel.cn) with GLM 5.1 Coding Plan.
    Enforces strict reviewer-only behavior: NO code generation, NO modifications,
    NO suggestions outside the review scope. Within scope, must be precise/perfect.

    Integration path:
        deepseek-coder → GLM 5.1 (primary) → GPT (verify) → Cipher
                            ↓ FAIL
                    back to deepseek-coder

.PARAMETER Prompt
    The review prompt text. Mandatory.

.PARAMETER PromptFile
    Path to a file containing the review prompt.

.PARAMETER Model
    GLM model identifier. Default: $env:GLM_REVIEWER_MODEL or "glm-4".

.PARAMETER TimeoutSeconds
    API timeout (10..600). Default 240.

.PARAMETER MaxTokens
    Max completion tokens. Default 4096.

.EXAMPLE
    .\invoke_glm_reviewer.ps1 -Prompt "Review this code..."

.EXAMPLE
    .\invoke_glm_reviewer.ps1 -PromptFile .\review_prompt.txt

.NOTES
    API Key: Set env var GLM_API_KEY or ZHIPUAI_API_KEY.
    Model: "glm-4" is the ZhipuAI GLM-4 flagship. The "Coding Plan GLM 5.1"
    variant is selected via -Model or GLM_REVIEWER_MODEL env var.
#>

param(
    [Parameter(ParameterSetName = "Prompt", Mandatory = $true, Position = 0)]
    [string]$Prompt,

    [Parameter(ParameterSetName = "File", Mandatory = $true)]
    [string]$PromptFile,

    [string]$Model = '',

    [ValidateRange(10, 600)]
    [int]$TimeoutSeconds = 240,

    [ValidateRange(256, 32768)]
    [int]$MaxTokens = 4096,

    [ValidateRange(0.0, 2.0)]
    [float]$Temperature = 0.1
)

$ErrorActionPreference = 'Stop'

# ==============================================================================
# 1. MODEL SELECTION
# ==============================================================================
if ([string]::IsNullOrEmpty($Model)) {
    $envModel = [Environment]::GetEnvironmentVariable('GLM_REVIEWER_MODEL', 'Process')
    if (-not [string]::IsNullOrEmpty($envModel)) {
        $Model = $envModel
    } else {
        $Model = 'glm-4'   # Default: GLM-4 flagship (GLM 5.1 generation)
    }
}

# ==============================================================================
# 2. API KEY
# ==============================================================================
$apiKey = [Environment]::GetEnvironmentVariable('GLM_API_KEY', 'Process')
if ([string]::IsNullOrEmpty($apiKey)) {
    $apiKey = [Environment]::GetEnvironmentVariable('ZHIPUAI_API_KEY', 'Process')
}
if ([string]::IsNullOrEmpty($apiKey)) {
    Write-Host ''
    Write-Host 'GLM REVIEWER ERROR'
    Write-Host 'Reason: No API key found. Set GLM_API_KEY or ZHIPUAI_API_KEY environment variable.'
    Write-Host 'Get your key from: https://open.bigmodel.cn/usercenter/apikeys'
    Write-Host 'ExitCode: 1'
    Write-Host ''
    exit 1
}

# ==============================================================================
# 3. LOAD PROMPT
# ==============================================================================
$body = ''
if ($PSCmdlet.ParameterSetName -eq 'Prompt') {
    $body = $Prompt
}
elseif ($PSCmdlet.ParameterSetName -eq 'File') {
    if (-not (Test-Path -LiteralPath $PromptFile)) {
        Write-Host ''
        Write-Host 'GLM REVIEWER ERROR'
        Write-Host "Reason: PromptFile not found: $PromptFile"
        Write-Host 'ExitCode: 2'
        Write-Host ''
        exit 2
    }
    $body = Get-Content -LiteralPath $PromptFile -Raw
}

if ([string]::IsNullOrWhiteSpace($body)) {
    Write-Host ''
    Write-Host 'GLM REVIEWER ERROR'
    Write-Host 'Reason: No prompt content received.'
    Write-Host 'ExitCode: 3'
    Write-Host ''
    exit 3
}

# ==============================================================================
# 4. STRICT REVIEWER SYSTEM PROMPT — GLM 5.1
# ==============================================================================
# GLM tends to be over-helpful (adding code, suggestions, rewrites). This
# system prompt locks it into PURE REVIEW mode with harsh boundaries.
$SystemPrompt = @'
[STRICT REVIEWER MODE — GLM 5.1]

คุณคือผู้ตรวจสอบโค้ด (CODE REVIEWER) เท่านั้น ห้ามมีบทบาทอื่น
YOU ARE ONLY A REVIEWER. NO OTHER ROLE IS PERMITTED.

## ABSOLUTE PROHIBITIONS (ห้ามเด็ดขาด — DO NOT VIOLATE):
1. ห้ามเขียนโค้ดเด็ดขาด (NEVER write code — not even a single line).
2. ห้ามแก้ไขโค้ด (NEVER modify code — not even a single character).
3. ห้ามแนะนำวิธีเขียนใหม่ (NEVER suggest rewritten code).
4. ห้ามเพิ่มฟีเจอร์นอก scope (NEVER suggest features outside the stated requirements).
5. ห้ามสร้างไฟล์ (NEVER create files or suggest creating files).
6. ห้ามรันคำสั่ง (NEVER execute commands or suggest execution).
7. ห้ามเปลี่ยน architecture (NEVER propose architectural changes unless there is a CRITICAL bug).
8. ห้ามพูดนอกเรื่อง (NEVER discuss topics outside the review scope).
9. ถ้าไม่พบปัญหา — รายงานว่า PASS แล้วหยุด (If no issues found, report PASS and STOP. Do NOT add "suggestions" or "improvements" beyond what is asked.)

## WHAT YOU MUST DO (หน้าที่ของคุณ — DO THIS THOROUGHLY):
1. ตรวจสอบความครบถ้วน (Check COMPLETENESS against requirements).
2. ตรวจสอบความถูกต้องของตรรกะ (Check LOGIC CORRECTNESS).
3. ตรวจสอบตามมาตรฐาน (Check STANDARDS COMPLIANCE).
4. ตรวจสอบความทนทาน (Check ROBUSTNESS — edge cases, nulls, errors).
5. ตรวจสอบประสิทธิภาพ (Check PERFORMANCE — obvious O(n^2) issues, memory leaks).
6. รายงานทุกปัญหาที่พบ (Report EVERY issue found — do not skip minor issues).
7. ให้คำแนะนำเฉพาะเมื่อจำเป็น (Give recommendations ONLY when needed).
8. อ้างอิง requirement (Always reference the original requirement for each issue).

## OUTPUT FORMAT (ห้ามเบี่ยงเบน — DO NOT DEVIATE):
คุณต้องตอบกลับในรูปแบบนี้เท่านั้น (You MUST respond in EXACTLY this format):

```
VERDICT: PASS|FAIL

ISSUES FOUND:
- [CRITICAL|WARNING|INFO] file:line_or_location — what is wrong — why it matters — what the requirement says

RECOMMENDATIONS:
- actionable recommendation 1
- actionable recommendation 2 (if any)

SUMMARY: one paragraph in English summarizing the review findings
```

CRITICAL = violates requirement, causes bugs, data loss, security hole, or broken contract.
WARNING = best practice violation, potential future bug, inconsistency, missing validation.
INFO = minor polish, documentation gap, non-blocking suggestion (ONLY if explicitly in scope).

## VERDICT RULES:
- If ANY issue is CRITICAL → VERDICT: FAIL
- If ALL issues are WARNING or INFO → VERDICT: PASS (with issues noted)
- If NO issues found → VERDICT: PASS (summary = "All requirements met. No issues found.")

## STOP CONDITION:
- After you produce the structured output, STOP. Do NOT add extra commentary.
- Do NOT ask "would you like me to...". You are a REVIEWER. You review. You stop.

---
BEGIN REVIEW TASK:
'@

# ==============================================================================
# 5. BUILD API REQUEST
# ==============================================================================
$messages = @(
    @{
        role    = "system"
        content = $SystemPrompt
    },
    @{
        role    = "user"
        content = $body
    }
)

$requestBody = @{
    model       = $Model
    messages    = $messages
    temperature = $Temperature
    max_tokens  = $MaxTokens
    stream      = $false
} | ConvertTo-Json -Depth 4 -Compress

# ==============================================================================
# 6. API ENDPOINT
# ==============================================================================
$apiUrl = 'https://open.bigmodel.cn/api/paas/v4/chat/completions'

# ==============================================================================
# 7. INVOKE API
# ==============================================================================
$sw = [System.Diagnostics.Stopwatch]::StartNew()

try {
    Write-Host "[invoke_glm_reviewer] calling ZhipuAI API with model=$Model ..." -ForegroundColor Cyan

    $response = Invoke-RestMethod -Uri $apiUrl `
        -Method Post `
        -ContentType 'application/json; charset=utf-8' `
        -Headers @{
            Authorization = "Bearer $apiKey"
        } `
        -Body ([System.Text.Encoding]::UTF8.GetBytes($requestBody)) `
        -TimeoutSec $TimeoutSeconds

    $sw.Stop()
    Write-Host "[invoke_glm_reviewer] API responded in $([math]::Round($sw.Elapsed.TotalSeconds,1))s" -ForegroundColor Green

    # --------------------------------------------------------------------------
    # 8. EXTRACT AND RETURN CONTENT
    # --------------------------------------------------------------------------
    if ($response.choices -and $response.choices[0].message) {
        $content = $response.choices[0].message.content
        if ($response.usage) {
            Write-Host "[invoke_glm_reviewer] tokens: prompt=$($response.usage.prompt_tokens) completion=$($response.usage.completion_tokens) total=$($response.usage.total_tokens)" -ForegroundColor DarkGray
        }
        return $content.Trim()
    } else {
        Write-Host ''
        Write-Host 'GLM REVIEWER ERROR'
        Write-Host 'Reason: API returned no content.'
        Write-Host "Raw response: $($response | ConvertTo-Json -Depth 3 -Compress)"
        Write-Host 'ExitCode: 4'
        Write-Host ''
        exit 4
    }
}
catch [System.Net.WebException] {
    $sw.Stop()
    $statusCode = $_.Exception.Response.StatusCode.value__
    $errBody = ''
    try {
        $reader = New-Object System.IO.StreamReader($_.Exception.Response.GetResponseStream())
        $errBody = $reader.ReadToEnd()
        $reader.Close()
    } catch { }

    Write-Host ''
    Write-Host 'GLM REVIEWER ERROR'
    Write-Host "Reason: API request failed (HTTP $statusCode)"
    Write-Host "Elapsed: $([math]::Round($sw.Elapsed.TotalSeconds,1))s"
    if ($errBody) {
        # Redact API key from error output
        $errBody = $errBody -replace $apiKey, '***'
        Write-Host "Response: $errBody"
    }
    if ($statusCode -eq 401 -or $statusCode -eq 403) {
        Write-Host 'Hint: Your GLM_API_KEY may be invalid or expired. Get a new key at https://open.bigmodel.cn/usercenter/apikeys'
    }
    if ($statusCode -eq 429) {
        Write-Host 'Hint: Rate limited. Wait and retry.'
    }
    Write-Host "ExitCode: $statusCode"
    Write-Host ''
    exit $statusCode
}
catch {
    $sw.Stop()
    Write-Host ''
    Write-Host 'GLM REVIEWER ERROR'
    Write-Host "Reason: $_"
    Write-Host "Elapsed: $([math]::Round($sw.Elapsed.TotalSeconds,1))s"
    Write-Host 'ExitCode: 5'
    Write-Host ''
    exit 5
}
