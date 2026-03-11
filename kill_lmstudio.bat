@echo off
echo Killing LM Studio processes...
taskkill /F /IM "LM Studio.exe"
taskkill /F /IM "node.exe" /FI "WINDOWTITLE eq Polymath*"
taskkill /F /IM "python.exe" /FI "WINDOWTITLE eq Polymath*"
echo.
echo [Done] Memory should be freed now.
pause
