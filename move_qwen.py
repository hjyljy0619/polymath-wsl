import os
import shutil
import glob
import sys

def kill_process(name):
    print(f"Killing {name}...")
    os.system(f"taskkill /F /IM {name}.exe >nul 2>&1")
    os.system(f"taskkill /F /IM {name}_app.exe >nul 2>&1")

print("Stopping Ollama...")
kill_process("ollama")

source_dir = r"C:\Users\한정윤\.ollama\models\blobs"
dest_dir = r"E:\Qwen 2.5"

if not os.path.exists(dest_dir):
    os.makedirs(dest_dir)

# Main Model
model_pattern = os.path.join(source_dir, "sha256-ac3d1ba8aa7*")
files = glob.glob(model_pattern)

if not files:
    print("ERROR: Source model file not found!")
    # Debug: list dir
    print(f"Contents of {source_dir}:")
    try:
        print(os.listdir(source_dir)[:10]) # Show first 10
    except Exception as e:
        print(e)
    sys.exit(1)

model_file = files[0]
dest_file = os.path.join(dest_dir, "qwen2.5-coder-32b-model.gguf")

print(f"Found source: {model_file}")
print(f"Moving to: {dest_file}")

try:
    # Check space
    total, used, free = shutil.disk_usage(dest_dir)
    print(f"Destination Free Space: {free / (1024**3):.2f} GB")
    
    file_size = os.path.getsize(model_file)
    print(f"File Size: {file_size / (1024**3):.2f} GB")

    if free < file_size:
        print("ERROR: Not enough free space!")
        sys.exit(1)

    shutil.move(model_file, dest_file)
    print("SUCCESS: Model moved.")
except Exception as e:
    print(f"ERROR: Move failed: {e}")
    sys.exit(1)

# Move others
others = [
    ("sha256-f067*", "config.json"),
    ("sha256-66b9ea*", "system_prompt.txt"),
]

for pat, name in others:
    f = glob.glob(os.path.join(source_dir, pat))
    if f:
        shutil.copy(f[0], os.path.join(dest_dir, name))
        print(f"Copied {name}")

# Manifest
manifest_path = r"C:\Users\한정윤\.ollama\models\manifests\registry.ollama.ai\library\qwen2.5-coder\32b"
if os.path.exists(manifest_path):
    shutil.copy(manifest_path, os.path.join(dest_dir, "manifest.json"))
    print("Copied manifest.")

print("ALL DONE")
