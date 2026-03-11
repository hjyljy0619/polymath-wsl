@echo off
echo Starting Polymath Backend (Genius Logic Integration)...
cd /d "%~dp0backend"

set "PYEXE="
if exist ".venv\Scripts\python.exe" set "PYEXE=.venv\Scripts\python.exe"
if not defined PYEXE if exist ".venv_build\Scripts\python.exe" set "PYEXE=.venv_build\Scripts\python.exe"
if not defined PYEXE set "PYEXE=python"

echo Using Python: %PYEXE%
%PYEXE% sidecar_entry.py
pause
