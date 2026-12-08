@echo off
REM One-time setup: creates .venv, installs dependencies, creates .env
cd /d "%~dp0"
where python >nul 2>nul || (echo Python 3.11+ was not found. Install it from python.org and tick "Add to PATH". & pause & exit /b 1)
if not exist .venv python -m venv .venv
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements-dev.txt || (echo Install failed. & pause & exit /b 1)
if not exist .env copy .env.example .env >nul
echo.
echo Setup complete. Double-click run_ui.bat to start GhostHands.
pause
