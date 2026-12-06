$ErrorActionPreference = 'Stop'
$monitorRoot = $PSScriptRoot
$monitorSensorExe = Join-Path $monitorRoot 'sensors\bin-published\CpuSensors.exe'
if (-not (Test-Path -LiteralPath $monitorSensorExe)) { throw 'Build the CPU sensor helper with Install.ps1 first.' }
$monitorData = Join-Path $monitorRoot 'data'
New-Item -ItemType Directory -Path $monitorData -Force | Out-Null
$monitorIdentity = [Security.Principal.WindowsIdentity]::GetCurrent().Name
$monitorAction = New-ScheduledTaskAction -Execute $monitorSensorExe -Argument ('"' + $monitorData + '"') -WorkingDirectory $monitorRoot
$monitorTrigger = New-ScheduledTaskTrigger -AtLogOn -User $monitorIdentity
$monitorPrincipal = New-ScheduledTaskPrincipal -UserId $monitorIdentity -LogonType Interactive -RunLevel Highest
$monitorSettings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1)
Register-ScheduledTask -TaskName 'ESP32-PC-Monitor-CPU-Sensor' -Action $monitorAction -Trigger $monitorTrigger -Principal $monitorPrincipal -Settings $monitorSettings -Force | Out-Null
Start-ScheduledTask -TaskName 'ESP32-PC-Monitor-CPU-Sensor'
@{ task = 'ESP32-PC-Monitor-CPU-Sensor'; registered = $true; time = (Get-Date).ToString('o') } | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $monitorData 'sensor-task-ready.json') -Encoding UTF8
