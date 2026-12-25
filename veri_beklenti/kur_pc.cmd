@echo off
rem veri_beklenti ofis kurulumu: yedek alir, dosyalari kopyalar, 3 gorevi kurar, kuru deneme yapar.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0kur_pc.ps1"
echo.
pause
