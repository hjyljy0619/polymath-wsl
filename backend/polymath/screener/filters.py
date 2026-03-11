# -*- coding: utf-8 -*-
"""
Screener Filter Logic Module
============================
Contains isolated filter logic to reduce complexity in processor.py.
"""
import math
from polymath.screener.risk_models import calculate_expected_edge
from polymath.crisis_alpha_v34 import check_crisis_alpha

def check_tsmom_filter(df, context, is_kr, tech_bonus, drop_reason, tech_tags):
    """
    [Filter 1] TSMOM Absolute Momentum Gate
    Returns: (drop_reason, tech_bonus, tech_tags)
    """
    if drop_reason: return drop_reason, tech_bonus, tech_tags
    
    try:
        if len(df) >= 60:
            ret_60d = (df['Close'].iloc[-1] / df['Close'].iloc[-60]) - 1.0
            ret_20d = (df['Close'].iloc[-1] / df['Close'].iloc[-20]) - 1.0 if len(df) >= 20 else 0
            
            if ret_60d <= 0:
                drop_reason = f"TSMOM: Negative 60d Trend ({ret_60d*100:.1f}%)"
            elif ret_20d > 0 and ret_60d > 0:
                bench_df = context.get('bench_kr' if is_kr else 'bench_us')
                has_crisis, ca_score, _, _ = check_crisis_alpha(df, bench_df) if bench_df is not None else (False, 0, 0, 0)
                if has_crisis:
                    tech_bonus += 15
                    tech_tags.append(f"[CrisisAlpha] +15 Bonus (Score: {ca_score*100:.2f}%)")
            elif ret_20d < 0:
                tech_bonus -= 10
                tech_tags.append(f"[TSMOM] Short-term Weakness")
            
            # Extended TSMOM for Config
            config = context.get('CONFIG', {})
            tsmom_cfg = config.get('ten_filter_system', {}).get('tsmom', {})
            min_ret_120d = tsmom_cfg.get('min_ret_120d', 0.0)
            min_ret_252d = tsmom_cfg.get('min_ret_252d', -0.10)
            
            if len(df) >= 120 and not drop_reason:
                ret_120d = (df['Close'].iloc[-1] / df['Close'].iloc[-120]) - 1.0
                if ret_120d < min_ret_120d:
                    tech_bonus -= 15
                    tech_tags.append(f"[TSMOM] Weak 120d ({ret_120d*100:.1f}%)")
            
            if len(df) >= 252 and not drop_reason:
                ret_252d = (df['Close'].iloc[-1] / df['Close'].iloc[-252]) - 1.0
                if ret_252d < min_ret_252d:
                    tech_bonus -= 20
                    tech_tags.append(f"[TSMOM] Weak 252d ({ret_252d*100:.1f}%)")
                    
    except Exception:
        pass
        
    return drop_reason, tech_bonus, tech_tags

def check_quality_filter(stock_info, is_kr, tech_bonus, drop_reason, tech_tags):
    """[Filter 2] Fundamental Quality Filter"""
    if drop_reason: return drop_reason, tech_bonus, tech_tags
    
    try:
        if not is_kr and stock_info:
            roe = stock_info.get('returnOnEquity', None)
            fcf = stock_info.get('freeCashflow', None)
            debt_eq = stock_info.get('debtToEquity', None)
            
            if roe is not None and roe < 0:
                drop_reason = f"Quality: Negative ROE ({roe*100:.1f}%)"
            
            if not drop_reason and fcf is not None and fcf < 0:
                drop_reason = f"Quality: Negative FCF (${fcf/1e6:.0f}M)"
                
            if not drop_reason and debt_eq is not None and debt_eq > 200:
                drop_reason = f"Quality: High Debt ({debt_eq:.0f}% D/E)"
                
            if not drop_reason:
                if roe is not None and roe > 0.15:
                    tech_bonus += 5
                    tech_tags.append(f"[Quality] High ROE ({roe*100:.0f}%)")
                if fcf is not None and fcf > 0:
                    tech_bonus += 3
    except Exception:
        pass
        
    return drop_reason, tech_bonus, tech_tags

def check_value_filter(stock_info, is_kr, tech_bonus, drop_reason, tech_tags):
    """[Filter 3] Value Overheat Prevention"""
    if drop_reason: return drop_reason, tech_bonus, tech_tags
    
    try:
        if not is_kr and stock_info:
            per = stock_info.get('forwardPE') or stock_info.get('trailingPE') or 0
            pbr = stock_info.get('priceToBook') or 0
            
            if per > 100:
                tech_bonus -= 15
                tech_tags.append(f"[Value] Overvalued PER ({per:.0f}x)")
            elif per > 50:
                tech_bonus -= 8
                
            if pbr > 10:
                tech_bonus -= 10
                tech_tags.append(f"[Value] High PBR ({pbr:.1f}x)")
    except Exception:
        pass
        
    return drop_reason, tech_bonus, tech_tags

def check_earnings_momentum(stock_info, is_kr, tech_bonus, drop_reason, tech_tags):
    """[Filter 4] Earnings Momentum"""
    if drop_reason: return drop_reason, tech_bonus, tech_tags
    
    try:
        if not is_kr and stock_info:
            eps_growth = stock_info.get('earningsQuarterlyGrowth', None)
            if eps_growth is not None:
                if eps_growth < -0.20:
                    tech_bonus -= 12
                    tech_tags.append(f"[Earnings] Declining ({eps_growth*100:.0f}%)")
                elif eps_growth > 0.20:
                    tech_bonus += 8
                    tech_tags.append(f"[Earnings] Growing ({eps_growth*100:.0f}%)")
    except Exception:
        pass
        
    return drop_reason, tech_bonus, tech_tags

def check_momentum_crash(df, tech_bonus, drop_reason, tech_tags):
    """[Filter 5] Momentum Crash Alert"""
    if drop_reason: return drop_reason, tech_bonus, tech_tags
    
    try:
        if len(df) >= 20:
            ret_5d = (df['Close'].iloc[-1] / df['Close'].iloc[-5]) - 1.0 if len(df) >= 5 else 0
            ret_20d = (df['Close'].iloc[-1] / df['Close'].iloc[-20]) - 1.0
            
            if ret_5d < -0.05 and ret_20d > 0.05:
                tech_bonus -= 15
                tech_tags.append(f"[Crash Alert] 5d:{ret_5d*100:.0f}% vs 20d:{ret_20d*100:.0f}%")
    except Exception:
        pass
        
    return drop_reason, tech_bonus, tech_tags

def check_volume_structure(df, tech_bonus, drop_reason, tech_tags):
    """[Filter 6] Volume Accumulation/Distribution"""
    if drop_reason: return drop_reason, tech_bonus, tech_tags
    
    try:
        if len(df) >= 20:
            rets = df['Close'].pct_change().tail(20)
            vols = df['Volume'].tail(20)
            
            up_vol = vols[rets > 0].mean() if (rets > 0).sum() > 0 else 0
            down_vol = vols[rets < 0].mean() if (rets < 0).sum() > 0 else 0
            
            if down_vol > 0 and up_vol > 0:
                vol_ratio = up_vol / down_vol
                if vol_ratio > 1.5:
                    tech_bonus += 5
                    tech_tags.append(f"[Volume] Accumulation ({vol_ratio:.1f}x)")
                elif vol_ratio < 0.7:
                    tech_bonus -= 8
                    tech_tags.append(f"[Volume] Distribution ({vol_ratio:.1f}x)")
    except Exception:
        pass
        
    return drop_reason, tech_bonus, tech_tags

def check_52w_high(df, tech_bonus, drop_reason, tech_tags):
    """[Filter 7] Proximity to 52-Week High"""
    if drop_reason: return drop_reason, tech_bonus, tech_tags
    
    try:
        if len(df) >= 252:
            high_52w = df['High'].tail(252).max()
            current = df['Close'].iloc[-1]
            pct_from_high = (current / high_52w) - 1.0
            
            if pct_from_high < -0.20:
                tech_bonus -= 10
                tech_tags.append(f"[52wHigh] Far from High ({pct_from_high*100:.0f}%)")
            elif pct_from_high > -0.05:
                tech_bonus += 5
                tech_tags.append(f"[52wHigh] Near High ({pct_from_high*100:.0f}%)")
    except Exception:
        pass
        
    return drop_reason, tech_bonus, tech_tags
