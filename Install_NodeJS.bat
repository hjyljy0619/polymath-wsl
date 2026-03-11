@echo off
chcp 65001 >nul
title Install Node.js
echo ========================================================
echo   Polymath Pro: Installing Dependencies
echo ========================================================
echo.
echo [!] Node.js가 감지되지 않아 설치를 시작합니다.
echo     설치 팝업이 뜨면 '예(Yes)'를 눌러주세요.
echo.

winget install -e --id OpenJS.NodeJS.LTS --accept-package-agreements --accept-source-agreements

echo.
echo ========================================================
echo   설치가 완료되었습니다!
echo   이 창을 닫고 'PolymathPro.bat'를 다시 실행해주세요.
echo ========================================================
pause
