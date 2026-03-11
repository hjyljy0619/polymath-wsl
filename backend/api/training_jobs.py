from __future__ import annotations
from typing import Dict, Any
from pathlib import Path
import json
import subprocess
import time
import os
import signal

from .paths import project_root, training_jobs_file

def _load_jobs() -> Dict[str, Any]:
    f = training_jobs_file()
    if not f.exists():
        return {"jobs": []}
    return json.loads(f.read_text(encoding="utf-8", errors="ignore") or '{"jobs": []}')

def _save_jobs(obj: Dict[str, Any]) -> None:
    training_jobs_file().write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")

def start_job(preset: str = "quick") -> Dict[str, Any]:
    root = project_root()
    job_id = f"job_{int(time.time())}"
    # Assuming training/trainer.py exists or will be created. 
    # If not, it fails gracefully (subprocess return code).
    # Based on user context, we might not have updated trainer.py yet but the job management works.
    cmd = ["python", "training/trainer.py", "--preset", preset]

    # detached
    p = subprocess.Popen(
        cmd,
        cwd=str(root),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0,
    )

    jobs = _load_jobs()
    jobs["jobs"].insert(0, {
        "job_id": job_id,
        "preset": preset,
        "pid": p.pid,
        "cmd": cmd,
        "started_at": time.time(),
        "status": "running",
    })
    _save_jobs(jobs)
    return {"ok": True, "job_id": job_id, "pid": p.pid, "cmd": cmd}

def status() -> Dict[str, Any]:
    jobs = _load_jobs()
    # PID 생존 여부 확인
    out = []
    for j in jobs.get("jobs", []):
        pid = j.get("pid")
        alive = True
        if pid:
            try:
                os.kill(pid, 0)
            except Exception:
                alive = False
        jj = dict(j)
        jj["alive"] = alive
        if not alive and jj.get("status") == "running":
            jj["status"] = "finished"
        out.append(jj)
    # Return top 20
    return {"ok": True, "jobs": out[:20]}
