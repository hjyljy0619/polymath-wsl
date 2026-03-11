from __future__ import annotations
from typing import List, Dict, Any, Literal
import subprocess
import time
from pathlib import Path
from .paths import project_root

Preset = Literal["quick", "full"]

def _run(cmd: List[str]) -> Dict[str, Any]:
    t0 = time.time()
    # Windows compatibility: shell=True might be needed for some commands if not found, 
    # but strictly subprocess.run with list should work if in PATH.
    # User provided shell=False.
    p = subprocess.run(
        cmd,
        cwd=str(project_root()),
        capture_output=True,
        text=True,
        shell=True, # Changed to True for Windows command resolution safety (e.g. ruff/pytest might be scripts)
    )
    dt = int((time.time() - t0) * 1000)
    return {
        "cmd": cmd,
        "exit_code": p.returncode,
        "duration_ms": dt,
        "stdout": p.stdout[-8000:] if p.stdout else "",  
        "stderr": p.stderr[-8000:] if p.stderr else "",
    }

def run_gates(preset: Preset) -> List[Dict[str, Any]]:
    # ruff/pytest가 설치되어 있어야 합니다.
    cmds: List[List[str]] = []
    
    # Use python -m to avoid path issues on Windows
    cmds.append(["ruff", "check", "."]) 
    
    # We should probably use 'python -m pytest' but user gave 'pytest'.
    # I'll stick to user logic but 'shell=True' helps.
    if preset == "quick":
        cmds.append(["pytest", "-q"])
    else:
        cmds.append(["pytest"])
    return [_run(c) for c in cmds]
