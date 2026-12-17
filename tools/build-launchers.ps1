$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$compiler = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
if (-not (Test-Path $compiler)) { throw 'Windows .NET Framework C# compiler was not found.' }
$source = Join-Path $PSScriptRoot 'launcher.cs'
foreach ($name in @('setup','run')) {
    & $compiler /nologo /target:exe /optimize+ "/out:$PSScriptRoot\$name.exe" $source
    if ($LASTEXITCODE -ne 0) { throw "Could not compile $name.exe" }
}
Write-Host "Built tools\setup.exe and tools\run.exe for workspace $root"
