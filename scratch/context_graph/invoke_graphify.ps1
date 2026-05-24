$ErrorActionPreference = "Stop"

$GraphifyArgs = $args
$env:PYTHONIOENCODING = "utf-8"
$PathCommand = Get-Command graphify -ErrorAction SilentlyContinue
$UserGraphify = Join-Path $env:APPDATA "Python\Python311\Scripts\graphify.exe"

if ($PathCommand) {
    & $PathCommand.Source @GraphifyArgs
    exit $LASTEXITCODE
}

if (Test-Path $UserGraphify) {
    & $UserGraphify @GraphifyArgs
    exit $LASTEXITCODE
}

try {
    py -3 -c "import graphify" 2>$null
    if ($LASTEXITCODE -eq 0) {
        py -3 -m graphify @GraphifyArgs
        exit $LASTEXITCODE
    }
}
catch {
    # Fall through to the installation hint below.
}

throw "graphify is not installed. Run: py -3 -m pip install --user --upgrade graphifyy"
