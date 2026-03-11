from __future__ import annotations
import re
from typing import Optional

_KR_SUFFIX_RE = re.compile(r"\.(KS|KQ)$", re.I)

def infer_market(ticker: str, sheet_name: Optional[str] = None) -> str:
    t = (ticker or "").strip()
    s = (sheet_name or "").strip().lower()

    if "us" in s or "미국" in s:
        return "US"
    if "kr" in s or "한국" in s or "kospi" in s or "kosdaq" in s:
        return "KR"

    if _KR_SUFFIX_RE.search(t):
        return "KR"
    if t.isdigit():
        return "KR"
    return "US"

def map_ticker_to_market(ticker: str, sheet_name: Optional[str] = None) -> str:
    return infer_market(ticker, sheet_name=sheet_name)
