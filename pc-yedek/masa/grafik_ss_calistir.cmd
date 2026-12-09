@echo off
rem Grafik SS Analiz Botu - Telegram dinleyici (TELEGRAM_BOT_TOKEN / ForexBot). Cokerse 20 sn sonra yeniden baslar. Baska kopya varsa (kod 5) sessizce cikar.
set PYTHONIOENCODING=utf-8
set PYTHONUTF8=1
set MASA_HOME=%USERPROFILE%\kaya\masa
cd /d %MASA_HOME%
if not exist logs mkdir logs
:dongu
"%USERPROFILE%\.local\bin\uv.exe" run --python 3.11 --no-project --with tzdata --with matplotlib grafik_ss_telegram.py >> logs\grafik_ss_telegram.out 2>&1
if %errorlevel%==5 exit /b 0
ping -n 21 127.0.0.1 >nul
goto dongu
