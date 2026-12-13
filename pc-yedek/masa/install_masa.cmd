@echo off
rem Masa PC gorevleri (hepsi ucretsiz modeller, Grok kotasi 0). Calistirmadan once: kaya\masa klasoru dolu, MAIN_TELEGRAM_BOT_TOKEN ayarli.
rem Tum gorevler "Masa ..." adiyla kurulur. Kaldirmak icin: install_masa.cmd remove
setlocal
set R=%USERPROFILE%\kaya\masa\masa_run.cmd
if /i "%1"=="remove" goto remove
schtasks /create /f /tn "Masa Haber 5dk" /sc minute /mo 2  /tr "\"%R%\" masa_news --always"
schtasks /create /f /tn "Masa Veri Notlari"   /sc minute /mo 5  /tr "\"%R%\" masa_data"
schtasks /create /f /tn "Masa Hareket"        /sc minute /mo 5  /tr "\"%R%\" masa_move"
schtasks /create /f /tn "Masa Alarm"          /sc minute /mo 5  /tr "\"%R%\" masa_alarm"
schtasks /create /f /tn "Masa Sabah Listesi"  /sc minute /mo 15 /tr "\"%R%\" masa_sabah"
schtasks /create /f /tn "Masa Forexbot"       /sc minute /mo 30 /tr "\"%R%\" forexbot"
rem Gun sonu tutarlilik analizi: her gun 23:15 TSI (hafta ici tum semboller, hafta sonu yalniz BTC kaydi varsa)
schtasks /create /f /tn "Masa Tutarlilik"     /sc daily /st 23:15 /tr "\"%R%\" masa_tutarlilik"
rem Beklenen yon notu (ana grup): her sabah 10:00 TSI, 15 dk arayla 11:00e kadar tekrar dener (PC gec acilirsa); gunde bir kez gonderir
schtasks /create /f /tn "Masa Beklenen Yon"   /sc daily /st 10:00 /ri 15 /du 01:00 /tr "\"%R%\" masa_yon"
rem Haftalik bot karnesi: cuma 23:30 TSI (23:15 gunluk analizden sonra); PC gec acilirsa cumartesi 02:00ye kadar tekrar dener, haftada bir kez gonderir
schtasks /create /f /tn "Masa Haftalik Karne" /sc weekly /d FRI /st 23:30 /ri 15 /du 02:00 /tr "\"%R%\" masa_karne"
rem Dunya Ekonomik Takvim (ForexBot grubu konusu): 15 dk, 08:30 gunluk + pazartesi haftalik + 3* oncesi/sonrasi (dunya_takvim_calistir.cmd)
schtasks /create /f /tn "Masa Dunya Takvim"  /sc minute /mo 15 /tr "\"%USERPROFILE%\kaya\masa\dunya_takvim_calistir.cmd\""
schtasks /query /fo list | findstr /b /c:"TaskName:" | findstr /c:"Masa"
goto :eof
:remove
for %%T in ("Masa Haber 5dk" "Masa Veri Notlari" "Masa Hareket" "Masa Alarm" "Masa Sabah Listesi" "Masa Forexbot" "Masa Tutarlilik" "Masa Beklenen Yon" "Masa Haftalik Karne" "Masa Dunya Takvim") do schtasks /delete /f /tn %%T
