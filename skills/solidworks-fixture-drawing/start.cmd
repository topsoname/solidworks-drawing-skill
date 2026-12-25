@echo off
setlocal EnableExtensions DisableDelayedExpansion
set "FXPY=%USERPROFILE%\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe"
if not exist "%FXPY%" set "FXPY=python.exe"
"%FXPY%" -B -X utf8 "%~dp0scripts\run.py" %*
exit /b %ERRORLEVEL%
