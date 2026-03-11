# api/emergence_router.py
from __future__ import annotations
import os
from fastapi import APIRouter
from pydantic import BaseModel

from oracles.lmstudio_oracle import LMStudioOracle
from emergence.invest_pipeline import EmergenceInvest, VaultStub

router = APIRouter(prefix="/api/emergence", tags=["emergence"])

class RunResp(BaseModel):
    status: str
    payload: dict

# 모델명은 LM Studio “My Models”에 보이는 이름과 100% 동일해야 함
BUILDER_MODEL = os.getenv("MODEL_BUILDER", "qwen/qwen3-30b-a3b-2507")
AUDITOR_MODEL = os.getenv("MODEL_AUDITOR", "qwen/qwen3-30b-a3b-2507")

lm = LMStudioOracle()
vault = VaultStub()  # TODO: 기존 vault_db.py로 교체
engine = EmergenceInvest(BUILDER_MODEL, AUDITOR_MODEL, lm=lm, vault=vault)

@router.get("/status")
def status():
    return {"ok": True, "builder": BUILDER_MODEL, "auditor": AUDITOR_MODEL}

@router.post("/run", response_model=RunResp)
def run_emergence():
    out = engine.run()
    return RunResp(status=out.get("status","fail"), payload=out).model_dump()
