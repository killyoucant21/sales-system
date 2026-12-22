@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ===== تثبيت المكتبات =====
python -m pip install -r requirements.txt || goto :err
echo ===== بناء البرنامج (فولدر + ملفاته حواليه زي برنامج الضرايب) =====
python -m PyInstaller --noconfirm --clean --onedir --windowed --name "Venezia_Sales" --icon assets\app.ico --add-data "assets;assets" main.py || goto :err
set "DEST=%LOCALAPPDATA%\Programs\Venezia_Sales"
echo ===== نسخ البرنامج إلى %DEST% =====
if exist "%DEST%" rmdir /s /q "%DEST%"
mkdir "%DEST%"
xcopy /e /i /y "dist\Venezia_Sales\*" "%DEST%\" || goto :err
echo ===== اختصار على سطح المكتب بشعار V =====
powershell -NoProfile -Command "$s=(New-Object -COM WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Desktop')+'\Venezia Sales.lnk'); $s.TargetPath='%DEST%\Venezia_Sales.exe'; $s.WorkingDirectory='%DEST%'; $s.IconLocation='%DEST%\Venezia_Sales.exe,0'; $s.Save()"
echo.
echo تم. البرنامج في: %DEST%\Venezia_Sales.exe
echo وفيه اختصار «Venezia Sales» بشعار الـ V على سطح المكتب.
pause
exit /b 0
:err
echo حصل خطأ — ابعتلي صورة الشاشة دي.
pause
exit /b 1
