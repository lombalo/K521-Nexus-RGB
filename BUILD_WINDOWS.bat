@echo off
setlocal EnableDelayedExpansion
title K521 Nexus RGB v1.12.1 - EXE Builder
echo ============================================================
echo   K521 Nexus RGB - one-click EXE builder  (v1.12.1)
echo   unofficial Redragon K521 lighting tool
echo ============================================================
echo.
cd /d "%~dp0"

REM ------------------------------------------------ find python
set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY (
    where python >nul 2>nul && set "PY=python"
)
if not defined PY (
    echo [!] Python not found on this PC.
    echo     Trying to install it with winget ^(needs Windows 10/11^)...
    winget install -e --id Python.Python.3.12 --accept-source-agreements --accept-package-agreements
    if errorlevel 1 (
        echo.
        echo [X] Could not install Python automatically.
        echo     1. Download Python from https://www.python.org/downloads/
        echo     2. During setup CHECK "Add python.exe to PATH"
        echo     3. Run this file again.
        pause
        exit /b 1
    )
    set "PY=python"
    echo [i] Python installed. If this script still cannot find it, close and
    echo     reopen the terminal, then run this file again.
)
echo [i] Using Python: %PY%

REM ------------------------------------------------ venv
if not exist ".venv\Scripts\python.exe" (
    echo [i] Creating virtual environment...
    %PY% -m venv .venv || goto :err
)
call ".venv\Scripts\activate.bat"

REM ------------------------------------------------ fix the HID backend
REM The PyPI package "hid" is a DIFFERENT pure-Python package that loads an
REM external hidapi.dll and its import FAILS inside the exe. The project uses
REM "hidapi" - compiled and self-contained.
echo [i] Removing the broken/conflicting "hid" package if present...
python -m pip uninstall -y hid >nul 2>nul

echo [i] Installing dependencies ^(first run downloads ~60 MB^)...
python -m pip install --upgrade pip >nul
python -m pip install -r requirements.txt pyinstaller || goto :err

REM ------------------------------------------------ verify HID backend
echo [i] Verifying the HID backend before building...
python -c "import hid, sys; sys.exit(0 if hasattr(hid, 'device') and hasattr(hid, 'enumerate') else 3)" || goto :hiderr
python -c "import hid; print('    HID backend OK:', hid.__name__)"

REM ------------------------------------------------ offline self-test
echo [i] Running the offline protocol self-test (no keyboard needed)...
python run.py --selftest || goto :testerr

REM ------------------------------------------------ build
echo [i] Building K521_Nexus_RGB.exe ^(GUI^) ...
pyinstaller --noconfirm --clean K521_Nexus_RGB.spec >build_gui.log 2>&1 || goto :err
if not exist "dist\K521_Nexus_RGB.exe" goto :err

echo [i] Building K521_Probe.exe ^(console probe for the PC with the keyboard^) ...
pyinstaller --noconfirm --clean K521_Probe.spec >build_probe.log 2>&1 || goto :err
if not exist "dist\K521_Probe.exe" goto :err
del /q build_gui.log build_probe.log >nul 2>nul

echo.
echo ============================================================
echo   DONE!  K521 Nexus RGB v1.12.1
echo.
echo   dist\K521_Nexus_RGB.exe   the app - copy it to ANY Windows PC
echo   dist\K521_Probe.exe       diagnostic probe, writes probe_report.txt
echo ============================================================
echo.
pause
exit /b 0

:hiderr
echo.
echo [X] The HID backend did not import in the build environment.
echo     Fix it with these two commands, then run this file again:
echo         python -m pip uninstall -y hid
echo         python -m pip install hidapi
echo     Note: the PyPI package named "hid" must NOT be installed - it has
echo     the same module name but needs an external DLL and breaks the exe.
echo.
pause
exit /b 1

:testerr
echo.
echo [X] The offline self-test failed - the build was stopped on purpose.
echo     Read the [FAIL] lines above (they show got / expected packets).
echo.
pause
exit /b 1

:err
echo.
echo [X] Build failed - check the messages above and build_gui.log /
echo     build_probe.log in this folder.
pause
exit /b 1
