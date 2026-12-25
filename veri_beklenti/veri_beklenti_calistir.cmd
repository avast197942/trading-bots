@echo off
rem 2*-3* Veri Beklentileri Botu (ayri konu 20307). Token yalniz ortamdan/kayit defterinden, yazdirilmaz.
set PYTHONIOENCODING=utf-8
set PYTHONUTF8=1
set FOREXBOT_KANAL_ID=-1004294339593
set VERI_BEKLENTI_KONU_ID=20307
rem Canli gonderim ACIK (1): konu 20307'ye canli yazar (25.12.2026, Mehmet sayfanin bos oldugunu bildirdi).
rem Kuru deneme icin ortamda VERI_BEKLENTI_CANLI_GONDERIM=0 verin veya --dry-run kullanin.
set VERI_BEKLENTI_CANLI_GONDERIM=1
if not defined TELEGRAM_BOT_TOKEN for /f "tokens=2,*" %%A in ('reg query HKCU\Environment /v TELEGRAM_BOT_TOKEN 2^>nul ^| find "TELEGRAM_BOT_TOKEN"') do set "TELEGRAM_BOT_TOKEN=%%B"
cd /d "%USERPROFILE%\kaya\veri_beklenti"
if not exist logs mkdir logs
"%USERPROFILE%\.local\bin\uv.exe" run --python 3.11 --no-project --with tzdata --with truststore --with certifi python calistir.py >> logs\veri_beklenti.out 2>&1
exit /b %ERRORLEVEL%
