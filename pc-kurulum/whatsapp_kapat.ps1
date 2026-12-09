<#
.SYNOPSIS
  Oturum acildiginda WhatsApp masaustu uygulamasini ve WhatsApp pencerelerini kapatir. "WhatsApp Kapat" gorevini kurar.
.DESCRIPTION
  Iki kullanim:
    1) Kurulum : powershell -ExecutionPolicy Bypass -File .\whatsapp_kapat.ps1          (gorevi kurar; yonetici gerekir)
                 powershell -ExecutionPolicy Bypass -File .\whatsapp_kapat.ps1 -Kaldir (gorevi siler)
    2) Calisma : powershell -ExecutionPolicy Bypass -File .\whatsapp_kapat.ps1 -Calistir (gorev bunu cagirir)
       Oturum acildiktan ~30 sn sonra baslar; ~3 dakika boyunca her 15 sn'de bir kontrol eder (gec acilan WhatsApp'i da yakalar).
  Ne kapatilir:
    - WhatsApp masaustu: WhatsApp.exe (klasik) ve WhatsApp.Root.exe / WhatsAppDesktop.exe (Store / yeni uygulama)
    - WhatsApp Web: yalnizca BASLIGINDA "WhatsApp" gecen pencereler (kurulu PWA uygulama penceresi ya da WhatsApp'in AKTIF sekme
      oldugu tarayici penceresi). Pencereye WM_CLOSE gonderilir; tarayici sureci ASLA sonlandirilmaz.
  Sinir: Cok sekmeli bir pencerede WhatsApp arka plandaki bir sekmede ise pencere basligi baska sekmenin adini gosterir; bu durumda
  o sekme guvenilir bicimde kapatilamaz (tarayiciya dokunmadan sekmeyi ayirt etmenin yolu yok).
#>
param([switch]$Calistir, [switch]$Kaldir, [int]$SureSn = 180, [int]$AralikSn = 15)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot '_ortak.ps1')
$GorevAdi = 'WhatsApp Kapat'
$Gunluk = Join-Path $PSScriptRoot 'logs\whatsapp_kapat.log'

function Yaz([string]$m) {
    try {
        New-Item -ItemType Directory -Force -Path (Split-Path $Gunluk) | Out-Null
        Add-Content -Path $Gunluk -Value ("[{0:yyyy-MM-dd HH:mm:ss}] {1}" -f (Get-Date), $m) -Encoding UTF8
    } catch {}
}

if (-not $Calistir) {
    Assert-Yonetici
    if ($Kaldir) {
        if (Get-Gorev $GorevAdi) { Unregister-ScheduledTask -TaskName $GorevAdi -Confirm:$false; Write-Host "Silindi: $GorevAdi" } else { Write-Host "Yok: $GorevAdi" }
        exit 0
    }
    $kullanici = "$env:USERDOMAIN\$env:USERNAME"
    $ps = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
    $arg = "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$PSCommandPath`" -Calistir"
    $eylem = New-ScheduledTaskAction -Execute $ps -Argument $arg
    $tetik = New-ScheduledTaskTrigger -AtLogOn -User $kullanici
    $tetik.Delay = 'PT30S'
    $ilk = New-ScheduledTaskPrincipal -UserId $kullanici -LogonType Interactive -RunLevel Limited
    $ayar = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Minutes 10) -MultipleInstances IgnoreNew
    Register-ScheduledTask -TaskName $GorevAdi -Action $eylem -Trigger $tetik -Principal $ilk -Settings $ayar `
        -Description 'Oturum acilinca WhatsApp masaustu + WhatsApp pencerelerini kapatir (3 dk boyunca 15 sn arayla)' -Force | Out-Null
    Write-Host "Kuruldu: $GorevAdi (kullanici: $kullanici, oturum acildiktan 30 sn sonra)"
    exit 0
}

# ---------------- calisma kismi ----------------
if (-not ('FbPencere' -as [type])) {
    Add-Type -Namespace '' -Name FbPencere -MemberDefinition @'
[DllImport("user32.dll")] public static extern bool EnumWindows(EnumProc cb, IntPtr l);
public delegate bool EnumProc(IntPtr h, IntPtr l);
[DllImport("user32.dll")] public static extern int GetWindowText(IntPtr h, System.Text.StringBuilder s, int n);
[DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr h);
[DllImport("user32.dll", CharSet=CharSet.Auto)] public static extern IntPtr SendMessage(IntPtr h, uint m, IntPtr w, IntPtr l);
'@
}

function Get-WhatsAppPencereleri {
    $liste = New-Object System.Collections.ArrayList
    $cb = [FbPencere+EnumProc]{
        param($h, $l)
        if ([FbPencere]::IsWindowVisible($h)) {
            $sb = New-Object System.Text.StringBuilder 512
            [void][FbPencere]::GetWindowText($h, $sb, 512)
            $t = $sb.ToString()
            if ($t -match '(?i)whatsapp') { [void]$liste.Add([pscustomobject]@{ H = $h; Baslik = $t }) }
        }
        return $true
    }
    [void][FbPencere]::EnumWindows($cb, [IntPtr]::Zero)
    return $liste
}

function Kapat-BirTur {
    # 1) masaustu uygulamasi
    $adlar = 'WhatsApp', 'WhatsApp.Root', 'WhatsAppDesktop', 'WhatsAppBeta'
    foreach ($a in $adlar) {
        Get-Process -Name $a -ErrorAction SilentlyContinue | ForEach-Object {
            try { Stop-Process -Id $_.Id -Force -ErrorAction Stop; Yaz "masaustu kapatildi: $($_.ProcessName) ($($_.Id))" } catch { Yaz "kapatilamadi: $($_.ProcessName)" }
        }
    }
    # 2) WhatsApp baslikli pencereler (PWA / aktif sekme) - sadece WM_CLOSE
    $tarayicilar = 'chrome', 'msedge', 'firefox', 'brave', 'opera', 'vivaldi'
    foreach ($p in (Get-WhatsAppPencereleri)) {
        $surec = Get-Process | Where-Object { $_.MainWindowHandle -eq $p.H } | Select-Object -First 1
        if ($surec -and ($tarayicilar -contains $surec.ProcessName.ToLower())) {
            # tarayici penceresi: aktif sekme WhatsApp ise baslik "WhatsApp - Google Chrome" gibi olur -> pencereyi kapat (sureci degil)
            [void][FbPencere]::SendMessage($p.H, 0x0010, [IntPtr]::Zero, [IntPtr]::Zero)
            Yaz "WhatsApp tarayici penceresine WM_CLOSE: '$($p.Baslik)' ($($surec.ProcessName))"
        } elseif ($surec -and $surec.ProcessName -match '(?i)whatsapp') {
            # masaustu uygulama penceresi
            [void][FbPencere]::SendMessage($p.H, 0x0010, [IntPtr]::Zero, [IntPtr]::Zero)
            Yaz "WhatsApp uygulama penceresine WM_CLOSE: '$($p.Baslik)'"
        } elseif (-not $surec) {
            # ana penceresi olmayan (PWA) pencere: yine WM_CLOSE
            [void][FbPencere]::SendMessage($p.H, 0x0010, [IntPtr]::Zero, [IntPtr]::Zero)
            Yaz "WhatsApp penceresine WM_CLOSE: '$($p.Baslik)'"
        }
    }
}

Yaz 'basladi'
$son = (Get-Date).AddSeconds($SureSn)
while ((Get-Date) -lt $son) {
    try { Kapat-BirTur } catch { Yaz ("hata: " + $_.Exception.Message) }
    Start-Sleep -Seconds $AralikSn
}
Yaz 'bitti'
