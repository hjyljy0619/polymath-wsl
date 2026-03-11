# -*- coding: utf-8 -*-
"""
Three Genius Ensemble (The Quality Filter)
========================================
"Minervini(Trend) + Greenblatt(Quality) + Turtle(Trigger)"
3인의 전설적 트레이더의 로직을 앙상블하여 "확실한 종목만 가장 좋은 타이밍에" 진입.

Components:
1. **Minervini Trend Template**: 
   - MA50 > MA150 > MA200 정배열 + 52주 신고가 근접.
   - 역할: 1차 하드 컷 (추세 없는 놈은 버린다)
   
2. **Greenblatt Quality Score**: 
   - ROE + (1/PER) 랭킹 합산. (한국 데이터 현실 반영)
   - 역할: 가산점 부여 (펀더멘털 좋은 놈을 우대)
   
3. **Turtle Logic**:
   - Donchian Channel Breakout (20일/55일).
   - 역할: 진입 트리거 (점수 좋아도 신호 안 나오면 대기)
"""

import pandas as pd
import numpy as np
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

@dataclass
class GeniusScore:
    trend_passed: bool = False
    quality_score: float = 0.0 # 0~100
    turtle_signal: str = "WAIT" # BUY, SELL, WAIT
    vcp_score: float = 0.0 # 0~100 (Volatility Contraction)
    details: Dict = None

class ThreeGeniusEnsemble:
    def __init__(self):
        pass

    def evaluate(self, df: pd.DataFrame, fundamentals: Dict = None, regime_level: int = 0) -> GeniusScore:
        """
        Evaluate a single stock dataframe.
        Args:
            df: OHLCV DataFrame
            fundamentals: Dict with 'roe', 'per', 'pbr' etc.
            regime_level: 0(Normal) ~ 3(Critical) from Radar
        """
        if df.empty or len(df) < 200:
            return GeniusScore(details={"error": "Insufficient data"})
            
        current_price = df['close'].iloc[-1]
        
        # 1. Minervini Trend Template (The Gatekeeper)
        trend_pass, trend_reasons = self._check_minervini(df)
        
        # 2. Greenblatt Quality (The Quality Scorer)
        q_score = 50.0 # Default
        if fundamentals:
            q_score = self._calc_greenblatt_score(fundamentals)
            
        # 3. Turtle Logic (The Sniper)
        # Radar Level affects Turtle Trigger
        # Level 0: 20-day breakout
        # Level 2+: 55-day breakout (Conservative)
        entry_window = 55 if regime_level >= 2 else 20
        exit_window = 10 if regime_level >= 2 else 20 # Risk-off: exit fast
        
        turtle_sig = self._check_turtle(df, entry_window, exit_window)
        
        # 4. VCP (Volatility Contraction) - Bonus
        vcp = self._calc_vcp(df)
        
        return GeniusScore(
            trend_passed=trend_pass,
            quality_score=q_score,
            turtle_signal=turtle_sig,
            vcp_score=vcp,
            details={
                "trend_reasons": trend_reasons,
                "entry_window": entry_window,
                "exit_window": exit_window
            }
        )
        
    def _check_minervini(self, df: pd.DataFrame) -> Tuple[bool, List[str]]:
        # Calculate MAs
        ma50 = df['close'].rolling(50).mean().iloc[-1]
        ma150 = df['close'].rolling(150).mean().iloc[-1]
        ma200 = df['close'].rolling(200).mean().iloc[-1]
        close = df['close'].iloc[-1]
        
        # 52-week High/Low
        low_52w = df['close'].rolling(250).min().iloc[-1]
        high_52w = df['close'].rolling(250).max().iloc[-1]
        
        reasons = []
        if not (close > ma50): reasons.append("Close < MA50")
        if not (ma50 > ma150): reasons.append("MA50 < MA150")
        if not (ma150 > ma200): reasons.append("MA150 < MA200")
        if not (close > low_52w * 1.25): reasons.append("Not > 25% above 52w Low")
        if not (close > high_52w * 0.75): reasons.append("Not within 25% of 52w High") # Often strictly 0.85
        
        # Allow slight relaxation for "Candidate" generation (e.g. 4/5 pass)
        # But strict Minervini requires All. Let's be strict.
        passed = len(reasons) == 0
        return passed, reasons

    def _calc_greenblatt_score(self, fund: Dict) -> float:
        # Lite version: 1/PER + ROE
        # Normalize roughly
        try:
            roe = fund.get('roe', 0)
            per = fund.get('per', 0)
            
            # 1. Earnings Yield Proxy (1/PER)
            # PER 5 -> 20%, PER 20 -> 5%, PER 100 -> 1%
            # Cap PER at 5 (Yield 20%) to avoid Inf
            ey = 0.0
            if per > 0:
                ey = 1.0 / max(5.0, per)
            elif per < 0: # Loss making
                ey = 0.0
                
            # 2. ROC Proxy (ROE)
            # ROE 20% -> 0.2
            roc = max(0.0, roe / 100.0)
            
            # Combine (Rank based is best, here absolute scoring for single asset)
            # Target: EY > 5% (PER < 20), ROE > 15%
            # Score 0~100
            score = (ey * 100 * 2) + (roc * 100 * 2) # e.g. 5%*200 = 10 + 15%*200 = 30 -> 40 points?
            
            # Let's simple heuristic
            # EY: 0.05 -> 50pts
            # ROC: 0.15 -> 50pts
            s1 = min(50, ey * 1000)
            s2 = min(50, roc * 333)
            return s1 + s2
            
        except:
            return 50.0

    def _check_turtle(self, df: pd.DataFrame, entry_w: int, exit_w: int) -> str:
        close = df['close'].iloc[-1]
        highs = df['high']
        lows = df['low']
        
        # Entry: Close > Max High of prev N days
        # Shift 1 to exclude today for trigger check? 
        # Usually trigger is touching the level.
        prev_high = highs.iloc[-entry_w-1:-1].max()
        if close > prev_high:
            return "BUY"
            
        # Exit: Close < Min Low of prev N days
        prev_low = lows.iloc[-exit_w-1:-1].min()
        if close < prev_low:
            return "SELL"
            
        return "WAIT"

    def _calc_vcp(self, df: pd.DataFrame) -> float:
        # Volatility Contraction Pattern Proxy
        # ATR / Price should be decreasing
        # Or StdDev of last 10 days < StdDev of last 50 days
        try:
            ret = df['close'].pct_change()
            vol_short = ret.tail(10).std()
            vol_long = ret.tail(50).std()
            
            if vol_short == 0: return 50.0
            ratio = vol_short / vol_long
            
            # Ratio < 0.5 (Contraction) -> High Score
            # Ratio > 1.0 (Expansion) -> Low Score
            if ratio < 0.5: return 100.0
            if ratio < 0.7: return 80.0
            if ratio < 1.0: return 50.0
            return 20.0
        except:
            return 50.0

if __name__ == "__main__":
    # Smoke Test
    ensemble = ThreeGeniusEnsemble()
    
    # Mock Data
    dates = pd.date_range(end=datetime.now(), periods=300)
    data = pd.DataFrame({
        'close': np.linspace(100, 200, 300) + np.random.normal(0, 2, 300),
        'high': np.linspace(101, 201, 300) + np.random.normal(0, 2, 300),
        'low': np.linspace(99, 199, 300) + np.random.normal(0, 2, 300),
    }, index=dates)
    
    # 1. Rising Stock (Should Pass)
    score = ensemble.evaluate(data, {'per': 10, 'roe': 20}, regime_level=0)
    print(f"Bull: Trend={score.trend_passed}, Turtle={score.turtle_signal}, Quality={score.quality_score:.1f}")
    
    # 2. Falling Stock
    data_bear = data.copy()
    data_bear['close'] = np.linspace(200, 100, 300) # Downtrend
    score_bear = ensemble.evaluate(data_bear, {'per': 50, 'roe': -5}, regime_level=2)
    print(f"Bear: Trend={score_bear.trend_passed}, Turtle={score_bear.turtle_signal}, Quality={score_bear.quality_score:.1f}")
