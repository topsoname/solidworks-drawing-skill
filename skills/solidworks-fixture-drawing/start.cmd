@echo off
setlocal EnableExtensions DisableDelayedExpansion
if exist "%~dp0..\..\.venv\Scripts\python.exe" (
  "%~dp0..\..\.venv\Scripts\python.exe" -B -X utf8 "%~dp0scripts\run.py" %*
) else if defined VIRTUAL_ENV (
  "%VIRTUAL_ENV%\Scripts\python.exe" -B -X utf8 "%~dp0scripts\run.py" %*
) else (
  where python.exe >nul 2>&1
  if errorlevel 1 (
    py.exe -3 -B -X utf8 "%~dp0scripts\run.py" %*
  ) else (
    python.exe -B -X utf8 "%~dp0scripts\run.py" %*
  )
)
exit /b %ERRORLEVEL%
