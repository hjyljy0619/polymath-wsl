# PolymathPro.ps1 - Unified Start/Stop Script
# 바탕화면 아이콘 하나로 Start/Stop 모두 처리

param(
    [ValidateSet("Toggle", "Start", "Stop")]
    [string]$Mode = "Toggle",
    [switch]$SafeMode
)

$ErrorActionPreference = "SilentlyContinue"

# ====== CONFIG ======
$ROOT = "C:\Polymath"
$BACKEND_DIR = "$ROOT\backend"
$UI_DIR = "$ROOT\frontend"
$VENV_PYTHON = "$ROOT\venv\Scripts\python.exe"
$WSL_PROJECT_DIR = "/home/hjyljy0619/polymath_wsl"
$USE_WSL_RUNTIME = $true

$BACKEND_PORT = 8000
$UI_PORT = 3000

$RUNTIME_DIR = "$ROOT\runtime"
$PID_FILE = "$RUNTIME_DIR\polymathpro.pids.json"

# Window visibility policy:
# - Keep backend visible for diagnostics
# - Keep frontend/watchers hidden to avoid extra pop-up consoles
$SHOW_BACKEND_WINDOW = $true
$SHOW_FRONTEND_WINDOW = $false
$SHOW_WATCHER_WINDOWS = $false

# Stability policy:
# - Do not auto-stop backend/frontend just because browser window closes.
#   This prevents long jobs (e.g., v34) from being interrupted unexpectedly.
$AUTO_STOP_ON_CHAT_CLOSE = $false

function Test-WslPolymathProject {
    if (-not $USE_WSL_RUNTIME) { return $false }
    try {
        $out = & wsl.exe sh -lc "test -d '$WSL_PROJECT_DIR' && echo ok || echo missing" 2>$null
        return (($out | Out-String).Trim() -eq "ok")
    } catch {
        return $false
    }
}

function Assert-WslPolymathProject {
    if (-not $USE_WSL_RUNTIME) { return }
    if (Test-WslPolymathProject) { return }

    Write-Host "[ERROR] WSL project directory not found: $WSL_PROJECT_DIR" -ForegroundColor Red
    Write-Host "[ERROR] Desktop launcher is pinned to the Linux/WSL worktree and will not fall back to C:\\Polymath." -ForegroundColor Red
    exit 1
}

function Invoke-WslPolymathStop {
    if (-not $USE_WSL_RUNTIME) { return }
    if (-not (Test-WslPolymathProject)) { return }

    $cmd = "pkill -f '[s]idecar_entry.py' 2>/dev/null || true; pkill -f 'frontend/node_modules/.bin/[n]ext dev -p $UI_PORT -p $UI_PORT' 2>/dev/null || true"
    & wsl.exe --cd $WSL_PROJECT_DIR sh -lc $cmd | Out-Null
}

function Get-PortPids([int]$Port) {
    $pidSet = New-Object 'System.Collections.Generic.HashSet[int]'

    try {
        $conns = Get-NetTCPConnection -LocalPort $Port -ErrorAction SilentlyContinue
        foreach ($c in $conns) {
            if ($c.OwningProcess -gt 0) { [void]$pidSet.Add([int]$c.OwningProcess) }
        }
    } catch {}

    try {
        $netstatLines = netstat -ano | Select-String -Pattern "[:\.]$Port\s+.*(LISTENING|ESTABLISHED)" -AllMatches
        foreach ($line in $netstatLines) {
            $tokens = ($line.ToString().Trim() -split '\s+')
            if ($tokens.Length -ge 5) {
                $pidRaw = $tokens[-1]
                if ($pidRaw -match '^\d+$') { [void]$pidSet.Add([int]$pidRaw) }
            }
        }
    } catch {}

    return @($pidSet)
}

function Stop-Pids([int[]]$Pids, [string]$Label) {
    foreach ($pid in ($Pids | Where-Object { $_ -gt 0 } | Select-Object -Unique)) {
        Write-Host "  Killing $Label PID: $pid"
        taskkill /F /T /PID $pid 2>$null | Out-Null
    }
}

function Stop-OrphanPolymathProcesses {
    Write-Host "  Scanning orphan Polymath processes..." -ForegroundColor DarkGray
    $targets = @()
    try {
        $targets = Get-CimInstance Win32_Process | Where-Object {
            $_.ProcessId -ne $PID -and (
                (
                    $_.Name -eq "powershell.exe" -and
                    $_.CommandLine -match "(?i)Polymath Backend|Polymath Frontend|\\launcher\\PolymathPro\.ps1"
                ) -or (
                    $_.Name -eq "python.exe" -and
                    $_.CommandLine -match "(?i)\\Polymath\\backend\\.*\smain\.py"
                ) -or (
                    $_.Name -eq "node.exe" -and
                    $_.CommandLine -match "(?i)\\Polymath\\frontend\\.*(next|npm).*(dev|-p\s*3000)"
                )
            )
        }
    } catch {}

    if (-not $targets -or $targets.Count -eq 0) {
        Write-Host "  No orphan Polymath processes found." -ForegroundColor DarkGray
        return
    }

    foreach ($p in ($targets | Sort-Object ProcessId -Unique)) {
        Write-Host "  Killing orphan $($p.Name) PID: $($p.ProcessId)" -ForegroundColor DarkYellow
        taskkill /F /T /PID $p.ProcessId 2>$null | Out-Null
    }
}

function Start-PortCleanupWatcher([int]$GuardedPid, [int]$Port, [string]$Name) {
    $watcherCommand = @"
while (Get-Process -Id $GuardedPid -ErrorAction SilentlyContinue) {
    Start-Sleep -Seconds 1
}
`$portPids = @()
try {
    `$portPids = Get-NetTCPConnection -LocalPort $Port -ErrorAction SilentlyContinue | Select-Object -ExpandProperty OwningProcess -Unique
} catch {}
foreach (`$p in `$portPids) {
    if (`$p -gt 0) { taskkill /F /T /PID `$p 2>`$null | Out-Null }
}
try {
    `$lines = netstat -ano | Select-String -Pattern "[:\\.]$Port\\s+.*(LISTENING|ESTABLISHED)" -AllMatches
    foreach (`$line in `$lines) {
        `$parts = (`$line.ToString().Trim() -split '\s+')
        if (`$parts.Length -ge 5 -and `$parts[-1] -match '^\d+$') {
            taskkill /F /T /PID `$parts[-1] 2>`$null | Out-Null
        }
    }
} catch {}
"@
    $watchWindowStyle = if ($SHOW_WATCHER_WINDOWS) { "Normal" } else { "Hidden" }
    $watchProc = Start-Process powershell -ArgumentList "-NoProfile", "-WindowStyle", $watchWindowStyle, "-Command", $watcherCommand -WindowStyle $watchWindowStyle -PassThru
    Write-Host "  $Name watcher armed (PID: $($watchProc.Id))" -ForegroundColor DarkGray
    return $watchProc.Id
}

function Start-BrowserExitWatcher(
    [int]$BackendShellPid,
    [int]$UiShellPid,
    [int]$BackendWatcherPid,
    [int]$UiWatcherPid,
    [int]$BackendPort,
    [int]$UiPort,
    [string]$PidFilePath
) {
    $watcherCommand = @"
`$miss = 0
while (`$true) {
    `$exists = `$false
    try {
        `$w = Get-Process msedge -ErrorAction SilentlyContinue | Where-Object {
            `$_.MainWindowHandle -ne 0 -and `$_.MainWindowTitle -match '(?i)Polymath Pro'
        } | Select-Object -First 1
        if (`$w) { `$exists = `$true }
    } catch {}

    if (`$exists) {
        `$miss = 0
    } else {
        `$miss++
    }

    if (`$miss -ge 4) { break }
    Start-Sleep -Seconds 2
}

`$targets = @($BackendShellPid, $UiShellPid, $BackendWatcherPid, $UiWatcherPid)
foreach (`$p in (`$targets | Where-Object { `$_ -gt 0 } | Select-Object -Unique)) {
    taskkill /F /T /PID `$p 2>`$null | Out-Null
}

try {
    `$portPids = Get-NetTCPConnection -LocalPort $BackendPort,$UiPort -ErrorAction SilentlyContinue | Select-Object -ExpandProperty OwningProcess -Unique
    foreach (`$p in (`$portPids | Where-Object { `$_ -gt 0 } | Select-Object -Unique)) {
        taskkill /F /T /PID `$p 2>`$null | Out-Null
    }
} catch {}

try { Remove-Item -Path '$PidFilePath' -Force -ErrorAction SilentlyContinue } catch {}
"@
    $watchWindowStyle = if ($SHOW_WATCHER_WINDOWS) { "Normal" } else { "Hidden" }
    $watchProc = Start-Process powershell -ArgumentList "-NoProfile", "-WindowStyle", $watchWindowStyle, "-Command", $watcherCommand -WindowStyle $watchWindowStyle -PassThru
    Write-Host "  Browser-exit watcher armed (PID: $($watchProc.Id))" -ForegroundColor DarkGray
    return $watchProc.Id
}

function Invoke-SafePreflight {
    Write-Host "[SafeMode] Preflight: reducing GPU pressure..." -ForegroundColor Yellow

    # Do not kill browsers; users may have important tabs open (e.g., YouTube, docs).
    $gpuHeavyRegex = '(?i)^(obs64|NVIDIA Share|NVIDIA Web Helper|Discord|steam|steamwebhelper|NahimicSvc64|Nahimic3)$'
    $targets = @()
    try {
        $targets = Get-Process | Where-Object {
            $_.Id -ne $PID -and
            $_.ProcessName -notmatch '(?i)^(powershell|pwsh|cmd|conhost)$' -and
            $_.ProcessName -match $gpuHeavyRegex
        } | Sort-Object ProcessName -Unique
    } catch {}

    foreach ($p in $targets) {
        Write-Host "  Stopping GPU-heavy app: $($p.ProcessName) (PID $($p.Id))" -ForegroundColor DarkYellow
        Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue
    }
    if (-not $targets -or $targets.Count -eq 0) {
        Write-Host "  No matching GPU-heavy processes found." -ForegroundColor DarkGray
    }

    try {
        $nv = Get-WinEvent -FilterHashtable @{LogName='System'; ProviderName='nvlddmkm'; StartTime=(Get-Date).AddMinutes(-30)} -MaxEvents 1
        if ($nv) {
            Write-Host "  Warning: nvlddmkm error detected within last 30 minutes." -ForegroundColor Red
        }
    } catch {}

    try {
        $nahimicSvc = Get-Service -Name "NahimicService" -ErrorAction SilentlyContinue
        if ($nahimicSvc -and $nahimicSvc.Status -eq "Running") {
            Write-Host "  Warning: NahimicService is running. For best stability, disable it once as Administrator." -ForegroundColor Red
        }
    } catch {}

    try {
        $gpu = & nvidia-smi --query-gpu=name,temperature.gpu,utilization.gpu,memory.used,memory.total,pstate --format=csv,noheader 2>$null | Select-Object -First 1
        if ($gpu) {
            Write-Host "  GPU state: $gpu" -ForegroundColor Cyan
        }
    } catch {}

    Write-Host "  Safe preflight done." -ForegroundColor Green
    Write-Host ""
}

function Test-PolymathChatWindowExists {
    try {
        $w = Get-Process msedge -ErrorAction SilentlyContinue | Where-Object {
            $_.MainWindowHandle -ne 0 -and $_.MainWindowTitle -match "(?i)Polymath Pro"
        } | Select-Object -First 1
        return [bool]$w
    } catch {
        return $false
    }
}

function Get-EdgeExecutable {
    $edgePaths = @(
        "${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe",
        "$env:ProgramFiles\Microsoft\Edge\Application\msedge.exe"
    )
    return $edgePaths | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1
}

function Stop-PolymathPro {
    Write-Host "============================================" -ForegroundColor Red
    Write-Host "         PolymathPro Stopping...           " -ForegroundColor Red
    Write-Host "============================================" -ForegroundColor Red
    Write-Host ""

    if (Test-Path $PID_FILE) {
        try {
            $p = Get-Content $PID_FILE -Raw | ConvertFrom-Json
            Stop-Pids -Pids @($p.backend_shell_pid, $p.ui_shell_pid, $p.backend_watcher_pid, $p.ui_watcher_pid, $p.browser_watcher_pid) -Label "tracked"
            if ($p.runtime_mode -eq "wsl") {
                Invoke-WslPolymathStop
            }
        } catch {}
    }

    if ($USE_WSL_RUNTIME) {
        Invoke-WslPolymathStop
    } else {
        Stop-Pids -Pids (Get-PortPids -Port $BACKEND_PORT) -Label "port $BACKEND_PORT owner"
        Stop-Pids -Pids (Get-PortPids -Port $UI_PORT) -Label "port $UI_PORT owner"
    }
    Stop-OrphanPolymathProcesses

    Remove-Item -Path $PID_FILE -Force -ErrorAction SilentlyContinue
    Write-Host ""
    Write-Host "============================================" -ForegroundColor Green
    Write-Host "         PolymathPro Stopped!              " -ForegroundColor Green
    Write-Host "============================================" -ForegroundColor Green
    Write-Host ""
}

$backendUp = (Get-PortPids -Port $BACKEND_PORT).Count -gt 0
$uiUp = (Get-PortPids -Port $UI_PORT).Count -gt 0
$running = $backendUp -and $uiUp
$useWslRuntime = $USE_WSL_RUNTIME

Assert-WslPolymathProject

if ($Mode -eq "Stop") {
    Stop-PolymathPro
    exit 0
}

if ($Mode -eq "Toggle" -and $running) {
    Stop-PolymathPro
    exit 0
}

if ($Mode -eq "Toggle" -and ($backendUp -xor $uiUp)) {
    Write-Host "[Toggle] Partial state detected (backend=$backendUp, frontend=$uiUp). Will recover and start." -ForegroundColor Yellow
    Write-Host ""
}

Write-Host "============================================" -ForegroundColor Cyan
Write-Host "         PolymathPro Starting...           " -ForegroundColor Cyan
Write-Host "============================================" -ForegroundColor Cyan
Write-Host ""
if ($SafeMode) {
    Write-Host "SafeMode: ON (close GPU-heavy apps + launch browser with --disable-gpu)" -ForegroundColor Yellow
    Write-Host ""
}

# ====== STEP 1: 기존 프로세스 정리 ======
Write-Host "[1/4] Cleaning up old processes..." -ForegroundColor Yellow

# 이전 PID 파일 기반 정리
if (Test-Path $PID_FILE) {
    try {
        $prev = Get-Content $PID_FILE -Raw | ConvertFrom-Json
        Stop-Pids -Pids @($prev.backend_shell_pid, $prev.ui_shell_pid, $prev.backend_watcher_pid, $prev.ui_watcher_pid) -Label "previous"
        if ($prev.runtime_mode -eq "wsl") {
            Invoke-WslPolymathStop
        }
    } catch {}
}

# 포트 점유 프로세스 종료 (강화)
if ($useWslRuntime) {
    Invoke-WslPolymathStop
} else {
    $backendPids = Get-PortPids -Port $BACKEND_PORT
    $uiPids = Get-PortPids -Port $UI_PORT
    Stop-Pids -Pids $backendPids -Label "port $BACKEND_PORT owner"
    Stop-Pids -Pids $uiPids -Label "port $UI_PORT owner"
}
Stop-OrphanPolymathProcesses
Start-Sleep -Seconds 1

Write-Host "  Done!" -ForegroundColor Green
Write-Host ""

# ====== STEP 1.5: Python 캐시 정리 ======
Write-Host "[1.5/4] Cleaning Python cache..." -ForegroundColor Yellow
Remove-Item -Path "$BACKEND_DIR\api\__pycache__" -Recurse -Force -ErrorAction SilentlyContinue
Remove-Item -Path "$BACKEND_DIR\polymath\__pycache__" -Recurse -Force -ErrorAction SilentlyContinue
Remove-Item -Path "$BACKEND_DIR\__pycache__" -Recurse -Force -ErrorAction SilentlyContinue
Write-Host "  Done!" -ForegroundColor Green
Write-Host ""

# ====== SAFE MODE PREFLIGHT ======
if ($SafeMode) {
    Invoke-SafePreflight
}

# ====== STEP 2: 백엔드 시작 ======
Write-Host "[2/4] Starting Backend (port $BACKEND_PORT)..." -ForegroundColor Yellow

# 백엔드를 새 PowerShell 창에서 실행
$backendWindowStyle = if ($SHOW_BACKEND_WINDOW) { "Normal" } else { "Hidden" }
if ($useWslRuntime) {
    $backendProc = Start-Process powershell -ArgumentList "-NoProfile", "-Command", "wsl.exe --cd '$WSL_PROJECT_DIR' sh -lc 'exec ./run_backend.sh'" -WindowStyle $backendWindowStyle -PassThru
    $backendWatcherPid = 0
} else {
    $backendProc = Start-Process powershell -ArgumentList "-NoProfile", "-Command", "cd '$BACKEND_DIR'; `$host.UI.RawUI.WindowTitle='Polymath Backend'; & '$VENV_PYTHON' main.py" -WindowStyle $backendWindowStyle -PassThru
    $backendWatcherPid = Start-PortCleanupWatcher -GuardedPid $backendProc.Id -Port $BACKEND_PORT -Name "Backend"
}

# 백엔드 준비 대기 (최대 30초)
$timeout = 30
$elapsed = 0
while ($elapsed -lt $timeout) {
    $check = Get-NetTCPConnection -LocalPort $BACKEND_PORT -State Listen -ErrorAction SilentlyContinue
    if ($check) {
        Write-Host "  Backend ready!" -ForegroundColor Green
        break
    }
    Start-Sleep -Seconds 1
    $elapsed++
    Write-Host "  Waiting... ($elapsed/$timeout sec)"
}

if ($elapsed -ge $timeout) {
    Write-Host "  WARNING: Backend may not have started properly!" -ForegroundColor Red
}
Write-Host ""

# ====== STEP 3: 프론트엔드 시작 ======
Write-Host "[3/4] Starting Frontend (port $UI_PORT)..." -ForegroundColor Yellow

# 프론트엔드를 새 PowerShell 창에서 실행
$uiWindowStyle = if ($SHOW_FRONTEND_WINDOW) { "Normal" } else { "Hidden" }
if ($useWslRuntime) {
    $uiProc = Start-Process powershell -ArgumentList "-NoProfile", "-Command", "wsl.exe --cd '$WSL_PROJECT_DIR' sh -lc 'exec ./run_web_ui.sh'" -WindowStyle $uiWindowStyle -PassThru
    $uiWatcherPid = 0
} else {
    $uiProc = Start-Process powershell -ArgumentList "-NoProfile", "-Command", "cd '$UI_DIR'; `$host.UI.RawUI.WindowTitle='Polymath Frontend'; npm run dev -- -p $UI_PORT" -WindowStyle $uiWindowStyle -PassThru
    $uiWatcherPid = Start-PortCleanupWatcher -GuardedPid $uiProc.Id -Port $UI_PORT -Name "Frontend"
}

# 프론트엔드 준비 대기 (최대 30초)
$timeout = 30
$elapsed = 0
while ($elapsed -lt $timeout) {
    $check = Get-NetTCPConnection -LocalPort $UI_PORT -State Listen -ErrorAction SilentlyContinue
    if ($check) {
        Write-Host "  Frontend ready!" -ForegroundColor Green
        break
    }
    Start-Sleep -Seconds 1
    $elapsed++
    Write-Host "  Waiting... ($elapsed/$timeout sec)"
}

if ($elapsed -ge $timeout) {
    Write-Host "  WARNING: Frontend may not have started properly!" -ForegroundColor Red
}
Write-Host ""

# ====== STEP 4: 브라우저 열기 ======
Write-Host "[4/4] Opening browser..." -ForegroundColor Yellow
Start-Sleep -Seconds 2
if (Test-PolymathChatWindowExists) {
    Write-Host "  Existing Polymath chat window detected; skipping new browser window." -ForegroundColor DarkGray
} else {
    $edgeExe = Get-EdgeExecutable
    if ($SafeMode) {
        if ($edgeExe) {
            Start-Process -FilePath $edgeExe -ArgumentList "--inprivate", "--new-window", "--disable-gpu", "--disable-software-rasterizer", "http://localhost:$UI_PORT/chat"
        } else {
            Start-Process "http://localhost:$UI_PORT/chat"
        }
    } else {
        if ($edgeExe) {
            Start-Process -FilePath $edgeExe -ArgumentList "--inprivate", "--new-window", "http://localhost:$UI_PORT/chat"
        } else {
            Start-Process "http://localhost:$UI_PORT/chat"
        }
    }
}
Write-Host "  Done!" -ForegroundColor Green
Write-Host ""

# ====== STEP 4.5: 대화창 종료 감시 ======
$browserWatcherPid = 0
if ($AUTO_STOP_ON_CHAT_CLOSE) {
    $browserWatcherPid = Start-BrowserExitWatcher `
        -BackendShellPid $backendProc.Id `
        -UiShellPid $uiProc.Id `
        -BackendWatcherPid $backendWatcherPid `
        -UiWatcherPid $uiWatcherPid `
        -BackendPort $BACKEND_PORT `
        -UiPort $UI_PORT `
        -PidFilePath $PID_FILE
} else {
    Write-Host "  Chat-close auto-stop: disabled (stable long-run mode)" -ForegroundColor DarkGray
}

# PID 기록
if (-not (Test-Path $RUNTIME_DIR)) {
    New-Item -ItemType Directory -Path $RUNTIME_DIR -Force | Out-Null
}
$pidPayload = [ordered]@{
    launcher_pid = $PID
    runtime_mode = $(if ($useWslRuntime) { "wsl" } else { "windows" })
    backend_shell_pid = $backendProc.Id
    ui_shell_pid = $uiProc.Id
    backend_watcher_pid = $backendWatcherPid
    ui_watcher_pid = $uiWatcherPid
    browser_watcher_pid = $browserWatcherPid
    backend_port = $BACKEND_PORT
    ui_port = $UI_PORT
    started_at = (Get-Date).ToString("s")
}
$pidPayload | ConvertTo-Json | Set-Content -Path $PID_FILE -Encoding UTF8

Write-Host "============================================" -ForegroundColor Cyan
Write-Host "  PolymathPro Started Successfully!        " -ForegroundColor Green
Write-Host "  Frontend: http://localhost:$UI_PORT         " -ForegroundColor Cyan
Write-Host "============================================" -ForegroundColor Cyan
Write-Host ""
