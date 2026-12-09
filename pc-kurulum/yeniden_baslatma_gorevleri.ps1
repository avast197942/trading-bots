<#
.SYNOPSIS
  Ana PC icin gunluk otomatik yeniden baslatma gorevleri: 21:30, 23:43, 02:30 (TSİ = PC saati).
.DESCRIPTION
  Gorevler "SYSTEM" hesabiyla, en yuksek yetkiyle, kullanici oturumu olsun olmasin calisir.
  Eylem: shutdown.exe /r /t 60 /c "Planli yeniden baslatma"  (60 sn uyari verir; bu surede iptal icin: shutdown /a)
  Eski 23:00 / 03:00 gorevleri (ForexBot Restart 2300, ForexBot Restart 0300) varsa silinir.
  Tekrar calistirmak guvenli: ayni adli gorev uzerine yazilir (-Force).
.PARAMETER Kaldir
  Bu betigin kurdugu yeniden baslatma gorevlerini siler.
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File .\yeniden_baslatma_gorevleri.ps1
  powershell -ExecutionPolicy Bypass -File .\yeniden_baslatma_gorevleri.ps1 -Kaldir
#>
param([switch]$Kaldir)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot '_ortak.ps1')
Assert-Yonetici

$Saatler = @('21:30', '23:43', '02:30')
$EskiSaatler = @('23:00', '03:00')

foreach ($s in $EskiSaatler) {
    $ad = 'ForexBot Restart ' + $s.Replace(':', '')
    if (Get-Gorev $ad) { Unregister-ScheduledTask -TaskName $ad -Confirm:$false; Write-Host "Eski gorev silindi: $ad" }
}

if ($Kaldir) {
    foreach ($s in $Saatler) {
        $ad = 'ForexBot Restart ' + $s.Replace(':', '')
        if (Get-Gorev $ad) { Unregister-ScheduledTask -TaskName $ad -Confirm:$false; Write-Host "Silindi: $ad" } else { Write-Host "Yok: $ad" }
    }
    exit 0
}

$eylem = New-ScheduledTaskAction -Execute 'shutdown.exe' -Argument '/r /t 60 /c "Planli yeniden baslatma"'
$ilk   = New-ScheduledTaskPrincipal -UserId 'SYSTEM' -LogonType ServiceAccount -RunLevel Highest
$ayar  = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Minutes 5)

foreach ($s in $Saatler) {
    $ad = 'ForexBot Restart ' + $s.Replace(':', '')
    $tetik = New-ScheduledTaskTrigger -Daily -At $s
    Register-ScheduledTask -TaskName $ad -Action $eylem -Trigger $tetik -Principal $ilk -Settings $ayar `
        -Description "ForexBot: gunluk planli yeniden baslatma $s (60 sn uyari)" -Force | Out-Null
    Write-Host "Kuruldu: $ad"
}

Write-Host ''
Get-ScheduledTask -TaskName 'ForexBot Restart*' | ForEach-Object {
    $bilgi = $_ | Get-ScheduledTaskInfo
    [pscustomobject]@{ Gorev = $_.TaskName; Durum = $_.State; Sonraki = $bilgi.NextRunTime; Saat = ($_.Triggers | Select-Object -First 1).StartBoundary }
} | Format-Table -AutoSize
