@echo off
setlocal
cd /d "%~dp0.."
where node >nul 2>&1 || (echo Please install Node.js 24 or later. & pause & exit /b 1)
if not exist ".venv\Scripts\python.exe" (
    where py >nul 2>&1
    if errorlevel 1 (
        python -m venv .venv
    ) else (
        py -3.12 -m venv .venv || py -3 -m venv .venv
    )
)
if not exist ".venv\Scripts\python.exe" goto failed
".venv\Scripts\python.exe" -m pip install --only-binary=:all: -r requirements.txt || goto failed
".venv\Scripts\python.exe" -B -X utf8 workstation\setup.py || goto failed
echo Open workstation\start.py with the Python environment above, or use the launcher.
pause
exit /b 0
:failed
echo Setup failed. Check Python 3.12 and Node 24.
pause
exit /b 1
