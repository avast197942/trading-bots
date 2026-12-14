@echo off
rem Usage: masa_run.cmd <script-without-.py> [args]   e.g. masa_run.cmd masa_news
set PYTHONIOENCODING=utf-8
set PYTHONUTF8=1
set MASA_HOME=%USERPROFILE%\kaya\masa
cd /d %MASA_HOME%
if not exist logs mkdir logs
"%USERPROFILE%\.local\bin\uv.exe" run --python 3.11 --no-project --with tzdata --with truststore --with certifi %1.py %2 %3 >> logs\%1.out 2>&1

