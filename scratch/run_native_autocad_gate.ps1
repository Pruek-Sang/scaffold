param(
    [Parameter(Mandatory = $true)]
    [string]$EvidenceDir,

    [Parameter(Mandatory = $true)]
    [string]$OutputDir,

    [Parameter(Mandatory = $true)]
    [string]$CommitSha,

    [Parameter(Mandatory = $true)]
    [string]$RunId,

    [Parameter(Mandatory = $true)]
    [string]$GatewayUrl,

    [string]$AccoreConsolePath = $env:ACCORECONSOLE_PATH
)

$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest

function Get-Sha256([string]$Path) {
    return (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant()
}

function Assert-OwnedOutputPath([string]$Path) {
    $root = [System.IO.Path]::GetFullPath($script:OutputDir).TrimEnd('\', '/') + [System.IO.Path]::DirectorySeparatorChar
    $target = [System.IO.Path]::GetFullPath($Path)
    if (-not $target.StartsWith($root, [System.StringComparison]::OrdinalIgnoreCase)) {
        throw "Native output path is outside the owned output directory: $target"
    }
    if (Test-Path -LiteralPath $target) {
        $item = Get-Item -LiteralPath $target -Force
        if ($item.Attributes -band [System.IO.FileAttributes]::ReparsePoint) {
            throw "Native output cleanup refuses a reparse point: $target"
        }
    }
}

function Read-AutoCadLog([string]$Path) {
    $bytes = [System.IO.File]::ReadAllBytes($Path)
    if ($bytes.Length -ge 2 -and $bytes[0] -eq 0xFF -and $bytes[1] -eq 0xFE) {
        return [System.Text.Encoding]::Unicode.GetString($bytes, 2, $bytes.Length - 2)
    }
    $nullCount = @($bytes | Where-Object { $_ -eq 0 }).Count
    if ($bytes.Length -gt 0 -and $nullCount -gt ($bytes.Length / 5)) {
        return [System.Text.Encoding]::Unicode.GetString($bytes)
    }
    return [System.Text.Encoding]::UTF8.GetString($bytes)
}

function Assert-CleanAudit([string]$LogPath, [string]$Stage) {
    $text = Read-AutoCadLog $LogPath
    if ($text -notmatch "AutoCAD Core Engine Console") {
        throw "$Stage did not run through AutoCAD Core Console."
    }
    if ($text -notmatch "Total errors found\s+0\s+fixed\s+0") {
        throw "$Stage did not produce a clean AUDIT result."
    }
    if ($text -match "(?i)fatal error|unhandled exception|cannot find the specified drawing|invalid drawing") {
        throw "$Stage contains a fatal/native-open error."
    }
    return $text
}

function Get-NativeFontRegistryDigest {
    $entries = @(foreach ($hive in @([Microsoft.Win32.Registry]::CurrentUser, [Microsoft.Win32.Registry]::LocalMachine)) {
        $key = $hive.OpenSubKey('Software\Microsoft\Windows NT\CurrentVersion\Fonts')
        if ($null -eq $key) { [ordered]@{hive=$hive.Name;missing=$true}; continue }
        try {
            foreach ($name in ($key.GetValueNames() | Sort-Object)) {
                [ordered]@{hive=$hive.Name;name=$name;kind=[string]$key.GetValueKind($name);value=$key.GetValue($name)}
            }
        } finally { $key.Close() }
    })
    $bytes = [Text.Encoding]::UTF8.GetBytes((ConvertTo-Json $entries -Depth 15 -Compress))
    $hasher = [Security.Cryptography.SHA256]::Create()
    try { return ([BitConverter]::ToString($hasher.ComputeHash($bytes))).Replace('-', '').ToLowerInvariant() }
    finally { $hasher.Dispose() }
}

function Get-NativeCadFontResource([string]$SourceDirectory) {
    $profilePath = Join-Path $SourceDirectory 'fonts/cad-font-profile.json'
    if (-not (Test-Path -LiteralPath $profilePath -PathType Leaf)) {
        $manifest = Get-Content -LiteralPath (Join-Path $SourceDirectory 'manifest.json') -Raw | ConvertFrom-Json
        if ($manifest.cad_package_contract.schema -eq 'scaffold.cad_package_contract/2') {
            throw 'NATIVE_CAD_FONT_PROFILE_MISSING'
        }
        return (Join-Path $env:WINDIR 'Fonts/arial.ttf')
    }
    $profile = Get-Content -LiteralPath $profilePath -Raw | ConvertFrom-Json
    $font = Join-Path $SourceDirectory 'fonts/Sarabun-Regular.ttf'
    $license = Join-Path $SourceDirectory 'fonts/OFL-Sarabun.txt'
    $expected = '226d4f368fbc0457990ddef2692679badfd2c1a4e89e5ac4d43c10ba7743b2f1'
    if ($profile.schema -ne 'scaffold.cad_font_profile/1' -or
        $profile.profile_id -ne 'sarabun-regular-1.000' -or
        $profile.font_member -ne 'fonts/Sarabun-Regular.ttf' -or
        $profile.font_sha256 -ne $expected -or
        -not (Test-Path -LiteralPath $font -PathType Leaf) -or (Get-Sha256 $font) -ne $expected -or
        -not (Test-Path -LiteralPath $license -PathType Leaf) -or
        (Get-Sha256 $license) -ne 'b26cae1321380296ba8311b632a397d5eac11b47197f9d0aa0b9310f1531ad60') {
        throw 'NATIVE_CAD_FONT_RESOURCE_IDENTITY_MISMATCH'
    }
    return [IO.Path]::GetFullPath($font)
}

function Invoke-WithNativeRegularFont([string]$ReceiptPath, [scriptblock]$Operation) {
    Assert-OwnedOutputPath $ReceiptPath
    if (Test-Path -LiteralPath $ReceiptPath) { throw 'Preserve earlier native font receipt' }
    $selected = Get-Variable -Name NativeCadFontResource -Scope Script -ErrorAction SilentlyContinue
    $font = if ($null -ne $selected) { [string]$selected.Value } else { Join-Path $env:WINDIR 'Fonts/arial.ttf' }
    if (-not (Test-Path -LiteralPath $font -PathType Leaf)) { throw 'NATIVE_FONT_REGULAR_FILE_MISSING' }
    if (-not ('ScaffoldNativeFontSession' -as [type])) {
        Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public static class ScaffoldNativeFontSession {
    [DllImport("gdi32.dll", CharSet=CharSet.Unicode, EntryPoint="AddFontResourceExW")]
    public static extern int Add(string path, uint flags, IntPtr reserved);
    [DllImport("gdi32.dll", CharSet=CharSet.Unicode, EntryPoint="RemoveFontResourceExW")]
    [return: MarshalAs(UnmanagedType.Bool)]
    public static extern bool Remove(string path, uint flags, IntPtr reserved);
    [DllImport("user32.dll", SetLastError=true, EntryPoint="SendMessageTimeoutW")]
    public static extern IntPtr Notify(IntPtr window, uint message, UIntPtr wParam,
        IntPtr lParam, uint flags, uint timeout, out UIntPtr result);
}
'@
    }
    $mutex = [Threading.Mutex]::new($false, 'Local\SCAFFOLD.NativeRegularFontSession')
    $locked = $false
    try {
        $locked = $mutex.WaitOne(300000)
        if (-not $locked) { throw 'NATIVE_FONT_SESSION_BUSY' }
        $before = Get-NativeFontRegistryDigest
        $hash = Get-Sha256 $font
        $added = 0
        $removed = $false
        $completed = $false
        $notifications = [Collections.Generic.List[bool]]::new()
        try {
            # Registration alone does not make AutoCAD choose Regular; hold one
            # existing session resource until the native child has exited.
            $added = [ScaffoldNativeFontSession]::Add($font, 0, [IntPtr]::Zero)
            if ($added -le 0) { throw 'NATIVE_FONT_REGULAR_RESOURCE_LOAD_FAILED' }
            [UIntPtr]$result = [UIntPtr]::Zero
            $notified = [ScaffoldNativeFontSession]::Notify([IntPtr]0xffff, 0x001d,
                [UIntPtr]::Zero, [IntPtr]::Zero, 0x0002, 5000, [ref]$result) -ne [IntPtr]::Zero
            $notifications.Add($notified)
            if (-not $notified) { throw 'NATIVE_FONT_LOAD_NOTIFICATION_FAILED' }
            & $Operation
            $completed = $true
        } finally {
            if ($added -gt 0) {
                $removed = [ScaffoldNativeFontSession]::Remove($font, 0, [IntPtr]::Zero)
                [UIntPtr]$result = [UIntPtr]::Zero
                $notifications.Add([ScaffoldNativeFontSession]::Notify([IntPtr]0xffff, 0x001d,
                    [UIntPtr]::Zero, [IntPtr]::Zero, 0x0002, 5000, [ref]$result) -ne [IntPtr]::Zero)
            }
            $after = Get-NativeFontRegistryDigest
            $unchanged = $before -eq $after -and $hash -eq (Get-Sha256 $font)
            [ordered]@{schema='scaffold.native_font_session/1';font_path=$font;font_sha256=$hash;
                user=[Security.Principal.WindowsIdentity]::GetCurrent().Name;
                session_id=[Diagnostics.Process]::GetCurrentProcess().SessionId;
                added=$added;removed_exact_added_resource=$removed;operation_completed=$completed;
                font_file_and_registry_unchanged=$unchanged;registry_before_sha256=$before;
                registry_after_sha256=$after;notifications=@($notifications.ToArray())} |
                ConvertTo-Json -Depth 6 | Set-Content -LiteralPath $ReceiptPath -Encoding UTF8
            if ($added -gt 0 -and -not $removed) { throw 'NATIVE_FONT_RESOURCE_RELEASE_FAILED' }
            if (-not $unchanged) { throw 'NATIVE_FONT_FILE_OR_REGISTRY_DRIFT' }
            if ($notifications.Contains($false)) { throw 'NATIVE_FONT_CHANGE_NOTIFICATION_FAILED' }
        }
    } finally {
        if ($locked) { $mutex.ReleaseMutex() }
        $mutex.Dispose()
    }
}

function Invoke-AutoCadScript(
    [string]$DrawingPath,
    [string]$ScriptPath,
    [string]$LogPath,
    [string]$ErrorPath
) {
    Invoke-WithNativeRegularFont -ReceiptPath "$LogPath.font-session.json" -Operation {
        Invoke-AutoCadScriptProcess $DrawingPath $ScriptPath $LogPath $ErrorPath
    }
}

function Invoke-AutoCadScriptProcess(
    [string]$DrawingPath,
    [string]$ScriptPath,
    [string]$LogPath,
    [string]$ErrorPath
) {
    $startInfo = [System.Diagnostics.ProcessStartInfo]::new()
    $startInfo.FileName = $script:AccoreConsolePath
    $startInfo.WorkingDirectory = $script:OutputDir
    $startInfo.UseShellExecute = $false
    $startInfo.CreateNoWindow = $true
    $startInfo.RedirectStandardOutput = $true
    $startInfo.RedirectStandardError = $true
    $startInfo.StandardOutputEncoding = [System.Text.Encoding]::Unicode
    $startInfo.StandardErrorEncoding = [System.Text.Encoding]::Unicode
    $arguments = @("/i", $DrawingPath, "/s", $ScriptPath, "/l", "en-US")
    if ($startInfo.PSObject.Properties.Name -contains "ArgumentList") {
        foreach ($argument in $arguments) {
            [void]$startInfo.ArgumentList.Add($argument)
        }
    }
    else {
        # Windows PowerShell 5.1 runs on .NET Framework, where ProcessStartInfo
        # exposes only the command-line string API. Every value is quoted so
        # AutoCAD receives paths with spaces as a single argument.
        $startInfo.Arguments = ($arguments | ForEach-Object {
            '"' + ([string]$_).Replace('"', '\"') + '"'
        }) -join " "
    }
    $process = [System.Diagnostics.Process]::new()
    $process.StartInfo = $startInfo
    if (-not $process.Start()) {
        throw "Unable to start AutoCAD Core Console for $DrawingPath."
    }
    $stdoutTask = $process.StandardOutput.ReadToEndAsync()
    $stderrTask = $process.StandardError.ReadToEndAsync()
    if (-not $process.WaitForExit(300000)) {
        $process.Kill($true)
        throw "AutoCAD Core Console timed out after 300 seconds for $DrawingPath."
    }
    $stdoutTask.GetAwaiter().GetResult() | Set-Content -LiteralPath $LogPath -Encoding UTF8
    $stderrTask.GetAwaiter().GetResult() | Set-Content -LiteralPath $ErrorPath -Encoding UTF8
    if ($process.ExitCode -ne 0) {
        throw "AutoCAD Core Console exited with code $($process.ExitCode) for $DrawingPath."
    }
    if (-not (Test-Path -LiteralPath $LogPath)) {
        throw "AutoCAD log was not created for $DrawingPath."
    }
}

function Get-NativeSavedPlotReadCommand {
    return '(progn (setq scaffold_layoutdict (dictsearch (namedobjdict) "ACAD_LAYOUT")) (foreach scaffold_pair scaffold_layoutdict (if (and (= (car scaffold_pair) 3) (/= (cdr scaffold_pair) "Model")) (progn (setq scaffold_layout (cdr scaffold_pair)) (setq scaffold_settings (dictsearch (cdr (assoc -1 scaffold_layoutdict)) scaffold_layout)) (princ (strcat "\nSCAFFOLD_NATIVE_LAYOUT_PLOT=" scaffold_layout "|" (cdr (assoc 2 scaffold_settings)) "|" (cdr (assoc 4 scaffold_settings))))))) (princ "\nSCAFFOLD_NATIVE_SAVED_PLOTS_READ\n") (princ))'
}

function Get-ExpectedNativePlotMedia([object[]]$Sheets) {
    $result = @{}
    foreach ($sheet in $Sheets) {
        $format = 'A3'
        if ($sheet.PSObject.Properties.Name -contains 'viewport_policy' -and $sheet.viewport_policy -and
            $sheet.viewport_policy.PSObject.Properties.Name -contains 'paper_format') {
            $format = [string]$sheet.viewport_policy.paper_format
        }
        if ($format -in @('A2', 'A1', 'A0')) {
            $names = @($sheet.PSObject.Properties.Name)
            $policyNames = @($sheet.viewport_policy.PSObject.Properties.Name)
            $hasScalePolicy = ($policyNames -contains 'preferred_scale') -and ($policyNames -contains 'allowed_scales')
            $power = $hasScalePolicy -and ($names -contains 'power_annotation_mode') -and
                ($names -contains 'viewport_crop_mode') -and ($names -contains 'viewport_scale') -and
                $sheet.model_kind -eq 'power_plan' -and $sheet.power_annotation_mode -eq 'linked_overview' -and
                -not $sheet.viewport_crop_mode -and $sheet.viewport_scale -eq '1:100' -and
                $sheet.viewport_policy.preferred_scale -eq 100 -and
                @($sheet.viewport_policy.allowed_scales).Count -eq 1 -and $sheet.viewport_policy.allowed_scales[0] -eq 100
            $wet = $hasScalePolicy -and ($names -contains 'viewport_crop_mode') -and
                ($names -contains 'viewport_crop_source_id') -and ($names -contains 'viewport_crop_bounds_mm') -and
                ($names -contains 'viewport_scale') -and ($policyNames -contains 'oversize_fallback') -and
                $sheet.model_kind -eq 'wet_room_detail' -and $sheet.viewport_crop_mode -eq 'source_wet_room' -and
                -not [string]::IsNullOrWhiteSpace([string]$sheet.viewport_crop_source_id) -and
                $null -eq $sheet.viewport_crop_bounds_mm -and $sheet.viewport_scale -eq '1:25' -and
                $sheet.viewport_policy.oversize_fallback -eq 'one_wet_room_per_detail' -and
                $sheet.viewport_policy.preferred_scale -eq 25 -and
                @($sheet.viewport_policy.allowed_scales).Count -eq 1 -and $sheet.viewport_policy.allowed_scales[0] -eq 25
            $printedScaleNames = @(@('scale', 'display_scale', 'requested_scale') | Where-Object { $names -contains $_ })
            $printedScalesValid = $printedScaleNames.Count -gt 0 -and
                @($printedScaleNames | Where-Object { $sheet.$_ -ne '1:50' }).Count -eq 0
            $rcp = $hasScalePolicy -and ($names -contains 'rcp_annotation_mode') -and
                ($names -contains 'viewport_crop_mode') -and ($names -contains 'viewport_crop_source_id') -and
                ($names -contains 'viewport_crop_bounds_mm') -and ($names -contains 'floor_number') -and
                $printedScalesValid -and ($names -contains 'viewport_scale') -and
                ($policyNames -contains 'oversize_fallback') -and $sheet.model_kind -eq 'lighting_rcp' -and
                $sheet.rcp_annotation_mode -eq 'full_detail' -and $null -eq $sheet.viewport_crop_mode -and
                $null -eq $sheet.viewport_crop_source_id -and $null -eq $sheet.viewport_crop_bounds_mm -and
                ($sheet.floor_number -is [int] -or $sheet.floor_number -is [long]) -and
                $sheet.floor_number -gt 0 -and
                $sheet.viewport_scale -eq '1:50' -and
                $sheet.viewport_policy.oversize_fallback -eq 'full_floor_rcp_detail' -and
                $sheet.viewport_policy.preferred_scale -eq 50 -and
                @($sheet.viewport_policy.allowed_scales).Count -eq 1 -and $sheet.viewport_policy.allowed_scales[0] -eq 50
            $hasCropFields = @('viewport_crop_mode', 'viewport_crop_source_id', 'viewport_crop_bounds_mm' |
                Where-Object { $names -notcontains $_ }).Count -eq 0
            $hasTwists = ($policyNames -contains 'allowed_twists_deg') -and
                @($sheet.viewport_policy.allowed_twists_deg).Count -eq 1 -and
                $sheet.viewport_policy.allowed_twists_deg[0] -eq 0
            $zone = $hasScalePolicy -and $hasCropFields -and $hasTwists -and
                $sheet.model_kind -eq 'power_plan' -and
                ($names -contains 'power_annotation_mode') -and
                $sheet.power_annotation_mode -in @('full', 'full_detail') -and
                ($names -contains 'floor_number') -and
                ($sheet.floor_number -is [int] -or $sheet.floor_number -is [long]) -and
                $sheet.floor_number -gt 0 -and
                $sheet.viewport_crop_mode -eq 'source_plan_zone' -and
                $sheet.viewport_crop_source_id -cmatch "^F$($sheet.floor_number)-POWER-Z0*[1-9][0-9]*$" -and
                ($names -contains 'viewport_scale') -and $sheet.viewport_scale -eq '1:50' -and $printedScalesValid -and
                ($policyNames -contains 'oversize_fallback') -and $sheet.viewport_policy.oversize_fallback -eq 'power_zone_stair_context' -and
                $sheet.viewport_policy.preferred_scale -eq 50 -and
                @($sheet.viewport_policy.allowed_scales).Count -eq 1 -and $sheet.viewport_policy.allowed_scales[0] -eq 50
            if ($zone) {
                $crop = @($sheet.viewport_crop_bounds_mm)
                $zone = $crop.Count -eq 4 -and @($crop | Where-Object {
                    ($_ -isnot [int] -and $_ -isnot [long] -and $_ -isnot [double] -and $_ -isnot [decimal]) -or
                    [double]::IsNaN([double]$_) -or [double]::IsInfinity([double]$_)
                }).Count -eq 0 -and $crop[0] -lt $crop[2] -and $crop[1] -lt $crop[3]
            }
            $schematicScaleNames = @(@('scale', 'display_scale', 'requested_scale') | Where-Object { $names -contains $_ })
            $sld = $hasScalePolicy -and $hasCropFields -and $hasTwists -and
                $sheet.model_kind -eq 'electrical_single_line_diagram' -and
                $schematicScaleNames.Count -gt 0 -and @($schematicScaleNames | Where-Object { $sheet.$_ -ne 'NTS' }).Count -eq 0 -and
                $null -eq $sheet.viewport_crop_mode -and $null -eq $sheet.viewport_crop_source_id -and $null -eq $sheet.viewport_crop_bounds_mm -and
                ($policyNames -contains 'oversize_fallback') -and $sheet.viewport_policy.oversize_fallback -eq 'fail_closed' -and
                $null -eq $sheet.viewport_policy.preferred_scale -and @($sheet.viewport_policy.allowed_scales).Count -eq 0
            # A linked plan is valid only with its complete, same-floor 1:50 room set.
            $linkedRcp = $false
            if ($format -eq 'A2' -and $sheet.model_kind -eq 'lighting_rcp' -and
                ($names -contains 'rcp_annotation_mode') -and ($policyNames -contains 'oversize_fallback') -and
                $sheet.viewport_policy.oversize_fallback -in @('rcp_linked_overview','rcp_room_detail')) {
                $parents = @($Sheets | Where-Object {
                    $_.model_kind -eq 'lighting_rcp' -and $_.rcp_annotation_mode -eq 'linked_overview' -and
                    $_.floor_number -eq $sheet.floor_number
                })
                if ($parents.Count -eq 1) {
                    $plan = $parents[0]
                    $ids = @($plan.rcp_detail_sheet_ids)
                    $rooms = @($Sheets | Where-Object {
                        $_.model_kind -eq 'lighting_rcp' -and $_.floor_number -eq $plan.floor_number -and
                        $_.viewport_crop_mode -eq 'source_rcp_room'
                    })
                    $linkedRcp = $hasCropFields -and $hasTwists -and $hasScalePolicy -and
                        @($plan.viewport_policy.allowed_twists_deg).Count -eq 1 -and $plan.viewport_policy.allowed_twists_deg[0] -eq 0 -and
                        $plan.viewport_policy.paper_format -eq 'A2' -and
                        $plan.viewport_policy.oversize_fallback -eq 'rcp_linked_overview' -and
                        $plan.viewport_policy.preferred_scale -eq 50 -and @($plan.viewport_policy.allowed_scales).Count -eq 0 -and
                        $plan.requested_scale -eq 'AUTO_STANDARD' -and $plan.display_scale -eq '1:75' -and
                        $plan.viewport_scale -eq $plan.display_scale -and $null -eq $plan.viewport_crop_mode -and
                        $null -eq $plan.viewport_crop_bounds_mm -and $null -eq $plan.viewport_crop_source_id -and
                        ($plan.floor_number -is [int] -or $plan.floor_number -is [long]) -and $plan.floor_number -gt 0 -and
                        $ids.Count -gt 0 -and $rooms.Count -eq $ids.Count -and
                        @($ids | Sort-Object -Unique).Count -eq $ids.Count -and
                        @($rooms.viewport_crop_source_id | Sort-Object -Unique).Count -eq $ids.Count -and
                        ($sheet.sheet_id -ceq $plan.sheet_id -or $sheet.sheet_id -cin $ids)
                    foreach ($id in $ids) {
                        $found = @($rooms | Where-Object { $_.sheet_id -ceq $id })
                        if ($found.Count -ne 1 -or -not $id.StartsWith($plan.sheet_id + '-R')) {
                            $linkedRcp = $false
                            break
                        }
                        $detail = $found[0]
                        $policy = $detail.viewport_policy
                        $box = @($detail.viewport_crop_bounds_mm)
                        $roomId = [guid]::Empty
                        $linkedRcp = $linkedRcp -and $detail.rcp_annotation_mode -eq 'full_detail' -and
                            $detail.requested_scale -eq '1:50' -and $detail.viewport_scale -eq '1:50' -and
                            $detail.display_scale -eq '1:50' -and $policy.paper_format -in @('A2','A3') -and
                            @($policy.allowed_twists_deg).Count -eq 1 -and $policy.allowed_twists_deg[0] -eq 0 -and
                            (($policy.paper_format -eq 'A2' -and $policy.oversize_fallback -eq 'rcp_room_detail') -or
                             ($policy.paper_format -eq 'A3' -and $policy.oversize_fallback -eq 'fail_closed')) -and
                            $policy.preferred_scale -eq 50 -and
                            @($policy.allowed_scales).Count -eq 1 -and $policy.allowed_scales[0] -eq 50 -and
                            [guid]::TryParse($detail.viewport_crop_source_id, [ref]$roomId) -and $roomId -ne [guid]::Empty -and
                            $box.Count -eq 4 -and @($box | Where-Object {
                                ($_ -isnot [int] -and $_ -isnot [long] -and $_ -isnot [double] -and $_ -isnot [decimal]) -or
                                [double]::IsNaN([double]$_) -or [double]::IsInfinity([double]$_)
                            }).Count -eq 0 -and $box[0] -lt $box[2] -and $box[1] -lt $box[3]
                    }
                }
            }
            if (-not ($linkedRcp -or $rcp -or $zone -or ($format -eq 'A2' -and ($power -or $wet -or $sld)))) {
                throw "Unapproved $format native sheet contract: $($sheet.sheet_id)"
            }
            $media = switch ($format) {
                'A2' { 'ISO_full_bleed_A2_(594.00_x_420.00_MM)' }
                'A1' { 'ISO_full_bleed_A1_(841.00_x_594.00_MM)' }
                'A0' { 'ISO_full_bleed_A0_(1189.00_x_841.00_MM)' }
            }
        }
        elseif ($format -eq 'A3') { $media = 'ISO_full_bleed_A3_(420.00_x_297.00_MM)' }
        else { throw "Unsupported native paper format: $format" }
        $name = [string]$sheet.sheet_id
        if (-not $name -or $result.ContainsKey($name)) { throw 'Missing/duplicate native sheet contract' }
        $result[$name] = $media
    }
    return $result
}

function Assert-NativeSavedPlotSettings([string]$Text, [string]$StageLabel, [string[]]$ExpectedLayoutNames = @(),
    [hashtable]$ExpectedPlotMedia = @{}) {
    if ($Text -notmatch '(?m)^SCAFFOLD_NATIVE_SAVED_PLOTS_READ\s*$') {
        throw "$StageLabel missing native saved plot readback."
    }
    $rows = @([regex]::Matches($Text, '(?m)^SCAFFOLD_NATIVE_LAYOUT_PLOT=([^|\r\n]+)\|([^|\r\n]*)\|([^\r\n]*)'))
    if (-not $rows.Count) { throw "$StageLabel contains no native paper layouts." }
    $names = @()
    foreach ($row in $rows) {
        $name = $row.Groups[1].Value.Trim()
        $device = $row.Groups[2].Value.Trim()
        $media = $row.Groups[3].Value.Trim()
        $expected = 'ISO_full_bleed_A3_(420.00_x_297.00_MM)'
        if ($ExpectedPlotMedia.Count) {
            if (-not $ExpectedPlotMedia.ContainsKey($name)) { throw "Unexpected native sheet: $name" }
            $expected = $ExpectedPlotMedia[$name]
        }
        if ($device -ne 'AutoCAD PDF (High Quality Print).pc3' -or
            $media -ne $expected) {
            throw "CAD_NATIVE_SAVED_PLOT: $StageLabel/$name device=$device media=$media"
        }
        $names += $name
    }
    if (@($names | Select-Object -Unique).Count -ne $names.Count -or
        ($ExpectedLayoutNames.Count -and ($names.Count -ne $ExpectedLayoutNames.Count -or
            @(Compare-Object $names $ExpectedLayoutNames).Count)) -or
        ($ExpectedPlotMedia.Count -and $names.Count -ne $ExpectedPlotMedia.Count)) {
        throw "$StageLabel saved plot readback does not cover the exact layout inventory."
    }
}

function Invoke-NativeDrawingRoundTrip(
    [string]$SourceDrawing,
    [string]$Prefix,
    [string]$StageLabel,
    [hashtable]$ExpectedPlotMedia = @{}
) {
    $dwgPath = Join-Path $script:OutputDir "$Prefix-native.dwg"
    $openScriptPath = Join-Path $script:OutputDir "$Prefix-open-save.scr"
    $reopenScriptPath = Join-Path $script:OutputDir "$Prefix-reopen.scr"
    $openLogPath = Join-Path $script:OutputDir "$Prefix-open-save.log"
    $openErrorPath = Join-Path $script:OutputDir "$Prefix-open-save.stderr.log"
    $reopenLogPath = Join-Path $script:OutputDir "$Prefix-reopen.log"
    $reopenErrorPath = Join-Path $script:OutputDir "$Prefix-reopen.stderr.log"

    foreach ($ownedPath in @(
        $dwgPath,
        $openScriptPath,
        $reopenScriptPath,
        $openLogPath,
        $openErrorPath,
        $reopenLogPath,
        $reopenErrorPath
    )) {
        if (Test-Path -LiteralPath $ownedPath) {
            Remove-Item -LiteralPath $ownedPath -Force
        }
    }

    $dwgCommandPath = $dwgPath.Replace("\", "/")
    @(
        "_.FILEDIA", "0",
        "_.CMDDIA", "0",
        "_.AUDIT", "_Y",
        "_.SAVEAS", "2018", $dwgCommandPath,
        "_.QUIT", "_Y"
    ) | Set-Content -LiteralPath $openScriptPath -Encoding ASCII
    @(
        "_.FILEDIA", "0",
        "_.CMDDIA", "0",
        "_.AUDIT", "_Y",
        "_.QSAVE",
        (Get-NativeSavedPlotReadCommand),
        "_.QUIT", "_Y"
    ) | Set-Content -LiteralPath $reopenScriptPath -Encoding ASCII

    Invoke-AutoCadScript $SourceDrawing $openScriptPath $openLogPath $openErrorPath
    $openText = Assert-CleanAudit $openLogPath "$StageLabel DXF open/AUDIT/save"
    if (-not (Test-Path -LiteralPath $dwgPath) -or (Get-Item -LiteralPath $dwgPath).Length -le 1024) {
        throw "AutoCAD did not create a usable DWG for $StageLabel."
    }

    Invoke-AutoCadScript $dwgPath $reopenScriptPath $reopenLogPath $reopenErrorPath
    $reopenText = Assert-CleanAudit $reopenLogPath "$StageLabel DWG reopen/AUDIT"
    Assert-NativeSavedPlotSettings -Text $reopenText -StageLabel $StageLabel -ExpectedPlotMedia $ExpectedPlotMedia
    $versionMatch = [regex]::Match($openText, "Version Number:\s*([^\r\n]+)")
    $engineMatch = [regex]::Match($openText, "AutoCAD Core Engine Console[^\r\n]*")

    return [ordered]@{
        source_dxf_sha256 = Get-Sha256 $SourceDrawing
        source_dxf_byte_size = (Get-Item -LiteralPath $SourceDrawing).Length
        output_dwg = [System.IO.Path]::GetFileName($dwgPath)
        output_dwg_sha256 = Get-Sha256 $dwgPath
        output_dwg_byte_size = (Get-Item -LiteralPath $dwgPath).Length
        open_audit_log = [System.IO.Path]::GetFileName($openLogPath)
        open_audit_log_sha256 = Get-Sha256 $openLogPath
        reopen_audit_log = [System.IO.Path]::GetFileName($reopenLogPath)
        reopen_audit_log_sha256 = Get-Sha256 $reopenLogPath
        open_audit_errors_found = 0
        open_audit_errors_fixed = 0
        reopen_audit_errors_found = 0
        reopen_audit_errors_fixed = 0
        autocad_engine = $engineMatch.Value.Trim()
        autocad_version = $versionMatch.Groups[1].Value.Trim()
    }
}

function Invoke-NativeDrawingPlot(
    [string]$SourceDrawing,
    [string]$ExpectedDwgSha256,
    [string]$Prefix,
    [string[]]$LayoutNames,
    [bool]$RenderLayoutImages,
    [string]$PublisherToolsDir = $PSScriptRoot,
    [hashtable]$ExpectedPlotMedia = @{}
) {
    if (-not $SourceDrawing.EndsWith('.dwg', [System.StringComparison]::OrdinalIgnoreCase) -or
        $ExpectedDwgSha256 -notmatch '^[0-9a-f]{64}$') {
        throw "$Prefix requires an audited DWG and its expected SHA-256 for plotting."
    }
    $plotInputSha = Get-Sha256 $SourceDrawing
    $plotInputSize = (Get-Item -LiteralPath $SourceDrawing).Length
    if ($plotInputSha -ne $ExpectedDwgSha256) {
        throw "$Prefix render-input DWG differs from the reopened AUDIT proof."
    }
    Assert-NativeSavedPlotSettings -Text (Read-AutoCadLog (Join-Path $script:OutputDir "$Prefix-reopen.log")) `
        -StageLabel $Prefix -ExpectedLayoutNames $LayoutNames -ExpectedPlotMedia $ExpectedPlotMedia
    $ExpectedLayoutCount = @($LayoutNames).Count
    if ($ExpectedLayoutCount -lt 1) {
        throw "$Prefix has no contracted paper-space layouts to plot."
    }
    if (@($LayoutNames | Select-Object -Unique).Count -ne $ExpectedLayoutCount -or
        @($LayoutNames | Where-Object { $_ -notmatch '^[A-Z]-[0-9]{3}(?:-[A-Z0-9]+)?$' }).Count) {
        throw "$Prefix requires unique canonical sheet IDs; refuse DSD injection."
    }
    $FirstLayoutName = [string]$LayoutNames[0]

    $pdfPath = Join-Path $script:OutputDir "$Prefix-layouts.pdf"
    $plotScriptPath = Join-Path $script:OutputDir "$Prefix-export-pdf.scr"
    $plotLogPath = Join-Path $script:OutputDir "$Prefix-export-pdf.log"
    $plotErrorPath = Join-Path $script:OutputDir "$Prefix-export-pdf.stderr.log"
    foreach ($ownedPath in @($pdfPath, $plotScriptPath, $plotLogPath, $plotErrorPath)) {
        if (Test-Path -LiteralPath $ownedPath) {
            Remove-Item -LiteralPath $ownedPath -Force
        }
    }

    $dsdPath = Join-Path $script:OutputDir "$Prefix-publish.dsd"
    $publishCsv = Join-Path $script:OutputDir "$Prefix-publish.csv"
    $publisherAssembly = Join-Path $script:OutputDir "$Prefix-native-publisher.dll"
    foreach ($ownedPath in @($dsdPath, $publishCsv, $publisherAssembly)) {
        Assert-OwnedOutputPath $ownedPath
        if (Test-Path -LiteralPath $ownedPath) { throw "Preserve prior native publish proof: $ownedPath" }
    }
    $entries = @('[DWF6Version]', 'Ver=1', '[DWF6MinorVersion]', 'MinorVer=1')
    foreach ($layout in $LayoutNames) {
        $entries += @("[DWF6Sheet:$layout]", "DWG=$SourceDrawing", "Layout=$layout", 'Setup=',
                      "OriginalSheetPath=$SourceDrawing", 'Has Plot Port=0', 'Has3DDWF=0')
    }
    $entries += @('[Target]', 'Type=6', "DWF=$pdfPath", "OUT=$script:OutputDir", 'PWD=',
        '[PdfOptions]', 'IncludeHyperlinks=FALSE', 'CreateBookmarks=TRUE', 'CaptureFontsInDrawing=TRUE',
        'ConvertTextToGeometry=FALSE', 'VectorResolution=2400', 'RasterResolution=400',
        '[SheetSet Properties]', 'NoOfCopies=1', 'PlotStampOn=FALSE', 'ViewFile=FALSE',
        "LogFilePath=$publishCsv", 'IncludeLayer=TRUE', 'LineMerge=FALSE',
        'PromptForDwfName=FALSE', 'PwdProtectPublishedDWF=FALSE', 'PromptForPwd=FALSE')
    $entries | Set-Content -LiteralPath $dsdPath -Encoding ASCII
    if (-not $PublisherToolsDir) { throw 'Require the bound native publisher source directory' }
    & (Join-Path $PublisherToolsDir 'build_native_cad_publisher.ps1') -OutputAssembly $publisherAssembly `
        -AutoCadDir (Split-Path $script:AccoreConsolePath -Parent) | Out-Null
    # Core Console QUIT asks to discard changes; Y preserves the audited file bytes.
    @(
        "_.FILEDIA", "0",
        "_.CMDDIA", "0",
        "_.BACKGROUNDPLOT", "0",
        '(setq scaffold_trustedpaths (getvar "TRUSTEDPATHS"))',
        "(setvar `"TRUSTEDPATHS`" (strcat scaffold_trustedpaths `";$($script:OutputDir.Replace('\', '/'))`"))",
        "_.NETLOAD", $publisherAssembly.Replace("\", "/"),
        '(setvar "TRUSTEDPATHS" scaffold_trustedpaths)',
        '(progn (if (= (getvar "TRUSTEDPATHS") scaffold_trustedpaths) (princ "\nSCAFFOLD_NATIVE_TRUST_RESTORED") (princ "\nSCAFFOLD_NATIVE_TRUST_FAILED")) (princ))',
        'SCAFFOLDPUBLISH', $dsdPath.Replace("\", "/"),
        "_.QUIT", "_Y"
    ) | Set-Content -LiteralPath $plotScriptPath -Encoding ASCII

    Invoke-AutoCadScript $SourceDrawing $plotScriptPath $plotLogPath $plotErrorPath
    $plotText = Read-AutoCadLog $plotLogPath
    if ($plotText -match '; error:|Unknown command|Invalid option|Exception' -or
        $plotText -notmatch '(?m)^SCAFFOLD_NATIVE_PUBLISH_COMPLETED\s*$' -or
        $plotText -notmatch '(?m)^SCAFFOLD_NATIVE_TRUST_RESTORED\s*$') {
        throw "$Prefix native device override/publish did not complete cleanly."
    }
    if ((Get-Sha256 $SourceDrawing) -ne $plotInputSha -or
        (Get-Item -LiteralPath $SourceDrawing).Length -ne $plotInputSize) {
        throw "$Prefix render-input DWG changed during plotting."
    }
    if (-not (Test-Path -LiteralPath $pdfPath) -or (Get-Item -LiteralPath $pdfPath).Length -le 1024) {
        throw "AutoCAD did not create a usable all-layout PDF for $Prefix."
    }

    $pdfInfoOutput = & $script:PdfInfoPath $pdfPath 2>&1 | Out-String
    if ($LASTEXITCODE -ne 0) {
        throw "pdfinfo failed for the AutoCAD plot of $Prefix.`n$pdfInfoOutput"
    }
    $pageMatch = [regex]::Match($pdfInfoOutput, "(?m)^Pages:\s+(\d+)\s*$")
    if (-not $pageMatch.Success) {
        throw "Unable to read the page count from the AutoCAD plot of $Prefix."
    }
    $pageCount = [int]$pageMatch.Groups[1].Value
    if ($pageCount -ne $ExpectedLayoutCount) {
        throw "AutoCAD plotted $pageCount pages for $Prefix; contract requires $ExpectedLayoutCount."
    }

    $renderedImages = @()
    if ($RenderLayoutImages) {
        $renderDir = Join-Path $script:OutputDir "$Prefix-rendered-layouts"
        Assert-OwnedOutputPath $renderDir
        if (Test-Path -LiteralPath $renderDir) {
            Remove-Item -LiteralPath $renderDir -Recurse -Force
        }
        New-Item -ItemType Directory -Path $renderDir -Force | Out-Null
        $renderPrefix = Join-Path $renderDir "layout"
        $renderOutput = & $script:PdfToPpmPath -png -r 120 $pdfPath $renderPrefix 2>&1 | Out-String
        if ($LASTEXITCODE -ne 0) {
            throw "pdftoppm failed for the AutoCAD plot of $Prefix.`n$renderOutput"
        }
        $images = @(Get-ChildItem -LiteralPath $renderDir -Filter "layout-*.png" -File | Sort-Object Name)
        if ($images.Count -ne $ExpectedLayoutCount) {
            throw "Rendered image count for $Prefix is $($images.Count); expected $ExpectedLayoutCount."
        }
        $renderedImages = @(
            for ($imageIndex = 0; $imageIndex -lt $images.Count; $imageIndex++) {
                $image = $images[$imageIndex]
                [ordered]@{
                    sheet_id = [string]$LayoutNames[$imageIndex]
                    filename = "$Prefix-rendered-layouts/$($image.Name)"
                    sha256 = Get-Sha256 $image.FullName
                    byte_size = $image.Length
                }
            }
        )
    }

    return [ordered]@{
        plot_input = [System.IO.Path]::GetFileName($SourceDrawing)
        plot_input_sha256 = $plotInputSha
        plot_input_byte_size = $plotInputSize
        pdf_file = [System.IO.Path]::GetFileName($pdfPath)
        pdf_sha256 = Get-Sha256 $pdfPath
        pdf_byte_size = (Get-Item -LiteralPath $pdfPath).Length
        page_count = $pageCount
        expected_layout_count = $ExpectedLayoutCount
        first_layout = $FirstLayoutName
        plot_log = [System.IO.Path]::GetFileName($plotLogPath)
        plot_log_sha256 = Get-Sha256 $plotLogPath
        native_publish_method = 'PublishExecute'
        native_plot_device = 'AutoCAD PDF (High Quality Print).pc3'
        publish_plan = [System.IO.Path]::GetFileName($dsdPath)
        publish_plan_sha256 = Get-Sha256 $dsdPath
        publisher_assembly_sha256 = Get-Sha256 $publisherAssembly
        rendered_layout_images = $renderedImages
    }
}

$script:EvidenceDir = (Resolve-Path -LiteralPath $EvidenceDir).Path
$script:OutputDir = [System.IO.Path]::GetFullPath($OutputDir)
New-Item -ItemType Directory -Path $script:OutputDir -Force | Out-Null

if (-not $AccoreConsolePath) {
    $candidate = Get-ChildItem "C:\Program Files\Autodesk" -Filter accoreconsole.exe -Recurse -ErrorAction SilentlyContinue |
        Sort-Object FullName -Descending |
        Select-Object -First 1
    if ($candidate) {
        $AccoreConsolePath = $candidate.FullName
    }
}
if (-not $AccoreConsolePath -or -not (Test-Path -LiteralPath $AccoreConsolePath)) {
    throw "accoreconsole.exe is required. Set ACCORECONSOLE_PATH or install AutoCAD on the native runner."
}
$script:AccoreConsolePath = (Resolve-Path -LiteralPath $AccoreConsolePath).Path
$pdfInfoCommand = Get-Command pdfinfo.exe -ErrorAction SilentlyContinue
$pdfToPpmCommand = Get-Command pdftoppm.exe -ErrorAction SilentlyContinue
if (-not $pdfInfoCommand -or -not $pdfToPpmCommand) {
    throw "pdfinfo.exe and pdftoppm.exe are required to prove native layout plots."
}
$script:PdfInfoPath = $pdfInfoCommand.Source
$script:PdfToPpmPath = $pdfToPpmCommand.Source
$systemMonochrome = Get-ChildItem -Path $env:APPDATA\Autodesk -Recurse -Filter "monochrome.ctb" -File -ErrorAction SilentlyContinue |
    Sort-Object FullName -Descending |
    Select-Object -First 1
if (-not $systemMonochrome) {
    throw "AutoCAD plot-style directory could not be located from monochrome.ctb."
}
$script:PlotStyleDir = $systemMonochrome.Directory.FullName

$requiredPackages = @(
    [ordered]@{ key = "canonical"; pattern = "PT-CAD-QC-001_FLR-PLAN-DXF_*.zip" },
    [ordered]@{ key = "A"; pattern = "PT-P28H-A_FLR-PLAN-DXF_*.zip" },
    [ordered]@{ key = "B"; pattern = "PT-P28H-B_FLR-PLAN-DXF_*.zip" },
    [ordered]@{ key = "C"; pattern = "PT-P28H-C_FLR-PLAN-DXF_*.zip" }
)

$allAssertions = [System.Collections.Generic.List[object]]::new()
$packageProofs = @()
$artifacts = [ordered]@{}
$canonicalProof = $null

foreach ($requiredPackage in $requiredPackages) {
    $packageMatches = @(
        Get-ChildItem -LiteralPath $script:EvidenceDir -Recurse -File |
            Where-Object { $_.Name -like $requiredPackage.pattern }
    )
    if ($packageMatches.Count -ne 1) {
        throw "Expected exactly one deployed $($requiredPackage.key) FLR-PLAN-DXF ZIP matching $($requiredPackage.pattern), found $($packageMatches.Count)."
    }

    $package = $packageMatches[0]
    $packageSha = Get-Sha256 $package.FullName
    $packageKey = [string]$requiredPackage.key
    $slug = $packageKey.ToLowerInvariant()
    $sourceDir = Join-Path $script:OutputDir "source-$slug"
    Assert-OwnedOutputPath $sourceDir
    if (Test-Path -LiteralPath $sourceDir) {
        Remove-Item -LiteralPath $sourceDir -Recurse -Force
    }
    Expand-Archive -LiteralPath $package.FullName -DestinationPath $sourceDir
    $script:NativeCadFontResource = Get-NativeCadFontResource $sourceDir

    $packagePlotStyle = Join-Path $sourceDir "plot-styles\SCAFFOLD-MONO.ctb"
    if (-not (Test-Path -LiteralPath $packagePlotStyle)) {
        throw "$packageKey CAD package has no plot-styles/SCAFFOLD-MONO.ctb."
    }
    $installedPlotStyle = Join-Path $script:PlotStyleDir "SCAFFOLD-MONO.ctb"
    $packagePlotStyleSha = Get-Sha256 $packagePlotStyle
    if (Test-Path -LiteralPath $installedPlotStyle) {
        if ((Get-Sha256 $installedPlotStyle) -ne $packagePlotStyleSha) {
            throw "Installed SCAFFOLD-MONO.ctb differs from the deployed package."
        }
    }
    else {
        Copy-Item -LiteralPath $packagePlotStyle -Destination $installedPlotStyle
    }
    $allAssertions.Add([ordered]@{
        name = "native.$slug.plot-style.package-consumed"
        passed = $true
        expected = $packagePlotStyleSha
        actual = Get-Sha256 $installedPlotStyle
    })

    $manifestPath = Join-Path $sourceDir "manifest.json"
    if (-not (Test-Path -LiteralPath $manifestPath)) {
        throw "Deployed $packageKey DXF ZIP has no manifest.json."
    }
    $manifest = Get-Content -LiteralPath $manifestPath -Raw -Encoding UTF8 | ConvertFrom-Json
    if ($manifest.schema -notmatch "^scaffold\.dxf\.manifest/") {
        throw "Unexpected $packageKey DXF manifest schema: $($manifest.schema)"
    }
    if (-not $manifest.export_id -or -not $manifest.design_run_id -or -not $manifest.project_id -or -not $manifest.spec_id) {
        throw "$packageKey DXF manifest is missing project/spec/design-run/export lineage."
    }
    if (@($manifest.floors).Count -lt 1) {
        throw "$packageKey DXF manifest does not contain any floor entries."
    }

    $allAssertions.Add([ordered]@{
        name = "native.$slug.source.package.unique"
        passed = $true
        expected = 1
        actual = 1
    })
    $allAssertions.Add([ordered]@{
        name = "native.$slug.source.manifest.lineage"
        passed = $true
        expected = "project/spec/design-run/export lineage"
        actual = "$($manifest.project_id)/$($manifest.spec_id)/$($manifest.design_run_id)/$($manifest.export_id)"
    })

    $floorProofs = @()
    foreach ($floor in @($manifest.floors)) {
        $relativeDxf = [string]$floor.dxf_file
        $sourceDxf = Join-Path $sourceDir ($relativeDxf -replace "/", "\")
        if (-not (Test-Path -LiteralPath $sourceDxf)) {
            throw "$packageKey manifest DXF missing from extracted package: $relativeDxf"
        }
        $sourceSha = Get-Sha256 $sourceDxf
        if ($sourceSha -ne ([string]$floor.sha256).ToLowerInvariant()) {
            throw "$packageKey manifest SHA mismatch for $relativeDxf."
        }

        $floorNumber = [int]$floor.floor_number
        $prefix = "$slug-floor-$floorNumber"
        $dwgPath = Join-Path $script:OutputDir "$prefix-native.dwg"
        $openScriptPath = Join-Path $script:OutputDir "$prefix-open-save.scr"
        $reopenScriptPath = Join-Path $script:OutputDir "$prefix-reopen.scr"
        $openLogPath = Join-Path $script:OutputDir "$prefix-open-save.log"
        $openErrorPath = Join-Path $script:OutputDir "$prefix-open-save.stderr.log"
        $reopenLogPath = Join-Path $script:OutputDir "$prefix-reopen.log"
        $reopenErrorPath = Join-Path $script:OutputDir "$prefix-reopen.stderr.log"

        foreach ($ownedPath in @(
            $dwgPath,
            $openScriptPath,
            $reopenScriptPath,
            $openLogPath,
            $openErrorPath,
            $reopenLogPath,
            $reopenErrorPath
        )) {
            if (Test-Path -LiteralPath $ownedPath) {
                Remove-Item -LiteralPath $ownedPath -Force
            }
        }

        $dwgCommandPath = $dwgPath.Replace("\", "/")
        @(
            "_.FILEDIA", "0",
            "_.CMDDIA", "0",
            "_.AUDIT", "_Y",
            "_.SAVEAS", "2018", $dwgCommandPath,
            "_.QUIT", "_Y"
        ) | Set-Content -LiteralPath $openScriptPath -Encoding ASCII
        @(
            "_.FILEDIA", "0",
            "_.CMDDIA", "0",
            "_.AUDIT", "_Y",
            "_.QSAVE",
            "_.QUIT", "_Y"
        ) | Set-Content -LiteralPath $reopenScriptPath -Encoding ASCII

        Invoke-AutoCadScript $sourceDxf $openScriptPath $openLogPath $openErrorPath
        $openText = Assert-CleanAudit $openLogPath "$packageKey floor-$floorNumber DXF open/AUDIT/save"
        if (-not (Test-Path -LiteralPath $dwgPath) -or (Get-Item -LiteralPath $dwgPath).Length -le 1024) {
            throw "AutoCAD did not create a usable DWG for $packageKey floor $floorNumber."
        }

        Invoke-AutoCadScript $dwgPath $reopenScriptPath $reopenLogPath $reopenErrorPath
        $reopenText = Assert-CleanAudit $reopenLogPath "$packageKey floor-$floorNumber DWG reopen/AUDIT"
        $versionMatch = [regex]::Match($openText, "Version Number:\s*([^\r\n]+)")
        $engineMatch = [regex]::Match($openText, "AutoCAD Core Engine Console[^\r\n]*")

        $floorProof = [ordered]@{
            floor_number = $floorNumber
            dxf_file = $relativeDxf
            source_dxf_sha256 = $sourceSha
            source_dxf_byte_size = (Get-Item -LiteralPath $sourceDxf).Length
            output_dwg = [System.IO.Path]::GetFileName($dwgPath)
            output_dwg_sha256 = Get-Sha256 $dwgPath
            output_dwg_byte_size = (Get-Item -LiteralPath $dwgPath).Length
            open_audit_log = [System.IO.Path]::GetFileName($openLogPath)
            open_audit_log_sha256 = Get-Sha256 $openLogPath
            reopen_audit_log = [System.IO.Path]::GetFileName($reopenLogPath)
            reopen_audit_log_sha256 = Get-Sha256 $reopenLogPath
            open_audit_errors_found = 0
            open_audit_errors_fixed = 0
            reopen_audit_errors_found = 0
            reopen_audit_errors_fixed = 0
            autocad_engine = $engineMatch.Value.Trim()
            autocad_version = $versionMatch.Groups[1].Value.Trim()
        }
        $floorProofs += $floorProof
        $allAssertions.Add([ordered]@{
            name = "native.$slug.floor-$floorNumber.manifest-sha"
            passed = $true
            expected = ([string]$floor.sha256).ToLowerInvariant()
            actual = $sourceSha
        })
        $allAssertions.Add([ordered]@{
            name = "native.$slug.floor-$floorNumber.open-audit-save"
            passed = $true
            expected = "errors found 0 fixed 0 and DWG created"
            actual = "errors found 0 fixed 0; $((Get-Item -LiteralPath $dwgPath).Length) bytes"
        })
        $allAssertions.Add([ordered]@{
            name = "native.$slug.floor-$floorNumber.reopen-audit"
            passed = $true
            expected = "errors found 0 fixed 0"
            actual = "errors found 0 fixed 0"
        })
        $artifacts["$slug-floor-$floorNumber"] = [ordered]@{
            source_dxf_sha256 = $floorProof.source_dxf_sha256
            output_dwg = $floorProof.output_dwg
            output_dwg_sha256 = $floorProof.output_dwg_sha256
            open_audit_log = $floorProof.open_audit_log
            reopen_audit_log = $floorProof.reopen_audit_log
        }
    }

    $disciplineEntries = @($manifest.cad_package_contract.discipline_files)
    $requiredDisciplineFiles = @("A-ARCH.dxf", "E-ELECTRICAL.dxf", "P-SANITARY.dxf")
    $actualDisciplineFiles = @(
        $disciplineEntries |
            ForEach-Object { [string]$_.file_name }
    )
    foreach ($requiredDisciplineFile in $requiredDisciplineFiles) {
        if ($requiredDisciplineFile -notin $actualDisciplineFiles) {
            throw "$packageKey package is missing mandatory discipline file $requiredDisciplineFile."
        }
    }

    $disciplineProofs = @()
    foreach ($disciplineEntry in $disciplineEntries) {
        $relativeDxf = [string]$disciplineEntry.file_name
        if (-not $relativeDxf -or -not $relativeDxf.EndsWith(".dxf", [System.StringComparison]::OrdinalIgnoreCase)) {
            throw "$packageKey discipline registry contains an invalid DXF path '$relativeDxf'."
        }
        $sourceDxf = Join-Path $sourceDir ($relativeDxf -replace "/", "\")
        if (-not (Test-Path -LiteralPath $sourceDxf)) {
            throw "$packageKey discipline DXF is missing from the extracted package: $relativeDxf"
        }
        $sourceSha = Get-Sha256 $sourceDxf
        $expectedSha = ([string]$disciplineEntry.sha256).ToLowerInvariant()
        if ($sourceSha -ne $expectedSha) {
            throw "$packageKey discipline manifest SHA mismatch for $relativeDxf."
        }

        $disciplineName = [string]$disciplineEntry.discipline
        $disciplineSlug = (($relativeDxf -replace "\.dxf$", "") -replace "[^A-Za-z0-9]+", "-").ToLowerInvariant()
        $expectedPlotMedia = Get-ExpectedNativePlotMedia @($disciplineEntry.sheets)
        $nativeProof = Invoke-NativeDrawingRoundTrip `
            -SourceDrawing $sourceDxf `
            -Prefix "$slug-$disciplineSlug" `
            -StageLabel "$packageKey $disciplineName" -ExpectedPlotMedia $expectedPlotMedia
        $expectedLayoutCount = @($disciplineEntry.sheets).Count
        if ([int]$disciplineEntry.sheet_count -ne $expectedLayoutCount) {
            throw "$packageKey $relativeDxf sheet_count disagrees with its sheet contract."
        }
        $plotProof = Invoke-NativeDrawingPlot `
            -SourceDrawing (Join-Path $script:OutputDir $nativeProof.output_dwg) `
            -ExpectedDwgSha256 $nativeProof.output_dwg_sha256 `
            -Prefix "$slug-$disciplineSlug" `
            -LayoutNames @($disciplineEntry.sheets | ForEach-Object { [string]$_.sheet_id }) `
            -RenderLayoutImages $true -ExpectedPlotMedia $expectedPlotMedia
        $disciplineProof = [ordered]@{
            discipline = $disciplineName
            dxf_file = $relativeDxf
            source_dxf_sha256 = $nativeProof.source_dxf_sha256
            source_dxf_byte_size = $nativeProof.source_dxf_byte_size
            output_dwg = $nativeProof.output_dwg
            output_dwg_sha256 = $nativeProof.output_dwg_sha256
            output_dwg_byte_size = $nativeProof.output_dwg_byte_size
            open_audit_log = $nativeProof.open_audit_log
            open_audit_log_sha256 = $nativeProof.open_audit_log_sha256
            reopen_audit_log = $nativeProof.reopen_audit_log
            reopen_audit_log_sha256 = $nativeProof.reopen_audit_log_sha256
            open_audit_errors_found = 0
            open_audit_errors_fixed = 0
            reopen_audit_errors_found = 0
            reopen_audit_errors_fixed = 0
            autocad_engine = $nativeProof.autocad_engine
            autocad_version = $nativeProof.autocad_version
            native_plot_input = $plotProof.plot_input
            native_plot_input_sha256 = $plotProof.plot_input_sha256
            native_plot_input_byte_size = $plotProof.plot_input_byte_size
            native_plot_pdf = $plotProof.pdf_file
            native_plot_pdf_sha256 = $plotProof.pdf_sha256
            native_plot_pdf_byte_size = $plotProof.pdf_byte_size
            native_plot_page_count = $plotProof.page_count
            contracted_layout_count = $plotProof.expected_layout_count
            native_plot_log = $plotProof.plot_log
            native_plot_log_sha256 = $plotProof.plot_log_sha256
            rendered_layout_images = $plotProof.rendered_layout_images
        }
        $disciplineProofs += $disciplineProof
        $allAssertions.Add([ordered]@{
            name = "native.$slug.$disciplineSlug.manifest-sha"
            passed = $true
            expected = $expectedSha
            actual = $sourceSha
        })
        $allAssertions.Add([ordered]@{
            name = "native.$slug.$disciplineSlug.open-audit-save-reopen"
            passed = $true
            expected = "DXF and saved DWG each AUDIT with errors found 0 fixed 0"
            actual = "errors found 0 fixed 0; $($nativeProof.output_dwg_byte_size) DWG bytes"
        })
        $allAssertions.Add([ordered]@{
            name = "native.$slug.$disciplineSlug.plot-reopened-dwg"
            passed = $plotProof.plot_input_sha256 -eq $nativeProof.output_dwg_sha256
            expected = $nativeProof.output_dwg_sha256
            actual = $plotProof.plot_input_sha256
        })
        $allAssertions.Add([ordered]@{
            name = "native.$slug.$disciplineSlug.plot-all-contracted-layouts"
            passed = $true
            expected = $expectedLayoutCount
            actual = $plotProof.page_count
        })
        $artifacts["$slug-$disciplineSlug"] = [ordered]@{
            source_dxf_sha256 = $disciplineProof.source_dxf_sha256
            output_dwg = $disciplineProof.output_dwg
            output_dwg_sha256 = $disciplineProof.output_dwg_sha256
            native_plot_input = $disciplineProof.native_plot_input
            native_plot_input_sha256 = $disciplineProof.native_plot_input_sha256
            native_plot_input_byte_size = $disciplineProof.native_plot_input_byte_size
            open_audit_log = $disciplineProof.open_audit_log
            reopen_audit_log = $disciplineProof.reopen_audit_log
            native_plot_pdf = $disciplineProof.native_plot_pdf
            native_plot_pdf_sha256 = $disciplineProof.native_plot_pdf_sha256
            native_plot_page_count = $disciplineProof.native_plot_page_count
            rendered_layout_images = $disciplineProof.rendered_layout_images
        }
    }

    $packageProof = [ordered]@{
        scenario = $packageKey
        source_zip = [ordered]@{
            filename = $package.Name
            sha256 = $packageSha
            byte_size = $package.Length
        }
        project_id = [string]$manifest.project_id
        spec_id = [string]$manifest.spec_id
        design_run_id = [string]$manifest.design_run_id
        export_id = [string]$manifest.export_id
        floors = $floorProofs
        disciplines = $disciplineProofs
    }
    $packageProofs += $packageProof
    $artifacts["$slug-source-zip"] = [ordered]@{
        filename = $package.Name
        sha256 = $packageSha
        byte_size = $package.Length
        export_id = [string]$manifest.export_id
    }
    if ($packageKey -eq "canonical") {
        $canonicalProof = $packageProof
    }
}

if ($null -eq $canonicalProof) {
    throw "Canonical native proof was not generated."
}

$verdict = [ordered]@{
    oracle = "native-autocad-verdict"
    schema = "scaffold.native_autocad_verdict/2"
    commit_sha = $CommitSha
    github_run_id = $RunId
    gateway_url = $GatewayUrl
    timestamp_utc = [DateTime]::UtcNow.ToString(
        "yyyy-MM-ddTHH:mm:ss.fff'Z'",
        [System.Globalization.CultureInfo]::InvariantCulture
    )
    project_id = [string]$canonicalProof.project_id
    spec_id = [string]$canonicalProof.spec_id
    design_run_id = [string]$canonicalProof.design_run_id
    export_id = [string]$canonicalProof.export_id
    source_zip_sha256 = [string]$canonicalProof.source_zip.sha256
    autocad_executable = $script:AccoreConsolePath
    required_scenarios = @("canonical", "A", "B", "C")
    packages = $packageProofs
    floors = $canonicalProof.floors
    disciplines = $canonicalProof.disciplines
    artifacts = $artifacts
    assertions = @($allAssertions)
    verdict = "PASS"
    failure_reasons = @()
}
$verdictPath = Join-Path $script:OutputDir "native-autocad-verdict.json"
$verdict | ConvertTo-Json -Depth 12 | Set-Content -LiteralPath $verdictPath -Encoding UTF8
Write-Output "Native AutoCAD gate PASS: $verdictPath"
