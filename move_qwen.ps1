$ErrorActionPreference = "Stop"

Write-Host "Stopping Ollama processes to release file locks..."
Stop-Process -Name "ollama" -Force -ErrorAction SilentlyContinue
Stop-Process -Name "ollama_app" -Force -ErrorAction SilentlyContinue
Start-Sleep -Seconds 2

$sourceBlobs = "C:\Users\한정윤\.ollama\models\blobs"
$target = "E:\Qwen 2.5"

Write-Host "Creating target directory: $target"
if (!(Test-Path $target)) {
    New-Item -ItemType Directory -Force -Path $target
}

Write-Host "Moving files..."

# Model (19.8GB)
$modelBlob = "$sourceBlobs\sha256-ac3d1ba8aa77755dab3806d9024e9c385ea0d5b412d6bdf9157f8a4a7e9fc0d9"
if (Test-Path $modelBlob) {
    Write-Host "Moving Model Blob (This may take a while)..."
    Move-Item -Path $modelBlob -Destination "$target\qwen2.5-coder-32b-model.gguf" -Force
} else {
    Write-Warning "Model blob not found! It might have been moved already."
}

# Config
$configBlob = "$sourceBlobs\sha256-f0676bd3c336a0f995e270c5e2c80ce09aa5cfcab0c59ff574088eca52da32ee"
if (Test-Path $configBlob) {
    Move-Item -Path $configBlob -Destination "$target\config.json" -Force
}

# System
$systemBlob = "$sourceBlobs\sha256-66b9ea09bd5b7099cbb4fc820f31b575c0366fa439b08245566692c6784e281e"
if (Test-Path $systemBlob) {
    Move-Item -Path $systemBlob -Destination "$target\system_prompt.txt" -Force
}

# Template
$templateBlob = "$sourceBlobs\sha256-1e65450c30670713aa47fe23e8b9662bdf4065e81cc8e3cbfaa98924fcc0d320"
if (Test-Path $templateBlob) {
    Move-Item -Path $templateBlob -Destination "$target\chat_template.txt" -Force
}

# License
$licenseBlob = "$sourceBlobs\sha256-832dd9e00a68dd83b3c3fb9f5588dad7dcf337a0db50f7d9483f310cd292e92e"
if (Test-Path $licenseBlob) {
    Move-Item -Path $licenseBlob -Destination "$target\license.txt" -Force
}

# Manifest
$manifestFile = "C:\Users\한정윤\.ollama\models\manifests\registry.ollama.ai\library\qwen2.5-coder\32b"
if (Test-Path $manifestFile) {
    Move-Item -Path $manifestFile -Destination "$target\manifest.json" -Force
}

Write-Host "Success! All files moved to $target"
