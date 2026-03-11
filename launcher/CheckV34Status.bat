@echo off
set API=http://127.0.0.1:8000
echo ============================================
echo   Polymath v34 Status Check
echo ============================================
echo.
powershell -NoProfile -Command "try { $r=Invoke-RestMethod '%API%/v34/run/latest'; $o=[ordered]@{ latest=$r.latest; jobs_count=($r.jobs | Measure-Object).Count }; $o | ConvertTo-Json -Depth 8 } catch { Write-Host 'v34 status API call failed:' $_.Exception.Message; exit 1 }"
echo.
echo -------- latest result files --------
powershell -NoProfile -Command "try { $r=Invoke-RestMethod '%API%/results/latest'; $r.latest | ConvertTo-Json -Depth 8 } catch { Write-Host 'results API call failed:' $_.Exception.Message; exit 1 }"
echo.
pause
