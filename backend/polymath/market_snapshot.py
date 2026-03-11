# -*- coding: utf-8 -*-
"""
Polymath Market Snapshot
========================
Captures real-time market indices (S&P 500, KOSPI, USD/KRW) to provide
verified evidence for investment ideas.
"""
import datetime
import uuid
import pandas as pd
from typing import Dict, List, Any, Optional

from polymath.snapshot_store import snapshot_store
from polymath.market_symbols import MARKET_SYMBOLS
from polymath.market_scope import get_snapshot_markets, is_yfinance_enabled

class MarketSnapshot:
    def __init__(self):
        self.store = snapshot_store

    def capture(self, markets: Optional[List[str]] = None, include_v34: Optional[Dict] = None) -> Dict[str, Any]:
        """
        Attempts to fetch latest prices for specified markets and saves to store.
        """
        if markets is None:
            markets = get_snapshot_markets()
            
        snapshot_id = str(uuid.uuid4())[:10]
        snapshot = {
            "snapshot_id": snapshot_id,
            "captured_at": datetime.datetime.now().isoformat(),
            "markets": markets,
            "symbols": [], # To be populated
            "sources": [{"kind": "yfinance", "note": "Real-time API capture"}],
            "quotes": {},
            "v34": include_v34 if include_v34 else None,
            "data": {} # Legacy support
        }
        
        if not is_yfinance_enabled():
            print("[MarketSnapshot] yfinance is disabled via .env")
            self.store.save(snapshot, prefix="market")
            return snapshot

        try:
            import yfinance as yf
            # Iterate through each requested market
            for mkt in markets:
                if mkt not in MARKET_SYMBOLS: continue
                
                snapshot["data"][mkt] = {}
                mkt_def = MARKET_SYMBOLS[mkt]
                
                # Fetch categories (INDICES, ETFS, BONDS, etc.)
                for category, symbols in mkt_def.items():
                    snapshot["data"][mkt][category] = {}
                    for name, ticker in symbols.items():
                        try:
                            # Use 1d window for faster/fresh snapshots
                            data = yf.download(ticker, period="1d", progress=False)
                            if not data.empty:
                                if isinstance(data.columns, pd.MultiIndex):
                                    price = data['Close'].iloc[-1].item()
                                else:
                                    price = data['Close'].iloc[-1]
                                price = round(float(price), 2)
                                snapshot["data"][mkt][category][name] = price
                                # V1 Mapping
                                snapshot["symbols"].append(ticker)
                                snapshot["quotes"][ticker] = {"last": price}
                            else:
                                snapshot["data"][mkt][category][name] = None
                        except Exception as e:
                            print(f"[MarketSnapshot] Error for {ticker}: {e}")
                            snapshot["data"][mkt][category][name] = "ERR"
                            
        except Exception as e:
            print(f"[MarketSnapshot] Fatal Capture Error: {e}")
            
        # Physical Persistence
        self.store.save(snapshot, prefix="market")
        
        # [V10] Validate via Pydantic if possible
        try:
            from polymath.contracts_v1 import MarketSnapshotV1
            MarketSnapshotV1(**snapshot)
            print(f"[MarketSnapshot] G0_SCHEMA: PASS (id: {snapshot_id})")
        except Exception as ve:
            print(f"[MarketSnapshot] G0_SCHEMA: FAIL - {ve}")

        return snapshot

    def format_as_evidence(self, snapshot: Dict) -> str:
        """Formats the snapshot into a human-readable evidence string for IdeaCards."""
        if not snapshot or "data" not in snapshot: return "No market data available."
        
        parts = [f"[ID: {snapshot.get('snapshot_id', 'N/A')}] [KR/US 시장 통합 지표]"]
        
        for mkt, cats in snapshot["data"].items():
            if mkt == "KR":
                indices = cats.get("INDICES", {})
                parts.append(f"KR: KOSPI({indices.get('KOSPI')}), KOSDAQ({indices.get('KOSDAQ')})")
            elif mkt == "US":
                indices = cats.get("INDICES", {})
                etfs = cats.get("ETFS", {})
                parts.append(f"US: S&P500({indices.get('S&P 500')}), NASDAQ({indices.get('NASDAQ')}), SPY({etfs.get('SPY')}), QQQ({etfs.get('QQQ')})")
        
        if snapshot.get('v34_data'):
            parts.append(f"[v34 Signal Injected]")
        
        return " | ".join(parts)

def build_market_snapshot_text(snapshot: Dict) -> str:
    """Helper for Maestro prompt injection."""
    if not snapshot or "data" not in snapshot: return ""
    
    ts = snapshot.get("timestamp", "N/A")
    text = f"\n[CRITICAL EVIDENCE: INTEGRATED MARKET SNAPSHOT - {ts}]\n"
    
    for mkt, cats in snapshot["data"].items():
        text += f"### {mkt} Market Status\n"
        for cat, syms in cats.items():
            text += f"- {cat}: "
            text += ", ".join([f"{n}({p})" for n, p in syms.items()])
            text += "\n"
            
    if snapshot.get('v34_data'):
        text += f"- v34 Systematic Data Injected (v34_snapshot_id: {snapshot['v34_data'].get('id', 'N/A')})\n"
        
    text += f"Snapshot ID: {snapshot.get('snapshot_id', 'N/A')}\n"
    text += "지시: 위 실시간 지표를 바탕으로 현재 시장의 'Regime'(상승/하락/변동성)을 최우선으로 분석에 반영하세요. 정보가 'ERR'이면 단정하지 마세요.\n"
    return text

def create_market_snapshot(markets: Optional[List[str]] = None, include_v34: Optional[Dict] = None) -> Dict:
    """Convenience singleton call for V7."""
    return market_snapshot.capture(markets=markets, include_v34=include_v34)

# Singleton
market_snapshot = MarketSnapshot()
