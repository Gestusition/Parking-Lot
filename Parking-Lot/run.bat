@echo off
cd /d "%~dp0"
if not exist venv\Scripts\python.exe (
    echo The virtual environment is missing. See README.md for the setup.
    pause
    exit /b 1
)
venv\Scripts\python.exe main.py
pause
