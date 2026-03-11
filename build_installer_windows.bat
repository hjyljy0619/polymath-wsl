@echo off
setlocal EnableExtensions EnableDelayedExpansion

echo ==========================================================
echo Polymath Pro - Installer Build (Windows)
echo   1) Build Python backend sidecar (PyInstaller)
echo   2) Export Next.js UI
echo   3) Build Tauri installer
echo ==========================================================

REM ---- Step 1: Build sidecar (backend exe)
echo.
echo [1/3] Building backend sidecar (PyInstaller)...
cd /d %~dp0backend

if not exist .venv_build (
  python -m venv .venv_build
)
call .venv_build\Scripts\activate

pip install -r requirements.txt
pip install pyinstaller

pyinstaller pyinstaller\polymath_backend.spec --noconfirm

REM ---- Copy to Tauri bin folder using Tauri target triple naming
set BIN_DIR=%~dp0desktop\src-tauri\bin
if not exist "%BIN_DIR%" mkdir "%BIN_DIR%"

REM Default target triple for 64-bit Windows builds
set SIDE_NAME=polymath_backend-x86_64-pc-windows-msvc.exe

copy /Y dist\polymath_backend.exe "%BIN_DIR%\%SIDE_NAME%"
if errorlevel 1 (
  echo ERROR: Failed to copy sidecar to %BIN_DIR%
  exit /b 1
)

echo Sidecar copied: %BIN_DIR%\%SIDE_NAME%

REM ---- Step 2: Export UI
echo.
echo [2/3] Exporting UI (Next.js)...
cd /d %~dp0frontend
if not exist node_modules (
  npm install
)
npm run build:export
if errorlevel 1 (
  echo ERROR: UI export failed
  exit /b 1
)

REM ---- Step 3: Build installer
echo.
echo [3/3] Building desktop installer (Tauri)...
cd /d %~dp0desktop
if not exist node_modules (
  npm install
)
npm run tauri:build
if errorlevel 1 (
  echo ERROR: Tauri build failed
  exit /b 1
)

echo.
echo DONE. Check installers under:
echo   desktop\src-tauri\target\release\bundle\
echo ==========================================================
endlocal
