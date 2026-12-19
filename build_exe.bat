@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ===== تثبيت المكتبات =====
python -m pip install -r requirements.txt || goto :err
echo ===== بناء البرنامج =====
python -m PyInstaller --noconfirm --clean --onefile --windowed --name VeneziaSales --icon assets\app.ico --add-data "assets;assets" main.py || goto :err
if not exist "C:\VeneziaSales" mkdir "C:\VeneziaSales"
copy /y dist\VeneziaSales.exe "C:\VeneziaSales\VeneziaSales.exe"
echo.
echo تم. البرنامج في C:\VeneziaSales\VeneziaSales.exe
powershell -NoProfile -Command "$s=(New-Object -COM WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Desktop')+'\Venezia Sales.lnk'); $s.TargetPath='C:\VeneziaSales\VeneziaSales.exe'; $s.WorkingDirectory='C:\VeneziaSales'; $s.Save()"
pause
exit /b 0
:err
echo حصل خطأ — ابعتلي صورة الشاشة دي.
pause
