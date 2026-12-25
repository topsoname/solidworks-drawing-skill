@echo off
setlocal EnableExtensions DisableDelayedExpansion
if exist "%~dp0.venv\Scripts\python.exe" (
  "%~dp0.venv\Scripts\python.exe" -B -X utf8 "%~dp0fixture.py" %*
) else (
  python -B -X utf8 "%~dp0fixture.py" %*
)
exit /b %errorlevel%
