param([switch]$RegenerateFonts)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$monitorRoot = $PSScriptRoot
$monitorPython = Join-Path $monitorRoot '.venv\Scripts\python.exe'
function Check-Exit([string]$step) { if ($LASTEXITCODE -ne 0) { throw "$step failed (exit $LASTEXITCODE)" } }
Push-Location -LiteralPath $monitorRoot
try {
    if (-not (Test-Path -LiteralPath $monitorPython)) {
        if (Get-Command py -ErrorAction SilentlyContinue) { & py -3 -m venv (Join-Path $monitorRoot '.venv') }
        else { & python -m venv (Join-Path $monitorRoot '.venv') }
        Check-Exit 'Python environment'
    }
    & $monitorPython -m pip install -r requirements.txt
    Check-Exit 'Dependencies'
    if ($RegenerateFonts) {
        & $monitorPython -m pip install -r requirements-build.txt
        Check-Exit 'Font dependencies'
        & $monitorPython tools/build_fonts.py
        Check-Exit 'Font generation'
    }
    & $monitorPython -m unittest discover -s tests -v
    Check-Exit 'Python tests'
    & $monitorPython -m platformio run --project-dir firmware
    Check-Exit 'Firmware build'
    $monitorPrebuilt = Join-Path $monitorRoot 'prebuilt\firmware'
    New-Item -ItemType Directory -Path $monitorPrebuilt -Force | Out-Null
    foreach ($monitorName in @('firmware.bin','bootloader.bin','partitions.bin')) {
        Copy-Item -LiteralPath (Join-Path $monitorRoot ('firmware\.pio\build\esp32-2432s028r\' + $monitorName)) -Destination $monitorPrebuilt -Force
    }
    $monitorCoreDir = if ($env:PLATFORMIO_CORE_DIR) { $env:PLATFORMIO_CORE_DIR } else { Join-Path $env:USERPROFILE '.platformio' }
    Copy-Item -LiteralPath (Join-Path $monitorCoreDir 'packages\framework-arduinoespressif32\tools\partitions\boot_app0.bin') -Destination $monitorPrebuilt -Force
    & dotnet publish sensors/CpuSensors.csproj -c Release -r win-x64 --self-contained true -o sensors/bin-published
    Check-Exit 'Self-contained hidden CPU sensor'
    & $monitorPython tools/package_release.py
    Check-Exit 'Release package'
} finally { Pop-Location }
