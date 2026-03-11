# -*- coding: utf-8 -*-
from fastapi import APIRouter
from polymath.market_snapshot import market_snapshot
from polymath.snapshot_store import snapshot_store

router = APIRouter(prefix="/snapshot", tags=["snapshot"])

@router.get("/latest")
async def get_latest_snapshot():
    snap = snapshot_store.get_latest()
    if not snap:
        return {"status": "empty", "message": "No snapshots recorded yet."}
    return snap

@router.post("/market")
async def trigger_market_snapshot():
    try:
        snap = market_snapshot.capture()
        return {"status": "ok", "snapshot_id": snap["snapshot_id"], "data": snap}
    except Exception as e:
        return {"status": "error", "message": str(e)}

@router.get("/{snapshot_id}")
async def get_snapshot_by_id(snapshot_id: str):
    snap = snapshot_store.get_by_id(snapshot_id)
    if not snap:
        return {"status": "error", "message": f"Snapshot {snapshot_id} not found."}
    return snap
