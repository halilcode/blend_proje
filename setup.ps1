param(
    [ValidateSet('fresh', 'restore')][string]$Mode = 'fresh',
    [switch]$Demo,
    [string]$PythonExe = 'python'
)
$ErrorActionPreference = 'Stop'
if ($Demo -and $Mode -eq 'restore') { throw 'Demo is available only for a fresh database.' }
Push-Location -LiteralPath $PSScriptRoot
try {
    Get-Command $PythonExe -ErrorAction Stop | Out-Null
    & $PythonExe -c "import sys; raise SystemExit(0 if sys.version_info >= (3,12) else 'Install Python 3.12 or newer first.')"
    if ($LASTEXITCODE) { exit $LASTEXITCODE }
    $venvPython = Join-Path $PSScriptRoot '.venv/Scripts/python.exe'
    if (-not (Test-Path -LiteralPath $venvPython)) {
        & $PythonExe -m venv .venv
        if ($LASTEXITCODE) { exit $LASTEXITCODE }
    }
    & $venvPython -m pip install -r requirements.txt
    if ($LASTEXITCODE) { exit $LASTEXITCODE }
    $setupArgs = @('scripts/configure_local.py', '--mode', $Mode)
    if ($Demo) { $setupArgs += '--demo' }
    & $venvPython @setupArgs
    if ($LASTEXITCODE) { exit $LASTEXITCODE }
} finally {
    Pop-Location
}

