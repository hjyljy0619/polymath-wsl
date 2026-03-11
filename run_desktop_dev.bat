@echo off
setlocal EnableExtensions

set BIN_DIR=%~dp0desktop\src-tauri\bin
set SIDE_NAME=polymath_backend-x86_64-pc-windows-msvc.exe

echo ==========================================================
echo Polymath Pro - Desktop Dev Runner
echo ==========================================================

REM If sidecar exists, Tauri will spawn it automatically.
REM If not, we start uvicorn for development fallback.
if exist "%BIN_DIR%\%SIDE_NAME%" (
  echo Sidecar detected: %BIN_DIR%\%SIDE_NAME%
  echo Backend will be spawned by the Tauri app.
) else (
  echo Sidecar not found. Starting backend via uvicorn (dev fallback)...
  cd /d %~dp0backend

  if not exist .venv (
    python -m venv .venv
  )

  call .venv\Scripts\activate
  pip install -r requirements.txt

  start "Polymath Backend" cmd /k "uvicorn main:app --reload --port 8000"
)

echo Starting Tauri desktop (will start Next dev server too)...
cd /d %~dp0desktop
if not exist node_modules (
  npm install
)

npm run tauri:dev

endlocal
