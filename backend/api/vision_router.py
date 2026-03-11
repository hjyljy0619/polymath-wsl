# api/vision_router.py
from __future__ import annotations

import json
import os

from fastapi import APIRouter, HTTPException, UploadFile, File

from api.polymathpro_router import (
    LMSTUDIO_VISION_MODEL as DEFAULT_VISION_MODEL,
    _ensure_lmstudio_available,
    lmstudio_vision_chat,
)

router = APIRouter(prefix="/api", tags=["vision"])

VISION_MODEL = os.getenv("LMSTUDIO_VISION_MODEL", os.getenv("MODEL_VISION", DEFAULT_VISION_MODEL))

SYSTEM = "You are a visual analyst. Extract actionable signals for markets and risk. Return JSON only."
USER = """\
Analyze the image and return:
{"type":"chart|document|ui|other","key_points":[...],"market_signals":[...],"risks":[...],"suggested_questions":[...]}
JSON only.
"""

@router.post("/vision/analyze")
async def analyze_image(file: UploadFile = File(...)):
    b = await file.read()
    if not await _ensure_lmstudio_available():
        raise HTTPException(status_code=503, detail="LM Studio unavailable")
    out = await lmstudio_vision_chat(
        VISION_MODEL,
        SYSTEM,
        USER,
        b,
        mime=file.content_type or "image/png",
    )
    payload = None
    try:
        payload = json.loads(out)
    except Exception:
        payload = {"text": out}
    return {"ok": True, "model": VISION_MODEL, "payload": payload, "raw": out}
