param([ValidateRange(1,65535)][int]$Port = 8000)
$ErrorActionPreference = 'Stop'
Push-Location -LiteralPath $PSScriptRoot
try {
    $venvPython = Join-Path $PSScriptRoot '.venv/Scripts/python.exe'
    if (-not (Test-Path -LiteralPath $venvPython)) { throw 'Run setup.ps1 first.' }
    & $venvPython manage.py runserver "127.0.0.1:$Port"
    if ($LASTEXITCODE) { exit $LASTEXITCODE }
} finally {
    Pop-Location
}

