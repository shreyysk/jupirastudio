@echo off
title Jupira Studio
cd /d "%~dp0"
where py >nul 2>nul
if %errorlevel%==0 (
  py -3 scripts\start.py
  goto :end
)
where python >nul 2>nul
if %errorlevel%==0 (
  python scripts\start.py
  goto :end
)
echo.
echo Python is not installed yet.
echo Your browser will open the download page. Install it, and TICK "Add python.exe to PATH".
echo Then double-click start.bat again.
start https://www.python.org/downloads/
:end
pause
