param(
  [Parameter(Mandatory = $false)]
  [string]$ApiUrl = "https://scaffold-gateway-rc5mtgajza-as.a.run.app",

  [Parameter(Mandatory = $false)]
  [string]$FrontendUrl = "https://scaffold-web-portal-rc5mtgajza-as.a.run.app",

  [Parameter(Mandatory = $false)]
  [string]$RagUrl = "https://scaffold-rag-rc5mtgajza-as.a.run.app"
)

$ErrorActionPreference = "Stop"

function ConvertTo-ShortText {
  param(
    [Parameter(Mandatory = $false)]
    [AllowNull()]
    [string]$Value,

    [Parameter(Mandatory = $false)]
    [int]$MaxLength = 300
  )

  if ([string]::IsNullOrEmpty($Value)) {
    return ""
  }

  if ($Value.Length -le $MaxLength) {
    return $Value
  }

  return $Value.Substring(0, $MaxLength)
}

$common = {
  function New-SmokeHttpClient {
    Add-Type -AssemblyName System.Net.Http
    $client = [System.Net.Http.HttpClient]::new()
    $client.Timeout = [TimeSpan]::FromSeconds(45)
    return $client
  }

  function ConvertTo-SmokeShortText {
    param(
      [Parameter(Mandatory = $false)]
      [AllowNull()]
      [string]$Value,

      [Parameter(Mandatory = $false)]
      [int]$MaxLength = 300
    )

    if ([string]::IsNullOrEmpty($Value)) {
      return ""
    }

    if ($Value.Length -le $MaxLength) {
      return $Value
    }

    return $Value.Substring(0, $MaxLength)
  }

  function Send-SmokeRequest {
    param(
      [Parameter(Mandatory = $true)]
      [System.Net.Http.HttpClient]$Client,

      [Parameter(Mandatory = $true)]
      [string]$Method,

      [Parameter(Mandatory = $true)]
      [string]$Url,

      [Parameter(Mandatory = $false)]
      [AllowNull()]
      $Body = $null,

      [Parameter(Mandatory = $false)]
      [hashtable]$Headers = @{}
    )

    $request = [System.Net.Http.HttpRequestMessage]::new(
      [System.Net.Http.HttpMethod]::new($Method),
      $Url
    )

    foreach ($key in $Headers.Keys) {
      [void]$request.Headers.TryAddWithoutValidation($key, [string]$Headers[$key])
    }

    if ($null -ne $Body) {
      $json = $Body | ConvertTo-Json -Depth 20 -Compress
      $request.Content = [System.Net.Http.StringContent]::new(
        $json,
        [System.Text.Encoding]::UTF8,
        "application/json"
      )
    }

    $stopwatch = [Diagnostics.Stopwatch]::StartNew()
    $response = $Client.SendAsync($request).GetAwaiter().GetResult()
    $text = $response.Content.ReadAsStringAsync().GetAwaiter().GetResult()
    $stopwatch.Stop()

    $parsed = $null
    if (-not [string]::IsNullOrWhiteSpace($text)) {
      try {
        $parsed = $text | ConvertFrom-Json
      }
      catch {
        $parsed = $null
      }
    }

    [pscustomobject]@{
      status      = [int]$response.StatusCode
      text        = $text
      json        = $parsed
      contentType = [string]$response.Content.Headers.ContentType
      ms          = $stopwatch.ElapsedMilliseconds
    }
  }

  function New-SmokeAuthContext {
    param(
      [Parameter(Mandatory = $true)]
      [System.Net.Http.HttpClient]$Client,

      [Parameter(Mandatory = $true)]
      [string]$ApiUrl,

      [Parameter(Mandatory = $true)]
      [string]$Prefix,

      [Parameter(Mandatory = $true)]
      [string]$Password
    )

    $email = "$Prefix-$([guid]::NewGuid().ToString('N').Substring(0, 12))@scaffold-ci.example.com"
    $register = Send-SmokeRequest $Client "POST" "$ApiUrl/api/v1/auth/register" @{
      email        = $email
      password     = $Password
      display_name = "Live Smoke"
    }

    if ($register.status -notin @(200, 201)) {
      throw "register HTTP $($register.status): $(ConvertTo-SmokeShortText $register.text)"
    }

    $login = Send-SmokeRequest $Client "POST" "$ApiUrl/api/v1/auth/login" @{
      email    = $email
      password = $Password
    }

    if ($login.status -ne 200) {
      throw "login HTTP $($login.status): $(ConvertTo-SmokeShortText $login.text)"
    }

    [pscustomobject]@{
      email   = $email
      userId  = $register.json.id
      headers = @{ Authorization = "Bearer $($login.json.access_token)" }
    }
  }
}

$jobs = @()

$jobs += Start-Job -Name "health-http" -ArgumentList $ApiUrl, $FrontendUrl, $RagUrl, $common -ScriptBlock {
  param($ApiUrl, $FrontendUrl, $RagUrl, $Common)
  . ([scriptblock]::Create($Common.ToString()))

  $client = New-SmokeHttpClient
  try {
    $checks = @(
      @{ name = "gateway /health"; url = "$ApiUrl/health"; expect = 200; content = $null },
      @{ name = "gateway /health/ready"; url = "$ApiUrl/health/ready"; expect = 200; content = $null },
      @{ name = "frontend /"; url = "$FrontendUrl/"; expect = 200; content = "html" },
      @{ name = "frontend /health"; url = "$FrontendUrl/health"; expect = 200; content = "json" },
      @{ name = "frontend SPA fallback"; url = "$FrontendUrl/this-route-does-not-exist-12345"; expect = 200; content = "html" },
      @{ name = "rag direct /health protected"; url = "$RagUrl/health"; expect = 403; content = $null }
    )

    foreach ($check in $checks) {
      try {
        $response = Send-SmokeRequest $client "GET" $check.url
        $pass = $response.status -eq $check.expect
        if ($pass -and $check.content -eq "html") {
          $bodyLower = $response.text.ToLowerInvariant()
          $pass = $bodyLower.Contains("<!doctype html>") -and -not $bodyLower.Contains("listbucketresult")
        }
        if ($pass -and $check.content -eq "json") {
          $pass = $null -ne $response.json
        }

        [pscustomobject]@{
          flow     = "health-http"
          name     = $check.name
          pass     = [bool]$pass
          status   = $response.status
          expected = $check.expect
          ms       = $response.ms
          detail   = $null
        }
      }
      catch {
        [pscustomobject]@{
          flow     = "health-http"
          name     = $check.name
          pass     = $false
          status   = $null
          expected = $check.expect
          ms       = $null
          detail   = $_.Exception.Message
        }
      }
    }
  }
  finally {
    $client.Dispose()
  }
}

$jobs += Start-Job -Name "auth-brief" -ArgumentList $ApiUrl, $common -ScriptBlock {
  param($ApiUrl, $Common)
  . ([scriptblock]::Create($Common.ToString()))

  $client = New-SmokeHttpClient
  try {
    $auth = New-SmokeAuthContext $client $ApiUrl "fast-brief" "SmokeTest!2026"
    $projectCode = "FS-$([guid]::NewGuid().ToString('N').Substring(0, 6).ToUpperInvariant())"
    $project = Send-SmokeRequest $client "POST" "$ApiUrl/api/v1/projects" @{
      owner_id = $auth.userId
      name     = "Fast Smoke Brief $projectCode"
      code     = $projectCode
    } $auth.headers

    if ($project.status -notin @(200, 201)) {
      throw "project HTTP $($project.status): $(ConvertTo-SmokeShortText $project.text)"
    }

    $brief = Send-SmokeRequest $client "POST" "$ApiUrl/api/v1/brief/projects/$($project.json.id)/turns" @{
      conversation_id = $null
      input           = @{
        type    = "text"
        content = "House 2 floors 3 bedrooms 2 bathrooms budget 2.5 million THB land 50 sqw"
      }
    } $auth.headers

    if ($brief.status -notin @(200, 201)) {
      throw "brief HTTP $($brief.status): $(ConvertTo-SmokeShortText $brief.text 500)"
    }

    $pass = $null -ne $brief.json.mapping -and -not [string]::IsNullOrWhiteSpace([string]$brief.json.mode)
    [pscustomobject]@{
      flow           = "auth-brief"
      name           = "register/login/project/brief"
      pass           = [bool]$pass
      status         = $brief.status
      expected       = "200|201 with mapping"
      ms             = $brief.ms
      project_id     = $project.json.id
      mode           = $brief.json.mode
      spec_generated = $brief.json.spec_generated
      detail         = $null
    }
  }
  catch {
    [pscustomobject]@{
      flow           = "auth-brief"
      name           = "register/login/project/brief"
      pass           = $false
      status         = $null
      expected       = "200|201 with mapping"
      ms             = $null
      project_id     = $null
      mode           = $null
      spec_generated = $null
      detail         = $_.Exception.Message
    }
  }
  finally {
    $client.Dispose()
  }
}

$jobs += Start-Job -Name "rag-gateway" -ArgumentList $ApiUrl, $common -ScriptBlock {
  param($ApiUrl, $Common)
  . ([scriptblock]::Create($Common.ToString()))

  $client = New-SmokeHttpClient
  try {
    $auth = New-SmokeAuthContext $client $ApiUrl "fast-rag" "RagAuthTest!2026"
    $status = Send-SmokeRequest $client "GET" "$ApiUrl/api/v1/rag/status" $null $auth.headers
    if ($status.status -ne 200) {
      throw "rag/status HTTP $($status.status): $(ConvertTo-SmokeShortText $status.text)"
    }

    $search = Send-SmokeRequest $client "POST" "$ApiUrl/api/v1/rag/search" @{
      query          = "single house two floors"
      top_k          = 3
      embedding_mode = "none"
    } $auth.headers

    if ($search.status -ne 200) {
      throw "rag/search HTTP $($search.status): $(ConvertTo-SmokeShortText $search.text)"
    }

    $pass = $null -ne $status.json.vector_ready -and $null -ne $search.json.hits
    [pscustomobject]@{
      flow            = "rag-gateway"
      name            = "gateway rag status/search"
      pass            = [bool]$pass
      status          = "status=$($status.status); search=$($search.status)"
      expected        = "200; 200"
      ms              = $status.ms + $search.ms
      vector_ready    = $status.json.vector_ready
      hits_count      = $search.json.hits.Count
      detail          = $null
    }
  }
  catch {
    [pscustomobject]@{
      flow            = "rag-gateway"
      name            = "gateway rag status/search"
      pass            = $false
      status          = $null
      expected        = "200; 200"
      ms              = $null
      vector_ready    = $null
      hits_count      = $null
      detail          = $_.Exception.Message
    }
  }
  finally {
    $client.Dispose()
  }
}

$results = @($jobs | Wait-Job | Receive-Job)
$jobs | Remove-Job

$results |
  Sort-Object flow, name |
  Format-Table flow, name, pass, status, expected, ms, detail -AutoSize

$json = $results | ConvertTo-Json -Depth 10
Write-Host ""
Write-Host "JSON_RESULT_BEGIN"
Write-Host $json
Write-Host "JSON_RESULT_END"

$failed = @($results | Where-Object { -not $_.pass })
if ($failed.Count -gt 0) {
  Write-Error "Live smoke failed: $($failed.Count) check(s) failed."
  exit 1
}

Write-Host "Live smoke passed: $($results.Count) check(s)."
