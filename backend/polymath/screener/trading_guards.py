import pandas as pd
import numpy as np
from pathlib import Path
import logging

def log_feature_failure(logger, ticker, feature, error):
    logger.warning(f"[{ticker}] Feature Fail: {feature} | {error}")

def validate_output_integrity(df_top, pm_meta, is_watchlist_mode=False):
    """[HARD STOP] Validates critical data integrity before publishing."""
    if df_top.empty: return True
    
    REQUIRED = [
        'ticker', 'Regime', 'Stock_Regime', 'Total_Score', 'Weight', 
        'Stop_Loss', 'Target_Price', 'ATR', 'Max_Weight_Cap', 
        'Reason', 'Best_Horizon', 'Investment_Point', 'Date'
    ]
    missing = [c for c in REQUIRED if c not in df_top.columns]
    if missing:
        raise ValueError(f"[HARD STOP] Schema Violation. Missing columns: {missing}")
        
    total_weight = df_top['Weight'].sum()
    if total_weight < 0 or total_weight > 100.1:
        raise ValueError(f"[HARD STOP] Weight Insanity: {total_weight:.1f}%")
        
    if not is_watchlist_mode:
        avg_vol = pm_meta.get('avg_vol', 0)
        if avg_vol < 0.001 and total_weight > 1.0:
            df_top['Weight'] = 0.0 
        
    return True

def is_crisis_squad_asset(ticker):
    """Defines assets used for defense in extreme regimes."""
    defense_keywords = ['SH', 'SQQQ', 'BIL', 'TLT', 'GLD', 'KODEX 200선물인버스', 'KODEX 인버스']
    return any(kw in ticker for kw in defense_keywords)

def score_safe_haven(df, ticker):
    """Scores safe havens based on inverse correlation and momentum."""
    try:
        # Simple trend-following score for defense
        if len(df) < 20: return 0.0
        ret_20d = (df['Close'].iloc[-1] / df['Close'].iloc[-20]) - 1
        vol_20d = df['Close'].pct_change().std() * np.sqrt(252)
        return ret_20d / vol_20d if vol_20d > 0 else 0.0
    except:
        return 0.0

# Standard ATR Calculation Helper (duplicated here for independence if needed)
def calculate_local_atr(df, period=14):
    """ Standard ATR Calculation """
    try:
        high = df['High']
        low = df['Low']
        close = df['Close'].shift(1)
        tr = np.maximum(high - low, np.maximum((high - close).abs(), (low - close).abs()))
        return tr.rolling(period).mean().iloc[-1]
    except: return 0.0

def get_benchmark_data(ticker="SPY", days=60):
    """Downloads benchmark data for RS calculations."""
    try:
        import yfinance as yf
        from datetime import datetime, timedelta
        end_date = datetime.now()
        start_date = end_date - timedelta(days=days*2)
        df = yf.download(ticker, start=start_date, end=end_date, progress=False, auto_adjust=True)
        if isinstance(df.columns, pd.MultiIndex): df.columns = df.columns.get_level_values(0)
        return df['Close']
    except: return None

def check_gates(df, market_series=None):
    """
    Returns (Passed(bool), Reason(str), SoftPenalty(int))
    Production-level filtering gates.
    """
    try:
        curr_price = df['Close'].iloc[-1]
        if hasattr(curr_price, 'item'): curr_price = curr_price.item()
        soft_penalty = 0
        
        # 1. ATR Gate
        atr = calculate_local_atr(df)
        atr_pct = (atr / curr_price) * 100 if curr_price > 0 else 0
        
        if atr_pct < 1.0: return False, f"Too Boring (ATR {atr_pct:.1f}% < 1%)", 0
        if atr_pct > 10.0: return False, f"Too Crazy (ATR {atr_pct:.1f}% > 10%)", 0
        
        # 2. Acceleration Gate
        p10 = df['Close'].iloc[-11] if len(df) > 11 else df['Close'].iloc[0]
        if hasattr(p10, 'item'): p10 = p10.item()
        
        ret_10d = (curr_price / p10) - 1.0
        if ret_10d < 0: return False, f"Decelerating (10d Ret {ret_10d*100:.1f}% < 0)", 0
        
        # 3. Gap Gate (Event Risk Filter)
        last_open = df['Open'].iloc[-1]
        prev_close = df['Close'].iloc[-2] if len(df) > 1 else last_open
        gap_pct = (last_open - prev_close) / prev_close
        if gap_pct > 0.08: return False, f"Extreme Gap Up ({gap_pct*100:.1f}% > 8%)", 0
        if gap_pct < -0.08: return False, f"Extreme Gap Down ({gap_pct*100:.1f}% < -8%)", 0
        
        # 4. Momentum Gate (RS Check)
        if market_series is not None:
             mkt_curr = market_series.iloc[-1]
             mkt_prev = market_series.iloc[-21] if len(market_series) > 21 else market_series.iloc[0]
             mkt_ret_20d = (mkt_curr / mkt_prev) - 1.0
             p20 = df['Close'].iloc[-21] if len(df) > 21 else df['Close'].iloc[0]
             stock_ret_20d = (curr_price / p20) - 1.0
             rs = stock_ret_20d - mkt_ret_20d
             if rs < -0.05: 
                 return False, f"Weak RS ({rs*100:.1f}% vs Mkt)", 0
             if rs < 0:
                 soft_penalty = 10 # Cautious but allowed
                 
        return True, "Pass", soft_penalty
    except Exception as e:
        return False, f"Gate Error: {e}", 0

def get_current_vix(context):
    """Retrieves current VIX level from context or default."""
    try:
        if 'vix' in context: return context['vix']
        # Fallback to broad market vol if VIX missing
        return 20.0
    except:
        return 20.0

def check_crisis_squad_entry(ticker, market_regime, ticker_regime):
    """Determines if an asset should be entered during a crisis."""
    is_crisis = (market_regime == 3)
    if not is_crisis: return False
    
    # Only allow specific inverse/gold assets in crisis
    return is_crisis_squad_asset(ticker)

def get_best_safe_haven(candidates: list):
    """Selects the best safe haven asset from a list of candidates."""
    if not candidates: return None
    return max(candidates, key=lambda x: x.get('Total_Score', 0))

def get_diversified_safe_havens(candidates: list, top_n=3):
    """Returns a diversified set of top-scoring safe havens."""
    if not candidates: return []
    sorted_cands = sorted(candidates, key=lambda x: x.get('Total_Score', 0), reverse=True)
    return sorted_cands[:top_n]
