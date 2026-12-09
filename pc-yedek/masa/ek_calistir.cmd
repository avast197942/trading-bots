@echo off
rem Ek dongu (takvim uyarisi + COT + yogunlasma ozeti). Kullanim: ek_calistir.cmd [arg]
set PYTHONIOENCODING=utf-8
set PYTHONUTF8=1
set MASA_HOME=%USERPROFILE%\kaya\masa
cd /d %MASA_HOME%
if not exist logs mkdir logs
"%USERPROFILE%\.local\bin\uv.exe" run --python 3.11 --no-project --with tzdata --with truststore --with certifi --with matplotlib ek_dongu.py %1 %2 %3 >> logs\ek_dongu.out 2>&1
