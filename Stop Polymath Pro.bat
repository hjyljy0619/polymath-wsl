@echo off
chcp 65001 >nul
title Stop Polymath Pro
echo ========================================================
echo   Polymath Pro: One-Click Shutdown
echo ========================================================

echo [1/2] Stopping Backend (Python)...
taskkill /F /IM python.exe /T 2>nul
if %errorlevel% equ 0 echo    - Python processes terminated.

echo [2/2] Stopping Frontend (Node.js)...
taskkill /F /IM node.exe /T 2>nul
if %errorlevel% equ 0 echo    - Node processes terminated.

echo.
echo [3/3] Stopping & Unloading LM Studio (Free RAM)...
lms unload --all 2>nul
taskkill /F /IM "LM Studio.exe" /T 2>nul
if %errorlevel% equ 0 (
    echo    - LM Studio stopped and RAM freed.
) else (
    echo    - LM Studio was not running.
)
echo.
timeout /t 3
