<#
.SYNOPSIS
  Microsoft Sysinternals Autologon aracini indirir ve acar. Sifreyi Mehmet aracın penceresine KENDISI yazar.
.DESCRIPTION
  Bu betik sifre ISTEMEZ, KABUL ETMEZ ve KAYDETMEZ (betikte, depoda, gunlukte sifre yoktur).
  Arac: https://download.sysinternals.com/files/AutoLogon.zip  (resmi Sysinternals; sifreyi LSA gizli alaninda saklar, kayit defterinde duz metin tutmaz)
  Guvenlik notu: Otomatik oturum acma, bilgisayara fiziksel erisen herkesin oturumu acabilmesi demektir.
.PARAMETER Kontrol
  Yalnizca durumu gosterir (AutoAdminLogon=1 mi?), hicbir sey indirmez/acmaz.
.PARAMETER Kaldir
  Otomatik oturum acmayi kapatir: AutoAdminLogon=0 yapar ve kayit defterindeki (varsa) DefaultPassword degerini siler.
  Aracin kaydettigi LSA gizli bilgisini silmek icin Autologon.exe'yi acip "Disable" dugmesine basin.
#>
param([switch]$Kontrol, [switch]$Kaldir)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot '_ortak.ps1')
$Anahtar = 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon'

function Durum {
    $w = Get-ItemProperty -Path $Anahtar -ErrorAction SilentlyContinue
    $acik = ($w.AutoAdminLogon -eq '1')
    Write-Host ("Otomatik oturum acma (AutoAdminLogon): " + $(if ($acik) { 'ACIK' } else { 'KAPALI' }))
    Write-Host ("Varsayilan kullanici (DefaultUserName): " + $(if ($w.DefaultUserName) { $w.DefaultUserName } else { '(yok)' }))
    $duz = $null -ne ($w.PSObject.Properties | Where-Object { $_.Name -eq 'DefaultPassword' })
    Write-Host ("Kayit defterinde duz metin DefaultPassword: " + $(if ($duz) { 'VAR (guvenlik acisindan silinmeli; -Kaldir siler)' } else { 'yok' }))
}

Durum
if ($Kontrol) { exit 0 }

if ($Kaldir) {
    Assert-Yonetici
    Set-ItemProperty -Path $Anahtar -Name AutoAdminLogon -Value "0" -Type String
    Remove-ItemProperty -Path $Anahtar -Name DefaultPassword -ErrorAction SilentlyContinue
    Write-Host "Kapatildi. Autologon.exe'yi acip 'Disable' dugmesine de basin (LSA gizli bilgisi icin)."
    Durum
    exit 0
}

$hedef = Join-Path $PSScriptRoot 'autologon'
$zip = Join-Path $hedef 'AutoLogon.zip'
New-Item -ItemType Directory -Force -Path $hedef | Out-Null
$exe = Get-ChildItem -Path $hedef -Filter 'Autologon*.exe' -ErrorAction SilentlyContinue | Select-Object -First 1
if (-not $exe) {
    Write-Host "Indiriliyor: Sysinternals AutoLogon ..."
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
    Invoke-WebRequest -UseBasicParsing -Uri 'https://download.sysinternals.com/files/AutoLogon.zip' -OutFile $zip
    Expand-Archive -Path $zip -DestinationPath $hedef -Force
    Remove-Item $zip -Force
    $exe = Get-ChildItem -Path $hedef -Filter 'Autologon*.exe' | Where-Object { $_.Name -notmatch '64a' } | Select-Object -First 1
}
if (-not $exe) { Write-Host "HATA: Autologon.exe bulunamadi." -ForegroundColor Red; exit 3 }
$imza = Get-AuthenticodeSignature $exe.FullName
Write-Host ("Imza: " + $imza.Status + " | " + $imza.SignerCertificate.Subject)
if ($imza.Status -ne 'Valid' -or $imza.SignerCertificate.Subject -notmatch 'Microsoft') {
    Write-Host "HATA: Dosyanin Microsoft imzasi dogrulanamadi; acilmadi." -ForegroundColor Red; exit 4
}
Write-Host ''
Write-Host "Autologon aciliyor. Pencerede:" -ForegroundColor Cyan
Write-Host "  1) Username: Windows kullanici adiniz   2) Password: sifrenizi KENDINIZ yazin   3) 'Enable' dugmesine basin."
Start-Process -FilePath $exe.FullName
