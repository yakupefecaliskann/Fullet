# "Fullet Opet Listesi" haftalik gorevini kurar (yeniden calistirmak gunceller).
# Kaldirma: Unregister-ScheduledTask "Fullet Opet Listesi" -Confirm:$false
$ErrorActionPreference = 'Stop'
$scraper = Join-Path (Split-Path $PSScriptRoot -Parent) 'scraper'
$python = Join-Path $scraper '.venv\Scripts\pythonw.exe'
if (-not (Test-Path $python)) { throw "Bulunamadi: $python" }

$eylem = New-ScheduledTaskAction -Execute $python -Argument 'yerel_kosu.py' -WorkingDirectory $scraper
$zaman = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Sunday -At '13:00'
# Bilgisayari uyandirmaz; kacan kosu acilista yapilir. Dusuk oncelik (7), 15 dk tavan.
$ayar = New-ScheduledTaskSettingsSet -StartWhenAvailable -RunOnlyIfNetworkAvailable `
    -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -Priority 7 `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 15)
Register-ScheduledTask -TaskName 'Fullet Opet Listesi' -Action $eylem -Trigger $zaman -Settings $ayar `
    -Description 'Opet istasyon listesini haftada bir gunceller (yaklasik 10 saniye).' -Force | Out-Null
Get-ScheduledTaskInfo 'Fullet Opet Listesi' | Select-Object TaskName, NextRunTime
