@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0"

echo ============================================================
echo   AgriMandi Intelligence - Local Windows Setup
echo ============================================================

python --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python is not installed or not on PATH. Please install Python 3.12+.
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo [1/6] Creating virtual environment in .venv ...
    python -m venv .venv
    if errorlevel 1 (
        echo [ERROR] Failed to create virtual environment.
        exit /b 1
    )
) else (
    echo [1/6] Existing .venv found.
)

echo [2/6] Installing Python dependencies ...
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install --no-binary sqlalchemy -r requirements.txt
if errorlevel 1 (
    echo [ERROR] Dependency installation failed.
    exit /b 1
)

echo [3/6] Initializing .env, directories, SQLite database & migrations ...
".venv\Scripts\python.exe" scripts\setup_database.py
if errorlevel 1 (
    echo [ERROR] Database setup failed.
    exit /b 1
)

echo [4/6] Generating SVG branding assets ...
".venv\Scripts\python.exe" scripts\generate_svg_assets.py

echo [5/6] Generating reproducible synthetic demonstration datasets ...
".venv\Scripts\python.exe" scripts\seed_demo_data.py
if errorlevel 1 (
    echo [ERROR] Demonstration data generation failed.
    exit /b 1
)

echo [6/6] Training baseline & ML forecasting models and computing metrics ...
".venv\Scripts\python.exe" scripts\train_models.py

echo.
echo ============================================================
echo   Setup Completed Successfully!
echo   To create an Administrator account, run:
echo     .venv\Scripts\python.exe scripts\create_admin.py
echo   To start the web application:
echo     run.bat  (opens http://127.0.0.1:8000)
echo ============================================================
endlocal
