@echo off
chcp 65001 >nul
cd /d %~dp0..
REM === عدّل البيانات دي ببيانات SQL Server عندك ===
set VENEZIA_DB=mssql+pyodbc://USER:PASS@SERVER/DBNAME?driver=ODBC+Driver+17+for+SQL+Server
set PORT=8000
echo   افتح المتصفح على http://127.0.0.1:8000  (او http://IP-الجهاز:8000)
python web\app.py
pause
