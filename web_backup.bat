@echo off
chcp 65001 >nul
REM ============================================================
REM   حفظ تلقائي لكل ملفات الويب (ومعاها web_config.txt)
REM   بيطلّع ملف مضغوط مؤرّخ في فولدر النسخ، وبيحذف الأقدم من 30 يوم.
REM ============================================================

REM ====== عدّل المكانين دول مرة واحدة ======
set "WEB_DIR=C:\VeneziaWeb"
set "BACKUP_DIR=D:\VeneziaWebBackups"
REM =========================================

if not exist "%BACKUP_DIR%" mkdir "%BACKUP_DIR%"

set "TS=%date:~-4%-%date:~3,2%-%date:~0,2%_%time:~0,2%%time:~3,2%"
set "TS=%TS: =0%"
set "ZIP=%BACKUP_DIR%\VeneziaWeb_%TS%.zip"

echo جاري حفظ نسخة من ملفات الويب...
powershell -NoProfile -Command "Compress-Archive -Path '%WEB_DIR%\*' -DestinationPath '%ZIP%' -Force"
if errorlevel 1 (
  echo فشل الحفظ — راجع إن المسار %WEB_DIR% صح.
  exit /b 1
)

echo تمّت النسخة: %ZIP%
exit /b 0
