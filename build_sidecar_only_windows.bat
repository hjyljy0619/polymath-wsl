@echo off
setlocal

echo Building backend sidecar [PyInstaller] only...
cd /d %~dp0backend

if not exist .venv_build ( python -m venv .venv_build )
call .venv_build\Scripts\activate

pip install -r requirements.txt
pip install pyinstaller

REM [OLD] pyinstaller pyinstaller\polymath_backend.spec --noconfirm
REM OneDir 방식으로 전환 - uvicorn 모듈 경로 문제 해결
python -m PyInstaller --clean --noconfirm --onedir --console --name polymath_backend --collect-all uvicorn --collect-all fastapi --collect-all starlette sidecar_entry.py

echo.
echo ============================================
echo OneDir 빌드 완료!
echo 실행 파일 위치: dist\polymath_backend\polymath_backend.exe
echo ============================================

REM [DISABLED] Tauri sidecar copy - OneDir 방식에서는 폴더 복사 필요
REM set BIN_DIR=%~dp0desktop\src-tauri\bin
REM if not exist "%BIN_DIR%" mkdir "%BIN_DIR%"
REM set SIDE_NAME=polymath_backend-x86_64-pc-windows-msvc.exe
REM copy /Y dist\polymath_backend.exe "%BIN_DIR%\%SIDE_NAME%"
REM echo Sidecar ready: %BIN_DIR%\%SIDE_NAME%
endlocal
