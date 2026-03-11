@echo off
set "SRC_DIR=C:\Users\한정윤\.ollama\models\blobs"
set "DEST=E:\Qwen 2.5\qwen2.5-coder-32b-model.gguf"

echo Listing matches in source:
dir /b "%SRC_DIR%\sha256-ac3d*"

echo Killing Ollama...
taskkill /F /IM ollama.exe 2>nul
taskkill /F /IM ollama_app.exe 2>nul
timeout /t 2 /nobreak >nul

echo Moving with wildcard...
move /Y "%SRC_DIR%\sha256-ac3d*" "%DEST%"

if errorlevel 1 (
    echo Move command FAILED!
) else (
    echo Move command Executed.
)

if exist "%DEST%" (
    echo Move Successful! File is at E:\Qwen 2.5
) else (
    echo Move FAILED! File not found at destination.
)

REM Move Manifest
copy /Y "C:\Users\한정윤\.ollama\models\manifests\registry.ollama.ai\library\qwen2.5-coder\32b" "E:\Qwen 2.5\manifest.json"
copy /Y "%SRC_DIR%\sha256-f067*" "E:\Qwen 2.5\config.json"

echo DONE
