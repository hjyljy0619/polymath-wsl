# -*- coding: utf-8 -*-
"""
Idea Store (v1)

Notion 없이도 운영 가능하도록:
- POLYMATH_HOME/data/ideas/YYYY-MM-DD/idea_id.json
- POLYMATH_HOME/data/ideas/YYYY-MM-DD/idea_id.gates.json
- index.jsonl (메타데이터 라인 append)

파일 시스템 기반이라 초보자도 확인/백업이 쉽습니다.
"""
from __future__ import annotations

import os
import json
from pathlib import Path
from datetime import datetime
from typing import Any, Dict, List, Optional

from .idea_contracts import IdeaCard, GateReport

def _polymath_home() -> Path:
    v = os.environ.get("POLYMATH_HOME")
    if v:
        return Path(v)
    # fallback: 프로젝트 루트 기준(backend 기준)
    return Path(__file__).resolve().parent.parent

class IdeaStore:
    def __init__(self, base_dir: Optional[Path] = None):
        home = base_dir or _polymath_home()
        self.root = home / "data" / "ideas"
        self.root.mkdir(parents=True, exist_ok=True)

    def _day_dir(self, dt: Optional[datetime] = None) -> Path:
        dt = dt or datetime.now()
        d = self.root / dt.strftime("%Y-%m-%d")
        d.mkdir(parents=True, exist_ok=True)
        return d

    def save(self, card: IdeaCard, gates: Optional[GateReport] = None) -> Dict[str, Any]:
        day = self._day_dir(card.created_at)
        card_path = day / f"{card.idea_id}.json"
        gates_path = day / f"{card.idea_id}.gates.json"
        card_path.write_text(card.model_dump_json(ensure_ascii=False, indent=2), encoding="utf-8")
        if gates is not None:
            gates_path.write_text(gates.model_dump_json(ensure_ascii=False, indent=2), encoding="utf-8")

        # append index line
        idx = day / "index.jsonl"
        meta = {
            "idea_id": card.idea_id,
            "created_at": card.created_at.isoformat(),
            "title": card.title,
            "domain": card.domain,
            "tags": card.tags,
            "overall": gates.overall if gates else None,
        }
        with idx.open("a", encoding="utf-8") as f:
            f.write(json.dumps(meta, ensure_ascii=False) + "\n")

        return {"card_path": str(card_path), "gates_path": str(gates_path) if gates else None, "day_dir": str(day)}

    def list_recent(self, days: int = 7, limit: int = 50) -> List[Dict[str, Any]]:
        """최근 N일 index.jsonl에서 목록 구성"""
        results: List[Dict[str, Any]] = []
        for day_dir in sorted(self.root.glob("*"), reverse=True):
            if not day_dir.is_dir():
                continue
            idx = day_dir / "index.jsonl"
            if not idx.exists():
                continue
            try:
                lines = idx.read_text(encoding="utf-8").splitlines()
                for line in reversed(lines):
                    if line.strip():
                        results.append(json.loads(line))
                        if len(results) >= limit:
                            return results
            except Exception:
                continue
        return results[:limit]

    def recent_titles(self, days: int = 14, limit: int = 100) -> List[str]:
        return [r.get("title", "") for r in self.list_recent(days=days, limit=limit) if r.get("title")]
