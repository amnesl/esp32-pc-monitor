$ErrorActionPreference = 'Stop'
$monitorData = Join-Path $PSScriptRoot 'data'
if (Test-Path -LiteralPath $monitorData) {
    Set-Content -LiteralPath (Join-Path $monitorData 'stop.request') -Value 'stop'
    Set-Content -LiteralPath (Join-Path $monitorData 'stop-sensor.request') -Value 'stop'
}
Write-Host 'Stop requested. Autostart remains enabled; run UninstallAutostart.ps1 to remove it.'
