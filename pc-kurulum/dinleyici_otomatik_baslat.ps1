<#
.SYNOPSIS
  Telegram dinleyicilerini Windows oturumu acildiginda otomatik baslatir (kullanici baglaminda, 60 sn gecikmeyle, simge durumunda).
.DESCRIPTION
  Varsayilan baslaticilar (C:\Users\ad\kaya\masa\):
     grafik_ss_calistir.cmd        (Grafik SS Analiz Botu / @avast1979bot)
     islem_kontrol_calistir.cmd    (Islem Kontrol Botu / @Forexbizimisimizbot)
  -Baslaticilar ile degistirilebilir. Verilmezse ve varsayilanlar yoksa klasordeki *_calistir.cmd dosyalari bulunur ve listelenir
  (futbol vb. baska botlarin baslaticilari da olabilir; hangilerinin baslatilacagini -Baslaticilar ile acikca secin).
  Kullanici baglami: dinleyiciler kullanicinin ortam degiskenlerini (or. GEMINI_API_KEY) kullanir; bu yuzden gorev SYSTEM degil,
  oturum acan kullanici olarak calisir.
  Cift baslatma onlemi: Baslangic klasorundeki kisayollar ve diger zamanlanmis gorevler ayni .cmd'yi baslatiyor mu diye bakar,
  bulursa uyarir. Ayrica .cmd'ler zaten calisan ikinci kopyada (kilit kodu 5) kendiliginden cikar.
.PARAMETER Kaldir
  "ForexBot Dinleyici Otomatik Baslat" gorevini siler.
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File .\dinleyici_otomatik_baslat.ps1
  powershell -ExecutionPolicy Bypass -File .\dinleyici_otomatik_baslat.ps1 -Baslaticilar grafik_ss_calistir.cmd,islem_kontrol_calistir.cmd
#>
param(
    [string]$Klasor = 'C:\Users\ad\kaya\masa',
    [string[]]$Baslaticilar = @(),
    [int]$GecikmeSn = 60,
    [switch]$Kaldir
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot '_ortak.ps1')
Assert-Yonetici
$GorevAdi = 'ForexBot Dinleyici Otomatik Baslat'

if ($Kaldir) {
    if (Get-Gorev $GorevAdi) { Unregister-ScheduledTask -TaskName $GorevAdi -Confirm:$false; Write-Host "Silindi: $GorevAdi" } else { Write-Host "Yok: $GorevAdi" }
    exit 0
}

if (-not (Test-Path $Klasor)) { Write-Host "HATA: klasor yok: $Klasor" -ForegroundColor Red; exit 3 }

if ($Baslaticilar.Count -eq 0) {
    $varsayilan = @('grafik_ss_calistir.cmd', 'islem_kontrol_calistir.cmd')
    $Baslaticilar = @($varsayilan | Where-Object { Test-Path (Join-Path $Klasor $_) })
    if ($Baslaticilar.Count -lt $varsayilan.Count) {
        Write-Host "Bilgi: varsayilan baslaticilardan bazilari yok. Klasordeki *_calistir.cmd dosyalari:" -ForegroundColor Yellow
        Get-ChildItem -Path $Klasor -Filter '*_calistir.cmd' | ForEach-Object { Write-Host "   - $($_.Name)" }
        if ($Baslaticilar.Count -eq 0) { Write-Host "HATA: baslatici bulunamadi; -Baslaticilar ile verin." -ForegroundColor Red; exit 3 }
    }
}

# ---- cift baslatma kontrolu ----
$uyari = @()
$startup = [Environment]::GetFolderPath('Startup')
$ortakStartup = [Environment]::GetFolderPath('CommonStartup')
$sh = $null
try { $sh = New-Object -ComObject WScript.Shell } catch {}
foreach ($d in @($startup, $ortakStartup)) {
    if (-not (Test-Path $d)) { continue }
    Get-ChildItem -Path $d -ErrorAction SilentlyContinue | ForEach-Object {
        $hedef = $_.Name
        if ($_.Extension -eq '.lnk' -and $sh) { try { $l = $sh.CreateShortcut($_.FullName); $hedef += ' -> ' + $l.TargetPath + ' ' + $l.Arguments } catch {} }
        foreach ($b in $Baslaticilar) { if ($hedef -like "*$b*") { $uyari += "Baslangic klasoru: $($_.FullName)  ($b)" } }
    }
}
Get-ScheduledTask -ErrorAction SilentlyContinue | Where-Object { $_.TaskName -ne $GorevAdi } | ForEach-Object {
    $t = $_
    foreach ($a in $t.Actions) {
        $s = "$($a.Execute) $($a.Arguments)"
        foreach ($b in $Baslaticilar) { if ($s -like "*$b*") { $uyari += "Zamanlanmis gorev: $($t.TaskPath)$($t.TaskName)  ($b)" } }
    }
}
if ($uyari.Count) {
    Write-Host "UYARI: Bu baslaticilar baska bir yerden de baslatiliyor olabilir (dinleyiciler kendi kilidiyle ikinci kopyayi kapatir, ama gereksiz):" -ForegroundColor Yellow
    $uyari | Select-Object -Unique | ForEach-Object { Write-Host "   - $_" -ForegroundColor Yellow }
}

# ---- gorev ----
$cmdExe = Join-Path $env:SystemRoot 'System32\cmd.exe'
$eylemler = foreach ($b in $Baslaticilar) {
    $yol = Join-Path $Klasor $b
    if (-not (Test-Path $yol)) { Write-Host "HATA: yok: $yol" -ForegroundColor Red; exit 3 }
    # start /min : simge durumunda ayri pencere; /d : calisma klasoru
    New-ScheduledTaskAction -Execute $cmdExe -Argument "/c start `"$b`" /min /d `"$Klasor`" `"$yol`"" -WorkingDirectory $Klasor
}
$kullanici = "$env:USERDOMAIN\$env:USERNAME"
$tetik = New-ScheduledTaskTrigger -AtLogOn -User $kullanici
$tetik.Delay = ('PT{0}S' -f $GecikmeSn)
$ilk = New-ScheduledTaskPrincipal -UserId $kullanici -LogonType Interactive -RunLevel Limited
$ayar = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName $GorevAdi -Action $eylemler -Trigger $tetik -Principal $ilk -Settings $ayar `
    -Description ("Oturum acilinca {0} sn sonra dinleyicileri baslatir: {1}" -f $GecikmeSn, ($Baslaticilar -join ', ')) -Force | Out-Null
Write-Host "Kuruldu: $GorevAdi  ($kullanici, +$GecikmeSn sn)  -> $($Baslaticilar -join ', ')"
