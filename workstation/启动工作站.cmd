@echo off
pushd "%~dp0"
if not exist "..\.venv\Scripts\python.exe" call "%~dp0install.cmd" || exit /b 1
cd /d "%~dp0"
"..\.venv\Scripts\python.exe" -B -X utf8 start.py
if errorlevel 1 pause
