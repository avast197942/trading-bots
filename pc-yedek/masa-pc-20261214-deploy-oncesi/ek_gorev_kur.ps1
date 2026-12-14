# Ek dongu gorevi (27.11.2026): takvim uyarisi 60/15 dk + Cumartesi 09:00 COT + gunluk/haftalik yogunlasma ozeti. 5 dk'da bir, gizli.
# Kurulum: powershell -ExecutionPolicy Bypass -File ek_gorev_kur.ps1      Kaldirma: ... -Kaldir
param([switch]$Kaldir)
$ad = 'Masa Ek Takvim COT Yogunlasma'
$vbs = Join-Path $env:USERPROFILE 'kaya\masa\ek_gizli.vbs'
if ($Kaldir) { Unregister-ScheduledTask -TaskName $ad -Confirm:$false -ErrorAction SilentlyContinue; 'kaldirildi'; return }
$p = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Limited
$s = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 10)
$a = New-ScheduledTaskAction -Execute 'wscript.exe' -Argument ('//B //Nologo "' + $vbs + '"') -WorkingDirectory (Split-Path $vbs)
$t = New-ScheduledTaskTrigger -Once -At ((Get-Date).Date.AddMinutes(2)) -RepetitionInterval (New-TimeSpan -Minutes 5) -RepetitionDuration (New-TimeSpan -Days 3650)
Register-ScheduledTask -TaskName $ad -Action $a -Trigger $t -Settings $s -Principal $p -Description 'Ek dongu: takvim 60/15 dk uyari, Cmt 09:00 COT, yogunlasma ozeti -> ForexBot grubu (ucretsiz, emir yok)' -Force | Out-Null
Get-ScheduledTask -TaskName $ad | Select TaskName, State | Format-Table -AutoSize | Out-String
