# Islem Kontrol Botu zamanlanmis gorevi: oturum acilinca baslar, 15 dk'da bir canlilik kontrolu (tek kopya), cokerse yeniden baslar.
# Kullanim: powershell -ExecutionPolicy Bypass -File islem_kontrol_gorev_kur.ps1 [-Kaldir]
param([switch]$Kaldir)
$ad = 'Islem Kontrol Botu'
if ($Kaldir) { Unregister-ScheduledTask -TaskName $ad -Confirm:$false -ErrorAction SilentlyContinue; Get-CimInstance Win32_Process | ? { $_.CommandLine -match 'islem_kontrol_telegram' } | % { Stop-Process -Id $_.ProcessId -Force }; 'kaldirildi'; return }
$vbs = Join-Path $env:USERPROFILE 'kaya\masa\islem_kontrol_gizli.vbs'
$a = New-ScheduledTaskAction -Execute 'wscript.exe' -Argument ('//B //Nologo "' + $vbs + '"')
$t1 = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
$t2 = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 15) -RepetitionDuration (New-TimeSpan -Days 3650)
$s = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 99 -RestartInterval (New-TimeSpan -Minutes 1)
Register-ScheduledTask -TaskName $ad -Action $a -Trigger @($t1, $t2) -Settings $s -Description 'Islem Kontrol Botu: Telegram dinleyici (ucretsiz, Grok kotasi 0)' -Force | Out-Null
Get-ScheduledTask -TaskName $ad | Select TaskName, State | Format-Table -AutoSize | Out-String
