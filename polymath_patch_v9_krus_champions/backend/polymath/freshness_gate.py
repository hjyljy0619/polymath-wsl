from __future__ import annotations
import re
from typing import Any, Dict

_TIME_WORDS = [
    "오늘","현재","실시간","방금","마감","이번주","이번 달","이번달",
    "금리","환율","코스피","코스닥","나스닥","S&P","다우","VIX","지수",
    "물가","CPI","PCE","GDP","실업률"
]
_DATE_RE = re.compile(r"(20\d{2}[-./년]\s*\d{1,2}[-./월]\s*\d{1,2}(일)?)")
_URL_RE = re.compile(r"https?://")

def _is_time_sensitive(text: str) -> bool:
    if not text:
        return False
    if _DATE_RE.search(text):
        return True
    for w in _TIME_WORDS:
        if w in text:
            return True
    return False

def enforce_freshness_gate(result: Dict[str, Any], response: str, user_query: str = None, context: str = None) -> Dict[str, Any]:
    uq = user_query or ""
    ctx = context or ""
    if not _is_time_sensitive(uq) and not _is_time_sensitive(response or ""):
        return result

    has_url = bool(_URL_RE.search(response or "")) or bool(_URL_RE.search(ctx))
    has_snapshot = ("snapshot_id" in ctx) or ("[MARKET SNAPSHOT]" in ctx) or ("market_snapshot_id" in ctx)

    if not (has_url or has_snapshot):
        result.setdefault("warnings", []).append("Freshness Gate: 시간민감(오늘/현재/지표) 주장은 근거(URL/스냅샷) 없으면 제시 금지(ABSTAIN).")
        result["should_abstain"] = True
        result["verified"] = False
        result["confidence"] = min(float(result.get("confidence", 0.8)), 0.2)
    return result
