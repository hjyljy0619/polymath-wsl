import os
import subprocess
import sys
import time

# Force UTF-8 for stdout to prevent cp949 errors
sys.stdout.reconfigure(encoding='utf-8')

# Common Git paths on Windows
GIT_PATHS = [
    r"C:\Program Files\Git\cmd\git.exe",
    r"C:\Program Files\Git\bin\git.exe",
    r"C:\Users\hjylj\AppData\Local\Programs\Git\cmd\git.exe",
]

def find_git():
    # 1. Try global command
    try:
        result = subprocess.run(["git", "--version"], capture_output=True, text=True)
        if result.returncode == 0:
            return "git"
    except FileNotFoundError:
        pass

    # 2. Try hardcoded paths
    for path in GIT_PATHS:
        if os.path.exists(path):
            return path
            
    return None

def check_git():
    print(">>> 1. Checking Git Availability...")
    git_cmd = find_git()
    
    if git_cmd:
        print(f"✅ Git Found: {git_cmd}")
        # Configure Git to handle long paths (important for AI projects)
        subprocess.run([git_cmd, "config", "--global", "core.longpaths", "true"], capture_output=True)
        return True
    else:
        print("⚠️  Git command not found in PATH.")
        print("    (We will proceed with Python-based model download, but please check Git installation later.)")
        return False

def check_gpu():
    print("\n>>> 2. Checking GPU/Torch...")
    try:
        import torch
        if torch.cuda.is_available():
            print(f"✅ GPU Detected: {torch.cuda.get_device_name(0)}")
            print(f"✅ VRAM: {torch.cuda.get_device_properties(0).total_memory / 1024**3:.2f} GB")
        else:
            print("⚠️  Torch installed but GPU not detected (CUDA issue?).")
    except ImportError:
        print("❌ Torch module not found. Installing dependencies...")
        subprocess.run([sys.executable, "-m", "pip", "install", "torch", "torchvision", "torchaudio", "--index-url", "https://download.pytorch.org/whl/cu121"])

def resume_learner_download():
    print("\n>>> 3. Resuming Learner Model (14B) Download...")
    # Using the existing download script which uses snapshot_download (resumable)
    script_path = os.path.join(os.path.dirname(__file__), "download_learner.py")
    if os.path.exists(script_path):
        # Pass the python executable explicitly
        subprocess.run([sys.executable, script_path])
    else:
        print(f"❌ Download script not found at {script_path}")

def check_lm_studio():
    print("\n>>> 4. Checking LM Studio Status...")
    print("ℹ️  Please launch 'LM Studio' manually if not running.")
    print("ℹ️  In LM Studio, search and download: 'Qwen2.5-Coder-32B-Instruct' (Q4_K_M)")
    print("ℹ️  Start the Local Server (Green Arrow) on port 1234.")

if __name__ == "__main__":
    print("=== Polymath Post-Reboot Final Setup (Safe Mode) ===\n")
    
    # We proceed even if Git check warns, because download_learner.py is pure Python
    has_git = check_git()
    check_gpu()
    resume_learner_download()
    check_lm_studio()
    
    print("\n✅ Setup Sequence Completed.")
    if not has_git:
        print("\n[!] Warning: Git was not found in PATH. You may need to add it manually or reinstall Git if you plan to use 'git clone' later.")
