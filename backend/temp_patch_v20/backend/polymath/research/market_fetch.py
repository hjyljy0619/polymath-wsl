# -*- coding: utf-8 -*-
from __future__ import annotations

import datetime
from typing import Dict, Any, List, Optional, Tuple
import requests

# Baseline symbols by region (indices + FX proxy)
DEFAULT_SYMBOLS = {
    "KR": ["^KS11", "^KQ11", "KRW=X", "USDKRW=X"],
    "US": ["^GSPC", "^IXIC", "^DJI", "USDKRW=X"],
    "JP": ["^N225", "JPY=X", "USDJPY=X"],
    "CN": ["000001.SS", "USDCNY=X"],
    "EU": ["^STOXX50E", "EURUSD=X"],
}

DEFAULT_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9,ko;q=0.8",
    "Connection": "keep-alive",
}

def normalize_symbol(sym: str) -> str:
    s = (sym or "").strip().upper()
    if not s:
        return s
    # Korean numeric tickers → assume KOSPI unless already suffixed
    if s.isdigit() and len(s) == 6:
        return s + ".KS"
    return s

def _safe_float(x) -> Optional[float]:
    try:
        if x is None:
            return None
        return float(x)
    except Exception:
        return None

def _fetch_yahoo_quote(session: requests.Session, symbol: str, timeout: float = 8.0) -> Dict[str, Any]:
    """
    Minimal Yahoo Finance quote endpoint.
    주의: 일부 네트워크/지역에서 403/429가 날 수 있어 headers와 예외 메시지를 보강.
    """
    url = f"https://query1.finance.yahoo.com/v7/finance/quote?symbols={symbol}"
    r = session.get(url, headers=DEFAULT_HEADERS, timeout=timeout)
    if r.status_code != 200:
        raise RuntimeError(f"YahooHTTP {r.status_code}: {r.text[:180]}")
    data = r.json()
    result = (((data or {}).get("quoteResponse") or {}).get("result") or [])
    if not result:
        raise RuntimeError("YahooEmptyResult")
    it = result[0]
    price = it.get("regularMarketPrice")
    ts = it.get("regularMarketTime")
    cur = it.get("currency") or it.get("financialCurrency")
    return {
        "symbol": symbol,
        "price": _safe_float(price),
        "currency": cur,
        "ts": ts,
        "source": "yahoo_v7",
        "raw": {
            "regularMarketPrice": it.get("regularMarketPrice"),
            "regularMarketTime": it.get("regularMarketTime"),
            "regularMarketChangePercent": it.get("regularMarketChangePercent"),
        },
    }

def _fetch_yfinance(symbol: str) -> Optional[Dict[str, Any]]:
    """
    Optional fallback using yfinance (if installed).
    """
    try:
        import yfinance as yf  # type: ignore
    except Exception:
        return None
    try:
        t = yf.Ticker(symbol)
        info = {}
        # fast_info is light
        fi = getattr(t, "fast_info", None)
        if isinstance(fi, dict):
            info = fi
        price = info.get("last_price") or info.get("lastPrice") or info.get("last") or None
        cur = info.get("currency") or None
        if price is None:
            # fallback heavier
            d = t.history(period="1d", interval="1m")
            if len(d) > 0:
                price = float(d["Close"].iloc[-1])
        return {"symbol": symbol, "price": _safe_float(price), "currency": cur, "ts": None, "source": "yfinance"}
    except Exception:
        return None

def _collect_symbols(regions: List[str], extra_symbols: Optional[List[str]] = None) -> List[str]:
    syms: List[str] = []
    for r in (regions or []):
        syms.extend(DEFAULT_SYMBOLS.get(r, []))
    if extra_symbols:
        syms.extend(extra_symbols)
    # normalize + dedup
    out=[]
    seen=set()
    for s in syms:
        ns = normalize_symbol(str(s))
        if ns and ns not in seen:
            seen.add(ns)
            out.append(ns)
    return out[:32]

def ensure_market_snapshot(
    vault,
    run_id: str,
    regions: Optional[List[str]] = None,
    extra_symbols: Optional[List[str]] = None,
    max_age_hours: int = 3,
) -> Dict[str, Any]:
    """
    Returns dict:
      ok: bool
      generated_ts
      source
      symbols
      quotes: {symbol: {price,currency,ts,source}}
      error (if any)
    """
    regions = regions or ["KR", "US", "JP", "CN", "EU"]

    # 1) try cached snapshot
    try:
        cached = vault.get_latest_market_snapshot(regions=regions, max_age_hours=max_age_hours)
        if cached and isinstance(cached, dict) and cached.get("ok"):
            return cached
    except Exception:
        cached = None

    symbols = _collect_symbols(regions, extra_symbols=extra_symbols)
    quotes: Dict[str, Any] = {}
    err_notes: List[str] = []

    session = requests.Session()
    for sym in symbols:
        try:
            q = _fetch_yahoo_quote(session, sym)
            if q.get("price") is not None:
                quotes[sym] = q
        except Exception as e:
            # optional fallback
            q2 = _fetch_yfinance(sym)
            if q2 and q2.get("price") is not None:
                quotes[sym] = q2
            else:
                err_notes.append(f"{sym}:{str(e)[:80]}")

    ok = len(quotes) > 0
    snap = {
        "ok": ok,
        "generated_ts": datetime.datetime.now().isoformat(),
        "source": "yahoo_v7(+yfinance_fallback)",
        "symbols": symbols,
        "quotes": quotes,
    }
    if not ok:
        snap["error"] = " / ".join(err_notes[:6]) or "NoQuotes"
    else:
        # if partial failures, keep as warning for debugging
        if err_notes:
            snap["warning"] = " / ".join(err_notes[:4])

    try:
        vault.save_market_snapshot(run_id=run_id, payload=snap)
    except Exception:
        pass
    return snap
