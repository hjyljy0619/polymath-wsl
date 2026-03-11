@echo off
setlocal
set "ROOT=%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%ROOT%launcher\PolymathPro.ps1" -Mode Toggle -SafeMode
if %errorlevel% neq 0 pause
