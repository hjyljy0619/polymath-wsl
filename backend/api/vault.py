from __future__ import annotations
from typing import Dict, Any, List
from datetime import datetime
import json

from .paths import vault_dir

def _samples_path():
    return vault_dir() / "training_samples.jsonl"

def save_training_sample(sample: Dict[str, Any]) -> Dict[str, Any]:
    sample = dict(sample)
    sample["saved_at"] = datetime.utcnow().isoformat() + "Z"
    line = json.dumps(sample, ensure_ascii=False)
    p = _samples_path()
    with p.open("a", encoding="utf-8") as f:
        f.write(line + "\n")
    return {"ok": True, "path": str(p), "bytes": len(line)}

def stats() -> Dict[str, Any]:
    p = _samples_path()
    if not p.exists():
        return {"ok": True, "count": 0, "path": str(p)}
    lines = p.read_text(encoding="utf-8", errors="ignore").splitlines()
    return {"ok": True, "count": len(lines), "path": str(p)}
