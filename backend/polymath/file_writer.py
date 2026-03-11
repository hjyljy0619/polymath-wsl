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

    def propose_modification(self, file_path: str, new_content: str, rationale: str = "") -> Dict:
        items = self._load()
        pid = str(uuid.uuid4())
        proposal = {
            "id": pid, 
            "file_path": file_path, 
            "new_content": new_content, 
            "rationale": rationale, 
            "ts": time.time(), 
            "status": "pending"
        }
        items.append(proposal)
        self._save(items)
        
        # Add preview for Maestro
        proposal['preview'] = f"""
### 🛠️ 코드 수정 제안
**대상 파일:** `{file_path}`
**수정 사유:** {rationale}

```python
{new_content}
```

위 수정을 적용할까요? (Yes/No로 답해주세요)
"""
        return proposal

    def get_pending_proposals(self) -> List[Dict]:
        return [p for p in self._load() if p.get("status") == "pending"]

    def cancel_modification(self, pid: str) -> Tuple[bool, str]:
        items = self._load()
        for p in items:
            if p.get("id") == pid and p.get("status") == "pending":
                p["status"] = "cancelled"
                self._save(items)
                return True, "✅ 수정이 취소되었습니다."
        return False, "❌ 취소할 제안을 찾지 못했습니다."

    def apply_modification(self, pid: str) -> Tuple[bool, str]:
        items = self._load()
        for p in items:
            if p.get("id") == pid and p.get("status") == "pending":
                fp = Path(p["file_path"])
                fp.parent.mkdir(parents=True, exist_ok=True)
                # backup
                if fp.exists():
                    try:
                        bk = fp.with_suffix(fp.suffix + ".bak")
                        bk.write_text(fp.read_text(encoding="utf-8", errors="ignore"), encoding="utf-8")
                    except: pass
                
                fp.write_text(p["new_content"], encoding="utf-8")
                p["status"] = "applied"
                self._save(items)
                return True, f"✅ 적용 완료: {fp}"
        return False, "❌ 해당 제안(PID)을 찾지 못했습니다."
