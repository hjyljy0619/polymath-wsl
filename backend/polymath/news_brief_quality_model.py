from __future__ import annotations

import json
import math
import re
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional


def _tokenize(text: str) -> List[str]:
    toks = re.findall(r"[0-9A-Za-z가-힣/]{2,}", str(text or "").lower())
    out: List[str] = []
    seen = set()
    for tok in toks:
        if tok in seen:
            continue
        seen.add(tok)
        out.append(tok)
    return out[:64]


def _feature_keys(headline: str, why: str, axis: str, topic: str) -> List[str]:
    h_toks = _tokenize(headline)
    w_toks = _tokenize(why)
    h_set = set(h_toks)
    keys: List[str] = []
    for tok in w_toks:
        keys.append(f"w:{tok}")
        if tok in h_set:
            keys.append(f"ov:{tok}")
    axis_key = str(axis or "").strip().lower()
    topic_key = str(topic or "").strip().lower()
    if axis_key:
        keys.append(f"axis:{axis_key}")
    if topic_key:
        keys.append(f"topic:{topic_key}")
    if any(k in str(why or "").lower() for k in ["금리", "환율", "달러", "국채", "연준", "금리차"]):
        keys.append("macro:1")
    if re.fullmatch(r"[\d\.,%\s원달러엔¥$~\-·:]+", str(why or "").strip()):
        keys.append("numeric_stub:1")
    return keys


def _default_model() -> Dict[str, Any]:
    return {"bias": 0.0, "weights": {}, "version": "fallback"}


@lru_cache(maxsize=4)
def _load_quality_model(path: str) -> Dict[str, Any]:
    p = Path(path)
    if not p.exists():
        return _default_model()
    try:
        obj = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return _default_model()
    if not isinstance(obj, dict):
        return _default_model()
    if not isinstance(obj.get("weights"), dict):
        return _default_model()
    return obj


def score_why_alignment(
    *,
    headline: str,
    why: str,
    axis: str = "",
    topic: str = "",
    model_path: Optional[str] = None,
) -> float:
    if not str(why or "").strip():
        return 0.0
    path = model_path or "backend/data/learning/news_brief/model/why_quality_linear.json"
    model = _load_quality_model(path)
    weights = model.get("weights") if isinstance(model.get("weights"), dict) else {}
    bias = float(model.get("bias") or 0.0)
    z = bias
    for key in _feature_keys(headline=headline, why=why, axis=axis, topic=topic):
        z += float(weights.get(key) or 0.0)
    # numerically stable sigmoid for small models.
    if z >= 0:
        ez = math.exp(-z)
        return float(1.0 / (1.0 + ez))
    ez = math.exp(z)
    return float(ez / (1.0 + ez))
