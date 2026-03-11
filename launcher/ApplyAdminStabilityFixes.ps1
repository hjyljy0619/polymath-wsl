param(
    [switch]$NoReboot
)

$ErrorActionPreference = 'Stop'

function Test-IsAdmin {
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    $principal = New-Object Security.Principal.WindowsPrincipal($identity)
    return $principal.IsInRole([Security.Principal.WindowsBuiltinRole]::Administrator)
}

function Ensure-Admin {
    if (Test-IsAdmin) {
        return
    }

    Write-Host 'Requesting Administrator elevation...' -ForegroundColor Yellow
    $args = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', "`"$PSCommandPath`"")
    if ($NoReboot) { $args += '-NoReboot' }
    Start-Process -FilePath 'powershell.exe' -Verb RunAs -ArgumentList $args | Out-Null
    exit 0
}

function Set-RegistryDword {
    param(
        [string]$Path,
        [string]$Name,
        [int]$Value
    )

    if (-not (Test-Path $Path)) {
        New-Item -Path $Path -Force | Out-Null
    }
    New-ItemProperty -Path $Path -Name $Name -PropertyType DWord -Value $Value -Force | Out-Null
    Write-Host "  Set $Path::$Name = $Value"
}

Ensure-Admin

Write-Host 'Applying admin stability fixes...' -ForegroundColor Cyan

# 1) Disable GameDVR via machine policy.
Set-RegistryDword -Path 'HKLM:\SOFTWARE\Policies\Microsoft\Windows\GameDVR' -Name 'AllowGameDVR' -Value 0

# 2) Stop and disable Nahimic service.
$nahimic = Get-Service -Name 'NahimicService' -ErrorAction SilentlyContinue
if ($nahimic) {
    if ($nahimic.Status -ne 'Stopped') {
        Stop-Service -Name 'NahimicService' -Force -ErrorAction SilentlyContinue
    }
    Set-Service -Name 'NahimicService' -StartupType Disabled
    Write-Host '  NahimicService disabled'
} else {
    Write-Host '  NahimicService not found (skipped)'
}

# 3) Disable Nvidia self-update scheduled tasks if present.
$taskPatterns = @(
    'NVIDIA app SelfUpdate*',
    'NvDriverUpdateCheckDaily*'
)
foreach ($pattern in $taskPatterns) {
    $tasks = Get-ScheduledTask -TaskName $pattern -ErrorAction SilentlyContinue
    foreach ($task in $tasks) {
        Disable-ScheduledTask -TaskName $task.TaskName -TaskPath $task.TaskPath | Out-Null
        Write-Host "  Disabled task: $($task.TaskPath)$($task.TaskName)"
    }
}

Write-Host ''
Write-Host 'Completed admin stability fixes.' -ForegroundColor Green
if (-not $NoReboot) {
    Write-Host 'Reboot is recommended now to fully apply service/task changes.' -ForegroundColor Yellow
}
