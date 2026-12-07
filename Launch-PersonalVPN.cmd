@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 goto python
py -3 client\personal_vpn.py
goto done
:python
where python >nul 2>nul
if errorlevel 1 (
  echo Install Python 3 for Windows with Tcl/Tk from https://www.python.org/downloads/windows/
  pause
  exit /b 1
)
python client\personal_vpn.py
:done
if errorlevel 1 pause
