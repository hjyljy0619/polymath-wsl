# -*- coding: utf-8 -*-
"""
QuantSignalAgent (formerly Three Genius Ensemble)
===============================================
"The Alpha Engine" - V19 Standard
Generates trading candidates based on Minervini + Greenblatt + Turtle logic.
"""

import pandas as pd
import numpy as np
from dataclasses import dataclass, asdict
from typing import Dict, List, Optional, Tuple

@dataclass
class QuantCandidate:
    ticker: str
    action: str
    score: float
    rationale: str
    stop_loss: float = 0.0
    target_price: float = 0.0
    details: Dict = None

class QuantSignalAgent:
    def __init__(self):
        pass

    def check_candidate(self, ticker: str, df: pd.DataFrame, fundamentals: Dict = None, regime_level: int = 0) -> Optional[QuantCandidate]:
        """
        Evaluate a single stock and return a candidate if it passes basic filters.
        """
        if df.empty or len(df) < 200: 
            print(f"[{ticker}] Data Insufficient (len={len(df)})")
            return None
        
        current_price = df['close'].iloc[-1]
        
        # 1. Minervini (The Gatekeeper)
        trend_pass, trend_reasons = self._check_minervini(df)
        if not trend_pass: 
            print(f"[{ticker}] Minervini Fail: {trend_reasons}")
            return None # Strict Filter
        
        # 2. Greenblatt (Quality Score)
        q_score = 50.0
        if fundamentals:
            q_score = self._calc_greenblatt_score(fundamentals)
            
        # 3. Turtle (Trigger)
        entry_window = 55 if regime_level >= 2 else 20
        exit_window = 10 if regime_level >= 2 else 20
        turtle_sig = self._check_turtle(df, entry_window, exit_window)
        
        # 4. VCP Bonus
        vcp = self._calc_vcp(df)
        
        # Final Score
        final_score = 50 + (q_score * 0.5) + (vcp * 0.2)
        
        action = "WAIT"
        if turtle_sig == "BUY": action = "BUY"
        elif turtle_sig == "SELL": action = "SELL"
        
        # Stop Loss
        atr = self._calc_atr(df)
        stop_price = current_price - (2.0 * atr)
        target_price = current_price + (6.0 * atr)
        
        rationale = f"Trend:PASS | Qual:{q_score:.0f} | VCP:{vcp:.0f} | Trigger:{turtle_sig}"
        
        if action != "BUY": 
            print(f"[{ticker}] Action is {action} (Trend Passed, but no Trigger)")
            return None
        
        return QuantCandidate(
            ticker=ticker,
            action=action,
            score=round(final_score, 1),
            rationale=rationale,
            stop_loss=round(stop_price, 2),
            target_price=round(target_price, 2),
            details={
                "quality_score": q_score,
                "vcp_score": vcp,
                "regime_level": regime_level
            }
        )
        
    def _check_minervini(self, df: pd.DataFrame) -> Tuple[bool, List[str]]:
        close = df['close'].iloc[-1]
        ma50 = df['close'].rolling(50).mean().iloc[-1]
        ma150 = df['close'].rolling(150).mean().iloc[-1]
        ma200 = df['close'].rolling(200).mean().iloc[-1]
        low_52w = df['close'].rolling(250).min().iloc[-1]
        high_52w = df['close'].rolling(250).max().iloc[-1]
        
        reasons = []
        if not (close > ma50): reasons.append("Close < MA50")
        if not (ma50 > ma150): reasons.append("MA50 < MA150")
        if not (ma150 > ma200): reasons.append("MA150 < MA200")
        if not (close > low_52w * 1.25): reasons.append(f"Not > 25% above Low ({close:.2f} vs {low_52w*1.25:.2f})")
        if not (close > high_52w * 0.75): reasons.append("Too far from High")
        
        return (len(reasons) == 0), reasons

    def _calc_greenblatt_score(self, fund: Dict) -> float:
        try:
            roe = fund.get('roe', 0)
            per = fund.get('per', 0)
            ey = 1.0 / max(5.0, per) if per > 0 else 0.0
            roc = max(0.0, roe / 100.0)
            return min(100.0, (ey * 100 * 2) + (roc * 100 * 2))
        except: return 50.0

    def _check_turtle(self, df: pd.DataFrame, entry_w: int, exit_w: int) -> str:
        close = df['close'].iloc[-1]
        highs = df['high']
        lows = df['low']
        prev_high = highs.iloc[-entry_w-1:-1].max()
        if close > prev_high: return "BUY"
        prev_low = lows.iloc[-exit_w-1:-1].min()
        if close < prev_low: return "SELL"
        return "WAIT"

    def _calc_vcp(self, df: pd.DataFrame) -> float:
        try:
            ret = df['close'].pct_change()
            ratio = ret.tail(10).std() / (ret.tail(50).std() + 1e-9)
            if ratio < 0.5: return 100.0
            if ratio < 0.7: return 80.0
            if ratio < 1.0: return 50.0
            return 20.0
        except: return 50.0
        
    def _calc_atr(self, df: pd.DataFrame, period=14) -> float:
        high_low = df['high'] - df['low']
        high_close = (df['high'] - df['close'].shift()).abs()
        low_close = (df['low'] - df['close'].shift()).abs()
        ranges = pd.concat([high_low, high_close, low_close], axis=1)
        true_range = ranges.max(axis=1)
        return true_range.rolling(period).mean().iloc[-1]
