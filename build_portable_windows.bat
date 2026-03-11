@echo off
setlocal EnableExtensions EnableDelayedExpansion

REM Try to find node in parallel project tools folder
if exist "%~dp0..\polymath_pro_next_fastapi_connected\tools" set "PATH=%~dp0..\polymath_pro_next_fastapi_connected\tools;%PATH%"

echo ==========================================================
echo Polymath Pro - Portable Build (No Tauri/Rust required)
echo   1) Build Python backend sidecar (PyInstaller)
echo   2) Export Next.js UI
echo   3) Package for portable distribution
echo ==========================================================

REM ---- Step 1: Build sidecar (backend exe)
echo.
echo [1/3] Building backend sidecar (PyInstaller)...
cd /d %~dp0backend

if not exist .venv_build (
  echo Creating global venv for build...
  python -m venv .venv_build
)
call .venv_build\Scripts\activate

echo Installing Requirements...
pip install -r requirements.txt
pip install pyinstaller

echo Running PyInstaller...
pyinstaller pyinstaller\polymath_backend.spec --noconfirm

REM ---- Step 2: Export UI
echo.
echo [2/3] Exporting UI (Next.js)...
cd /d %~dp0frontend
if not exist node_modules (
  echo Installing Node Modules...
  call npm install
)
echo Building Static Export...
call npm run build:export
if errorlevel 1 (
  echo ERROR: UI export failed
  exit /b 1
)

REM ---- Step 3: Package
echo.
echo [3/3] Packaging to dist_portable...
cd /d %~dp0
if exist dist_portable rmdir /s /q dist_portable
mkdir dist_portable
mkdir dist_portable\backend
mkdir dist_portable\frontend

echo Copying Backend...
copy /Y backend\dist\polymath_backend.exe dist_portable\backend\polymath_backend.exe
copy /Y backend\.env.example dist_portable\backend\.env

echo Copying Frontend...
xcopy /E /I /Y frontend\out dist_portable\frontend

echo Creating Run Script...
(
echo @echo off
echo echo Starting Polymath Pro Portable...
echo.
echo echo [1/2] Starting Backend...
echo start "" "backend\polymath_backend.exe"
echo.
echo echo [2/2] Opening Frontend...
echo echo Waiting for backend to initialize...
echo timeout /t 3
echo start "" "frontend\index.html"
echo.
echo echo Done!
) > dist_portable\run_polymath_portable.bat

echo.
echo DONE. Portable distribution is ready in:
echo   %~dp0dist_portable\
echo.
echo You can zip this folder and share it, or run 'run_polymath_portable.bat' inside it.
echo ==========================================================
endlocal
