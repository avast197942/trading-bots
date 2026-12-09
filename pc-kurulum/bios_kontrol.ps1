<#
.SYNOPSIS
  Anakart / BIOS bilgisini ve (Dell/HP/Lenovo ise) BIOS ayarlarini Windows'tan okuma arayuzunun olup olmadigini GOSTERIR. Hicbir sey degistirmez.
.DESCRIPTION
  Amac: elektrik kesilip geri geldiginde PC'nin kendiliginden acilmasi (AC Power Recovery / Restore on AC Power Loss = Power On).
  Bu ayar cogu bilgisayarda yalnizca BIOS/UEFI menusunden elle degistirilir.
#>
$ErrorActionPreference = 'Continue'

$cs = Get-CimInstance Win32_ComputerSystem
$bb = Get-CimInstance Win32_BaseBoard
$bi = Get-CimInstance Win32_BIOS
Write-Host "Uretici (sistem)   : $($cs.Manufacturer)"
Write-Host "Model (sistem)     : $($cs.Model)"
Write-Host "Anakart uretici    : $($bb.Manufacturer)"
Write-Host "Anakart modeli     : $($bb.Product)"
Write-Host "BIOS               : $($bi.Manufacturer) | surum $($bi.SMBIOSBIOSVersion) | tarih $($bi.ReleaseDate)"
Write-Host ''

$u = "$($cs.Manufacturer) $($bb.Manufacturer)".ToLower()
$sinif = $null
if ($u -match 'dell') { $sinif = 'root\dcim\sysman\biosattributes'; $ad = 'Dell (Dell Command)' }
elseif ($u -match 'hp|hewlett') { $sinif = 'root\hp\instrumentedbios'; $ad = 'HP' }
elseif ($u -match 'lenovo') { $sinif = 'root\wmi'; $ad = 'Lenovo' }

if ($sinif) {
    try {
        $k = Get-CimInstance -Namespace $sinif -ClassName __NAMESPACE -ErrorAction Stop
        Write-Host "$ad BIOS WMI arayuzu: VAR ($sinif)" -ForegroundColor Green
        if ($ad -like 'Dell*') {
            $a = Get-CimInstance -Namespace root\dcim\sysman\biosattributes -ClassName EnumerationAttribute -ErrorAction SilentlyContinue |
                 Where-Object { $_.AttributeName -match 'AcPwrRcvry|ACPower|Power' }
            $a | ForEach-Object { Write-Host ("   {0} = {1}" -f $_.AttributeName, $_.CurrentValue) }
        } elseif ($ad -eq 'HP') {
            $a = Get-CimInstance -Namespace root\hp\instrumentedbios -ClassName HP_BIOSEnumeration -ErrorAction SilentlyContinue |
                 Where-Object { $_.Name -match 'After Power Loss|Power Loss' }
            $a | ForEach-Object { Write-Host ("   {0} = {1}" -f $_.Name, $_.CurrentValue) }
        } elseif ($ad -eq 'Lenovo') {
            $a = Get-CimInstance -Namespace root\wmi -ClassName Lenovo_BiosSetting -ErrorAction SilentlyContinue |
                 Where-Object { $_.CurrentSetting -match 'AfterPowerLoss|PowerLoss' }
            $a | ForEach-Object { Write-Host ("   {0}" -f $_.CurrentSetting) }
        }
        Write-Host "   (Bu betik ayari DEGISTIRMEZ; yalnizca gosterir.)"
    } catch {
        Write-Host "$ad BIOS WMI arayuzu: YOK ya da okunamadi ($sinif). Ayar BIOS menusunden elle yapilir." -ForegroundColor Yellow
    }
} else {
    Write-Host "Bu anakart (Dell/HP/Lenovo degil) icin Windows'tan BIOS ayari okunamaz. Ayar BIOS menusunden elle yapilir." -ForegroundColor Yellow
}

Write-Host ''
Write-Host "BIOS'a giris: PC acilirken Del veya F2 (markaya gore F1/F10/F12). Windows'tan: Ayarlar > Sistem > Kurtarma > Gelismis baslangic > Simdi yeniden baslat > Sorun gider > Gelismis secenekler > UEFI Uretici Yazilimi Ayarlari."
Write-Host ''
Write-Host "Tipik menu yollari (AC Power Recovery / Restore on AC Power Loss = Power On):"
@(
  'ASUS     : Advanced > APM Configuration > Restore AC Power Loss = Power On',
  'MSI      : Settings > Advanced > Power Management Setup > Restore after AC Power Loss = Power On',
  'Gigabyte : Settings > Platform Power > AC BACK = Always On',
  'ASRock   : Advanced > Chipset Configuration > Restore on AC/Power Loss = Power On',
  'Dell     : Power Management > AC Recovery = Power On',
  'HP       : Advanced > Power Management Options > After Power Loss = Power On',
  'Lenovo   : Power > After Power Loss = Power On'
) | ForEach-Object { Write-Host "  $_" }
Write-Host ''
Write-Host "Degisiklikten sonra F10 ile kaydedip cikin. (Menu adlari BIOS surumune gore biraz farkli olabilir.)"
