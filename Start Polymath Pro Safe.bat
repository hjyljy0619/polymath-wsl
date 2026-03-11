@echo off
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0launcher\PolymathPro.ps1" -Mode Start -SafeMode
if %errorlevel% neq 0 pause
