$ErrorActionPreference = "Continue"
$logFile = "c:\Polymath\move_log.txt"
"Starting Move Operation at $(Get-Date)" | Out-File $logFile

function Log {
    param([string]$msg)
    Write-Host $msg
    "$msg" | Out-File $logFile -Append
}

Log "Stopping Ollama..."
Stop-Process -Name "ollama" -Force -ErrorAction SilentlyContinue
Stop-Process -Name "ollama_app" -Force -ErrorAction SilentlyContinue
Start-Sleep -Seconds 2

$sourceBlobs = "C:\Users\한정윤\.ollama\models\blobs"
$targetDir = "E:\Qwen 2.5"

# Check Drive Space
try {
    $drive = Get-PSDrive E
    Log "Drive E: detected. Free space: $([math]::round($drive.Free/1GB, 2)) GB"
}
catch {
    Log "Error checking drive E: $_"
}

if (!(Test-Path $targetDir)) {
    Log "Creating target directory..."
    New-Item -ItemType Directory -Force -Path $targetDir | Out-Null
}

$files = @(
    @{Src = "$sourceBlobs\sha256-ac3d1ba8aa77755dab3806d9024e9c385ea0d5b412d6bdf9157f8a4a7e9fc0d9"; Dest = "qwen2.5-coder-32b-model.gguf" },
    @{Src = "$sourceBlobs\sha256-f0676bd3c336a0f995e270c5e2c80ce09aa5cfcab0c59ff574088eca52da32ee"; Dest = "config.json" },
    @{Src = "$sourceBlobs\sha256-66b9ea09bd5b7099cbb4fc820f31b575c0366fa439b08245566692c6784e281e"; Dest = "system_prompt.txt" },
    @{Src = "$sourceBlobs\sha256-1e65450c30670713aa47fe23e8b9662bdf4065e81cc8e3cbfaa98924fcc0d320"; Dest = "chat_template.txt" },
    @{Src = "$sourceBlobs\sha256-832dd9e00a68dd83b3c3fb9f5588dad7dcf337a0db50f7d9483f310cd292e92e"; Dest = "license.txt" },
    @{Src = "C:\Users\한정윤\.ollama\models\manifests\registry.ollama.ai\library\qwen2.5-coder\32b"; Dest = "manifest.json" }
)

foreach ($file in $files) {
    $srcPath = $file.Src
    $destPath = "$targetDir\$($file.Dest)"
    
    if (Test-Path $srcPath) {
        try {
            Log "Copying $($file.Dest)..."
            Copy-Item -Path $srcPath -Destination $destPath -Force
            
            if (Test-Path $destPath) {
                # Verify size
                $srcSize = (Get-Item $srcPath).Length
                $destSize = (Get-Item $destPath).Length
                
                if ($srcSize -eq $destSize) {
                    Log "Verification successful ($srcSize bytes). Deleting source..."
                    Remove-Item -Path $srcPath -Force
                }
                else {
                    Log "ERROR: Size mismatch for $($file.Dest). Src: $srcSize, Dest: $destSize"
                }
            }
            else {
                Log "ERROR: Destination file not found after copy: $destPath"
            }
        }
        catch {
            Log "CRITICAL ERROR copying $($file.Dest): $_"
        }
    }
    else {
        Log "Source file not found (already moved?): $srcPath"
    }
}

Log "Operation Completed."
