@echo off
setlocal

set "PROJECT_DIR=C:\Polymath"
set "VSCODE_EXE=%LocalAppData%\Programs\Microsoft VS Code\Code.exe"

if not exist "%PROJECT_DIR%" (
  echo Project path not found: %PROJECT_DIR%
  pause
  exit /b 1
)

if exist "%VSCODE_EXE%" (
  start "" "%VSCODE_EXE%" --reuse-window "%PROJECT_DIR%"
  exit /b 0
)

where code >nul 2>nul
if %errorlevel% equ 0 (
  start "" code --reuse-window "%PROJECT_DIR%"
  exit /b 0
)

echo VS Code executable was not found.
echo Install VS Code or enable the 'code' command in PATH.
pause
exit /b 1
