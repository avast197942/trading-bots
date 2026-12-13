<#
.SYNOPSIS
  Ana PC kurulumunu tek seferde yapar: yeniden baslatma gorevleri (21:30, 23:43, 02:30), WhatsApp kapatma, dinleyici otomatik baslatma,
  BIOS bilgisi (yalnizca rapor). Sonunda durum tablosu gosterir ve otomatik oturum acmayi (autologon) hatirlatir.
.PARAMETER Kaldir
  Kurdugu gorevleri kaldirir (autologon'a dokunmaz; onun icin: autologon_kur.ps1 -Kaldir).
#>
param([switch]$Kaldir)
$ErrorActionPreference = 'Continue'
. (Join-Path $PSScriptRoot '_ortak.ps1')
Assert-Yonetici
$ek = @{}
if ($Kaldir) { $ek['Kaldir'] = $true }

foreach ($b in 'yeniden_baslatma_gorevleri.ps1', 'whatsapp_kapat.ps1', 'dinleyici_otomatik_baslat.ps1') {
    Write-Host ''
    Write-Host "===== $b =====" -ForegroundColor Cyan
    & (Join-Path $PSScriptRoot $b) @ek
}
# "Bot durdu" uyarisi: PC heartbeat gorevi (5 dk'da bir gizli gist'e sinyal). Betik heartbeat\ klasorunde.
$hbKur = Join-Path (Split-Path $PSScriptRoot -Parent) 'heartbeat\heartbeat_kur.ps1'
if (Test-Path $hbKur) {
    Write-Host ''
    Write-Host "===== heartbeat_kur.ps1 =====" -ForegroundColor Cyan
    if ($Kaldir) { & $hbKur -Kaldir } else { & $hbKur }
}

if (-not $Kaldir) {
    Write-Host ''
    Write-Host "===== bios_kontrol.ps1 (yalnizca rapor) =====" -ForegroundColor Cyan
    & (Join-Path $PSScriptRoot 'bios_kontrol.ps1')
}

Write-Host ''
Write-Host "===== Durum =====" -ForegroundColor Cyan
$adlar = 'ForexBot Restart 2130', 'ForexBot Restart 2343', 'ForexBot Restart 0230', 'ForexBot Restart 2300', 'ForexBot Restart 0300',
         'WhatsApp Kapat', 'ForexBot Dinleyici Otomatik Baslat', 'ForexBot Heartbeat'
$rows = foreach ($a in $adlar) {
    $t = Get-ScheduledTask -TaskName $a -TaskPath '\' -ErrorAction SilentlyContinue
    if ($t) {
        $i = $t | Get-ScheduledTaskInfo
        [pscustomobject]@{ Gorev = $a; Durum = $t.State; Hesap = $t.Principal.UserId; Sonraki = $i.NextRunTime }
    } else {
        [pscustomobject]@{ Gorev = $a; Durum = 'YOK'; Hesap = ''; Sonraki = '' }
    }
}
$rows | Format-Table -AutoSize

Write-Host ''
Write-Host "===== Otomatik oturum acma =====" -ForegroundColor Cyan
& (Join-Path $PSScriptRoot 'autologon_kur.ps1') -Kontrol
Write-Host ''
Write-Host "HATIRLATMA: Otomatik oturum acma icin:  powershell -ExecutionPolicy Bypass -File .\autologon_kur.ps1   (sifreyi pencerede kendiniz yazin)" -ForegroundColor Yellow
Write-Host "BIOS (elektrik gelince acilma) ayari icin yukaridaki bios_kontrol ciktisina bakin; gerekirse elle yapilir." -ForegroundColor Yellow
