@echo off
chcp 65001 >nul
cd /d %~dp0..
set VENEZIA_DB=sqlite:///%cd%\venezia_web.db
set PORT=8000
echo ====================================================
echo   سيراميكا فينيسيا - نسخة الويب
echo   افتح المتصفح على:  http://127.0.0.1:8000
echo   او من الشبكة على:  http://IP-الجهاز:8000
echo ====================================================
python web\app.py
pause
