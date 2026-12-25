@echo off
rem FoReX Bizim Isimiz kanali: yalniz 3 yildiz veri gunlerinde 13:00 TSI beklenti + igne seviyeleri. Token yazdirilmaz.
set PYTHONIOENCODING=utf-8
set PYTHONUTF8=1
set FOREXBIZIM_3YILDIZ_CANLI=1
cd /d "%USERPROFILE%\kaya\veri_beklenti"
if not exist logs mkdir logs
"%USERPROFILE%\.local\bin\uv.exe" run --python 3.11 --no-project --with tzdata --with truststore --with certifi python forexbizimisimiz_3yildiz.py >> logs\forexbizimisimiz_3yildiz.out 2>&1
exit /b %ERRORLEVEL%
