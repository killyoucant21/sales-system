@echo off
chcp 65001 >nul
REM ============================================================
REM   تفعيل النسخ الاحتياطي التلقائي اليومي
REM   بيعمل "مهمة ويندوز" تشغّل backup_sql.bat كل يوم.
REM   شغّله مرة واحدة بس (كـ Administrator).
REM ============================================================

REM وقت النسخة اليومية (24 ساعة) — غيّره لو حابب
set "RUNTIME=23:00"

schtasks /create /tn "VeneziaDailyBackup" /tr "\"%~dp0backup_sql.bat\"" /sc daily /st %RUNTIME% /rl highest /f
if errorlevel 1 (
  echo فشل التفعيل — شغّل الملف ده كـ Administrator (كليك يمين ^> Run as administrator).
  pause
  exit /b 1
)
echo.
echo تم تفعيل النسخ الاحتياطي التلقائي كل يوم الساعة %RUNTIME%.
echo تقدر تشوفها/تغيّرها من: Task Scheduler ^> VeneziaDailyBackup
echo ولإلغائها:  schtasks /delete /tn "VeneziaDailyBackup" /f
pause
