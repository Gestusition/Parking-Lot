@echo off
rem Creates the environment with the exact versions that are known to work.
rem   setup.bat        chooses by itself
rem   setup.bat cpu    never uses the graphics card
rem   setup.bat gpu    NVIDIA graphics card
setlocal
cd /d "%~dp0"

set KIND=%1
if "%KIND%"=="" (
    where nvidia-smi >nul 2>nul && set KIND=gpu || set KIND=cpu
)
if "%KIND%"=="cpu" set FILE=requirements.txt
if "%KIND%"=="gpu" set FILE=requirements-gpu.txt
if not defined FILE (
    echo Use: setup.bat, setup.bat cpu or setup.bat gpu
    exit /b 1
)

set PY=
for %%V in (3.13 3.12) do (
    py -%%V -c "" >nul 2>nul && set PY=py -%%V
)
if not defined PY (
    python -c "import sys; sys.exit(sys.version_info[:2] not in ((3, 12), (3, 13)))" >nul 2>nul && set PY=python
)
if not defined PY (
    echo Python 3.12 or 3.13 is needed: https://www.python.org/downloads/
    exit /b 1
)

echo Installing for: %KIND%
rem --clear removes packages of an older setup, which would not fit together.
%PY% -m venv --clear venv || exit /b 1
venv\Scripts\python.exe -m pip install --disable-pip-version-check -r %FILE% || exit /b 1
venv\Scripts\python.exe -m pip check || exit /b 1
rem run.bat looks for this file, so an interrupted setup starts again.
echo %KIND%> venv\setup-done.txt
echo.
echo Done. Start the program with run.bat
