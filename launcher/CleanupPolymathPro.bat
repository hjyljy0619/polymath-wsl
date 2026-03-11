@echo off
echo [PolymathPro] Cleaning up all processes...

REM Kill any process using port 8000 (Backend)
for /f "tokens=5" %%a in ('netstat -aon ^| find ":8000" ^| find "LISTEN"') do (
    echo Killing backend PID: %%a
    taskkill /F /T /PID %%a 2>nul
)

REM Kill any process using port 3000 (Frontend)
for /f "tokens=5" %%a in ('netstat -aon ^| find ":3000" ^| find "LISTEN"') do (
    echo Killing frontend PID: %%a
    taskkill /F /T /PID %%a 2>nul
)

REM Delete PID file
del /f /q "C:\Polymath\runtime\polymathpro.pids.json" 2>nul

echo [PolymathPro] Cleanup complete!
echo.
echo Now you can double-click PolymathPro.bat to start fresh.
pause
