@echo off
cd /d "%~dp0"
if not exist venv\setup-done.txt (
    call setup.bat
    if errorlevel 1 (
        pause
        exit /b 1
    )
)
venv\Scripts\python.exe main.py
if errorlevel 1 pause
