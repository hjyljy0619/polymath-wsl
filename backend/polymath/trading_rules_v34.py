import numpy as np

def generate_trading_rules(last_price, atr, score, is_kr=False):
    """
    Unified Exit Rules for both Backtest and Screener.
    Input: Price, ATR, Score
    Output: StopPrice, TargetPrice, MaxWeight
    """
    
    # Base Multipliers
    stop_mult = 2.0
    
    # Adjust by Score (Confidence)
    # If Score > 80 (High Confidence), widen Stop
    if score >= 80:
        stop_mult = 2.5
    elif score >= 60:
        stop_mult = 2.0
    else:
        # Weak Score = Tight Stop
        stop_mult = 1.5
        
    stop_price = last_price - (atr * stop_mult)
    
    # [FIX] Define Target Price (Consistency with Backtest)
    # Target = 5.0 * ATR (High Payoff)
    tgt_price = last_price + (atr * 5.0)

    # Simplified Max Weight Cap for Screener Display
    # Base 10%, scale up to 30%
    w_cap = 10.0
    if score > 70: w_cap = 20.0
    if score > 85: w_cap = 30.0
    
    # [FIX] Calculate Reward/Risk Ratio
    risk = (last_price - stop_price)
    reward = (tgt_price - last_price)
    
    rr_ratio = 0.0
    if risk > 0:
        rr_ratio = reward / risk
    
    return stop_price, tgt_price, w_cap, rr_ratio

def calculate_atr(df, period=14):
    """ Standard ATR Calculation """
    high = df['High']
    low = df['Low']
    close = df['Close'].shift(1)
    
    tr1 = high - low
    tr2 = (high - close).abs()
    tr3 = (low - close).abs()
    
    tr = np.maximum(tr1, np.maximum(tr2, tr3))
    atr = tr.rolling(period).mean().iloc[-1]
    
    if hasattr(atr, "item"): atr = atr.item()
    return atr
