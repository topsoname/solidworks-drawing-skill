@echo off
setlocal EnableExtensions DisableDelayedExpansion
set "DEMO_PAUSE=%SW_DRAWING_NOPAUSE%"
set "SW_DRAWING_NOPAUSE=1"
echo Synthetic hole review and dimension layout. No CAD files will be opened.
call "%~dp0..\start.cmd" demo
set "DEMO_RESULT=%ERRORLEVEL%"
echo.
if not "%DEMO_RESULT%"=="0" echo Demo incomplete. See README.md for the Python alternative.
if not defined DEMO_PAUSE pause
exit /b %DEMO_RESULT%
