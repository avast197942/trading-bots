# ForexBot "bot durdu" uyarisi - PC kurulumu. Yonetici gerekmez (kullanici gorevi).
# Yapar: dosyalari %USERPROFILE%\kaya\heartbeat\ altina kopyalar, "ForexBot Heartbeat" gorevini 5 dk'da bir kurar (gizli pencere),
#        GitHub anahtarini (gist yetkili) bir kez kullanici ortam degiskeni HEARTBEAT_GH_TOKEN olarak kaydeder, ilk sinyali gonderir.
# Anahtar sorulmaz/yazdirilmaz: once mevcut HEARTBEAT_GH_TOKEN, yoksa PC'deki gh oturumu (gh auth token) kullanilir.
# Kaldirmak: heartbeat_kur.ps1 -Kaldir   (yalnizca gorevi siler)
param([switch]$Kaldir)
$ErrorActionPreference = 'Continue'
$Gorev = 'ForexBot Heartbeat'
if ($Kaldir) { schtasks /delete /f /tn $Gorev; exit 0 }

$Hedef = Join-Path $env:USERPROFILE 'kaya\heartbeat'
New-Item -ItemType Directory -Path $Hedef -Force | Out-Null
foreach ($f in 'heartbeat_gonder.ps1', 'gist_id.txt') {
    $k = Join-Path $PSScriptRoot $f
    if ((Resolve-Path $k).Path -ne (Join-Path $Hedef $f)) { Copy-Item $k (Join-Path $Hedef $f) -Force }
}

# anahtar
$tok = [Environment]::GetEnvironmentVariable('HEARTBEAT_GH_TOKEN', 'User')
if (-not $tok) {
    $ghExe = $null
    $gh = Get-Command gh -ErrorAction SilentlyContinue
    if ($gh) { $ghExe = $gh.Source }
    if (-not $ghExe) {
        foreach ($c in @("$env:LOCALAPPDATA\Microsoft\WinGet\Packages\GitHub.cli_Microsoft.Winget.Source_8wekyb3d8bbwe\bin\gh.exe", "$env:ProgramFiles\GitHub CLI\gh.exe", "$env:LOCALAPPDATA\Programs\GitHub CLI\gh.exe", "$env:USERPROFILE\kaya\tools\gh\bin\gh.exe")) { if (Test-Path $c) { $ghExe = $c; break } }
    }
    if ($ghExe) { $t = (& $ghExe auth token 2>$null); if ($LASTEXITCODE -eq 0 -and $t) { $tok = ($t | Select-Object -First 1).Trim() } }
}
if ($tok) {
    [Environment]::SetEnvironmentVariable('HEARTBEAT_GH_TOKEN', $tok, 'User')
    Write-Host 'GitHub anahtari kayitli (gosterilmedi).'
} else {
    Write-Host 'UYARI: GitHub anahtari bulunamadi. Heartbeat gonderilemez. (gh ile oturum acin ya da HEARTBEAT_GH_TOKEN tanimlayin.)' -ForegroundColor Yellow
}

# gorev: 5 dk'da bir, gizli
$ps = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
$dosya = Join-Path $Hedef 'heartbeat_gonder.ps1'
$vbs = Join-Path $Hedef 'heartbeat_gizli.vbs'
$satir = 'CreateObject("WScript.Shell").Run """' + $ps + '"" -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File ""' + $dosya + '""", 0, True'
Set-Content -Path $vbs -Value $satir -Encoding ASCII
schtasks /create /f /tn $Gorev /sc minute /mo 5 /tr "wscript.exe //B //Nologo `"$vbs`"" | Out-Null
Write-Host "Gorev kuruldu: $Gorev (5 dk'da bir)"

# ilk sinyal
& $ps -NoProfile -ExecutionPolicy Bypass -File $dosya
$log = Join-Path $env:USERPROFILE 'kaya\masa\logs\heartbeat.out'
if (Test-Path $log) { Get-Content $log -Tail 1 }
