from __future__ import annotations
from typing import List

SYMBOLS_COMMON: List[str] = [
    "^VIX",
    "GC=F",
    "SI=F",
    "CL=F",
    "DX-Y.NYB",
    "KRW=X",
]

SYMBOLS_KR: List[str] = [
    "^KS11",
    "^KQ11",
]

SYMBOLS_US: List[str] = [
    "^GSPC",
    "^IXIC",
    "^DJI",
    "^TNX",
    "SPY",
    "QQQ",
    "IWM",
    "TLT",
    "IEF",
    "HYG",
    "LQD",
]

def symbols_for_markets(markets: List[str]) -> List[str]:
    mk = set([m.upper() for m in (markets or [])])
    out: List[str] = []
    if "KR" in mk:
        out += SYMBOLS_KR
    if "US" in mk:
        out += SYMBOLS_US
    out += SYMBOLS_COMMON

    seen = set()
    res: List[str] = []
    for s in out:
        if s not in seen:
            seen.add(s)
            res.append(s)
    return res
