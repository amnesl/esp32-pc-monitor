param([switch]$SkipFlash,[switch]$NoStart,[switch]$NoAutostart,[switch]$SkipSensors,[switch]$BuildFromSource,[switch]$ManualBoot)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$monitorRoot = $PSScriptRoot
$monitorPython = Join-Path $monitorRoot '.venv\Scripts\python.exe'
$monitorPythonw = Join-Path $monitorRoot '.venv\Scripts\pythonw.exe'
$monitorFirmware = Join-Path $monitorRoot 'firmware'
$monitorBinaries = Join-Path $monitorRoot 'prebuilt\firmware'
$env:PIP_DISABLE_PIP_VERSION_CHECK = '1'
function Check-Exit([string]$step) { if ($LASTEXITCODE -ne 0) { throw "$step failed (exit $LASTEXITCODE). No further steps were run." } }
Push-Location -LiteralPath $monitorRoot
try {
    if (-not (Test-Path -LiteralPath $monitorPython)) {
        if (Get-Command py -ErrorAction SilentlyContinue) { & py -3 -m venv (Join-Path $monitorRoot '.venv') }
        else { & python -m venv (Join-Path $monitorRoot '.venv') }
        Check-Exit 'Python environment'
    }
    & $monitorPython -m pip install -r (Join-Path $monitorRoot 'requirements.txt')
    Check-Exit 'Dependencies'
    & $monitorPython -m unittest discover -s tests -v
    Check-Exit 'Python tests'
    & (Join-Path $monitorRoot 'Stop.ps1')
    & $monitorPython -m monitor.control
    Check-Exit 'Stopping the previous collector'
    Start-Sleep -Seconds 2
    if ($BuildFromSource -or -not (Test-Path -LiteralPath (Join-Path $monitorBinaries 'firmware.bin'))) {
        & $monitorPython -m platformio run --project-dir $monitorFirmware
        Check-Exit 'ESP32 firmware build'
        $monitorBinaries = Join-Path $monitorFirmware '.pio\build\esp32-2432s028r'
        $monitorCoreDir = if ($env:PLATFORMIO_CORE_DIR) { $env:PLATFORMIO_CORE_DIR } else { Join-Path $env:USERPROFILE '.platformio' }
        Copy-Item -LiteralPath (Join-Path $monitorCoreDir 'packages\framework-arduinoespressif32\tools\partitions\boot_app0.bin') -Destination (Join-Path $monitorBinaries 'boot_app0.bin') -Force
    }
    if (-not $SkipSensors -and ($BuildFromSource -or -not (Test-Path -LiteralPath (Join-Path $monitorRoot 'sensors\bin-published\CpuSensors.exe')))) {
        if (-not (Get-Command dotnet -ErrorAction SilentlyContinue)) { throw '.NET SDK 9 or 10 is required for CPU temperature. Install it or use -SkipSensors.' }
        & dotnet publish (Join-Path $monitorRoot 'sensors\CpuSensors.csproj') -c Release -o (Join-Path $monitorRoot 'sensors\bin-published')
        Check-Exit 'CPU sensor helper build'
    }
    if (-not $SkipFlash) {
        $monitorConfig = Get-Content -LiteralPath (Join-Path $monitorRoot 'config.json') -Raw | ConvertFrom-Json
        $monitorBefore = if ($ManualBoot) { 'no_reset' } else { 'default_reset' }
        $monitorSavedPreference = $ErrorActionPreference
        $ErrorActionPreference = 'Continue'
        try {
            $monitorFlashInfo = & $monitorPython -m esptool --chip esp32 --port $monitorConfig.port --before $monitorBefore --after no_reset flash_id 2>&1
            $monitorFlashCode = $LASTEXITCODE
        } finally { $ErrorActionPreference = $monitorSavedPreference }
        $monitorFlashInfo | Write-Output
        if ($monitorFlashCode -ne 0) {
            Write-Host 'Manual boot required: hold BOOT/IO0, tap RESET/EN, release BOOT. Keep USB connected.'
            Read-Host 'Press Enter after the buttons have been released' | Out-Null
            $monitorSavedPreference = $ErrorActionPreference
            $ErrorActionPreference = 'Continue'
            try {
                $monitorFlashInfo = & $monitorPython -m esptool --chip esp32 --port $monitorConfig.port --before no_reset --after no_reset flash_id 2>&1
                $monitorFlashCode = $LASTEXITCODE
            } finally { $ErrorActionPreference = $monitorSavedPreference }
            $monitorFlashInfo | Write-Output
            if ($monitorFlashCode -ne 0) { throw 'ESP32 identification failed. Firmware was not written.' }
        }
        if (($monitorFlashInfo -join "`n") -notmatch 'Detected flash size:\s*4MB') { throw 'The module did not report 4 MB flash. Firmware was not written.' }
        & $monitorPython -m esptool --chip esp32 --port $monitorConfig.port --baud 115200 --before no_reset --after hard_reset write_flash -z --flash_mode dio --flash_freq 40m --flash_size 4MB 0x1000 (Join-Path $monitorBinaries 'bootloader.bin') 0x8000 (Join-Path $monitorBinaries 'partitions.bin') 0xe000 (Join-Path $monitorBinaries 'boot_app0.bin') 0x10000 (Join-Path $monitorBinaries 'firmware.bin')
        Check-Exit 'ESP32 upload'
    }
    if (-not $SkipSensors) {
        $monitorSensorInstaller = Join-Path $monitorRoot 'InstallSensors.ps1'
        $monitorSensorReceipt = Join-Path $monitorRoot 'data\sensor-task-ready.json'
        if (Test-Path -LiteralPath $monitorSensorReceipt) { Remove-Item -LiteralPath $monitorSensorReceipt }
        $monitorIsAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
        if ($monitorIsAdmin) { & $monitorSensorInstaller }
        else {
            Write-Host 'Windows will request elevation to enable the CPU temperature sensor task.'
            $monitorSensorProcess = Start-Process -FilePath 'powershell.exe' -Verb RunAs -ArgumentList ('-NoProfile -ExecutionPolicy Bypass -File "' + $monitorSensorInstaller + '"') -Wait -PassThru -WindowStyle Hidden
            if ($null -ne $monitorSensorProcess.ExitCode -and $monitorSensorProcess.ExitCode -ne 0) { throw 'CPU sensor task setup failed. See InstallSensors.ps1 or use -SkipSensors.' }
        }
        if (-not (Test-Path -LiteralPath $monitorSensorReceipt)) { throw 'CPU sensor task setup was not confirmed. Run InstallSensors.ps1 as administrator or use -SkipSensors.' }
    }
    if (-not $NoAutostart) {
        $monitorRun = '"' + $monitorPythonw + '" "' + (Join-Path $monitorRoot 'run_monitor.pyw') + '"'
        New-ItemProperty -LiteralPath 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run' -Name 'ESP32-PC-Monitor' -Value $monitorRun -PropertyType String -Force | Out-Null
    }
    if (-not $NoStart) {
        Start-Process -FilePath $monitorPythonw -ArgumentList ('"' + (Join-Path $monitorRoot 'run_monitor.pyw') + '"') -WorkingDirectory $monitorRoot -WindowStyle Hidden
    }
    Write-Host 'Setup finished. At first boot, tap the three calibration crosses on the ESP32 display.'
} finally { Pop-Location }
