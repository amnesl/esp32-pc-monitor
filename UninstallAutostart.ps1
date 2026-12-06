$ErrorActionPreference = 'Stop'
Remove-ItemProperty -LiteralPath 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run' -Name 'ESP32-PC-Monitor' -ErrorAction SilentlyContinue
if (Get-ScheduledTask -TaskName 'ESP32-PC-Monitor-CPU-Sensor' -ErrorAction SilentlyContinue) {
    Unregister-ScheduledTask -TaskName 'ESP32-PC-Monitor-CPU-Sensor' -Confirm:$false
}
& (Join-Path $PSScriptRoot 'Stop.ps1')
Write-Host 'Autostart removed. History and firmware were kept.'
