from __future__ import annotations
from fastapi import APIRouter
from typing import Dict, Any

from .snapshot_store import SnapshotStore
from .market_snapshot import create_market_snapshot
from .market_scope import get_markets_from_env

router = APIRouter()

@router.post("/snapshot/market")
def snapshot_market(payload: Dict[str, Any] = None):
    payload = payload or {}
    markets = payload.get("markets")
    if not markets:
        markets = list(get_markets_from_env(default=("KR","US")))
    snap = create_market_snapshot(markets=markets)
    return snap

@router.get("/snapshot/latest")
def snapshot_latest():
    store = SnapshotStore.from_env()
    snap = store.latest()
    return snap or {"ok": False, "reason": "no snapshots yet"}
