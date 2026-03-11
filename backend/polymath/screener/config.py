# -*- coding: utf-8 -*-
"""
Polymath Screener Config
========================
P0 Refactoring: Centralized configuration for v34/v35 screening.
Covers filters, weights, fees, and liquidity limits.
"""
from dataclasses import dataclass, field
from typing import Dict, List

@dataclass
class ScreenerConfig:
    # 1. Market Scope & Liquidity
    min_market_cap_kr: float = 50.0  # 억 단위
    min_market_cap_us: float = 100.0 # M USD 단위
    min_avg_volume_20d: int = 50000
    
    # 2. Layer 2 Core Scoring Weights
    momentum_weight: float = 0.4
    valuation_weight: float = 0.3
    sentiment_weight: float = 0.2
    quality_weight: float = 0.1
    
    # 3. Momentum Parameters
    rsi_window: int = 14
    macd_fast: int = 12
    macd_slow: int = 26
    macd_signal: int = 9
    
    # 4. Trading Costs & Limits
    slippage: float = 0.001
    commission_kr: float = 0.00015
    commission_us: float = 0.001
    max_position_size: float = 0.2
    
    # 5. Anti-찌질 Rules (Anti-Noise)
    penalty_low_vol: float = -20.0
    penalty_extreme_vix: float = -15.0
    
    # 6. US/KR Ticker Patterns
    kr_suffix: str = ".KS"
    kq_suffix: str = ".KQ"

def get_default_config() -> ScreenerConfig:
    return ScreenerConfig()
