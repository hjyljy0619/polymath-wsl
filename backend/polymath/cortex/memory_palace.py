# -*- coding: utf-8 -*-
"""MemoryPalace - 최소 구현: 장기기억(개념) 저장소"""
from __future__ import annotations
from dataclasses import dataclass, asdict
from typing import Dict, Any, List
import time

@dataclass
class MemoryItem:
    key: str
    value: Any
    ts: float

class MemoryPalace:
    def __init__(self):
        self._store: Dict[str, MemoryItem] = {}

    def upsert(self, key: str, value: Any):
        self._store[key] = MemoryItem(key=key, value=value, ts=time.time())

    def get(self, key: str, default=None):
        return self._store.get(key, MemoryItem(key, default, 0)).value

    def to_dict(self) -> Dict[str, Any]:
        return {k: asdict(v) for k, v in self._store.items()}
