@echo off
rem Haftalik Sinyal Karnesi (TP/SL Takibi). Varsayilan konu: 14965. Token yazdirilmaz.
set PYTHONIOENCODING=utf-8
set PYTHONUTF8=1
set MASA_HOME=%USERPROFILE%\kaya\masa
set FOREXBOT_KANAL_ID=-1004294339593
set KARNE_TOPIC_ID=14965
rem Canli gonderim varsayilan olarak KAPALI (0). Mehmet onayi sonrasi 1 yapilir.
set KARNE_CANLI_GONDERIM=0
if not defined TELEGRAM_BOT_TOKEN for /f "tokens=2,*" %%A in ('reg query HKCU\Environment /v TELEGRAM_BOT_TOKEN 2^>nul ^| find "TELEGRAM_BOT_TOKEN"') do set "TELEGRAM_BOT_TOKEN=%%B"
cd /d "%USERPROFILE%\kaya\sinyal_karne"
if not exist logs mkdir logs
"%USERPROFILE%\.local\bin\uv.exe" run --python 3.11 --no-project --with tzdata --with truststore --with certifi python sinyal_karne.py --gun 7 >> logs\sinyal_karne.out 2>&1
exit /b %ERRORLEVEL%
