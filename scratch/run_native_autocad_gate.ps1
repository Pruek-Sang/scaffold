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

function Invoke-AutoCadScript(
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

function Invoke-NativeDrawingRoundTrip(
    [string]$SourceDrawing,
    [string]$Prefix,
    [string]$StageLabel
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
        "_.QUIT", "_Y"
    ) | Set-Content -LiteralPath $reopenScriptPath -Encoding ASCII

    Invoke-AutoCadScript $SourceDrawing $openScriptPath $openLogPath $openErrorPath
    $openText = Assert-CleanAudit $openLogPath "$StageLabel DXF open/AUDIT/save"
    if (-not (Test-Path -LiteralPath $dwgPath) -or (Get-Item -LiteralPath $dwgPath).Length -le 1024) {
        throw "AutoCAD did not create a usable DWG for $StageLabel."
    }

    Invoke-AutoCadScript $dwgPath $reopenScriptPath $reopenLogPath $reopenErrorPath
    $null = Assert-CleanAudit $reopenLogPath "$StageLabel DWG reopen/AUDIT"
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
    [string]$Prefix,
    [string[]]$LayoutNames,
    [bool]$RenderLayoutImages
) {
    $ExpectedLayoutCount = @($LayoutNames).Count
    if ($ExpectedLayoutCount -lt 1) {
        throw "$Prefix has no contracted paper-space layouts to plot."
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

    $pdfCommandPath = $pdfPath.Replace("\", "/")
    @(
        "_.FILEDIA", "0",
        "_.CMDDIA", "0",
        "_.-LAYOUT", "_Set", $FirstLayoutName,
        "_.-EXPORT", "_PDF", "_All", $pdfCommandPath,
        "_.QUIT", "_Y"
    ) | Set-Content -LiteralPath $plotScriptPath -Encoding ASCII

    Invoke-AutoCadScript $SourceDrawing $plotScriptPath $plotLogPath $plotErrorPath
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
        pdf_file = [System.IO.Path]::GetFileName($pdfPath)
        pdf_sha256 = Get-Sha256 $pdfPath
        pdf_byte_size = (Get-Item -LiteralPath $pdfPath).Length
        page_count = $pageCount
        expected_layout_count = $ExpectedLayoutCount
        first_layout = $FirstLayoutName
        plot_log = [System.IO.Path]::GetFileName($plotLogPath)
        plot_log_sha256 = Get-Sha256 $plotLogPath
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
    if (Test-Path -LiteralPath $sourceDir) {
        Remove-Item -LiteralPath $sourceDir -Recurse -Force
    }
    Expand-Archive -LiteralPath $package.FullName -DestinationPath $sourceDir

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
        $nativeProof = Invoke-NativeDrawingRoundTrip `
            -SourceDrawing $sourceDxf `
            -Prefix "$slug-$disciplineSlug" `
            -StageLabel "$packageKey $disciplineName"
        $expectedLayoutCount = @($disciplineEntry.sheets).Count
        if ([int]$disciplineEntry.sheet_count -ne $expectedLayoutCount) {
            throw "$packageKey $relativeDxf sheet_count disagrees with its sheet contract."
        }
        $plotProof = Invoke-NativeDrawingPlot `
            -SourceDrawing $sourceDxf `
            -Prefix "$slug-$disciplineSlug" `
            -LayoutNames @($disciplineEntry.sheets | ForEach-Object { [string]$_.sheet_id }) `
            -RenderLayoutImages ($packageKey -eq "canonical")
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
            name = "native.$slug.$disciplineSlug.plot-all-contracted-layouts"
            passed = $true
            expected = $expectedLayoutCount
            actual = $plotProof.page_count
        })
        $artifacts["$slug-$disciplineSlug"] = [ordered]@{
            source_dxf_sha256 = $disciplineProof.source_dxf_sha256
            output_dwg = $disciplineProof.output_dwg
            output_dwg_sha256 = $disciplineProof.output_dwg_sha256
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
