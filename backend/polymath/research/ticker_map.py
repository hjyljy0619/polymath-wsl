from __future__ import annotations
import re
from typing import List

# Lightweight name->ticker hints (extend as needed)
# NOTE: This is only a hint list; MarketSnapshotPlus will still validate via quote fetch.
NAME_HINTS = [
    (re.compile(r"(SK\s*하이닉스|에스케이\s*하이닉스|SKHYNIX|하이닉스)", re.I), ["000660.KS"]),
    (re.compile(r"(삼성전자|Samsung\s*Electronics)", re.I), ["005930.KS"]),
    (re.compile(r"(네이버|NAVER)", re.I), ["035420.KS"]),
    (re.compile(r"(카카오|Kakao)", re.I), ["035720.KS"]),
    (re.compile(r"(현대차|현대\s*자동차|Hyundai\s*Motor)", re.I), ["005380.KS"]),
    (re.compile(r"(기아|Kia)", re.I), ["000270.KS"]),
    (re.compile(r"(엔비디아|NVIDIA)", re.I), ["NVDA"]),
    (re.compile(r"(애플|Apple)", re.I), ["AAPL"]),
    (re.compile(r"(마이크로소프트|Microsoft)", re.I), ["MSFT"]),
    (re.compile(r"(아마존|Amazon)", re.I), ["AMZN"]),
    (re.compile(r"(테슬라|Tesla)", re.I), ["TSLA"]),
    (re.compile(r"(Arm\s*Holdings|ARM)", re.I), ["ARM"]),
]

def resolve_ticker_candidates(text: str) -> List[str]:
    if not text:
        return []
    out: List[str] = []
    for pat, tickers in NAME_HINTS:
        if pat.search(text):
            out.extend(tickers)
    return out
