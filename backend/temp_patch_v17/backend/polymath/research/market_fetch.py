# -*- coding: utf-8 -*-
from __future__ import annotations

import datetime
from typing import Dict, Any, List, Optional
import requests

# Default baseline symbols (broad)
DEFAULT_SYMBOLS = {
    "KR": ["^KS11", "^KQ11", "KRW=X"],
    "US": ["^GSPC", "^IXIC", "^DJI", "USDKRW=X", "USDKRW=X"],
    "JP": ["^N225", "JPY=X", "USDJPY=X"],
    "CN": ["000001.SS", "CNY=X", "USDCNY=X"],
    "EU": ["^STOXX50E", "EURUSD=X"],
}

YAHOO_QUOTE_URL = "https://query1.finance.yahoo.com/v7/finance/quote?symbols={symbols}"


def normalize_symbol(sym: str) -> str:
    """Best-effort normalization for KR/US tickers."""
    sym = (sym or "").strip()
    if not sym:
        return sym
    # Korean 6-digit codes -> assume KOSPI suffix unless already has suffix
    if sym.isdigit() and len(sym) == 6:
        return f"{sym}.KS"
    # Common alias: USD/KRW
    if sym.upper() in ("USD/KRW", "USDKRW", "USD-KRW"):
        return "USDKRW=X"
    return sym


def _fetch_yahoo_quotes(symbols: List[str]) -> Dict[str, Dict[str, Any]]:
    if not symbols:
        return {}
    # Yahoo likes comma-separated list
    url = YAHOO_QUOTE_URL.format(symbols=",".join(symbols))
    resp = requests.get(url, timeout=8)
    resp.raise_for_status()
    data = resp.json()
    results = (((data or {}).get("quoteResponse") or {}).get("result") or [])
    out: Dict[str, Dict[str, Any]] = {}
    for r in results:
        sym = r.get("symbol")
        if not sym:
            continue
        out[sym] = {
            "symbol": sym,
            "price": r.get("regularMarketPrice"),
            "currency": r.get("currency"),
            "market_time": r.get("regularMarketTime"),
            "exchange": r.get("fullExchangeName") or r.get("exchange"),
            "name": r.get("shortName") or r.get("longName"),
        }
    return out


def ensure_market_snapshot(
    vault,
    run_id: str,
    regions: Optional[List[str]] = None,
    extra_symbols: Optional[List[str]] = None,
    max_age_hours: int = 3,
) -> Dict[str, Any]:
    """
    Ensures we have a recent market snapshot stored in Vault.
    - Uses indices/fx per region
    - Optionally adds extra_symbols (e.g., v34 candidate tickers) to ground absolute prices.
    """
    regions = regions or ["KR", "US", "JP", "CN", "EU"]
    extra_symbols = [normalize_symbol(s) for s in (extra_symbols or []) if s]
    # Build required symbol set
    symbols: List[str] = []
    for r in regions:
        symbols.extend(DEFAULT_SYMBOLS.get(r, []))
    symbols.extend(extra_symbols)

    # Dedup while preserving order
    seen=set(); dedup=[]
    for s in symbols:
        s = normalize_symbol(str(s))
        if not s or s in seen:
            continue
        seen.add(s); dedup.append(s)
    symbols = dedup

    # 1) Use existing snapshot if fresh and contains required symbols
    try:
        latest = vault.get_latest_market_snapshot()
        if latest and isinstance(latest, dict):
            ts = latest.get("generated_ts")
            if ts:
                dt = datetime.datetime.fromisoformat(str(ts))
                age_h = (datetime.datetime.now() - dt).total_seconds()/3600.0
            else:
                age_h = 999
            have = set((latest.get("quotes") or {}).keys())
            need = set(symbols)
            if age_h <= max_age_hours and need.issubset(have):
                return latest
    except Exception:
        pass

    # 2) Fetch from Yahoo
    snapshot = {
        "ok": False,
        "generated_ts": datetime.datetime.now().isoformat(),
        "source": "yahoo_quote",
        "regions": regions,
        "symbols": symbols,
        "quotes": {},
        "error": None,
    }

    try:
        quotes = _fetch_yahoo_quotes(symbols)
        snapshot["quotes"] = quotes
        snapshot["ok"] = True if quotes else False
    except Exception as e:
        snapshot["error"] = str(e)

    try:
        vault.save_market_snapshot(run_id=run_id, payload=snapshot)
    except Exception:
        pass

    return snapshot
