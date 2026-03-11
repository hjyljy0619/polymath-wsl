from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional
import time

@dataclass
class AppState:
    last_gate_results: Optional[List[Dict[str, Any]]] = None
    last_gate_ok: Optional[bool] = None
    last_gate_at: Optional[float] = None
    last_patch_session: Optional[str] = None
    last_patch_files: List[str] = field(default_factory=list)

STATE = AppState()

def set_gate(results: List[Dict[str, Any]]) -> None:
    ok = all(r.get("exit_code", 1) == 0 for r in results)
    STATE.last_gate_results = results
    STATE.last_gate_ok = ok
    STATE.last_gate_at = time.time()
