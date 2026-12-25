@echo off
setlocal EnableExtensions DisableDelayedExpansion
set "SWD_SCRIPTS=%~dp0scripts"
if not defined SW_DRAWING_HOME set "SW_DRAWING_HOME=%LOCALAPPDATA%\SolidworksDrawing"
set "SWD_BIN=%SW_DRAWING_HOME%\runtime\cp312-x64-r1"
set "SWD_DEMO_ONLY="
if /i "%~1"=="demo" if not exist "%SWD_BIN%\ready-v1" (
    set "SWD_DEMO_ONLY=1"
    set "SWD_BIN=%SW_DRAWING_HOME%\runtime\demo-cp312-x64-r1"
)
set "SWD_PY=%SWD_BIN%\python.exe"
if exist "%SWD_BIN%\ready-v1" goto run
echo Preparing the private Python runtime. First start only.
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -NonInteractive -Command "$ErrorActionPreference='Stop'; $root=Split-Path -Parent $env:SWD_BIN; $job=Join-Path $root ([guid]::NewGuid().ToString('N')); [void](New-Item -ItemType Directory -Force -Path $job); $p=(Get-Content -Raw -Encoding UTF8 -LiteralPath (Join-Path $env:SWD_SCRIPTS 'packages.json') | ConvertFrom-Json)[0]; $zip=Join-Path $job 'python.zip'; if ($env:SW_DRAWING_PACKAGES) {Copy-Item -LiteralPath (Join-Path $env:SW_DRAWING_PACKAGES 'python.zip') -Destination $zip} else {if ($p.url -notmatch '^https://www\.python\.org/ftp/python/') {throw 'Unknown source'}; for ($n=1; $n -le 3; $n++) {& (Join-Path $env:SystemRoot 'System32\curl.exe') -fSL --proto '=https' --proto-redir '=https' --connect-timeout 30 --max-time 240 -o $zip $p.url; if (!$LASTEXITCODE) {break}; if ($n -lt 3) {Write-Host 'Download interrupted. Retrying...'; Start-Sleep -Seconds (2*$n)}}; if ($LASTEXITCODE) {throw 'Python download failed. Check access to www.python.org or use the offline package directory.'}}; if ((Get-FileHash -Algorithm SHA256 -LiteralPath $zip).Hash -ne '4acbed6dd1c744b0376e3b1cf57ce906f9dc9e95e68824584c8099a63025a3c3') {throw 'Python archive checksum mismatch'}; Add-Type -AssemblyName System.IO.Compression.FileSystem; $bin=Join-Path $job 'bin'; [IO.Compression.ZipFile]::ExtractToDirectory($zip,$bin); & (Join-Path $bin 'python.exe') -B -X utf8 (Join-Path $env:SWD_SCRIPTS 'bootstrap.py'); if ($LASTEXITCODE) {throw 'Runtime preparation failed'}; if (!(Test-Path -LiteralPath $env:SWD_BIN)) {[IO.Directory]::Move($bin,$env:SWD_BIN)}; Remove-Item -LiteralPath $zip"
if errorlevel 1 goto failed
:run
if not exist "%SWD_PY%" goto failed
"%SWD_PY%" -B -X utf8 "%SWD_SCRIPTS%\run.py" %*
set "SWD_CODE=%ERRORLEVEL%"
if "%SWD_CODE%"=="1" goto failed
exit /b %SWD_CODE%
:failed
echo Could not finish. Check the error above. Alternative: python run.py doctor
if not defined SW_DRAWING_NOPAUSE pause
exit /b 1
