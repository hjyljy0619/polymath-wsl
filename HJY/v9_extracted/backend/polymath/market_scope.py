from __future__ import annotations
import os
from typing import Tuple

def get_markets_from_env(default: Tuple[str, ...] = ("KR","US")) -> Tuple[str, ...]:
    raw = os.getenv("DAILY_IDEA_MARKETS") or os.getenv("MARKET_SNAPSHOT_MARKETS")
    if not raw:
        return default
    parts = [p.strip().upper() for p in raw.split(",") if p.strip()]
    allowed = {"KR","US"}
    out = [p for p in parts if p in allowed]
    return tuple(out) if out else default
