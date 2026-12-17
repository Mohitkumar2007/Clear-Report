$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$audioPath = Join-Path $root '.local\synthetic-live-test.wav'
if (Test-Path -LiteralPath $audioPath) {
    throw 'Synthetic test WAV already exists. Remove it before generating this test-owned clip.'
}
$speaker = $null
try {
    New-Item -ItemType Directory -Path (Join-Path $root '.local') -Force | Out-Null
    Add-Type -AssemblyName System.Speech
    $speaker = New-Object System.Speech.Synthesis.SpeechSynthesizer
    $format = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(
        16000, [System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen,
        [System.Speech.AudioFormat.AudioChannel]::Mono)
    $speaker.SetOutputToWaveFile($audioPath, $format)
    $speaker.Speak('This is a synthetic voice test. The example glucose value is seven point two.')
    $speaker.Dispose()
    $speaker = $null
    Set-Location (Join-Path $root 'backend')
    & (Join-Path $root '.venv\Scripts\python.exe') (Join-Path $root 'backend\scripts\live_synthetic_smoke.py')
    $testExitCode = $LASTEXITCODE
} finally {
    if ($speaker) { $speaker.Dispose() }
    if (Test-Path -LiteralPath $audioPath) { Remove-Item -LiteralPath $audioPath -Force }
}
exit $testExitCode
