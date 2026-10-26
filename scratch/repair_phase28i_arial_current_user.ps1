param(
    [Parameter(Mandatory=$true)][string]$EvidenceDir,
    [Parameter(Mandatory=$true)][switch]$ApprovedCurrentUserOnly
)
$ErrorActionPreference = 'Stop'
if (-not $ApprovedCurrentUserOnly) { throw 'Explicit current-user repair approval is required' }
$root = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$output = [IO.Path]::GetFullPath($EvidenceDir, $root)
$scratch = [IO.Path]::GetFullPath((Join-Path $root 'scratch')) + [IO.Path]::DirectorySeparatorChar
if (-not $output.StartsWith($scratch, [StringComparison]::OrdinalIgnoreCase) -or (Test-Path -LiteralPath $output)) {
    throw 'Choose a fresh evidence directory inside the canonical scratch folder'
}
$font = [IO.Path]::GetFullPath((Join-Path $env:WINDIR 'Fonts\arial.ttf'))
if (-not (Test-Path -LiteralPath $font -PathType Leaf)) { throw 'Existing Arial Regular file is absent' }
$fontHash = (Get-FileHash -LiteralPath $font -Algorithm SHA256).Hash.ToLowerInvariant()
if ($fontHash -ne 'b3658eadae55e682b5f69eb64c439c1ecc8f196c0bb8d4756d145d13bc86476a') {
    throw 'Arial file differs from the inspected existing Regular source; inspect before proceeding'
}
$keyName = 'Software\Microsoft\Windows NT\CurrentVersion\Fonts'
$valueName = 'Arial (TrueType)'
function Read-FontKey([Microsoft.Win32.RegistryKey]$Hive) {
    $key = $Hive.OpenSubKey($keyName)
    if ($null -eq $key) { return [PSCustomObject]@{Exists=$false;Values=@()} }
    try {
        $values = @(foreach ($name in ($key.GetValueNames() | Sort-Object)) {
            [PSCustomObject]@{Name=$name;Kind=[string]$key.GetValueKind($name);Value=$key.GetValue($name)}
        })
        return [PSCustomObject]@{Exists=$true;Values=$values}
    } finally { $key.Close() }
}
$userBefore = Read-FontKey ([Microsoft.Win32.Registry]::CurrentUser)
$machineBefore = Read-FontKey ([Microsoft.Win32.Registry]::LocalMachine)
$prior = @($userBefore.Values | Where-Object { $_.Name -ceq $valueName })
if ($prior.Count -gt 0) { throw 'Arial Regular user entry already exists; do not overwrite it' }
New-Item -ItemType Directory -Path $output | Out-Null
$before = [PSCustomObject]@{
    Scope='APPROVED_CURRENT_USER_ONLY_NOT_SYSTEM_FONT_FILE_REPLACEMENT'
    Utc=[DateTime]::UtcNow.ToString('o'); User=[Security.Principal.WindowsIdentity]::GetCurrent().Name
    Key=$keyName; ValueName=$valueName; Font=$font; FontSha256=$fontHash
    UserBefore=$userBefore; MachineBefore=$machineBefore
    Rollback='Remove ONLY this newly created HKCU Arial (TrueType) value after checking its current value matches Font; do not import/replace other font values.'
}
$before | ConvertTo-Json -Depth 20 | Set-Content -LiteralPath (Join-Path $output 'before.json') -Encoding utf8
if ($userBefore.Exists) {
    & reg.exe export "HKCU\$keyName" (Join-Path $output 'current-user-fonts-before.reg')
    if ($LASTEXITCODE -ne 0) { throw 'Current-user font registry backup failed; no mutation performed' }
}
Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public static class Phase28IUserFontResource {
    [DllImport("gdi32.dll", CharSet=CharSet.Unicode, EntryPoint="AddFontResourceExW")]
    public static extern int Add(string name, uint flags, IntPtr reserved);
    [DllImport("gdi32.dll", CharSet=CharSet.Unicode, EntryPoint="RemoveFontResourceExW")]
    [return: MarshalAs(UnmanagedType.Bool)]
    public static extern bool Remove(string name, uint flags, IntPtr reserved);
    [DllImport("user32.dll", SetLastError=true, EntryPoint="SendMessageTimeoutW")]
    public static extern IntPtr Notify(IntPtr window, uint message, UIntPtr wParam, IntPtr lParam,
                                      uint flags, uint timeout, out UIntPtr result);
}
'@
$added = 0
$written = $false
try {
    $key = [Microsoft.Win32.Registry]::CurrentUser.CreateSubKey($keyName, $true)
    try {
        if ($key.GetValueNames() -contains $valueName) { throw 'User Arial entry changed after backup' }
        $key.SetValue($valueName, $font, [Microsoft.Win32.RegistryValueKind]::String)
        $written = $true
    } finally { $key.Close() }
    $added = [Phase28IUserFontResource]::Add($font, 0, [IntPtr]::Zero)
    if ($added -le 0) { throw 'AddFontResourceExW failed to load the existing Arial Regular file' }
    [UIntPtr]$result = [UIntPtr]::Zero
    $notified = [Phase28IUserFontResource]::Notify([IntPtr]0xffff, 0x001d, [UIntPtr]::Zero,
        [IntPtr]::Zero, 0x0002, 5000, [ref]$result)
    if ($notified -eq [IntPtr]::Zero) { throw 'WM_FONTCHANGE broadcast failed or timed out' }
    $after = Read-FontKey ([Microsoft.Win32.Registry]::CurrentUser)
    $machineAfter = Read-FontKey ([Microsoft.Win32.Registry]::LocalMachine)
    if (($machineBefore | ConvertTo-Json -Depth 20 -Compress) -cne ($machineAfter | ConvertTo-Json -Depth 20 -Compress)) {
        throw 'HKLM font registry changed externally during repair; inspect before native acceptance'
    }
    if ((Get-FileHash -LiteralPath $font -Algorithm SHA256).Hash.ToLowerInvariant() -cne $fontHash) {
        throw 'System font file changed during repair'
    }
    $retained = @($after.Values | Where-Object { $_.Name -cne $valueName })
    if ((ConvertTo-Json -InputObject $retained -Depth 20 -Compress) -cne
        (ConvertTo-Json -InputObject @($userBefore.Values) -Depth 20 -Compress)) {
        throw 'Other user font values changed during repair'
    }
    [PSCustomObject]@{Scope=$before.Scope;Utc=[DateTime]::UtcNow.ToString('o');AddedFontResources=$added
        UserAfter=$after;MachineFontKeyUnchanged=$true;SystemArialFileUnchanged=$true
        FontSha256=$fontHash;NativeVerdict='NEEDS_FRESH_AUTOCAD_PROOF'} |
        ConvertTo-Json -Depth 20 | Set-Content -LiteralPath (Join-Path $output 'after.json') -Encoding utf8
    Get-Content -LiteralPath (Join-Path $output 'after.json')
} catch {
    $failure = $_
    if ($written) {
        $key = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey($keyName, $true)
        try {
            if ($key.GetValue($valueName) -cne $font) { throw 'Refuse rollback over a concurrently changed font entry' }
            $key.DeleteValue($valueName, $true)
        } finally { $key.Close() }
    }
    if ($added -gt 0 -and -not [Phase28IUserFontResource]::Remove($font, 0, [IntPtr]::Zero)) {
        throw 'Font repair failed and resource rollback failed; inspect before continuing'
    }
    $failure | Out-String | Set-Content -LiteralPath (Join-Path $output 'failure.log') -Encoding utf8
    throw $failure
}
