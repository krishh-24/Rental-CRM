@echo off
TITLE Rental CRM - Database Integrity Check
COLOR 0E
echo ===============================================================================
echo            RENTAL CRM - DATABASE INTEGRITY & FORMULA CHECK
echo ===============================================================================
echo.

cd /d "%~dp0"

if exist ".venv\Scripts\python.exe" (
    .venv\Scripts\python.exe manage.py check_db_integrity
) else (
    python manage.py check_db_integrity
)

echo.
pause
