@echo off
setlocal
cd /d C:\polymath

if exist venv\Scripts\python.exe (
  venv\Scripts\python.exe backend\scripts\check_env.py %*
) else (
  py -3 backend\scripts\check_env.py %*
)

exit /b %errorlevel%
