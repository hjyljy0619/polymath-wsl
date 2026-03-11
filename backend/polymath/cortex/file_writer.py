# -*- coding: utf-8 -*-
"""FileWriter - 최소 구현: '수정 제안' 저장/적용"""
from __future__ import annotations
import json, time, uuid
from pathlib import Path
from typing import List, Dict, Tuple

class FileWriter:
    def __init__(self, proposals_path: Path = None):
        self.proposals_path = proposals_path or (Path(__file__).parent.parent / "vault" / "proposals.json")
        self.proposals_path.parent.mkdir(parents=True, exist_ok=True)
        if not self.proposals_path.exists():
            self.proposals_path.write_text("[]", encoding="utf-8")

    def _load(self) -> List[Dict]:
        try:
            return json.loads(self.proposals_path.read_text(encoding="utf-8"))
        except Exception:
            return []

    def _save(self, items: List[Dict]):
        self.proposals_path.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")

    def propose_modification(self, file_path: str, new_content: str, rationale: str = "") -> str:
        items = self._load()
        pid = str(uuid.uuid4())
        items.append({"id": pid, "file_path": file_path, "new_content": new_content, "rationale": rationale, "ts": time.time(), "status": "pending"})
        self._save(items)
        return pid

    def get_pending_proposals(self) -> List[Dict]:
        return [p for p in self._load() if p.get("status") == "pending"]

    def apply_modification(self, pid: str) -> Tuple[bool, str]:
        items = self._load()
        for p in items:
            if p.get("id") == pid and p.get("status") == "pending":
                fp = Path(p["file_path"])
                fp.parent.mkdir(parents=True, exist_ok=True)
                # backup
                if fp.exists():
                    bk = fp.with_suffix(fp.suffix + ".bak")
                    bk.write_text(fp.read_text(encoding="utf-8", errors="ignore"), encoding="utf-8")
                fp.write_text(p["new_content"], encoding="utf-8")
                p["status"] = "applied"
                self._save(items)
                return True, f"✅ 적용 완료: {fp}"
        return False, "❌ 해당 제안(PID)을 찾지 못했습니다."
