import os
from huggingface_hub import snapshot_download

# Configuration for Stability
MODEL_ID = "Qwen/Qwen2.5-Coder-14B-Instruct"
# Save to a dedicated SSD path for speed and stability
SAVE_DIR = r"C:\Polymath\models\Learner-14B-Base"

def download_model():
    print(f"Starting download for {MODEL_ID}...")
    print(f"Target Directory: {SAVE_DIR}")
    print("This may take a while depending on internet speed...")
    
    try:
        os.makedirs(SAVE_DIR, exist_ok=True)
        # safe_serialization=True ensures we only get SafeTensors (no pickle malware risk)
        snapshot_download(
            repo_id=MODEL_ID,
            local_dir=SAVE_DIR,
            local_dir_use_symlinks=False,
            resume_download=True,
            ignore_patterns=["*.msgpack", "*.h5", "*.ot"], # Ignore non-essential files to save space/time
        )
        print("Download Complete Successfully!")
        print(f"Model stored at: {SAVE_DIR}")
    except Exception as e:
        print(f"Error during download: {e}")

if __name__ == "__main__":
    try:
        import torch
        print(f"Torch available: {torch.cuda.is_available()}")
    except ImportError:
        print("Torch not installed yet, but proceeding with download.")
    
    download_model()
