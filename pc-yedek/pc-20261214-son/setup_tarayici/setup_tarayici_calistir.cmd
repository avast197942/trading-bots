@echo off
rem Setup Tarayici (15 dk) - ayri konu "Setup Tarayici". Token yalniz ortamdan/kayit defterinden, yazdirilmaz.
set PYTHONIOENCODING=utf-8
set PYTHONUTF8=1
set MASA_HOME=%USERPROFILE%\kaya\masa
set FOREXBOT_KANAL_ID=-1004294339593
set MASA_DRYRUN=0
rem Ayri konu "Setup Tarayici" kimligi (state\konular.json -> konular.setup_tarayici)
set SETUP_CHAT_ID=14965
rem Canli setup gonderimi (Mehmet onayi 2026-12-16 11:58). Kapatmak icin 0.
set SETUP_CANLI_GONDERIM=1
if not defined TELEGRAM_BOT_TOKEN for /f "tokens=2,*" %%A in ('reg query HKCU\Environment /v TELEGRAM_BOT_TOKEN 2^>nul ^| find "TELEGRAM_BOT_TOKEN"') do set "TELEGRAM_BOT_TOKEN=%%B"
cd /d "%USERPROFILE%\kaya\setup_tarayici"
"%USERPROFILE%\.local\bin\uv.exe" run --python 3.11 --no-project --with tzdata --with truststore --with certifi python calistir.py >> logs\setup_tarayici.out 2>&1
exit /b %ERRORLEVEL%

