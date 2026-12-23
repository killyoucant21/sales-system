@echo off
chcp 65001 >nul
REM ============================================================
REM   نسخة احتياطية من قاعدة بيانات فينيسيا (SQL Server)
REM   بتطلّع ملف .bak مؤرّخ في فولدر بعيد عن قرص C.
REM ============================================================

REM ====== عدّل الإعدادات دي مرة واحدة حسب سيرفرك ======
set "SERVER=.\SQLEXPRESS"
set "DBNAME=VeneziaSales"
set "BACKUP_DIR=D:\VeneziaBackups"
REM لو Windows Authentication: سيب AUTH=-E
REM لو SQL Login: امسح السطر اللي تحت وحط:  set "AUTH=-U sa -P باسوردك"
set "AUTH=-E"
REM ====================================================

if not exist "%BACKUP_DIR%" mkdir "%BACKUP_DIR%"

REM اسم الملف بالتاريخ والوقت
set "TS=%date:~-4%-%date:~3,2%-%date:~0,2%_%time:~0,2%%time:~3,2%"
set "TS=%TS: =0%"
set "FILE=%BACKUP_DIR%\%DBNAME%_%TS%.bak"

echo جاري أخذ نسخة احتياطية...
sqlcmd -S %SERVER% %AUTH% -Q "BACKUP DATABASE [%DBNAME%] TO DISK=N'%FILE%' WITH INIT, STATS=10"
if errorlevel 1 (
  echo.
  echo ======================================================
  echo  فشلت النسخة الاحتياطية — راجع اسم السيرفر/القاعدة/الصلاحيات.
  echo  ملاحظة: حساب خدمة SQL Server لازم يقدر يكتب في %BACKUP_DIR%
  echo ======================================================
  pause
  exit /b 1
)

REM احذف النسخ الأقدم من 30 يوم (عشان الهارد ما يمتلئش)
forfiles /p "%BACKUP_DIR%" /m *.bak /d -30 /c "cmd /c del @path" 2>nul

echo.
echo تمّت النسخة الاحتياطية: %FILE%
exit /b 0
