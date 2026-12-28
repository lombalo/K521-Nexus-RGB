@echo off
title K521 Nexus RGB - run from source
cd /d "%~dp0"

REM Run without building an exe. Needs Python on this PC.
set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY (
    where python >nul 2>nul && set "PY=python"
)
if not defined PY (
    echo [!] Python not found. Run BUILD_WINDOWS.bat once instead - it installs
    echo     everything and produces dist\K521_Nexus_RGB.exe
    pause
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    %PY% -m venv .venv
    call ".venv\Scripts\activate.bat"
    pip install -r requirements.txt
) else (
    call ".venv\Scripts\activate.bat"
)
python run.py
pause
