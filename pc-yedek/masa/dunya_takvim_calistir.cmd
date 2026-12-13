@echo off
rem Dunya Ekonomik Takvim (ForexBot grubu konusu "Dunya Ekonomik Takvim"). Gorev: 'Masa Dunya Takvim' (15 dk'da bir, --oto).
rem Elle deneme (Telegram'a GONDERMEZ): dunya_takvim_calistir.cmd --dry-run --gunluk   |  kaynak testi: dunya_takvim_calistir.cmd --kaynak-test
set PYTHONIOENCODING=utf-8
set PYTHONUTF8=1
set MASA_HOME=%USERPROFILE%\kaya\masa
cd /d %MASA_HOME%
if not exist logs mkdir logs
"%USERPROFILE%\.local\bin\uv.exe" run --python 3.11 --no-project --with tzdata --with truststore --with certifi --with fpdf2 dunya_takvim.py %* >> logs\dunya_takvim.out 2>&1
