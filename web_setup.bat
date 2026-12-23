@echo off
chcp 65001 >nul
REM ============================================================
REM   تظبيط الويب على السيرفر (شغّله مرة واحدة كـ Administrator):
REM   1) يخلّي الويب يشتغل تلقائي كل ما الجهاز يفتح.
REM   2) يعمل حفظ تلقائي يومي لملفات الويب.
REM ============================================================

REM ====== عدّل دول حسب سيرفرك ======
set "WEB_DIR=C:\VeneziaWeb"
set "BACKUP_TIME=22:00"
REM ==================================

echo جاري التظبيط...

REM 1) تشغيل الويب تلقائي عند إقلاع الجهاز
schtasks /create /tn "VeneziaWebStart" /tr "\"%WEB_DIR%\Venezia_Web.exe\"" /sc onstart /rl highest /f
if errorlevel 1 goto :err

REM 2) حفظ تلقائي يومي لملفات الويب
schtasks /create /tn "VeneziaWebBackup" /tr "\"%~dp0web_backup.bat\"" /sc daily /st %BACKUP_TIME% /rl highest /f
if errorlevel 1 goto :err

echo.
echo ======================================================
echo  تم ✓
echo  - الويب هيشتغل لوحده كل ما الجهاز يفتح.
echo  - ملفات الويب هتتحفظ كل يوم الساعة %BACKUP_TIME%.
echo  لتشغيل الويب دلوقتي من غير ريستارت:  "%WEB_DIR%\Venezia_Web.exe"
echo ======================================================
pause
exit /b 0

:err
echo فشل — شغّل الملف ده كـ Administrator (كليك يمين ^> Run as administrator).
pause
exit /b 1
