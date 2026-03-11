# -*- coding: utf-8 -*-
"""
Screener Validator (Three Genius Verification)
==============================================
3인의 천재 로직이 다양한 시나리오에서 올바르게 작동하는지 검증.
"""

import pandas as pd
import numpy as np
from three_genius_ensemble import ThreeGeniusEnsemble

def generate_stock(trend='bull', volatility=0.02, days=300):
    dates = pd.date_range(end='2026-01-01', periods=days)
    if trend == 'bull':
        price = np.linspace(100, 200, days) # Rising
    elif trend == 'bear':
        price = np.linspace(200, 100, days) # Falling
    else:
        price = np.linspace(100, 100, days) # Flat
        
    noise = np.random.normal(0, volatility, days) * price
    # Close, High, Low logic
    close = price + noise
    high = close * 1.02
    low = close * 0.98
    
    return pd.DataFrame({'close': close, 'high': high, 'low': low}, index=dates)

def run_test():
    ensemble = ThreeGeniusEnsemble()
    
    print("=== Three Genius Ensemble Validation ===")
    
    # Scene 1: Good Stock (Bull + Good Funda + Breakout)
    print("\n[Scene 1: Perfect Candidate]")
    df = generate_stock('bull')
    # Make a breakout at the end
    df.iloc[-1]['close'] = df.iloc[:-1]['high'].max() * 1.05
    
    funda = {'per': 10, 'roe': 20} # Good
    score = ensemble.evaluate(df, funda, regime_level=0)
    
    print(f"Trend Passed: {score.trend_passed}")
    print(f"Quality Score: {score.quality_score:.1f}")
    print(f"Turtle Signal: {score.turtle_signal}")
    print(f"VCP Score: {score.vcp_score:.1f}")
    
    # Scene 2: Trash Stock (Bull but Bad Funda)
    print("\n[Scene 2: Pump & Dump (Bad Quality)]")
    funda_bad = {'per': 1000, 'roe': -50}
    score_bad = ensemble.evaluate(df, funda_bad, regime_level=0)
    print(f"Quality Score: {score_bad.quality_score:.1f} (Should be low)")
    
    # Scene 3: Bear Stock (Falling)
    print("\n[Scene 3: Bear Market Stock]")
    df_bear = generate_stock('bear')
    score_bear = ensemble.evaluate(df_bear, funda, regime_level=0)
    print(f"Trend Passed: {score_bear.trend_passed} (Should Fail)")
    print(f"Reasons: {score_bear.details['trend_reasons']}")
    
    # Scene 4: Risk-Off regime (Turtle Conservative)
    print("\n[Scene 4: Risk-Off Regime (Level 2)]")
    # Breakout 30 days ago high, but not 60 days
    # Generate flat then small jump
    df_risk = generate_stock('flat', days=300)
    df_risk.iloc[-1]['close'] = 110 # Jump from 100
    # Make 55 day high 120 (so it fails long term breakout)
    df_risk.iloc[-50]['high'] = 120
    
    score_risk = ensemble.evaluate(df_risk, funda, regime_level=2)
    print(f"Regime Level: 2")
    print(f"Entry Window: {score_risk.details['entry_window']}")
    print(f"Turtle Signal: {score_risk.turtle_signal} (Expected WAIT)")

if __name__ == "__main__":
    run_test()
