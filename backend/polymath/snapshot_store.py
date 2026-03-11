# -*- coding: utf-8 -*-
"""
Polymath Snapshot Store
=======================
Handles physical persistence of market snapshots to the filesystem.
Prevents data loss and provides historical evidence for the AI.
"""
import json
import datetime
import os
from pathlib import Path
from typing import Dict, List, Optional

class SnapshotStore:
    def __init__(self):
        poly_home = os.getenv("POLYMATH_HOME")
        self.base_dir = Path(poly_home).resolve() if poly_home else Path(__file__).resolve().parent.parent
        self.snapshot_dir = self.base_dir / "data" / "snapshots"
        self.snapshot_dir.mkdir(parents=True, exist_ok=True)

    def save(self, data: Dict, prefix: str = "market") -> str:
        """Saves a snapshot and returns the snapshot_id."""
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        snapshot_id = f"{prefix}_{timestamp}"
        
        data["snapshot_id"] = snapshot_id
        data["created_at"] = datetime.datetime.now().isoformat()
        
        file_path = self.snapshot_dir / f"{snapshot_id}.json"
        with open(file_path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            
        print(f"[SnapshotStore] Saved: {snapshot_id}")
        return snapshot_id

    def get_latest(self, prefix: str = "market") -> Optional[Dict]:
        """Retrieves the most recent snapshot."""
        files = sorted(self.snapshot_dir.glob(f"{prefix}_*.json"), reverse=True)
        if not files:
            return None
        
        try:
            with open(files[0], "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            print(f"[SnapshotStore] Error loading latest: {e}")
            return None

    def get_by_id(self, snapshot_id: str) -> Optional[Dict]:
        """Retrieves a specific snapshot by ID."""
        file_path = self.snapshot_dir / f"{snapshot_id}.json"
        if not file_path.exists():
            return None
            
        with open(file_path, "r", encoding="utf-8") as f:
            return json.load(f)

# Singleton
snapshot_store = SnapshotStore()
