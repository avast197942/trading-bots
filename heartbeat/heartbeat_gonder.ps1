# ForexBot heartbeat (PC tarafi). "ForexBot Heartbeat" gorevi 5 dk'da bir calistirir. Ucretsiz, Grok kotasi 0.
# Botlarin gercekten calistigini kontrol eder:
#   - Haber akisi : logs\masa_news.out son 10 dk icinde yazilmis olmali (gorev "Masa Haber 5dk" 2 dk'da bir calisir)
#   - SS dinleyici: state\heartbeat_grafik_ss.txt son 15 dk icinde yazilmis olmali (dinleyici ~5 dk'da bir yazar)
# Ikisi de saglikliysa gizli gist'teki hb.json'a son_ok_unix = simdi yazar; degilse son_ok_unix eski kalir, neden yazilir.
# GitHub anahtari: kullanici ortam degiskeni HEARTBEAT_GH_TOKEN, yoksa %USERPROFILE%\kaya\masa\state\heartbeat_gh_token.txt
# Anahtar hicbir yere yazdirilmaz. Log: logs\heartbeat.out
$ErrorActionPreference = 'Continue'
$Masa = Join-Path $env:USERPROFILE 'kaya\masa'
$GistDosya = Join-Path $PSScriptRoot 'gist_id.txt'
$Log = Join-Path $Masa 'logs\heartbeat.out'
$HABER_DK = 10
$DINLEYICI_DK = 15

function Yaz([string]$m) {
    try {
        $d = Split-Path $Log
        if (-not (Test-Path $d)) { New-Item -ItemType Directory -Path $d -Force | Out-Null }
        if ((Test-Path $Log) -and (Get-Item $Log).Length -gt 500KB) { Move-Item $Log "$Log.1" -Force }
        Add-Content -Path $Log -Value ("{0} {1}" -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $m) -Encoding UTF8
    } catch {}
}

function Yas-Dk([string]$yol) {
    if (-not (Test-Path $yol)) { return $null }
    return ((Get-Date).ToUniversalTime() - (Get-Item $yol).LastWriteTimeUtc).TotalMinutes
}

$simdi = [int][double]::Parse((Get-Date -UFormat %s))

# --- saglik ---
$sorun = @()
$h = Yas-Dk (Join-Path $Masa 'logs\masa_news.out')
if ($null -eq $h) { $sorun += 'haber akisi logu yok' } elseif ($h -gt $HABER_DK) { $sorun += ('haber akisi {0} dk once calisti' -f [int]$h) }
$d = Yas-Dk (Join-Path $Masa 'state\heartbeat_grafik_ss.txt')
if ($null -eq $d) { $sorun += 'SS dinleyici sinyali yok' } elseif ($d -gt $DINLEYICI_DK) { $sorun += ('SS dinleyici {0} dk once sinyal verdi' -f [int]$d) }
$saglikli = ($sorun.Count -eq 0)
$neden = if ($saglikli) { 'haber akisi ve SS dinleyici calisiyor' } else { 'PC acik ama: ' + ($sorun -join '; ') }

# --- anahtar / gist ---
$tok = [Environment]::GetEnvironmentVariable('HEARTBEAT_GH_TOKEN', 'User')
if (-not $tok) { $tok = $env:HEARTBEAT_GH_TOKEN }
$tokDosya = Join-Path $Masa 'state\heartbeat_gh_token.txt'
if (-not $tok -and (Test-Path $tokDosya)) { $tok = (Get-Content $tokDosya -Raw).Trim() }
if (-not $tok) { Yaz 'anahtar yok (HEARTBEAT_GH_TOKEN); gonderilmedi'; exit 0 }
if (-not (Test-Path $GistDosya)) { Yaz 'gist_id.txt yok; gonderilmedi'; exit 0 }
$gid = (Get-Content $GistDosya -Raw).Trim()

[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$bas = @{ Authorization = "Bearer $tok"; Accept = 'application/vnd.github+json'; 'User-Agent' = 'forexbot-heartbeat-pc' }
try {
    $g = Invoke-RestMethod -Uri "https://api.github.com/gists/$gid" -Headers $bas -TimeoutSec 30
    $eski = @{}
    try { $eski = $g.files.'hb.json'.content | ConvertFrom-Json } catch {}
    $ilk = if ($eski.ilk_unix) { [int64]$eski.ilk_unix } else { $simdi }
    $sonOk = if ($eski.son_ok_unix) { [int64]$eski.son_ok_unix } else { $null }
    if ($saglikli) { $sonOk = $simdi }
    $yeni = [ordered]@{ kurulu = $true; ilk_unix = $ilk; son_ok_unix = $sonOk; son_kontrol_unix = $simdi;
                        saglikli = $saglikli; neden = $neden; pc = [Environment]::MachineName }
    $icerik = ($yeni | ConvertTo-Json -Compress)
    $govde = @{ files = @{ 'hb.json' = @{ content = $icerik } } } | ConvertTo-Json -Depth 5 -Compress
    Invoke-RestMethod -Method Patch -Uri "https://api.github.com/gists/$gid" -Headers $bas -TimeoutSec 30 `
        -Body ([Text.Encoding]::UTF8.GetBytes($govde)) -ContentType 'application/json; charset=utf-8' | Out-Null
    Yaz ("gonderildi; saglikli={0}; {1}" -f $saglikli, $neden)
} catch {
    Yaz ("gonderilemedi: {0}" -f $_.Exception.Message)
}
exit 0
