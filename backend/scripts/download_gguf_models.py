import os
from huggingface_hub import hf_hub_download
import sys

# Targets
MODELS = [
    {
        "role": "Builder",
        "repo": "bartowski/Qwen2.5-Coder-32B-Instruct-GGUF",
        "filename": "Qwen2.5-Coder-32B-Instruct-Q4_K_M.gguf"
    },
    {
        "role": "Auditor",
        "repo": "bartowski/DeepSeek-R1-Distill-Qwen-32B-GGUF",
        "filename": "DeepSeek-R1-Distill-Qwen-32B-Q4_K_M.gguf"
    }
]

TARGET_DIR = r"C:\Polymath\models\LM-Studio-Imports"

def download_models():
    print(f"Target Directory: {TARGET_DIR}")
    os.makedirs(TARGET_DIR, exist_ok=True)
    
    for m in MODELS:
        print(f"\n>>> Downloading {m['role']} ({m['filename']})...")
        try:
            path = hf_hub_download(
                repo_id=m['repo'],
                filename=m['filename'],
                local_dir=TARGET_DIR,
                local_dir_use_symlinks=False
            )
            print(f"[OK] Downloaded: {path}")
        except Exception as e:
            print(f"[ERR] Failed to download {m['role']}: {e}")

if __name__ == "__main__":
    download_models()
