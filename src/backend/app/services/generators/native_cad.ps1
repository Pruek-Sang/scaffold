param([Parameter(Mandatory=$true)][string]$Source,[Parameter(Mandatory=$true)][string]$Destination,[string]$Core='C:\Program Files\Autodesk\AutoCAD 2026\accoreconsole.exe')
$ErrorActionPreference='Stop'
if(!(Test-Path -LiteralPath $Core -PathType Leaf)){throw 'AutoCAD Core Console is unavailable'}
if(Test-Path -LiteralPath $Destination){throw 'Choose a fresh local directory'}
if($Destination -notmatch '^[A-Za-z]:[\\/][a-zA-Z0-9_./\\-]+$' -or $Destination.Contains('..')){throw 'A simple local work path is required'}
$dir=(New-Item -ItemType Directory -Path $Destination).FullName
$zip=[IO.Compression.ZipFile]::OpenRead((Resolve-Path -LiteralPath $Source).Path)
try{
 $rd=[IO.StreamReader]::new($zip.GetEntry("proofs/drawing_set_model.json").Open())
 $run=($rd.ReadToEnd() |ConvertFrom-Json -Depth 100).lineage.design_run_id
 $rd.Dispose()
 if(!$run){throw 'Run is missing'}
 foreach($e in $zip.Entries){
  if($e.Name -match '^(A-ARCH|S-STRUCTURAL-PRELIM|P-SANITARY|E-ELECTRICAL|P-SITE|M-COOLING|E-NETWORK-F[0-9]+|floor-[0-9]+)\.dxf$'){
   [IO.Compression.ZipFileExtensions]::ExtractToFile($e,(Join-Path $dir $e.Name))
  }
 }
 if(@($zip.Entries |Where-Object Name -like '*.dxf').Count -ne @(Get-ChildItem $dir -Filter '*.dxf').Count){throw 'DXF inventory mismatch'}
}finally{$zip.Dispose()}
function Invoke-LocalCadFile([string]$InputFile,[string]$ScriptFile){
 $start=[Diagnostics.ProcessStartInfo]::new()
 $start.FileName=$Core
 $start.WorkingDirectory=$dir
 $start.UseShellExecute=$false
 $start.CreateNoWindow=$true
 $start.RedirectStandardOutput=$true
 $start.RedirectStandardError=$true
 $start.StandardOutputEncoding=[Text.Encoding]::Unicode
 $start.StandardErrorEncoding=[Text.Encoding]::Unicode
 foreach($arg in ('/i',$InputFile,'/s',$ScriptFile,'/l','en-US')){[void]$start.ArgumentList.Add($arg)}
 $proc=[Diagnostics.Process]::Start($start)
 $out=$proc.StandardOutput.ReadToEndAsync()
 $err=$proc.StandardError.ReadToEndAsync()
 if(!$proc.WaitForExit(120000)){ $proc.Kill();throw 'Local converter timed out' }
 $msg=$out.GetAwaiter().GetResult()+$err.GetAwaiter().GetResult()
 $notes=@($msg -split '\r?\n'|Where-Object {$_ -match 'Total errors found|licen[cs]e|invalid drawing|fatal error|unhandled exception|cannot find the specified drawing|AutoCAD Core Engine Console|INSUNITS =|drawing units' -and $_ -notmatch '(?i)token|password|key=|https?://'}|ForEach-Object {$_.Trim()})
 $notes |Set-Content -LiteralPath "$ScriptFile.audit.txt" -Encoding utf8NoBOM
 if($proc.ExitCode -ne 0 -or $msg -notmatch 'AutoCAD Core Engine Console' -or $msg -notmatch 'Total errors found\s+0\s+fixed\s+0' -or $msg -match '(?i)fatal error|unhandled exception|cannot find the specified drawing|invalid drawing'){
  throw "Native audit failed for $InputFile, exit $($proc.ExitCode)"
 }
}
$rows=@()
$files=Get-ChildItem -LiteralPath $dir -Filter '*.dxf' -File |Sort-Object @{Expression={if($_.BaseName -eq 'floor-1'){0}else{1}}},Name
foreach($f in $files){
 $target=Join-Path $dir ($f.BaseName+'.dwg')
 $open=$f.FullName+'.scr'
 $reopen=$target+'.scr'
 @('_.FILEDIA','0','_.CMDDIA','0','_.AUDIT','_N','_.SAVEAS','2018',$target.Replace('\','/'),'_.QUIT','_Y')|Set-Content $open -Encoding ascii
 @('_.FILEDIA','0','_.CMDDIA','0','_.AUDIT','_N','_.QUIT','_Y')|Set-Content $reopen -Encoding ascii
 Invoke-LocalCadFile $f.FullName $open
 if(!(Test-Path $target) -or (Get-Item $target).Length -lt 1024){throw 'No DWG written'}
 $format=[Text.Encoding]::ASCII.GetString((Get-Content -LiteralPath $target -AsByteStream -TotalCount 6))
 if($format -ne 'AC1032'){throw "Unexpected format $format"}
 Invoke-LocalCadFile $target $reopen
 $rows+=[ordered]@{run=$run;file=$f.BaseName;format=$format;source_sha256=(Get-FileHash $f.FullName).Hash;dwg_sha256=(Get-FileHash $target).Hash;open_audit_errors=0;reopen_audit_errors=0}
 $rows|ConvertTo-Json -AsArray|Set-Content -LiteralPath "$dir/trace.json" -Encoding utf8NoBOM
 Write-Output "$($f.Name) -> $format OK"
}
if($rows.Count -lt 5){throw 'Incomplete native set'}
