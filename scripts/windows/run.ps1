param(
    [ValidateSet('start','dev','status','stop','restart','logs')]
    [string]$Command = 'start'
)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$stateDir = Join-Path $root '.local'
$logsDir = Join-Path $stateDir 'logs'
$stateFile = Join-Path $stateDir 'processes.json'
$apiLog = Join-Path $logsDir 'api.log'
$apiError = Join-Path $logsDir 'api-error.log'
$uiLog = Join-Path $logsDir 'ui.log'
$uiError = Join-Path $logsDir 'ui-error.log'
$apiUrl = 'http://127.0.0.1:8000'
$uiUrl = if ($Command -eq 'dev') { 'http://127.0.0.1:5173' } else { $apiUrl }

# A persistent service inherits its launcher's Windows security token. An
# offline automation token can serve localhost while all provider calls fail.
if ($Command -in @('start', 'dev', 'restart') -and
    [Security.Principal.WindowsIdentity]::GetCurrent().Name -match '\\CodexSandboxOffline$') {
    throw 'Start tools\run.exe from your normal Windows account. This offline automation account cannot run live external providers.'
}

function Get-Health([string]$Url) {
    try { return Invoke-RestMethod -Uri $Url -TimeoutSec 3 }
    catch { return $null }
}

function Read-State {
    if (Test-Path $stateFile) { return Get-Content $stateFile -Raw | ConvertFrom-Json }
    return $null
}

function Save-State($ApiProcess, $UiProcess) {
    New-Item -ItemType Directory -Force -Path $stateDir | Out-Null
    $state = @{ ApiPid = $ApiProcess.Id; Workspace = $root;
       ApiStartedUtc = $ApiProcess.StartTime.ToUniversalTime().ToString('o');
       ApiExecutable = $ApiProcess.Path }
    if ($UiProcess) {
        $state.UiPid = $UiProcess.Id
        $state.UiStartedUtc = $UiProcess.StartTime.ToUniversalTime().ToString('o')
        $state.UiExecutable = $UiProcess.Path
    }
    $state |
      ConvertTo-Json | Set-Content -LiteralPath $stateFile -Encoding utf8
}

function Stop-Tracked([int]$Id, [string]$ExpectedExecutable, [string]$ExpectedStart) {
    $processInfo = Get-Process -Id $Id -ErrorAction SilentlyContinue
    if (-not $processInfo) { return }
    $actualStart = $processInfo.StartTime.ToUniversalTime().ToString('o')
    if (-not $processInfo.Path -or
        -not $processInfo.Path.Equals($ExpectedExecutable, [StringComparison]::OrdinalIgnoreCase) -or
        $actualStart -ne $ExpectedStart) {
        Write-Warning "PID $Id no longer matches this workspace; leaving it untouched."
        return
    }
    try {
        Stop-Process -Id $Id -Force -ErrorAction Stop
        if (-not $processInfo.WaitForExit(5000)) {
            throw 'The tracked process did not exit.'
        }
    } catch {
        throw 'Could not stop the tracked ClearReport process. Use the launcher from the Windows account that started it; process tracking has been retained.'
    }
}

function Stop-App {
    $state = Read-State
    if ($state) {
        if ($state.UiPid) { Stop-Tracked ([int]$state.UiPid) $state.UiExecutable $state.UiStartedUtc }
        Stop-Tracked ([int]$state.ApiPid) $state.ApiExecutable $state.ApiStartedUtc
        Remove-Item -LiteralPath $stateFile -Force -ErrorAction SilentlyContinue
    }
    Write-Host 'ClearReport stop requested. Only tracked workspace processes were targeted.'
}

function Show-Status {
    $live = Get-Health "$apiUrl/api/v1/health/live"
    $ready = Get-Health "$apiUrl/api/v1/health/ready"
    if ($live) { Write-Host "API: phase $($live.phase), provider_mode=$($live.provider_mode), synthetic_only=$($live.synthetic_only)" }
    else { Write-Host 'API: stopped or unavailable' }
    if ($ready) { Write-Host "MongoDB/schema: $($ready.status)" }
    else { Write-Host 'MongoDB/schema: not ready' }
    try {
        $null = Invoke-WebRequest -UseBasicParsing -Uri $uiUrl -TimeoutSec 3
        Write-Host "Frontend: $uiUrl available"
    } catch { Write-Host 'Frontend: stopped or unavailable' }
}

switch ($Command) {
    'status' { Show-Status; exit 0 }
    'logs' {
        foreach ($path in @($apiLog,$apiError,$uiLog,$uiError)) {
            if (Test-Path $path) { Write-Host "--- $path"; Get-Content $path -Tail 50 }
        }
        exit 0
    }
    'stop' { Stop-App; exit 0 }
    'restart' { Stop-App }
}

$live = Get-Health "$apiUrl/api/v1/health/live"
if ($live -and $live.phase -eq 6 -and $live.synthetic_only -eq $true) {
    try {
        $null = Invoke-WebRequest -UseBasicParsing -Uri $uiUrl -TimeoutSec 3
    } catch { throw 'The Phase 6 API is running but the frontend port is occupied or unavailable.' }
    if (Read-State) {
        Write-Host "ClearReport is already running: $uiUrl"
        Show-Status
        exit 0
    }
    throw 'ClearReport is already running outside run.exe. Stop its verified project processes, then run this launcher to enable stop/restart management.'
}
if ($live) { throw 'Port 8000 serves a different or older API. Stop it manually after confirming its owner, then retry.' }

$venvPython = Join-Path $root '.venv\Scripts\python.exe'
$vite = Join-Path $root 'frontend\node_modules\vite\bin\vite.js'
if (-not (Test-Path $venvPython) -or -not (Test-Path (Join-Path $root '.env'))) {
    throw 'Setup is incomplete. Run tools\setup.exe first.'
}
if ($Command -ne 'dev' -and -not (Test-Path (Join-Path $root 'frontend\dist\index.html'))) {
    throw 'The frontend build is missing. Run tools\setup.exe to install and build it.'
}
$mongo = Get-Service -Name MongoDB -ErrorAction SilentlyContinue
if (-not $mongo -or $mongo.Status -ne 'Running') { throw 'Start the existing MongoDB service, then retry.' }

New-Item -ItemType Directory -Force -Path $logsDir | Out-Null
$env:LOCAL_WORKER_ENABLED = 'true'
$env:SERVE_FRONTEND = if ($Command -eq 'dev') { 'false' } else { 'true' }
$env:ALLOWED_ORIGINS = if ($Command -eq 'dev') {
    '["http://127.0.0.1:5173","http://localhost:5173"]'
} else { '["http://127.0.0.1:8000","http://localhost:8000"]' }
$apiProcess = Start-Process -FilePath $venvPython -ArgumentList @(
    '-m','uvicorn','app.main:create_app','--factory','--host','127.0.0.1',
    '--port','8000','--no-access-log'
) -WorkingDirectory (Join-Path $root 'backend') -RedirectStandardOutput $apiLog `
  -RedirectStandardError $apiError -WindowStyle Hidden -PassThru
$uiProcess = $null
if ($Command -eq 'dev') {
    $node = (Get-Command node.exe -ErrorAction Stop).Source
    $uiProcess = Start-Process -FilePath $node -ArgumentList @('"' + $vite + '"','--host','127.0.0.1') `
      -WorkingDirectory (Join-Path $root 'frontend') -RedirectStandardOutput $uiLog `
      -RedirectStandardError $uiError -WindowStyle Hidden -PassThru
}

Save-State $apiProcess $uiProcess

$ready = $false
for ($attempt = 0; $attempt -lt 30; $attempt++) {
    $live = Get-Health "$apiUrl/api/v1/health/live"
    $mongoReady = Get-Health "$apiUrl/api/v1/health/ready"
    if ($live -and $live.phase -eq 6 -and $mongoReady -and $mongoReady.status -eq 'ready') {
        try {
            $null = Invoke-WebRequest -UseBasicParsing -Uri $uiUrl -TimeoutSec 2
            $ready = $true
            break
        } catch { }
    }
    Start-Sleep -Seconds 1
}
if (-not $ready) {
    Stop-App
    Show-Status
    throw "Startup did not become ready. Inspect run.exe logs."
}
Write-Host 'ClearReport private runtime is running with synthetic records only.' -ForegroundColor Green
Write-Host "Open $uiUrl"
Write-Host 'API readiness and existing MongoDB: ready.'
Write-Host 'Maintenance: run.exe status | stop | restart | logs'
Write-Host 'Local upload processing is enabled. External provider status is shown in Privacy & settings.'
