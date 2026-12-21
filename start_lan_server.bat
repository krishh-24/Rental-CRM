@echo off
TITLE Rental CRM - LAN Server Launcher
COLOR 0B
echo ===============================================================================
echo            RENTAL CRM - PRIVATE FAMILY LOCAL WI-FI (LAN) SERVER
echo ===============================================================================
echo.

cd /d "%~dp0"

REM 1. Ensure Docker PostgreSQL Container is Running
echo [1/3] Checking PostgreSQL Docker Container...
docker inspect -f "{{.State.Running}}" rental_crm_postgres 2>nul | findstr "true" >nul
if %errorlevel% neq 0 (
    echo     Starting PostgreSQL container (rental_crm_postgres)...
    docker start rental_crm_postgres >nul 2>&1
    if %errorlevel% neq 0 (
        echo [!] WARNING: Could not start Docker container. Ensure Docker Desktop is running.
    ) else (
        echo [OK] PostgreSQL container started.
    )
) else (
    echo [OK] PostgreSQL container is already running.
)

REM 2. Activate Python Virtual Environment
echo [2/3] Activating Virtual Environment...
if exist ".venv\Scripts\activate.bat" (
    call .venv\Scripts\activate.bat
) else (
    echo [!] Warning: .venv not found. Using system python.
)

REM 3. Launch Django in LAN Mode
echo [3/3] Starting Django in LAN Mode (DEBUG=False, 0.0.0.0:8000)...
echo.
python manage.py run_lan

pause
