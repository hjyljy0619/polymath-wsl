@echo off
setlocal
cd /d %~dp0desktop
if not exist node_modules ( npm install )
npm run tauri:build
endlocal
