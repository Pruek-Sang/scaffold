param(
    [Parameter(Mandatory = $true)][ValidatePattern('^[0-9a-f]{64}$')][string]$ExpectedSource
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$root = Split-Path $PSScriptRoot -Parent
Set-Location -LiteralPath $root
$target = Join-Path $root 'scratch/phase28i-current-full'
$api = Join-Path $target 'api'
$python = Join-Path $root 'scratch/tooling/phase28i-checks/Scripts/python.exe'
$journal = Join-Path $target 'supervisor.log'
function Record([string]$Message) {
    Add-Content -LiteralPath $journal -Value "$(Get-Date -Format o) RECOVERY $Message" -Encoding utf8
}
function Require([bool]$Condition, [string]$Message) {
    if (-not $Condition) { throw $Message }
}
function Source {
    $value = (& $python -c 'from scratch.ci.cad_shards import source_state; print(source_state()[0])').Trim()
    Require ($LASTEXITCODE -eq 0 -and $value -eq $ExpectedSource) "Source changed: $value"
}
function CheckCad {
    $audit = Get-Content -LiteralPath (Join-Path $target 'cad-execution-audit.json') -Raw | ConvertFrom-Json
    Require ($audit.execution_complete -and $audit.verdict -eq 'PASS' -and $audit.source -eq $ExpectedSource) 'CAD audit is not complete at this source'
    Require ($audit.executed -eq $audit.collected -and $audit.passed_calls -eq $audit.executed -and $audit.groups.Count -eq 8) 'Incomplete CAD coverage'
    foreach ($group in $audit.groups) {
        foreach ($item in @(@('json','receipt_sha256'),@('xml','junit_sha256'),@('log','log_sha256'))) {
            $path = Join-Path $target "cad/cad-$($group.group).$($item[0])"
            Require ((Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLowerInvariant() -eq $group.($item[1])) "CAD evidence changed: $path"
        }
    }
    return $audit
}
try {
    Require (-not (Test-Path -LiteralPath (Join-Path $target 'terminal.json'))) 'Existing terminal outcome must not be overwritten'
    Require (-not (Test-Path -LiteralPath (Join-Path $target 'api-execution-audit.json'))) 'Existing API audit must not be overwritten'
    $env:PYTHONPATH = '.;src/backend'
    $env:PYTHONIOENCODING = 'utf-8'
    $env:PYTHONUNBUFFERED = '1'
    $env:DATABASE_URL = 'postgresql+asyncpg://postgres@127.0.0.1:55439/scaffold_28i_local_20261009'
    Source
    $cad = CheckCad
    $revision = (& git rev-parse HEAD).Trim()
    Require ($LASTEXITCODE -eq 0 -and $revision -eq $cad.revision) 'HEAD differs from completed CAD'
    $dependencies = (& $python -c 'from importlib.metadata import distributions; from scratch.ci.cad_shards import digest; print(digest(sorted((d.metadata["Name"].lower(), d.version) for d in distributions() if d.metadata["Name"])))').Trim()
    Require ($LASTEXITCODE -eq 0 -and $dependencies -eq $cad.dependencies) 'Dependencies changed after reboot'
    $baseline = Get-Content -LiteralPath (Join-Path $target 'api-collection-only.json') -Raw | ConvertFrom-Json
    Require ($baseline.collect_only -and $baseline.source_before -eq $ExpectedSource -and $baseline.dependencies -eq $dependencies) 'Collection baseline differs'
    $onePath = Join-Path $api 'api-1.json'
    $one = Get-Content -LiteralPath $onePath -Raw | ConvertFrom-Json
    Require ($one.source_before -eq $ExpectedSource -and $one.source_after -eq $ExpectedSource -and $one.revision -eq $revision -and $one.dependencies -eq $dependencies) 'API1 identity differs'
    Require ($one.schema -eq 'scaffold.cad-shard/1' -and $one.suite -eq 'api' -and $one.group -eq 1 -and $one.groups -eq 4 -and $one.mode -eq 'local' -and $one.collection_errors.Count -eq 0) 'API1 receipt type differs'
    Require (-not $one.collect_only -and $one.exit_code -eq 0 -and $one.events.Count -eq 3*$one.assigned.Count) 'API1 execution incomplete'
    Require (($one.inventory | ConvertTo-Json -Compress) -ceq ($baseline.inventory | ConvertTo-Json -Compress)) 'API1 inventory differs'
    Require (($one.assigned | ConvertTo-Json -Compress) -ceq ($baseline.assigned | ConvertTo-Json -Compress)) 'API1 assigned cases differ'
    foreach ($node in $one.assigned) {
        foreach ($phase in @('setup','call','teardown')) {
            $events = @($one.events | Where-Object { $_.nodeid -ceq $node -and $_.when -eq $phase })
            Require ($events.Count -eq 1 -and $events[0].outcome -eq 'passed' -and -not $events[0].wasxfail) "Incomplete API1 phase: $node/$phase"
        }
    }
    $oneHashes = @{}
    foreach ($extension in @('json','xml','log')) {
        $path = Join-Path $api "api-1.$extension"
        $oneHashes[$extension] = (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash
    }
    $oldWorkers = @(Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object { $_.CommandLine -like '*phase28i-current-full*' })
    Require ($oldWorkers.Count -eq 0) 'An API worker is still live; do not restart it'
    $boot = (Get-CimInstance Win32_OperatingSystem).LastBootUpTime
    Record "START supervisor=$PID boot=$($boot.ToString('o')) source=$ExpectedSource; retain completed CAD/API1, rerun entire API2-4; no copied receipts"
    $pg = Join-Path $root 'scratch/tooling/phase28i-postgres16/Library/bin/pg_ctl.exe'
    $data = Join-Path $root 'scratch/phase28i-postgres-isolated-20261009'
    & $pg status -D $data >> $journal 2>&1
    if ($LASTEXITCODE -ne 0) {
        $p = Start-Process -FilePath $pg -WorkingDirectory $root -WindowStyle Hidden -PassThru -ArgumentList @(
            'start','-D',"`"$data`"",'-o','"-p 55439 -h 127.0.0.1"','-l',"`"$(Join-Path $target 'postgres-recovery.log')`"",'-w')
        $p.WaitForExit()
        Require ($p.ExitCode -eq 0) 'Existing isolated PostgreSQL restart failed'
        $p.Dispose()
    }
    $failed = $false
    foreach ($group in @(2,3,4)) {
        $output = Join-Path $api "api-$group.json"
        Require (-not (Test-Path -LiteralPath $output)) "Terminal API$group receipt exists; refuse overwrite"
        foreach ($extension in @('log','stderr.log','xml')) {
            $path = Join-Path $api "api-$group.$extension"
            if (Test-Path -LiteralPath $path) {
                $interrupted = Join-Path $api "api-$group-interrupted.$extension"
                Require (-not (Test-Path -LiteralPath $interrupted)) 'Interruption diagnostic already exists'
                Move-Item -LiteralPath $path -Destination $interrupted
            }
        }
        Source
        $p = Start-Process -FilePath $python -WorkingDirectory $root -WindowStyle Hidden -PassThru -ArgumentList @(
            'scratch/ci/cad_shards.py','run','--suite','api','--group',"$group",'--local','--output',"`"$output`"") `
            -RedirectStandardOutput (Join-Path $api "api-$group.log") -RedirectStandardError (Join-Path $api "api-$group.stderr.log")
        Record "API$group START pid=$($p.Id)"
        $p.WaitForExit()
        $code = $p.ExitCode
        $p.Dispose()
        Record "API$group TERMINAL exit=$code"
        if ($code -ne 0) { $failed = $true }
    }
    & $python scratch/inspect_phase28i_full_cad_execution.py --suite api --directory $api `
        --output (Join-Path $target 'api-execution-audit.json') --revision $revision --source $ExpectedSource `
        --dependencies $dependencies --collected $baseline.inventory.Count >> $journal 2>&1
    $auditCode = $LASTEXITCODE
    foreach ($extension in $oneHashes.Keys) {
        Require ((Get-FileHash -LiteralPath (Join-Path $api "api-1.$extension") -Algorithm SHA256).Hash -eq $oneHashes[$extension]) 'Completed API1 evidence changed'
    }
    $null = CheckCad
    Source
    $code = if ($failed -or $auditCode -ne 0) { 1 } else { 0 }
    @{state='terminal';exit_code=$code;source=$ExpectedSource;revision=$revision;
      scope='FULL_REGISTERED_LOCAL_NOT_CI_OR_CLOUD';recovered_after_windows_reboot=$true;
      preserved_completed_api_groups=@(1);rerun_entire_api_groups=@(2,3,4);api_audit_exit_code=$auditCode} |
      ConvertTo-Json -Depth 5 | Set-Content -LiteralPath (Join-Path $target 'terminal.json') -Encoding utf8
    Record "TERMINAL exit=$code source=$ExpectedSource; CAD/API1 byte hashes unchanged"
    exit $code
} catch {
    Record ($_ | Out-String)
    @{state='recovery_error';exit_code=1;error=($_ | Out-String)} | ConvertTo-Json |
        Set-Content -LiteralPath (Join-Path $target 'recovery-error.json') -Encoding utf8
    throw
}
