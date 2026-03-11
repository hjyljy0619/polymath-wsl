# Polymath Pro Clean Launcher
# 1. Stops running processes on ports 8000 (Backend) and 3000 (Frontend)
# 2. Deletes frontend cache (.next) to fix "Zombie UI" issues
# 3. Starts Backend and Frontend in new windows

Write-Host "==========================================" -ForegroundColor Cyan
Write-Host "   Polymath Pro - Clean Start Launcher    " -ForegroundColor Cyan
Write-Host "==========================================" -ForegroundColor Cyan

# 1. Kill Ports
Write-Host "`n[1/4] Cleaning up old processes..." -ForegroundColor Yellow
$ports = @(8000, 3000)
foreach ($port in $ports) {
    $proc = Get-NetTCPConnection -LocalPort $port -ErrorAction SilentlyContinue
    if ($proc) {
        Write-Host "    Killing process on port $port (PID: $($proc.OwningProcess))" -ForegroundColor DarkGray
        Stop-Process -Id $proc.OwningProcess -Force -ErrorAction SilentlyContinue
    }
}
Write-Host "    Done!" -ForegroundColor Green

# 2. Kill Python/Node just in case (Optional, but safer for "Clean" start)
# Stop-Process -Name "python", "node" -Force -ErrorAction SilentlyContinue

# 3. Clean Cache
Write-Host "`n[2/4] Clearing Frontend Cache (.next)..." -ForegroundColor Yellow
$cachePath = "C:\Polymath\frontend\.next"
if (Test-Path $cachePath) {
    Remove-Item -Path $cachePath -Recurse -Force -ErrorAction SilentlyContinue
    Write-Host "    Cache deleted." -ForegroundColor Green
}
else {
    Write-Host "    Cache already clean." -ForegroundColor Green
}

# 4. Start Backend
Write-Host "`n[3/4] Starting Backend (port 8000)..." -ForegroundColor Yellow
# We run uvicorn directly. 
# Using Start-Process to open in a new window so the user can see logs.
Start-Process -FilePath "cmd.exe" -ArgumentList "/k cd /d C:\Polymath\backend && python -m uvicorn main:app --host 127.0.0.1 --port 8000 --reload" -WindowStyle Normal
Write-Host "    Backend window opened." -ForegroundColor Green

# 5. Start Frontend
Write-Host "`n[4/4] Starting Frontend (port 3000)..." -ForegroundColor Yellow
Start-Process -FilePath "cmd.exe" -ArgumentList "/k cd /d C:\Polymath\frontend && npm run dev" -WindowStyle Normal
Write-Host "    Frontend window opened." -ForegroundColor Green

Write-Host "`n==========================================" -ForegroundColor Cyan
Write-Host "   Startup Complete!                      " -ForegroundColor Cyan
Write-Host "   Please wait ~10 seconds for servers.   " -ForegroundColor Cyan
Write-Host "   Then open: http://localhost:3000       " -ForegroundColor Cyan
Write-Host "==========================================" -ForegroundColor Cyan
