# -*- coding: utf-8 -*-
"""
Polymath Market Scope (V7)
==========================
Determines active markets and configurations from environment variables.
"""
import os
from typing import List, Tuple

def get_markets_from_env(default: Tuple[str, ...] = ("KR", "US")) -> List[str]:
    """
    Parses DAILY_IDEA_MARKETS or MARKET_SNAPSHOT_MARKETS.
    Example: KR,US -> ['KR', 'US']
    """
    markets_str = os.getenv("DAILY_IDEA_MARKETS") or os.getenv("MARKET_SNAPSHOT_MARKETS")
    if not markets_str:
        return list(default)
    
    return [m.strip().upper() for m in markets_str.split(",") if m.strip()]

def get_snapshot_markets() -> List[str]:
    return get_markets_from_env(default=("KR", "US"))

def is_yfinance_enabled() -> bool:
    return os.getenv("MARKET_SNAPSHOT_YFINANCE", "1") == "1"
