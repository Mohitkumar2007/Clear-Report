param()
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
Set-Location $root

function Fail([string]$Message) { throw $Message }

$python = Get-Command python.exe -ErrorAction SilentlyContinue
if (-not $python) { Fail 'Python 3.13 is required. Install it and rerun setup.exe.' }
$pythonVersion = & $python.Source --version 2>&1
if ($pythonVersion -notmatch '^Python 3\.13\.') {
    Fail "Python 3.13 is required; found $pythonVersion. Install Python 3.13 and rerun setup.exe."
}
if (-not (Get-Command node.exe -ErrorAction SilentlyContinue) -or
    -not (Get-Command npm.cmd -ErrorAction SilentlyContinue)) {
    Fail 'Node.js 24 and npm are required. Install them and rerun setup.exe.'
}
$nodeVersion = & node.exe --version
if ($nodeVersion -notmatch '^v24\.') { Fail "Node.js 24 is required; found $nodeVersion." }

$mongo = Get-Service -Name MongoDB -ErrorAction SilentlyContinue
if (-not $mongo -or $mongo.Status -ne 'Running') {
    Fail 'The existing local MongoDB service must be running. Setup will not install or reconfigure MongoDB.'
}

$venvPython = Join-Path $root '.venv\Scripts\python.exe'
if (-not (Test-Path $venvPython)) {
    & $python.Source -m venv (Join-Path $root '.venv')
    if ($LASTEXITCODE -ne 0) { Fail 'Could not create the project virtual environment.' }
}
& $venvPython -m pip install -r (Join-Path $root 'backend\requirements.lock')
if ($LASTEXITCODE -ne 0) { Fail 'Python dependency installation failed.' }
& $venvPython -m pip install --no-deps -e (Join-Path $root 'backend')
if ($LASTEXITCODE -ne 0) { Fail 'ClearReport backend installation failed.' }

Push-Location (Join-Path $root 'frontend')
try {
    & npm.cmd ci
    if ($LASTEXITCODE -ne 0) { Fail 'Frontend dependency installation failed.' }
    & npm.cmd run build
    if ($LASTEXITCODE -ne 0) { Fail 'Frontend production build failed.' }
} finally { Pop-Location }

$envFile = Join-Path $root '.env'
if (-not (Test-Path $envFile)) {
    Copy-Item (Join-Path $root '.env.example') $envFile
    & $venvPython -c "from pathlib import Path; import secrets; p=Path('.env'); t=p.read_text(encoding='utf-8'); p.write_text(t.replace('APP_SECRET=', 'APP_SECRET='+secrets.token_urlsafe(48), 1), encoding='utf-8')"
    if ($LASTEXITCODE -ne 0) { Fail 'Could not initialize the local environment secret.' }
}

& $venvPython -m app.db.inspect
if ($LASTEXITCODE -ne 0) { Fail 'MongoDB inspection failed; see the error above.' }
& $venvPython -m app.db.bootstrap
if ($LASTEXITCODE -ne 0) { Fail 'ClearReport database bootstrap failed.' }

Write-Host ''
Write-Host 'ClearReport local setup finished.' -ForegroundColor Green
Write-Host 'Existing MongoDB was reused; no MongoDB server was installed or changed.'
Write-Host 'Providers remain mocked/disabled and the app remains synthetic-only.'
Write-Host 'Run tools\run.exe to start the prototype.'
