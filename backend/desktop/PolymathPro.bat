@echo off
setlocal

set "SCRIPT_DIR=%~dp0"
for %%I in ("%SCRIPT_DIR%..\..") do set "ROOT_DIR=%%~fI"
set "ROOT_LAUNCHER=%ROOT_DIR%\PolymathPro.bat"

if not exist "%ROOT_LAUNCHER%" (
    echo [ERROR] Root launcher not found: %ROOT_LAUNCHER%
    exit /b 1
)

call "%ROOT_LAUNCHER%"
exit /b %errorlevel%
