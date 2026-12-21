# PowerShell Script to Launch Rental CRM in Secure Private LAN Mode
[CmdletBinding()]
param(
    [int]$Port = 8000
)

$ErrorActionPreference = "Continue"
$Host.UI.RawUI.WindowTitle = "Rental CRM - LAN Server"

Write-Host "===============================================================================" -ForegroundColor Cyan
Write-Host "          RENTAL MANAGEMENT CRM — PRIVATE FAMILY WI-FI (LAN) SERVER            " -ForegroundColor Cyan
Write-Host "===============================================================================" -ForegroundColor Cyan
Write-Host ""

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $ScriptDir

# 1. Check PostgreSQL Docker Container
Write-Host "[1/3] Checking PostgreSQL container status..." -ForegroundColor Yellow
$containerStatus = docker inspect -f '{{.State.Running}}' rental_crm_postgres 2>$null
if ($containerStatus -ne "true") {
    Write-Host "      Starting rental_crm_postgres container..." -ForegroundColor DarkYellow
    docker start rental_crm_postgres | Out-Null
    if ($LASTEXITCODE -eq 0) {
        Write-Host "      [OK] PostgreSQL container started." -ForegroundColor Green
    } else {
        Write-Host "      [!] WARNING: Docker Desktop may not be running." -ForegroundColor Red
    }
} else {
    Write-Host "      [OK] PostgreSQL container is running." -ForegroundColor Green
}

# 2. Virtual Environment
Write-Host "[2/3] Checking Python virtual environment..." -ForegroundColor Yellow
$PythonExe = Join-Path $ScriptDir ".venv\Scripts\python.exe"
if (-not (Test-Path $PythonExe)) {
    $PythonExe = "python"
}
Write-Host "      [OK] Using Python interpreter: $PythonExe" -ForegroundColor Green

# 3. Start Server
Write-Host "[3/3] Launching Django in secure LAN mode..." -ForegroundColor Yellow
Write-Host ""

& $PythonExe manage.py run_lan --port $Port
