<#
.SYNOPSIS
  PC'deki ozellestirilmis bot dosyalarini (C:\Users\ad\kaya\masa) yedek icin hazirlar: kopyalar, gizli bilgi taramasi yapar, zip'ler.
.DESCRIPTION
  Alinanlar : *.py, *.cmd, *.bat, *.md (alt klasorler dahil)
  Alinmayanlar: .env*, *token*, *secret*, *.key, *.pem, state\, logs\, yedek-*\ ve yedek_* klasorleri, __pycache__, resimler, loglar
  Tarama    : Telegram bot anahtari (\d{8,10}:[A-Za-z0-9_-]{30,}), Google/Gemini anahtari (AIza...), OpenAI/OpenRouter (sk-...),
              GitHub anahtari (ghp_/github_pat_), AWS (AKIA...), ozel anahtar bloklari, "password/sifre/api_key = deger" atamalari.
              Bir eslesme varsa zip OLUSTURULMAZ (cikis kodu 1). Eslesen deger EKRANA YAZILMAZ, yalnizca dosya:satir.
  Cikti     : %TEMP%\pc-yedek-<zaman>\masa\  ve  %TEMP%\pc-yedek-<zaman>.zip
  PC'de git yok; zip, Grok Bot ile kutuya kopyalanir (CopyToBox) ve depoda pc-yedek/masa/ altina konur (README'ye bakin).
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File .\yedekle_pc_dosyalari.ps1
#>
param([string]$Kaynak = 'C:\Users\ad\kaya\masa', [string]$HedefKok = $env:TEMP)
$ErrorActionPreference = 'Stop'
if (-not (Test-Path $Kaynak)) { Write-Host "HATA: kaynak yok: $Kaynak" -ForegroundColor Red; exit 3 }

$zaman = Get-Date -Format 'yyyyMMdd-HHmmss'
$sahne = Join-Path $HedefKok "pc-yedek-$zaman"
$hedef = Join-Path $sahne 'masa'
New-Item -ItemType Directory -Force -Path $hedef | Out-Null

$uzanti = '.py', '.cmd', '.bat', '.md'
$yasakKlasor = '(?i)^(state|logs|__pycache__|yedek[-_].*|\.git|\.venv|venv)$'
$yasakDosya = '(?i)(^\.env|token|secret|\.key$|\.pem$)'

$kopya = 0; $atlanan = @()
Get-ChildItem -Path $Kaynak -Recurse -File -ErrorAction SilentlyContinue | ForEach-Object {
    $f = $_
    $goreli = $f.FullName.Substring($Kaynak.Length).TrimStart([char]'\', [char]'/')
    $parcalar = $goreli -split '[\\/]'
    $klasorler = if ($parcalar.Count -gt 1) { $parcalar[0..($parcalar.Count - 2)] } else { @() }
    if ($klasorler | Where-Object { $_ -match $yasakKlasor }) { return }
    if ($uzanti -notcontains $f.Extension.ToLower()) { return }
    if ($f.Name -match $yasakDosya) { $atlanan += $goreli; return }
    $h = Join-Path $hedef $goreli
    New-Item -ItemType Directory -Force -Path (Split-Path $h) | Out-Null
    Copy-Item -LiteralPath $f.FullName -Destination $h
    $kopya++
}
Write-Host "Kopyalanan dosya: $kopya"
if ($atlanan.Count) { Write-Host "Adi nedeniyle alinmayan:"; $atlanan | ForEach-Object { Write-Host "   - $_" } }

# ---- gizli bilgi taramasi ----
$desenler = [ordered]@{
    'Telegram bot anahtari' = '\b\d{8,10}:[A-Za-z0-9_-]{30,}\b'
    'Google/Gemini anahtari' = 'AIza[0-9A-Za-z_-]{35}'
    'OpenAI/OpenRouter anahtari' = '\bsk-[A-Za-z0-9_-]{20,}'
    'GitHub anahtari' = '\b(ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{36}\b|github_pat_[A-Za-z0-9_]{22,}'
    'AWS anahtari' = '\bAKIA[0-9A-Z]{16}\b'
    'Ozel anahtar' = '-----BEGIN [A-Z ]*PRIVATE KEY-----'
    'Sifre/anahtar atamasi' = '(?i)\b(password|passwd|sifre|şifre|api[_-]?key|apikey|secret)\b\s*[:=]\s*[''"][^''"\s]{6,}[''"]'
}
$bulgu = @()
Get-ChildItem -Path $hedef -Recurse -File | ForEach-Object {
    $dosya = $_
    $n = 0
    foreach ($satir in [IO.File]::ReadLines($dosya.FullName)) {
        $n++
        foreach ($k in $desenler.Keys) {
            if ($satir -match $desenler[$k]) {
                $bulgu += ('{0}:{1}  [{2}]' -f $dosya.FullName.Substring($hedef.Length).TrimStart([char]'\', [char]'/'), $n, $k)
            }
        }
    }
}
if ($bulgu.Count) {
    Write-Host ''
    Write-Host "DURDURULDU: gizli bilgi olabilecek satirlar bulundu (deger gosterilmez):" -ForegroundColor Red
    $bulgu | ForEach-Object { Write-Host "   $_" -ForegroundColor Red }
    Remove-Item -Recurse -Force $sahne
    Write-Host "Zip olusturulmadi. Bu satirlari kontrol edin; yanlis alarm ise haber verin."
    exit 1
}

$zip = "$sahne.zip"
Compress-Archive -Path (Join-Path $sahne '*') -DestinationPath $zip -Force
Remove-Item -Recurse -Force $sahne
Write-Host ''
Write-Host "Gizli bilgi taramasi temiz." -ForegroundColor Green
Write-Host "ZIP: $zip"
