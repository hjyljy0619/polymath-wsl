from __future__ import annotations
import json
from pathlib import Path
from typing import Dict, Any, List

DEFAULT_UNIVERSE = {
    "equity_us_etf": [
        {"symbol":"SPY","name":"S&P 500 ETF"},
        {"symbol":"QQQ","name":"Nasdaq 100 ETF"},
        {"symbol":"SMH","name":"Semiconductor ETF"},
        {"symbol":"XLK","name":"US Technology ETF"},
        {"symbol":"XLE","name":"US Energy ETF"},
    ],
    "bonds_us_etf": [
        {"symbol":"BIL","name":"T-Bill ETF"},
        {"symbol":"SHY","name":"1-3Y Treasury ETF"},
        {"symbol":"IEF","name":"7-10Y Treasury ETF"},
        {"symbol":"TLT","name":"20+Y Treasury ETF"},
    ],
    "metals_etf": [
        {"symbol":"GLD","name":"Gold ETF"},
        {"symbol":"SLV","name":"Silver ETF"},
        {"symbol":"CPER","name":"Copper proxy"},
        {"symbol":"COPX","name":"Copper miners"},
    ],
    "cash_fx": [
        {"symbol":"KRW=X","name":"USD/KRW FX (yfinance)"},
        {"symbol":"DX-Y.NYB","name":"DXY proxy"},
        {"symbol":"CASH","name":"Cash/MMF proxy"},
    ],
    "equity_kr_watch": [
        {"symbol":"005930.KS","name":"Samsung Electronics"},
        {"symbol":"000660.KS","name":"SK Hynix"},
        {"symbol":"035420.KS","name":"NAVER"},
        {"symbol":"035720.KS","name":"Kakao"},
    ],
}

def load_universe(path: str | None = None) -> Dict[str, Any]:
    if path:
        p = Path(path)
        if p.exists():
            return json.loads(p.read_text(encoding="utf-8"))
    return DEFAULT_UNIVERSE

def flatten_symbols(u: Dict[str, Any]) -> List[str]:
    out = []
    for _, arr in u.items():
        for x in arr:
            out.append(x["symbol"])
    return out
