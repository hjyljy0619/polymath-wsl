# -*- coding: utf-8 -*-
"""
Multi-Regime Signal Generator V20
=================================
Generates regime signals from multiple market indicators.
Beyond VIX: TLT (Rates), HYG-LQD (Credit), UUP (Dollar)
"""

import pandas as pd
import numpy as np
from typing import Dict, List, Tuple
from dataclasses import dataclass
import yfinance as yf
from datetime import datetime, timedelta

@dataclass
class RegimeSignal:
    regime: str  # RISK_ON, CAUTION, RISK_OFF, CRISIS
    confidence: float
    drivers: List[str]
    details: Dict

class MultiRegimeSignal:
    
    TICKERS = {
        'vix': '^VIX',
        'tlt': 'TLT',      # Long-term Treasury (inverse rate proxy)
        'hyg': 'HYG',      # High Yield Corporate
        'lqd': 'LQD',      # Investment Grade Corporate
        'uup': 'UUP',      # Dollar Index
        'spy': 'SPY'       # Market benchmark
    }
    
    def __init__(self):
        self.cache = {}
        self.cache_time = None
        
    def get_signals(self, lookback_days: int = 60) -> RegimeSignal:
        """
        Generate multi-factor regime signal.
        """
        # Fetch data
        data = self._fetch_data(lookback_days)
        if data.empty:
            return RegimeSignal('UNKNOWN', 0, [], {})
            
        scores = {}
        drivers = []
        
        # 1. VIX Signal (Fear Index)
        vix_score, vix_driver = self._analyze_vix(data)
        scores['vix'] = vix_score
        if vix_driver: drivers.append(vix_driver)
        
        # 2. Rate Signal (TLT momentum = inverse rate trend)
        rate_score, rate_driver = self._analyze_rates(data)
        scores['rates'] = rate_score
        if rate_driver: drivers.append(rate_driver)
        
        # 3. Credit Spread Signal (HYG-LQD spread)
        credit_score, credit_driver = self._analyze_credit(data)
        scores['credit'] = credit_score
        if credit_driver: drivers.append(credit_driver)
        
        # 4. Dollar Signal (UUP momentum)
        dollar_score, dollar_driver = self._analyze_dollar(data)
        scores['dollar'] = dollar_score
        if dollar_driver: drivers.append(dollar_driver)
        
        # Aggregate
        weights = {'vix': 0.35, 'rates': 0.20, 'credit': 0.25, 'dollar': 0.20}
        total_score = sum(scores.get(k, 0) * w for k, w in weights.items())
        
        # Determine Regime
        if total_score >= 70:
            regime = 'CRISIS'
        elif total_score >= 50:
            regime = 'RISK_OFF'
        elif total_score >= 30:
            regime = 'CAUTION'
        else:
            regime = 'RISK_ON'
            
        return RegimeSignal(
            regime=regime,
            confidence=min(1.0, abs(total_score - 50) / 50 + 0.5),
            drivers=drivers,
            details=scores
        )
        
    def _fetch_data(self, days: int) -> pd.DataFrame:
        """Fetch market data."""
        # Check cache (1 hour TTL)
        now = datetime.now()
        if self.cache_time and (now - self.cache_time).seconds < 3600:
            return self.cache.get('data', pd.DataFrame())
            
        try:
            end = now
            start = end - timedelta(days=days + 10)
            
            frames = {}
            for name, ticker in self.TICKERS.items():
                print(f"     [MultiRegime] Fetching {name} ({ticker})...")
                df = yf.download(ticker, start=start, end=end, progress=False)
                if not df.empty:
                    frames[name] = df['Adj Close']
                    
            data = pd.DataFrame(frames)
            self.cache['data'] = data
            self.cache_time = now
            return data
            
        except Exception as e:
            print(f"[MultiRegime] Data fetch error: {e}")
            return pd.DataFrame()
            
    def _analyze_vix(self, data: pd.DataFrame) -> Tuple[float, str]:
        """VIX analysis: current level + trend."""
        if 'vix' not in data.columns:
            return 0, ""
            
        vix = data['vix'].dropna()
        if len(vix) < 5:
            return 0, ""
            
        current = vix.iloc[-1]
        avg_20 = vix.tail(20).mean()
        
        # Scoring
        score = 0
        driver = ""
        
        if current > 35:
            score = 80
            driver = f"VIX Panic ({current:.1f})"
        elif current > 25:
            score = 60
            driver = f"VIX Elevated ({current:.1f})"
        elif current > 18:
            score = 30
            driver = f"VIX Normal ({current:.1f})"
        else:
            score = 10
            driver = f"VIX Low ({current:.1f})"
            
        # Trend adjustment
        if current > avg_20 * 1.2:
            score += 10
            driver += " Rising"
            
        return min(100, score), driver
        
    def _analyze_rates(self, data: pd.DataFrame) -> Tuple[float, str]:
        """Rate analysis via TLT (inverse relationship)."""
        if 'tlt' not in data.columns:
            return 0, ""
            
        tlt = data['tlt'].dropna()
        if len(tlt) < 20:
            return 0, ""
            
        ret_20d = (tlt.iloc[-1] / tlt.iloc[-20] - 1) * 100
        
        # TLT falling = rates rising = risk off
        if ret_20d < -5:
            return 70, f"Rates Rising Fast (TLT {ret_20d:.1f}%)"
        elif ret_20d < -2:
            return 50, f"Rates Rising (TLT {ret_20d:.1f}%)"
        elif ret_20d > 5:
            return 10, f"Rates Falling (TLT +{ret_20d:.1f}%)"
        else:
            return 25, ""
            
    def _analyze_credit(self, data: pd.DataFrame) -> Tuple[float, str]:
        """Credit spread analysis: HYG vs LQD."""
        if 'hyg' not in data.columns or 'lqd' not in data.columns:
            return 0, ""
            
        hyg = data['hyg'].dropna()
        lqd = data['lqd'].dropna()
        
        if len(hyg) < 20 or len(lqd) < 20:
            return 0, ""
            
        # Spread proxy: HYG relative performance vs LQD
        spread_ret = (hyg.iloc[-1] / hyg.iloc[-20]) / (lqd.iloc[-1] / lqd.iloc[-20]) - 1
        spread_ret *= 100
        
        # HYG underperforming LQD = credit stress
        if spread_ret < -3:
            return 80, f"Credit Stress (HYG/LQD {spread_ret:.1f}%)"
        elif spread_ret < -1:
            return 50, f"Credit Widening"
        else:
            return 15, ""
            
    def _analyze_dollar(self, data: pd.DataFrame) -> Tuple[float, str]:
        """Dollar analysis: Strong dollar = risk off."""
        if 'uup' not in data.columns:
            return 0, ""
            
        uup = data['uup'].dropna()
        if len(uup) < 20:
            return 0, ""
            
        ret_20d = (uup.iloc[-1] / uup.iloc[-20] - 1) * 100
        
        # Strong dollar = risk off
        if ret_20d > 3:
            return 60, f"Dollar Surge (UUP +{ret_20d:.1f}%)"
        elif ret_20d > 1:
            return 40, f"Dollar Rising"
        elif ret_20d < -2:
            return 10, f"Dollar Weak"
        else:
            return 25, ""
