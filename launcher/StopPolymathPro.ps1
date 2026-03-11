# StopPolymathPro.ps1 - Simple Stop Script
# 모든 PolymathPro 관련 프로세스 종료

$ErrorActionPreference = "SilentlyContinue"
$ROOT = "C:\Polymath"
$PID_FILE = "$ROOT\runtime\polymathpro.pids.json"

Write-Host "============================================" -ForegroundColor Red
Write-Host "         PolymathPro Stopping...           " -ForegroundColor Red
Write-Host "============================================" -ForegroundColor Red
Write-Host ""

# PID 파일 기반 종료
if (Test-Path $PID_FILE) {
    try {
        $p = Get-Content $PID_FILE -Raw | ConvertFrom-Json
        foreach ($pid in @($p.backend_shell_pid, $p.ui_shell_pid, $p.backend_watcher_pid, $p.ui_watcher_pid)) {
            if ($pid -and $pid -gt 0) {
                Write-Host "Killing tracked process (PID: $pid)..." -ForegroundColor Yellow
                taskkill /F /T /PID $pid 2>$null
            }
        }
    } catch {}
}

# Port 8000 종료
$backend = Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue
if ($backend) {
    foreach ($conn in $backend) {
        Write-Host "Killing Backend (PID: $($conn.OwningProcess))..." -ForegroundColor Yellow
        taskkill /F /T /PID $conn.OwningProcess 2>$null
    }
}

# Port 3000 종료
$frontend = Get-NetTCPConnection -LocalPort 3000 -State Listen -ErrorAction SilentlyContinue
if ($frontend) {
    foreach ($conn in $frontend) {
        Write-Host "Killing Frontend (PID: $($conn.OwningProcess))..." -ForegroundColor Yellow
        taskkill /F /T /PID $conn.OwningProcess 2>$null
    }
}

Start-Sleep -Seconds 2
Remove-Item -Path $PID_FILE -Force -ErrorAction SilentlyContinue

Write-Host ""
Write-Host "============================================" -ForegroundColor Green
Write-Host "         PolymathPro Stopped!              " -ForegroundColor Green
Write-Host "============================================" -ForegroundColor Green
Write-Host ""
Write-Host "Press any key to close..." -ForegroundColor Gray
$null = $Host.UI.RawUI.ReadKey("NoEcho,IncludeKeyDown")
