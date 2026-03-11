from __future__ import annotations
from pathlib import Path

def project_root() -> Path:
    # main.py 위치가 루트라는 가정 (backend/)
    return Path(__file__).resolve().parents[1]

def runtime_dir() -> Path:
    p = project_root() / "runtime"
    p.mkdir(parents=True, exist_ok=True)
    return p

def patch_backup_dir() -> Path:
    p = runtime_dir() / "patch_backups"
    p.mkdir(parents=True, exist_ok=True)
    return p

def vault_dir() -> Path:
    p = runtime_dir() / "vault"
    p.mkdir(parents=True, exist_ok=True)
    return p

def training_jobs_file() -> Path:
    return runtime_dir() / "training_jobs.json"
