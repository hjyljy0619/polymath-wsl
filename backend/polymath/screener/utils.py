# -*- coding: utf-8 -*-
"""
Polymath Screener Utilities
===========================
P0 Refactoring: Ticker normalization and market detection.
"""
import re
from typing import Optional, Tuple

def normalize_ticker(ticker: str, market: Optional[str] = None) -> str:
    """
    Normalizes ticker for yfinance and internal consistency.
    Examples:
        - 005930 (KR) -> 005930.KS
        - 066570.KQ -> 066570.KQ
        - AAPL -> AAPL
    """
    if not ticker: return ""
    ticker = ticker.strip().upper()
    
    # 1. Detect market if not provided
    if not market:
        if re.match(r'^\d{6}', ticker):
            market = "KR"
        else:
            market = "US"
            
    # 2. KR Normalization
    if market == "KR":
        if re.match(r'^\d{6}$', ticker):
            # Default to KOSPI (.KS) or need further logic. 
            # Often .KS is safer for top picks, but we check if it's already suffixed.
            return f"{ticker}.KS"
        return ticker # Already suffixed or specialty
        
    # 3. US Normalization
    return ticker

def detect_market(ticker: str) -> str:
    """Detects market based on ticker pattern."""
    if re.match(r'^\d{6}', ticker) or ".KS" in ticker or ".KQ" in ticker:
        return "KR"
    return "US"

def clean_value(val: any) -> Optional[float]:
    """Cleans numeric values from various inputs."""
    try:
        if val is None or val == "ERR" or val == "":
            return None
        if isinstance(val, str):
            val = val.replace(",", "")
        return float(val)
    except:
        return None
