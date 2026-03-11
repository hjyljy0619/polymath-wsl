from __future__ import annotations
import os
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional, Sequence

from .snapshot_store import SnapshotStore
from .market_symbols import symbols_for_markets

def _utcnow() -> str:
    return datetime.utcnow().isoformat()

def _try_yfinance(symbols: List[str]) -> Dict[str, Any]:
    import yfinance as yf  # optional dependency
    tickers = yf.Tickers(" ".join(symbols))
    out: Dict[str, Any] = {"quotes": {}}
    for sym in symbols:
        t = tickers.tickers.get(sym)
        if t is None:
            continue
        price = None
        try:
            fi = getattr(t, "fast_info", None)
            if fi and "last_price" in fi:
                price = fi.get("last_price")
        except Exception:
            price = None
        if price is None:
            try:
                hist = t.history(period="5d")
                if not hist.empty:
                    price = float(hist["Close"].iloc[-1])
            except Exception:
                price = None
        out["quotes"][sym] = {"last": price}
    return out

def create_market_snapshot(
    markets: Optional[Sequence[str]] = None,
    symbols: Optional[List[str]] = None,
    include_v34: Optional[dict] = None,
    store: Optional[SnapshotStore] = None,
) -> Dict[str, Any]:
    store = store or SnapshotStore.from_env()
    if symbols is None:
        mk = list(markets) if markets else ["KR","US"]
        symbols = symbols_for_markets(mk)

    snapshot: Dict[str, Any] = {
        "snapshot_id": str(uuid.uuid4()),
        "captured_at": _utcnow(),
        "markets": list(markets) if markets else ["KR","US"],
        "symbols": symbols,
        "sources": [],
        "quotes": {},
        "v34": None,
    }

    if include_v34:
        snapshot["v34"] = include_v34
        snapshot["sources"].append({"kind": "internal_v34", "note": "v34 엑셀 스냅샷 기반"})

    enabled = os.getenv("MARKET_SNAPSHOT_YFINANCE", "1") == "1"
    if enabled:
        try:
            q = _try_yfinance(symbols)
            snapshot["quotes"] = q.get("quotes", {})
            snapshot["sources"].append({"kind": "yfinance", "note": "yfinance 기반 시세 스냅샷"})
        except Exception as e:
            snapshot["sources"].append({"kind": "yfinance_error", "note": str(e)[:200]})

    store.save(snapshot)
    return snapshot

def build_market_snapshot_text(snapshot: Dict[str, Any]) -> str:
    lines = []
    lines.append("## Market Snapshot (Evidence Bundle)")
    lines.append(f"- snapshot_id: {snapshot.get('snapshot_id')}")
    lines.append(f"- captured_at(UTC): {snapshot.get('captured_at')}")
    lines.append(f"- markets: {','.join(snapshot.get('markets') or [])}")
    src = snapshot.get("sources") or []
    if src:
        lines.append("- sources:")
        for s in src[:8]:
            lines.append(f"  - {s.get('kind')}: {s.get('note')}")
    quotes = snapshot.get("quotes") or {}
    if quotes:
        lines.append("- quotes(last):")
        for sym, q in list(quotes.items())[:20]:
            lines.append(f"  - {sym}: {q.get('last')}")
    v34 = snapshot.get("v34") if isinstance(snapshot.get("v34"), dict) else None
    if v34 and v34.get("top_picks"):
        tickers = []
        for r in (v34.get("top_picks") or [])[:10]:
            tickers.append(str(r.get("ticker") or r.get("Ticker") or ""))
        tickers = [t for t in tickers if t]
        if tickers:
            lines.append(f"- v34_top_picks: {', '.join(tickers)}")
    lines.append("규칙: 위 snapshot_id/근거 없이 ‘오늘/현재/실시간 수치’를 단정하지 말 것. 필요시 ABSTAIN.")
    return "\n".join(lines)
