@echo off
echo ========================================================
echo [Polymath] Learner Model (Qwen 14B) Auto Setup
echo ========================================================
echo.
echo Downloading 'qwen2.5-coder-14b-instruct' from LM Studio using 'lms' CLI...
echo This is a large file (9GB). It may take 10-15 minutes.
echo.
echo Please DO NOT close this window until it says "All Done".
echo.

:: 1. Download Model (using specific ID to avoid interactive menu if possible)
:: If lms get still asks, user might need to press Enter.
lms get lmstudio-community/Qwen2.5-Coder-14B-Instruct-GGUF

:: 2. Load Model
echo.
echo [Polymath] Loading Learner Model into LM Studio...
lms load qwen2.5-coder-14b-instruct

echo.
echo [OK] All Done! Learner is ready.
echo You can now restart Polymath backend.
pause
