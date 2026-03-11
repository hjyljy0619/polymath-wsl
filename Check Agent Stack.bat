@echo off
setlocal
cd /d C:\polymath

if exist venv\Scripts\python.exe (
  venv\Scripts\python.exe backend\scripts\check_agent_stack.py %*
) else (
  py -3 backend\scripts\check_agent_stack.py %*
)

exit /b %errorlevel%
