@echo off
cd /d "%~dp0"
call .venv\Scripts\activate.bat
python -m pytest tests/ -v
python -m ruff check .
pause
