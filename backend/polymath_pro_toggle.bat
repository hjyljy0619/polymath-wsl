@echo off
setlocal
chcp 65001 > nul
title Polymath Pro Launcher

:: --- CONFIGURATION ---
set "TARGET_PORT=8000"
set "WORK_DIR=%~dp0"
set "APP_CMD=python main.py"

echo [Polymath Pro] Smart Toggle...
echo -------------------------------------------

:: --- CHECK PORT 8000 ---
:: Find PID using Port 8000
set "PID="
for /f "tokens=5" %%a in ('netstat -ano ^| findstr /r /c:":%TARGET_PORT% .*LISTENING"') do (
    set "PID=%%a"
)

if defined PID (
    echo [STATUS] Found Polymath running on PID: %PID%
    echo [ACTION] Stopping Polymath Pro...
    taskkill /F /PID %PID%
    if %errorlevel% equ 0 (
        echo [SUCCESS] Polymath Pro has been STOPPED.
    ) else (
        echo [ERROR] Failed to stop process.
    )
    timeout /t 3
) else (
    echo [STATUS] Polymath is NOT running.
    echo [ACTION] Starting Polymath Pro...
    cd /d "%WORK_DIR%"
    start "Polymath Pro Backend" cmd /k "%APP_CMD%"
    echo [SUCCESS] Launch command sent.
    timeout /t 3
)

endlocal
exit
