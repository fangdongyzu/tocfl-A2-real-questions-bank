@echo off
setlocal
cd /d "%~dp0"
set "TOCFL_RUNTIME=%USERPROFILE%\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe"
if exist "%~dp0.venv\Scripts\python.exe" (
  "%~dp0.venv\Scripts\python.exe" server.py --open --port 0 %*
) else if exist "%TOCFL_RUNTIME%" (
  "%TOCFL_RUNTIME%" server.py --open --port 0 %*
) else (
  py -3 server.py --open --port 0 %*
)
if errorlevel 1 pause
