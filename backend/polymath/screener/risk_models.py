import numpy as np
import pandas as pd

def calculate_cvar(df, confidence=0.05):
    """
    Calculates Conditional Value at Risk (Expected Shortfall) at 5% confidence.
    Returns a NEGATIVE value (e.g., -0.05).
    """
    try:
        if df is None or df.empty or 'Returns' not in df.columns:
            return None
            
        valid_rets = df['Returns'].replace([np.inf, -np.inf], np.nan).dropna()
        
        if len(valid_rets) < 60:
             return None 
            
        if valid_rets.std() == 0:
             return None

        # Winsorization
        valid_rets = valid_rets.clip(lower=-0.3)
        
        var_cutoff = valid_rets.quantile(confidence)
        
        tail_losses = valid_rets[valid_rets <= var_cutoff]
        if len(tail_losses) == 0:
            return var_cutoff
            
        cvar = tail_losses.mean()
        
        if pd.isna(cvar) or cvar == 0:
             return None 
            
        if cvar <= -0.99:
            return None 
             
        return cvar 
        
    except: 
        return None

def calculate_mdd(df, period=252):
    """
    Calculates Max Drawdown over period (Default 12m).
    Returns negative float (e.g. -0.25).
    """
    try:
        if len(df) < 1: return 0.0
        window = min(len(df), period)
        closes = df['Close'].iloc[-window:]
        
        roll_max = closes.rolling(window=window, min_periods=1).max()
        daily_dd = closes / roll_max - 1.0
        mdd = daily_dd.min()
        return mdd
    except: return -1.0

def calculate_downside_deviation(df, period=252):
    """
    Calculates Downside Deviation (Sortino Denominator).
    Returns annualized downside vol.
    """
    try:
        if 'Returns' not in df.columns: return 0.0
        
        window = min(len(df), period)
        rets = df['Returns'].iloc[-window:].dropna()
        
        neg_rets = rets[rets < 0]
        
        if len(neg_rets) < 2: return 0.0
        
        down_vol = neg_rets.std() * np.sqrt(252)
        return down_vol
    except: return 0.0

def calculate_downside_beta(stock_df, bench_df, window=60):
    """
    시장 하락일에만 회귀 -> 방어력 측정
    Downside Beta < 1.0 = 방어주
    Downside Beta > 1.0 = 공격주
    """
    try:
        stock_rets = stock_df['Close'].pct_change().dropna()
        bench_rets = bench_df['Close'].pct_change().dropna()
        aligned = pd.concat([stock_rets, bench_rets], axis=1, keys=['stock', 'bench']).dropna().tail(window)
        
        if len(aligned) < 20:
            return 1.0
        
        mask = aligned['bench'] < 0
        if mask.sum() < 10:
            return 1.0
            
        down = aligned[mask]
        cov = np.cov(down['stock'], down['bench'])[0, 1]
        var = np.var(down['bench'])
        
        return cov / var if var > 0 else 1.0
    except:
        return 1.0

def calculate_expected_edge(row, fee_cost=0.004):
    """
    Calculates net expectancy of a trade.
    Net Expectancy = (WinProb * AvgWin) - (LossProb * AvgLoss) - Costs
    In this simplified AI model: PredRet * Prob - Costs
    """
    try:
        pred_ret = row.get('pred_ret', 0)
        prob = row.get('prob', 0.5)
        # Simplified: net = expected gross return - cost
        return (pred_ret * prob) - fee_cost
    except:
        return 0.0

def sigmoid_penalty(x, midpoint, steepness=10):
    """
    A smooth penalty function using sigmoid.
    Returns 1.0 at high x, drops to 0.0 around midpoint.
    """
    return 1 / (1 + np.exp(-steepness * (x - midpoint)))

def normalize_scores(scores: pd.Series) -> pd.Series:
    """Robust Z-Score normalization."""
    if scores.std() == 0: return scores * 0
    return (scores - scores.mean()) / scores.std()

def calculate_risk_adjusted_weight(base_weight, risk_score, max_cap=0.1):
    """
    Adjusts position weight based on multi-factor risk score.
    Higher risk_score (normalized) results in lower weight.
    """
    try:
        # Simple inverse scaling: lower weight if risk is higher than average
        penalty_factor = 1.0 / (1.0 + max(0, risk_score))
        adj_weight = base_weight * penalty_factor
        return min(adj_weight, max_cap)
    except:
        return min(base_weight, max_cap)
