@echo off
REM Runs the Notepad demo from the terminal. Do not touch mouse/keyboard while it runs.
REM Emergency stop: slam the mouse into any screen corner (PyAutoGUI fail-safe).
cd /d "%~dp0"
if not exist .venv\Scripts\activate.bat (echo Run setup_windows.bat first. & pause & exit /b 1)
call .venv\Scripts\activate.bat
python main.py --demo-notepad
pause
