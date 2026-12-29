@echo off
setlocal
cd /d "%~dp0"
where python >nul 2>nul
if errorlevel 1 (
  echo Install Python 3.11 or newer and add it to PATH.
  pause
  exit /b 1
)
if not exist "server\rattlestone.exe" (
  echo Place rattlestone.exe in the server folder next to this launcher.
  pause
  exit /b 1
)
if not exist panel.json (
  echo Choose a username and password for the local web panel.
  python panel.py --dir . --set-password
  if errorlevel 1 (
    pause
    exit /b 1
  )
)
echo Open http://127.0.0.1:8080 in your browser.
echo Stop the server in the panel before closing this window.
python panel.py --dir . --host 127.0.0.1 --port 8080
if errorlevel 1 pause
