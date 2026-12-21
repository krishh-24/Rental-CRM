@echo off
TITLE Rental CRM - Database Backup
COLOR 0A
echo ===============================================================================
echo                RENTAL CRM - AUTOMATED DATABASE BACKUP
echo ===============================================================================
echo.

cd /d "%~dp0"

if exist ".venv\Scripts\python.exe" (
    .venv\Scripts\python.exe manage.py backup_db
) else (
    python manage.py backup_db
)

echo.
echo Backup operation finished.
timeout /t 5
