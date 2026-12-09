# Ortak yardimcilar (diger betikler tarafindan yuklenir). Tek basina calistirilmaz.
function Test-Yonetici {
    $id = [Security.Principal.WindowsIdentity]::GetCurrent()
    return (New-Object Security.Principal.WindowsPrincipal($id)).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}

function Assert-Yonetici {
    if (-not (Test-Yonetici)) {
        Write-Host "HATA: Bu betik YONETICI olarak calistirilmali (PowerShell'e sag tik > Yonetici olarak calistir)." -ForegroundColor Red
        exit 2
    }
}

function Get-Gorev([string]$Ad) {
    return Get-ScheduledTask -TaskName $Ad -TaskPath '\' -ErrorAction SilentlyContinue
}
