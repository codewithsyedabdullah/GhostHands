@echo off
setlocal
title GhostHands Launcher
cd /d "%~dp0"

where python >nul 2>&1
if errorlevel 1 (
    echo [GhostHands] Python was not found in PATH. Install Python 3.10+ first.
    pause
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo [GhostHands] Creating virtual environment...
    python -m venv .venv
)

call ".venv\Scripts\activate.bat"
python -c "import PySide6" >nul 2>&1
if errorlevel 1 (
    echo [GhostHands] Installing dependencies...
    python -m pip install --upgrade pip >nul
    python -m pip install -r requirements.txt
)

echo [GhostHands] Running diagnostics...
python main.py --doctor
echo [GhostHands] Launching GhostHands UI...
python main.py
if errorlevel 1 pause
