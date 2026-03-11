from __future__ import annotations

import json
from dataclasses import dataclass, asdict
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

import yfinance as yf


@dataclass
class Quote:
    ticker: str
    price: float
    currency: str
    asof: str
    source: str


class MarketSnapshotPlus:
    """Lightweight quote fetcher with caching.

    Goals:
      - Provide *groundable* numeric evidence for tickers/indices referenced in emergence cards.
      - Prefer latest available (intraday if possible), but always record the asof/source.
      - Cache for a short TTL to reduce repeated calls.
    """

    def __init__(self, project_root: str | Path):
        self.project_root = Path(project_root)
        self.cache_dir = self.project_root / "data" / "market_snapshots"
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    def normalize_tickers(self, tickers: List[str]) -> List[str]:
        out: List[str] = []
        for t in tickers:
            if not t:
                continue
            s = str(t).strip().upper()

            # Already has suffix or is index
            if "." in s or s.startswith("^"):
                out.append(s)
                continue

            # Korean numeric codes: include both
            if s.isdigit() and len(s) == 6:
                out.append(f"{s}.KS")
                out.append(f"{s}.KQ")
                continue

            out.append(s)

        # de-dupe
        seen = set()
        dedup: List[str] = []
        for x in out:
            if x in seen:
                continue
            seen.add(x)
            dedup.append(x)
        return dedup

    def _infer_currency_from_suffix(self, sym: str) -> str:
        sym = sym.upper()
        if sym.endswith(".KS") or sym.endswith(".KQ"):
            return "KRW"
        if sym.endswith(".T"):
            return "JPY"
        if sym.endswith(".HK"):
            return "HKD"
        if sym.endswith(".SS") or sym.endswith(".SZ"):
            return "CNY"
        if sym.endswith(".L"):
            return "GBP"
        if sym.endswith(".PA") or sym.endswith(".DE") or sym.endswith(".AS") or sym.endswith(".MI"):
            return "EUR"
        if sym.startswith("^"):
            return "IDX"
        return "USD"

    def _cache_path_latest(self) -> Path:
        return self.cache_dir / "latest.json"

    def load_cached(self, ttl_minutes: int = 15) -> Optional[Dict[str, Quote]]:
        p = self._cache_path_latest()
        if not p.exists():
            return None
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            ts = data.get("_meta", {}).get("generated_ts")
            if not ts:
                return None
            gen = datetime.fromisoformat(ts)
            age = (datetime.now() - gen).total_seconds() / 60.0
            if age > ttl_minutes:
                return None

            out: Dict[str, Quote] = {}
            for k, v in data.get("quotes", {}).items():
                out[k] = Quote(**v)
            return out
        except Exception:
            return None

    def save_cache(self, quotes: Dict[str, Quote]) -> None:
        payload = {
            "_meta": {"generated_ts": datetime.now().isoformat(timespec="seconds")},
            "quotes": {k: asdict(v) for k, v in quotes.items()},
        }
        self._cache_path_latest().write_text(
            json.dumps(payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def fetch_quotes(self, tickers: List[str], ttl_minutes: int = 15, max_symbols: int = 25) -> Dict[str, Quote]:
        tickers = [t for t in tickers if t]
        tickers = self.normalize_tickers(tickers)
        tickers = tickers[:max_symbols]

        cached = self.load_cached(ttl_minutes=ttl_minutes)
        if cached and all(t in cached for t in tickers):
            return cached

        quotes: Dict[str, Quote] = {}
        now = datetime.now().isoformat(timespec="seconds")

        # 1) Bulk intraday fetch (best-effort)
        try:
            df = yf.download(
                tickers=tickers,
                period="1d",
                interval="1m",
                group_by="ticker",
                auto_adjust=False,
                progress=False,
                threads=True,
            )
            for sym in tickers:
                try:
                    series = None
                    # MultiIndex columns in multi-ticker mode
                    if hasattr(df.columns, "levels") and len(getattr(df.columns, "levels", [])) > 1:
                        if (sym, "Close") in df.columns:
                            series = df[(sym, "Close")].dropna()
                    else:
                        if "Close" in df.columns:
                            series = df["Close"].dropna()
                    if series is None or series.empty:
                        continue
                    price = float(series.iloc[-1])
                    quotes[sym] = Quote(
                        ticker=sym,
                        price=price,
                        currency=self._infer_currency_from_suffix(sym),
                        asof=now,
                        source="yahoo(yfinance_intraday)",
                    )
                except Exception:
                    continue
        except Exception:
            pass

        # 2) Fill missing with fast_info/history
        missing = [t for t in tickers if t not in quotes]
        for sym in missing:
            try:
                tkr = yf.Ticker(sym)
                fi = getattr(tkr, "fast_info", None)
                price = None
                if fi:
                    price = fi.get("last_price") or fi.get("regular_market_price") or fi.get("lastPrice")
                if price is None:
                    hist = tkr.history(period="10d")
                    if not hist.empty and "Close" in hist.columns:
                        price = float(hist["Close"].dropna().iloc[-1])
                if price is None:
                    continue
                quotes[sym] = Quote(
                    ticker=sym,
                    price=float(price),
                    currency=self._infer_currency_from_suffix(sym),
                    asof=now,
                    source="yahoo(yfinance_fast)",
                )
            except Exception:
                continue

        if quotes:
            self.save_cache(quotes)
        return quotes
