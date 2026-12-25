# veri_beklenti ofis kurulumu (25.12.2026)
# - GitHub'daki son veri_beklenti/ dosyalarini indirir (git gerekmez), onceki commitleri listeler
# - Mevcut C:\Users\ad\kaya\veri_beklenti\ klasorunu yedekler (hicbir sey silinmez)
# - Dosyalari kopyalar (state/ ve logs/ korunur)
# - 3 zamanlanmis gorevi kurar/gunceller: Masa Veri Beklenti (hafta ici 08:30, 13:30),
#   Masa Veri Surpriz (15 dk), Masa Veri Anlik (1 dk)
# - Kuru deneme yapar (VERI_BEKLENTI_CANLI_GONDERIM=0) -> kurulum sirasinda Telegram'a mesaj gitmez
# Kullanim: kur_pc.cmd cift tikla  (veya: powershell -ExecutionPolicy Bypass -File kur_pc.ps1)
$ErrorActionPreference = "Stop"
$Kok = Join-Path $env:USERPROFILE "kaya"
$Hedef = Join-Path $Kok "veri_beklenti"
$Zaman = Get-Date -Format "yyyyMMdd-HHmmss"
$Gecici = Join-Path $env:TEMP "veri_beklenti_kur_$Zaman"
New-Item -ItemType Directory -Force -Path $Gecici | Out-Null

Write-Host "== 1) GitHub son commitler (veri_beklenti) =="
try {
    $commits = Invoke-RestMethod -Uri "https://api.github.com/repos/avast197942/trading-bots/commits?path=veri_beklenti&per_page=8" -TimeoutSec 20
    foreach ($c in $commits) { Write-Host ("  {0} {1} {2}" -f $c.sha.Substring(0,7), $c.commit.author.date, ($c.commit.message -split "`n")[0]) }
} catch { Write-Host "  (commit listesi alinamadi: $($_.Exception.Message))" }

$Kaynak = $null
$Burasi = Split-Path -Parent $MyInvocation.MyCommand.Path
if ($Burasi -and (Test-Path (Join-Path $Burasi "calistir.py")) -and ($Burasi -ne $Hedef)) {
    $Kaynak = $Burasi
    Write-Host "  Kaynak: yerel klasor $Kaynak"
} else {
    Write-Host "== GitHub arsivi indiriliyor =="
    $Zip = Join-Path $Gecici "repo.zip"
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
    Invoke-WebRequest -Uri "https://github.com/avast197942/trading-bots/archive/refs/heads/main.zip" -OutFile $Zip -TimeoutSec 120 -UseBasicParsing
    Expand-Archive -Path $Zip -DestinationPath $Gecici -Force
    $Kaynak = Join-Path $Gecici "trading-bots-main\veri_beklenti"
}
if (-not (Test-Path (Join-Path $Kaynak "calistir.py"))) { throw "Kaynak veri_beklenti bulunamadi: $Kaynak" }

Write-Host "== 2) Yedek =="
if (Test-Path $Hedef) {
    $Yedek = Join-Path $Kok "yedek-veri-beklenti-$Zaman"
    Copy-Item -Path $Hedef -Destination $Yedek -Recurse -Force
    Write-Host "  Yedek: $Yedek"
} else {
    New-Item -ItemType Directory -Force -Path $Hedef | Out-Null
    Write-Host "  Mevcut klasor yok, yeni olusturuldu."
}

Write-Host "== 3) Dosyalar kopyalaniyor =="
Get-ChildItem -Path $Kaynak -File | Where-Object { $_.Extension -ne ".pyc" } | ForEach-Object {
    Copy-Item -Path $_.FullName -Destination (Join-Path $Hedef $_.Name) -Force
    Write-Host "  + $($_.Name)"
}
New-Item -ItemType Directory -Force -Path (Join-Path $Hedef "logs"), (Join-Path $Hedef "state") | Out-Null

Write-Host "== 4) Zamanlanmis gorevler =="
$Ornek = $null
foreach ($ad in @("Masa Setup Tarayici", "Masa Veri Beklenti")) {
    try { $Ornek = Get-ScheduledTask -TaskName $ad -ErrorAction Stop; break } catch {}
}
if ($Ornek) { $Principal = $Ornek.Principal; $Ayar = $Ornek.Settings }
else {
    $Principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Limited
    $Ayar = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable
}
$Ayar.MultipleInstances = "IgnoreNew"
$Ayar.ExecutionTimeLimit = "PT1H"

function Kaydet($Ad, $Cmd, $Tetikler) {
    $Eylem = New-ScheduledTaskAction -Execute "cmd.exe" -Argument ("/c `"" + (Join-Path $Hedef $Cmd) + "`"") -WorkingDirectory $Hedef
    Register-ScheduledTask -TaskName $Ad -Action $Eylem -Trigger $Tetikler -Principal $Principal -Settings $Ayar -Force | Out-Null
    Write-Host "  OK $Ad -> $Cmd"
}
$Gunler = "Monday","Tuesday","Wednesday","Thursday","Friday"
$t1 = New-ScheduledTaskTrigger -Weekly -DaysOfWeek $Gunler -At "08:30"
$t2 = New-ScheduledTaskTrigger -Weekly -DaysOfWeek $Gunler -At "13:30"
Kaydet "Masa Veri Beklenti" "veri_beklenti_calistir.cmd" @($t1, $t2)

$t3 = New-ScheduledTaskTrigger -Once -At (Get-Date).Date.AddMinutes(2) -RepetitionInterval (New-TimeSpan -Minutes 15) -RepetitionDuration (New-TimeSpan -Days 3650)
Kaydet "Masa Veri Surpriz" "surpriz_ozet_calistir.cmd" @($t3)

$t4 = New-ScheduledTaskTrigger -Once -At (Get-Date).Date.AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 1) -RepetitionDuration (New-TimeSpan -Days 3650)
Kaydet "Masa Veri Anlik" "anlik_veri_izle_calistir.cmd" @($t4)

Write-Host "== 5) Kuru deneme (Telegram mesaji GITMEZ) =="
$env:VERI_BEKLENTI_CANLI_GONDERIM = "0"
$env:PYTHONIOENCODING = "utf-8"; $env:PYTHONUTF8 = "1"
$Uv = Join-Path $env:USERPROFILE ".local\bin\uv.exe"
Push-Location $Hedef
function Kos($Baslik, $ArgList) {
    $ErrorActionPreference = "Continue"   # uv/unittest stderr ciktisi kurulumu durdurmasin
    Write-Host "--- $Baslik"
    if (Test-Path $Uv) {
        & $Uv run --python 3.11 --no-project --with tzdata --with truststore --with certifi python @ArgList 2>&1 | Select-Object -First 40 | ForEach-Object { Write-Host "  $_" }
    } else {
        & python @ArgList 2>&1 | Select-Object -First 40 | ForEach-Object { Write-Host "  $_" }
    }
    Write-Host "  cikis kodu: $LASTEXITCODE"
}
Kos "Birim testleri" @("-m", "unittest", "test_veri_beklenti", "test_anlik_veri_izle", "test_duzeltmeler")
Kos "Gunluk rapor (kuru)" @("calistir.py", "--dry-run")
Kos "Surpriz ozeti (kuru)" @("surpriz_ozet.py", "--dry-run")
Kos "Anlik izleyici kaynak hizi" @("anlik_veri_izle.py", "--kaynak-hiz")
Pop-Location
Write-Host ""
Write-Host "KURULUM TAMAM. Gorevler canli ayarli (.cmd icinde VERI_BEKLENTI_CANLI_GONDERIM=1), konu 20307."
Write-Host "Kurulum sirasindaki denemeler kuru calisti; Telegram mesaji gonderilmedi."
