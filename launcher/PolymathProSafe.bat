@echo off
set ROOT=C:\Polymath
powershell -NoProfile -ExecutionPolicy Bypass -File "%ROOT%\launcher\PolymathPro.ps1" -Mode Toggle -SafeMode
if %errorlevel% neq 0 pause
