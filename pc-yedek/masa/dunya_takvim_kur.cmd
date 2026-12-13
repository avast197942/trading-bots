@echo off
rem Yalniz 'Masa Dunya Takvim' gorevini kurar (diger Masa gorevlerine dokunmaz). Kaldirmak: dunya_takvim_kur.cmd remove
rem Kullanici 'ad' olarak, oturum acikken calisir (yonetici gerekmez). Ilk calismada bot konuyu kendisi acar ve kapatir (yalniz yoneticiler yazar).
setlocal
set R=%USERPROFILE%\kaya\masa\dunya_takvim_calistir.cmd
if /i "%1"=="remove" goto remove
schtasks /create /f /tn "Masa Dunya Takvim" /sc minute /mo 15 /tr "\"%R%\""
schtasks /query /tn "Masa Dunya Takvim" /fo list
goto :eof
:remove
schtasks /delete /f /tn "Masa Dunya Takvim"
