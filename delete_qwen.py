import os
import shutil
import glob
import time

def kill_process(name):
    print(f"Killing {name}...")
    os.system(f"taskkill /F /IM {name}.exe >nul 2>&1")
    os.system(f"taskkill /F /IM {name}_app.exe >nul 2>&1")

print("Stopping Ollama...")
kill_process("ollama")
time.sleep(2)

source_dir = r"C:\Users\한정윤\.ollama\models\blobs"

# Qwen2.5-Coder specific blobs (Verified unique)
blobs_to_delete = [
    "sha256-ac3d1ba8aa77755dab3806d9024e9c385ea0d5b412d6bdf9157f8a4a7e9fc0d9", # Model
    "sha256-f0676bd3c336a0f995e270c5e2c80ce09aa5cfcab0c59ff574088eca52da32ee", # Config
    "sha256-66b9ea09bd5b7099cbb4fc820f31b575c0366fa439b08245566692c6784e281e", # System
    "sha256-1e65450c30670713aa47fe23e8b9662bdf4065e81cc8e3cbfaa98924fcc0d320", # Template
    "sha256-832dd9e00a68dd83b3c3fb9f5588dad7dcf337a0db50f7d9483f310cd292e92e"  # License
]

print("Deleting Blobs...")
for blob in blobs_to_delete:
    path = os.path.join(source_dir, blob)
    if os.path.exists(path):
        try:
            os.remove(path)
            print(f"Deleted: {blob}")
        except Exception as e:
            print(f"Failed to delete {blob}: {e}")
    else:
        print(f"Not found (already deleted?): {blob}")

# Delete Manifest
manifest_path = r"C:\Users\한정윤\.ollama\models\manifests\registry.ollama.ai\library\qwen2.5-coder\32b"
# Also try to delete the empty parent folder if it exists
manifest_dir = r"C:\Users\한정윤\.ollama\models\manifests\registry.ollama.ai\library\qwen2.5-coder"

if os.path.exists(manifest_path):
    try:
        os.remove(manifest_path)
        print("Deleted Manifest file.")
    except Exception as e:
        print(f"Failed to delete manifest: {e}")

if os.path.exists(manifest_dir):
    try:
        if not os.listdir(manifest_dir): # Only delete if empty
            os.rmdir(manifest_dir)
            print("Deleted Manifest directory.")
    except Exception as e:
        print(f"Failed to clean up directory: {e}")

# Clean up E:\Qwen 2.5
usb_dir = r"E:\Qwen 2.5"
if os.path.exists(usb_dir):
    print(f"Cleaning up {usb_dir}...")
    try:
        shutil.rmtree(usb_dir)
        print("Deleted E:\\Qwen 2.5")
    except Exception as e:
        print(f"Failed to delete {usb_dir}: {e}")

print("Deletion Complete.")
