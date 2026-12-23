@echo off
chcp 65001 >nul
REM ============================================================
REM   تحديث الويب لنسخة جديدة — مع الحفاظ على web_config.txt
REM   حطّ فولدر النسخة الجديدة (اسمه Venezia_Web) جنب الملف ده وشغّله.
REM ============================================================

REM ====== مكان الويب المثبّت ======
set "WEB_DIR=C:\VeneziaWeb"
set "NEW_DIR=%~dp0Venezia_Web"
REM ================================

if not exist "%NEW_DIR%\Venezia_Web.exe" (
  echo مش لاقي النسخة الجديدة في: %NEW_DIR%
  echo حطّ فولدر Venezia_Web الجديد جنب الملف ده.
  pause & exit /b 1
)

echo 1) بحفظ web_config.txt الحالي...
if exist "%WEB_DIR%\web_config.txt" copy /y "%WEB_DIR%\web_config.txt" "%TEMP%\venezia_web_config_keep.txt" >nul

echo 2) بقفل الويب الشغّال...
taskkill /im Venezia_Web.exe /f >nul 2>&1
timeout /t 2 >nul

echo 3) بنسخ ملفات النسخة الجديدة...
if not exist "%WEB_DIR%" mkdir "%WEB_DIR%"
xcopy /e /i /y "%NEW_DIR%\*" "%WEB_DIR%\" >nul
if errorlevel 1 (echo فشل النسخ & pause & exit /b 1)

echo 4) برجّع web_config.txt بتاعك في مكانه...
if exist "%TEMP%\venezia_web_config_keep.txt" copy /y "%TEMP%\venezia_web_config_keep.txt" "%WEB_DIR%\web_config.txt" >nul

echo 5) بشغّل الويب الجديد...
start "" "%WEB_DIR%\Venezia_Web.exe"

echo.
echo تم التحديث — و web_config.txt فضل زي ما هو. الناس يعملوا Refresh للمتصفح.
pause
exit /b 0
