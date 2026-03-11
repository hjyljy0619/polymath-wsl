@echo off
set ROOT=C:\Polymath
powershell -NoProfile -ExecutionPolicy Bypass -File "%ROOT%\launcher\ApplyAdminStabilityFixes.ps1"
if %errorlevel% neq 0 pause
