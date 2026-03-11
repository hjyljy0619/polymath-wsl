# -*- coding: utf-8 -*-
import numpy as np
import pandas as pd
import requests
from scipy.stats import linregress

try:
    from bs4 import BeautifulSoup
    HAS_BS4 = True
except ImportError:
    HAS_BS4 = False

def add_features_v31(df):
    df = df.copy()
    
    # [FIX] Data Guardrails: Filter non-positive prices
    df = df[df['Close'] > 0]
    
    # [FIX] Safer Returns Calculation
    df['Returns'] = df['Close'].pct_change()
    df['Returns'] = df['Returns'].replace([np.inf, -np.inf], np.nan).fillna(0)
    
    # [ROUND 5] Winsorizing (Outlier Suppression)
    lower = df['Returns'].quantile(0.01)
    upper = df['Returns'].quantile(0.99)
    df['Returns'] = df['Returns'].clip(lower=lower, upper=upper)
    
    delta = df['Close'].diff()
    up, down = delta.clip(lower=0), -1 * delta.clip(upper=0)
    rs = up.ewm(com=13, adjust=False).mean() / down.ewm(com=13, adjust=False).mean()
    df['RSI_14'] = 100 - (100 / (1 + rs))
    
    ema12 = df['Close'].ewm(span=12).mean()
    ema26 = df['Close'].ewm(span=26).mean()
    df['MACD'] = ema12 - ema26
    
    df['MA200'] = df['Close'].rolling(200).mean()
    
    df['RSI_Slope'] = df['RSI_14'].diff(3)
    df['MACD_Slope'] = df['MACD'].diff(3)
    df['RSI_Accel'] = df['RSI_Slope'].diff(3)
    
    df['Vol_20'] = df['Returns'].rolling(20).std()
    df['Vol_60'] = df['Returns'].rolling(60).std()
    df['Vol_Regime'] = df['Vol_20'] / df['Vol_60']
    
    df['Gap'] = (df['Open'] / df['Close'].shift(1)) - 1
    
    last_120_gaps = df['Gap'].iloc[-120:].dropna()
    if len(last_120_gaps) > 60:
        gap_1pct = np.percentile(last_120_gaps, 1)
    else:
        gap_1pct = -0.03
        
    df['Gap_Risk'] = gap_1pct

    for i in range(1, 21):
        df[f'Ret_Lag_{i}'] = df['Returns'].shift(i)
    return df

def calculate_momentum_structure(df):
    """[DEPRECATED] structural momentum."""
    return 0

def calculate_trend_quality(df, period=20):
    try:
        if len(df) < period: return 0, 0, 0
        y = df['Close'].iloc[-period:].values
        x = np.arange(len(y))
        if y[0] == 0: return 0, 0, 0
        y_norm = (y / y[0]) - 1.0
        slope, intercept, r_value, p_value, std_err = linregress(x, y_norm)
        slope_score = slope * period * 100 
        if std_err < 1e-9:
            t_stat = 0 if abs(slope) < 1e-9 else 99.0
        else:
            t_stat = slope / std_err
        return slope_score, (r_value ** 2), t_stat
    except: return 0, 0, 0

def calculate_relative_strength(df_stock, df_bench, periods=[20, 60, 120]):
    rs = {}
    try:
        if df_stock is None or df_stock.empty or df_bench is None or df_bench.empty:
            return {p: 0.0 for p in periods}
        curr_price = df_stock['Close'].iloc[-1]
        bench_curr = df_bench['Close'].iloc[-1]
        for p in periods:
            if len(df_stock) < p or len(df_bench) < p:
                rs[p] = 0.0
                continue
            s_ret = (curr_price / df_stock['Close'].iloc[-p]) - 1.0
            b_ret = (bench_curr / df_bench['Close'].iloc[-p]) - 1.0
            rs[p] = s_ret - b_ret
        return rs
    except: return {p: 0.0 for p in periods}

def calc_up_down_stats(df, period=40):
    try:
        if len(df) < period: return 0.5, 1.0
        rets = df['Close'].pct_change().tail(period).dropna()
        if len(rets) < 10: return 0.5, 1.0
        up_days = (rets > 0).sum()
        down_days = (rets < 0).sum()
        total_days = up_days + down_days
        win_rate = up_days / total_days if total_days > 0 else 0.5
        avg_up = rets[rets > 0].mean() if up_days > 0 else 0.001
        avg_down = abs(rets[rets < 0].mean()) if down_days > 0 else 0.001
        wl_ratio = avg_up / avg_down if avg_down > 0 else 1.0
        return win_rate, wl_ratio
    except: return 0.5, 1.0

def calculate_efficiency_ratio(df, period=20):
    try:
        if len(df) < period: return 0.0
        subset = df.iloc[-period:]
        if subset.empty: return 0.0
        start_p = subset['Close'].iloc[0]
        end_p = subset['Close'].iloc[-1]
        direction = abs(end_p - start_p)
        volatility = subset['Close'].diff().abs().sum()
        if volatility == 0: return 0.0
        return direction / volatility
    except: return 0.0

def get_naver_fundamental(ticker):
    if not HAS_BS4: return None
    try:
        code = ticker.split(".")[0]
        url = f"https://finance.naver.com/item/main.nhn?code={code}"
        res = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=3)
        soup = BeautifulSoup(res.text, 'html.parser')
        vals = {'roe': 0, 'eps': 0, 'per': 0}
        per_tag = soup.select_one('#_per')
        eps_tag = soup.select_one('#_eps')
        if eps_tag:
            txt = eps_tag.get_text().replace(',', '').strip()
            vals['eps'] = float(txt) if txt else 0
        pbr_tag = soup.select_one('#_pbr')
        if per_tag and pbr_tag:
            p = float(per_tag.get_text().replace(',', ''))
            b = float(pbr_tag.get_text().replace(',', ''))
            vals['per'] = p
            if p > 0:
                vals['roe'] = b / p
        return vals
    except: return None
