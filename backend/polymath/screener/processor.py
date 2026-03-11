import os
import sys
import pandas as pd
import numpy as np
import socket
import logging
import pickle
import math
from datetime import datetime
from pathlib import Path

# Standardize path
backend_root = str(Path(__file__).parent.parent.parent.absolute())
if backend_root not in sys.path:
    sys.path.insert(0, backend_root)

# Internal Imports
from polymath.trading_rules_v34 import generate_trading_rules, calculate_atr
from polymath.v34_logger import get_logger
from polymath.contracts_v1 import GateReportV1, GateResult
from polymath.screener.utils import detect_market, clean_value

logger = get_logger()

def process_single_stock(row, market_series, context):
    """
    P1 Refactored: 3-Layer Scoring & GateReportV1 Generation.
    Layer 1: Hard Filters (Liquidity, Price)
    Layer 2: Core Scoring (Momentum, RS, Trend)
    Layer 3: Anti-Noise (VIX Penalty, Volatility)
    """
    t = row['ticker']
    df = row.get('df')
    config = context.get('CONFIG') # ScreenerConfig dataclass
    
    gates = []
    passed = True
    core_score = 0
    total_penalty = 0
    
    # ============================================
    # LAYER 1: Hard Filters (G1_MARKET_SCOPE)
    # ============================================
    is_kr = detect_market(t) == "KR"
    last_price = row.get('last_price', 0)
    avg_vol = df['Volume'].tail(20).mean() if df is not None else 0
    
    # Price Check
    p_passed = True
    if is_kr and last_price < 1000: p_passed = False
    elif not is_kr and last_price < 1.0: p_passed = False
    
    gates.append(GateResult(
        gate_id="G1_MARKET_SCOPE",
        passed=p_passed,
        reason_code="OK" if p_passed else "PENNY_STOCK",
        reason_text=f"Price {last_price} check."
    ))
    if not p_passed: passed = False

    # ============================================
    # LAYER 2: Core Scoring (G3_ACTIONABILITY)
    # ============================================
    # Momentum (RSI/MA)
    slope = row.get('slope', 0)
    r2 = row.get('r2', 0)
    rs_60 = row.get('rs_60', 0)
    
    m_score = (slope * r2 * 10) + (rs_60 * 20)
    core_score += m_score
    
    gates.append(GateResult(
        gate_id="G3_ACTIONABILITY",
        passed=slope > 0,
        reason_code="OK" if slope > 0 else "NEGATIVE_TREND",
        reason_text=f"Slope {slope:.2f}, R2 {r2:.2f}",
        metrics={"momentum_score": m_score}
    ))
    if slope <= 0: passed = False

    # ============================================
    # LAYER 3: Anti-Noise (G4_RISK_INVALIDATION)
    # ============================================
    # Volatility Penalty
    ann_vol = row.get('ann_vol', 0.5)
    v_pen = 0
    if ann_vol > 0.4: v_pen = 20
    elif ann_vol > 0.6: v_pen = 50
    total_penalty += v_pen
    
    # VIX Penalty (if US)
    vix = context.get('vix', 20)
    vix_pen = 0
    if not is_kr and vix > 30: vix_pen = 15
    total_penalty += vix_pen
    
    gates.append(GateResult(
        gate_id="G4_RISK_INVALIDATION",
        passed=ann_vol < 0.8,
        reason_code="OK" if ann_vol < 0.8 else "EXTREME_VOL",
        reason_text=f"Vol {ann_vol*100:.1f}%, VIX {vix}",
        metrics={"penalty": v_pen + vix_pen}
    ))
    if ann_vol >= 0.8: passed = False

    # Final Calculation
    final_score = 50 + core_score - total_penalty
    final_score = max(0, min(100, int(final_score)))
    
    report = GateReportV1(
        idea_id=f"scr_{t}_{datetime.now().strftime('%H%M%S')}",
        passed=passed,
        score=final_score,
        gates=gates
    )
    
    cand_obj = {
        'ticker': t,
        'Type': 'Stock',
        'Total_Score': final_score,
        'Grand_Score': final_score,
        'Close': last_price,
        'Date': row.get('last_date'),
        'Raw_Trend': row.get('slope', 0),
        'Raw_Return': row.get('rs_60', 0),
        'Raw_Risk': row.get('ann_vol', 0),
        'Reason': f"Score {final_score} | Top Gates: {gates[1].reason_code}",
        'report_v1': report.dict() # Embed V1 report
    }
    
    # Trading Rules
    atr = calculate_atr(df) if df is not None else (last_price * 0.03)
    stop, tgt, w_cap, rr_ratio = generate_trading_rules(last_price, atr, final_score, is_kr)
    cand_obj.update({
        'Stop_Loss': stop, 
        'Target_Price': tgt, 
        'Max_Weight_Cap': w_cap, 
        'RR_Ratio': rr_ratio,
        'ATR': atr,
        'Vol_20': df['Vol_20'].iloc[-1] if df is not None and 'Vol_20' in df else 0,
        'Vol_60': df['Vol_60'].iloc[-1] if df is not None and 'Vol_60' in df else 0
    })

    return {
        'status': 'candidate' if passed and final_score > 40 else 'drop',
        'data': cand_obj
    }
