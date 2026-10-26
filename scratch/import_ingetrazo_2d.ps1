$ErrorActionPreference = 'Stop'
$repo = Split-Path $PSScriptRoot -Parent
$upstream = Join-Path $PSScriptRoot 'upstream-ingetrazo-20261004'
$destination = Join-Path $repo 'src/shared/third_party/ingetrazo_2d/upstream'
$pinnedCommit = '6be29fe437a7cd992d4e079f71720821b25216b9'
if (-not (Test-Path -LiteralPath $upstream)) {
    & git clone --no-checkout https://github.com/ingelibre/ingetrazo $upstream
    if ($LASTEXITCODE -ne 0) { throw 'Upstream clone failed' }
    & git -C $upstream checkout --detach $pinnedCommit
    if ($LASTEXITCODE -ne 0) { throw 'Pinned upstream checkout failed' }
}
$commit = (& git -C $upstream rev-parse HEAD).Trim()
if ($commit -ne $pinnedCommit) { throw 'Review and update the pinned commit before refreshing' }
$files = @(& git -C $upstream ls-files)
$entry = @(
    'core/composition.py', 'core/dimension.py', 'core/textlabel.py', 'core/hlr.py',
    'core/guide.py', 'core/units.py', 'core/snap.py', 'core/section.py',
    'tools/arc.py', 'tools/circle.py', 'tools/line.py', 'tools/rectangle.py',
    'tools/rotated_rectangle.py', 'tools/freehand.py', 'tools/dimension.py',
    'tools/text.py', 'tools/tape.py', 'tools/offset.py', 'tools/image.py',
    'tools/select.py', 'tools/eraser.py', 'tools/move.py', 'tools/rotate.py',
    'tools/scale.py', 'tools/protractor.py', 'tools/base.py',
    'formats/dxf_in.py', 'formats/dxf_out.py', 'formats/dwg_bridge.py',
    'views/composer.py', 'views/sheet_tabs.py'
)
$shared = @('core/__init__.py','core/i18n.py','core/camera.py','core/layers.py',
    'core/style.py','core/saved_views.py','core/geometry.py','core/mesh.py',
    'core/scene.py','core/history.py','core/axes.py','core/paths.py',
    'core/group.py','core/select_ops.py','core/edits.py','core/arrangement.py',
    'core/topology.py','core/triangulate.py','core/offset.py','core/image_plane.py',
    'core/materials.py','core/texture.py','core/orient.py','core/pieces.py',
    'core/finish.py','core/parts.py','core/insert.py','core/paths.py',
    'views/__init__.py','views/color_dialog.py','views/filedialogs.py',
    'views/viewport.py','views/main_window.py','views/tray.py','views/profile_panel.py',
    'views/fold_section.py','views/status_hints.py','views/tooltips.py',
    'views/icons.py','views/prompts.py','views/theme.py','tools/__init__.py',
    'formats/__init__.py','styles/__init__.py','tests/conftest.py',
    'formats/igz.py','views/shortcuts.py')
$records = foreach ($relative in $files) {
    $category = 'DEFERRED_OUTSIDE_2D_SCOPE'
    $reason = '3D application or unrelated upstream capability; not imported'
    if ($relative -in $entry) { $category = '2D_SOURCE'; $reason = 'Sheet drafting, annotation, primitive editing or CAD exchange' }
    elseif ($relative -in $shared) { $category = 'SHARED_REFERENCE'; $reason = 'Shared model/Qt support for studying 2D; mixed 3D dependencies are not activated' }
    elseif ($relative -notmatch '^tests/test_text3d' -and $relative -match '^tests/test_(composer|composition|cota|dimension|drawing_tools|dxf|dwg_bridge|export_view_dxf|hlr|guide|line_|rectangle|rotated_rectangle|offset|tape|units|model_units|new_document_units|vcb_units|snap|snapped_plane|text|arc|annotation_depth_occlusion|igz_sheets_forward_compat|north_angle|sheet_)') {
        $category = '2D_TEST_REFERENCE'; $reason = 'Upstream drafting, paper, annotation, scale or drawing regression'
    }
    elseif ($relative -match '^examples/.+\.pdf$') { $category = '2D_PUBLISHED_SHEET'; $reason = 'All upstream example PDF drawing sheets; underlying 3D models deferred' }
    elseif ($relative -in @('LICENSE','AUTHORS','README.md','requirements.txt','pytest.ini','CONTRIBUTING.md','docs/composer-plan.md','docs/architecture.md','examples/README.md','docs/images/laminas.jpeg','docs/development.md','docs/plugins.md','CHANGELOG.md')) {
        $category = 'ATTRIBUTION_AND_DOCUMENTATION'; $reason = 'License, provenance, configuration and drafting architecture'
    }
    elseif ($relative -match '^(i18n/|resources/icons/|resources/fonts/|resources/styles/)') {
        $category = '2D_UI_RESOURCE'; $reason = 'Paper/editor icons, font hooks, styles and translations'
    }
    $record = [ordered]@{path=$relative; category=$category; reason=$reason; imported=($category -ne 'DEFERRED_OUTSIDE_2D_SCOPE')}
    $target = Join-Path $destination $relative
    if (-not $record.imported -and (Test-Path -LiteralPath $target)) {
        # Remove only a previously imported, byte-identical upstream file.
        $oldManifestPath = Join-Path (Split-Path $destination -Parent) 'UPSTREAM_MANIFEST.json'
        $oldManifest = Get-Content -LiteralPath $oldManifestPath -Raw | ConvertFrom-Json
        $old = $oldManifest.files | Where-Object { $_.path -eq $relative -and $_.imported }
        if (-not $old -or (Get-FileHash -LiteralPath $target -Algorithm SHA256).Hash.ToLowerInvariant() -ne $old.sha256) {
            throw "Refusing to remove unverified local reference: $relative"
        }
        Remove-Item -LiteralPath $target
    }
    if ($record.imported) {
        $source = Join-Path $upstream $relative
        $target = Join-Path $destination $relative
        New-Item -ItemType Directory -Force -Path (Split-Path $target -Parent) | Out-Null
        Copy-Item -LiteralPath $source -Destination $target
        $record.sha256 = (Get-FileHash -LiteralPath $source -Algorithm SHA256).Hash.ToLowerInvariant()
        if ((Get-FileHash -LiteralPath $target -Algorithm SHA256).Hash.ToLowerInvariant() -ne $record.sha256) { throw "Copy hash mismatch: $relative" }
        $record.bytes = (Get-Item -LiteralPath $source).Length
    }
    [pscustomobject]$record
}
$manifest = [ordered]@{version=1; repository='https://github.com/ingelibre/ingetrazo'; upstream_commit=$commit;
    captured_date='2026-10-04'; license='GPL-3.0-or-later'; runtime_integration=$false;
    scope='2D source/reference snapshot, shared support identified; 3D models and exporters deferred';
    upstream_file_count=$files.Count; imported_file_count=@($records | Where-Object imported).Count; files=@($records)}
$path = Join-Path (Split-Path $destination -Parent) 'UPSTREAM_MANIFEST.json'
$manifest | ConvertTo-Json -Depth 7 | Set-Content -LiteralPath $path -Encoding utf8
$records | Group-Object category | Select-Object Name,Count | Format-Table
Write-Output "Pinned upstream: $commit"
