@echo off
rem Haberler konusundaki bot mesajlarini 47 saat sonra siler (saatlik zamanlanmis gorev cagirir). Sohbet / Islem Analizi'ne dokunmaz.
set PYTHONIOENCODING=utf-8
set PYTHONUTF8=1
set MASA_HOME=%USERPROFILE%\kaya\masa
cd /d %MASA_HOME%
"%USERPROFILE%\.local\bin\uv.exe" run --python 3.11 --no-project --with tzdata telegram_konular.py --temizle >> logs\konu_temizle.out 2>&1
