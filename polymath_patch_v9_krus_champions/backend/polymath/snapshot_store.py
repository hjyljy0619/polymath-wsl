from __future__ import annotations
import os, json
from pathlib import Path
from datetime import datetime
from typing import Any, Dict, Optional

def _now_tag() -> str:
    return datetime.utcnow().strftime("%Y%m%d_%H%M%S")

class SnapshotStore:
    def __init__(self, base_dir: Path):
        self.base_dir = base_dir
        self.snap_dir = base_dir / "data" / "snapshots"
        self.snap_dir.mkdir(parents=True, exist_ok=True)

    @classmethod
    def from_env(cls) -> "SnapshotStore":
        home = os.getenv("POLYMATH_HOME")
        base = Path(home).resolve() if home else Path.cwd()
        return cls(base)

    def save(self, snapshot: Dict[str, Any]) -> Path:
        sid = snapshot.get("snapshot_id", "unknown")
        p = self.snap_dir / f"market_{_now_tag()}_{sid}.json"
        p.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2), encoding="utf-8")
        return p

    def latest(self) -> Optional[Dict[str, Any]]:
        files = sorted(self.snap_dir.glob("market_*.json"), reverse=True)
        if not files:
            return None
        try:
            return json.loads(files[0].read_text(encoding="utf-8"))
        except Exception:
            return None
