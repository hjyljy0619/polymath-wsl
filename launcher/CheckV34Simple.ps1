$ErrorActionPreference = "Stop"
$api = "http://127.0.0.1:8000"

Write-Host "============================================"
Write-Host "  Polymath v34 Quick Check"
Write-Host "============================================"
Write-Host ""

try {
    $r = Invoke-RestMethod "$api/v34/run/latest"
    $latest = $r.latest
    if (-not $latest) {
        Write-Host "STATUS: NO_JOB"
    } else {
        Write-Host ("STATUS: " + $latest.status)
        Write-Host ("JOB_ID: " + $latest.job_id)
        Write-Host ("SLOT: " + $latest.slot)
        Write-Host ("CREATED_AT: " + $latest.created_at)
        if ($latest.started_at) { Write-Host ("STARTED_AT: " + $latest.started_at) }
        if ($latest.finished_at) { Write-Host ("FINISHED_AT: " + $latest.finished_at) }
        if ($latest.error) { Write-Host ("ERROR: " + $latest.error) }
        $running = @($r.jobs | Where-Object { $_.status -eq "running" }).Count
        Write-Host ("RUNNING_JOBS: " + $running)
    }
} catch {
    Write-Host "STATUS: BACKEND_DOWN"
    Write-Host ("ERROR: " + $_.Exception.Message)
    Write-Host ""
    Write-Host "Press any key to close..."
    [void][System.Console]::ReadKey($true)
    exit 1
}

Write-Host ""
Write-Host "-------- latest result files --------"
try {
    $res = Invoke-RestMethod "$api/results/latest"
    if ($res.latest.v34_xlsx) { Write-Host ("V34_XLSX: " + $res.latest.v34_xlsx) } else { Write-Host "V34_XLSX: (none)" }
    if ($res.latest.deepdive_json) { Write-Host ("DEEPDIVE_JSON: " + $res.latest.deepdive_json) }
    if ($res.latest.deepdive_html) { Write-Host ("DEEPDIVE_HTML: " + $res.latest.deepdive_html) }
    if ($res.latest.deepdive_xlsx) { Write-Host ("DEEPDIVE_XLSX: " + $res.latest.deepdive_xlsx) }
} catch {
    Write-Host ("results API call failed: " + $_.Exception.Message)
}

Write-Host ""
Write-Host "STATUS guide:"
Write-Host "  running   = still processing (normal)"
Write-Host "  completed = done"
Write-Host "  failed    = failed (check ERROR line)"
Write-Host ""
Write-Host "Press any key to close..."
[void][System.Console]::ReadKey($true)
