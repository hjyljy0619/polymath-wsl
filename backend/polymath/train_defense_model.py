# ============================================
# TRAIN DEFENSE MODEL (Bear Market Specialist)
# ============================================
# Trains a specialized model for bear market conditions.
# Features: Crisis Alpha metrics, Downside Beta, Bear period data
# Output: defense_model.pkl
# ============================================

import os
import sys
import numpy as np
import pandas as pd
import yfinance as yf
import xgboost as xgb
import pickle
import time
from datetime import datetime, timedelta
from sklearn.decomposition import PCA
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor, ExtraTreesClassifier
from sklearn.model_selection import RandomizedSearchCV, TimeSeriesSplit
from sklearn.pipeline import Pipeline
from sklearn.compose import ColumnTransformer

# Force UTF-8 Encoding
try:
    if sys.stdout.encoding != 'utf-8':
        sys.stdout.reconfigure(encoding='utf-8')
except:
    pass

# Settings
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MODEL_DIR = os.path.join(BASE_DIR, "models")
if not os.path.exists(MODEL_DIR): os.makedirs(MODEL_DIR)

# Tickers for Training (Same as main model)
TRAIN_TICKERS = [
    # US Mega/Tech
    "AAPL", "NVDA", "MSFT", "AMZN", "TSLA", "GOOGL", "AMD", "META", "AVGO", "COST",
    # US Sectors/Value
    "JPM", "UNH", "XOM", "RTX", "LMT", "CAT", "DE", "JNJ", "PG", "KO",
    # US ETFs
    "SPY", "QQQ", "IWM", "SOXX", "XBI", "XLE", "XLF", "XLV", "XLI",
    # KR Mega
    "005930.KS", "000660.KS", "005380.KS", "051910.KS", "035420.KS",
]

# Bear Market Periods (for data filtering)
BEAR_PERIODS = [
    ("2008-01-01", "2009-03-31"),  # Financial Crisis
    ("2011-05-01", "2011-10-31"),  # Euro Crisis
    ("2015-08-01", "2016-02-28"),  # China Slowdown
    ("2018-10-01", "2018-12-31"),  # Trade War
    ("2020-02-01", "2020-04-30"),  # Covid Crash
    ("2022-01-01", "2022-12-31"),  # Inflation Bear
]

class suppress_output:
    def __enter__(self):
        self.stdout_fd = sys.stdout.fileno()
        self.stderr_fd = sys.stderr.fileno()
        self.saved_stdout_fd = os.dup(self.stdout_fd)
        self.saved_stderr_fd = os.dup(self.stderr_fd)
        self.devnull = os.open(os.devnull, os.O_RDWR)
        os.dup2(self.devnull, self.stdout_fd)
        os.dup2(self.devnull, self.stderr_fd)
        
    def __exit__(self, exc_type, exc_val, exc_tb):
        os.dup2(self.saved_stdout_fd, self.stdout_fd)
        os.dup2(self.saved_stderr_fd, self.stderr_fd)
        os.close(self.saved_stdout_fd)
        os.close(self.saved_stderr_fd)
        os.close(self.devnull)

def get_data(ticker, period="5y"):
    """Fetch longer history for bear market coverage."""
    try:
        with suppress_output():
            df = yf.download(ticker, period=period, progress=False, auto_adjust=True)
        if isinstance(df.columns, pd.MultiIndex): 
            df.columns = df.columns.droplevel(1)
        if len(df) < 300: 
            return None
        return df.dropna()
    except: 
        return None

def get_benchmark_data(is_kr=False, period="5y"):
    """Fetch benchmark for Crisis Alpha calculation."""
    ticker = "^KS11" if is_kr else "SPY"
    try:
        with suppress_output():
            df = yf.download(ticker, period=period, progress=False, auto_adjust=True)
        if isinstance(df.columns, pd.MultiIndex): 
            df.columns = df.columns.droplevel(1)
        return df
    except:
        return None

def filter_bear_periods(df):
    """Filter dataframe to only include bear market periods."""
    masks = []
    for start, end in BEAR_PERIODS:
        mask = (df.index >= start) & (df.index <= end)
        masks.append(mask)
    
    combined_mask = masks[0]
    for m in masks[1:]:
        combined_mask = combined_mask | m
    
    return df[combined_mask]

def calculate_crisis_alpha(stock_df, bench_df, lookback=60):
    """
    Calculate Crisis Alpha metrics for each row.
    Returns series of crisis_alpha_avg and crisis_win_rate.
    """
    stock_ret = stock_df['Close'].pct_change()
    bench_ret = bench_df['Close'].pct_change()
    
    # Align indices
    aligned = pd.concat([stock_ret, bench_ret], axis=1, keys=['stock', 'bench']).dropna()
    
    crisis_alpha_list = []
    crisis_win_rate_list = []
    
    for i in range(len(stock_df)):
        if i < lookback:
            crisis_alpha_list.append(0.0)
            crisis_win_rate_list.append(0.5)
            continue
        
        # Get lookback window
        window_end = stock_df.index[i]
        window_start = stock_df.index[max(0, i - lookback)]
        
        window = aligned.loc[window_start:window_end]
        
        # Down days (bench < -1%)
        down_days = window[window['bench'] < -0.01]
        
        if len(down_days) < 3:
            crisis_alpha_list.append(0.0)
            crisis_win_rate_list.append(0.5)
            continue
        
        # Alpha on down days
        alpha = down_days['stock'] - down_days['bench']
        avg_alpha = alpha.mean()
        win_rate = (alpha > 0).mean()
        
        crisis_alpha_list.append(avg_alpha)
        crisis_win_rate_list.append(win_rate)
    
    return pd.Series(crisis_alpha_list, index=stock_df.index), pd.Series(crisis_win_rate_list, index=stock_df.index)

def calculate_downside_beta(stock_df, bench_df, lookback=60):
    """
    Calculate rolling Downside Beta (beta on down days only).
    """
    stock_ret = stock_df['Close'].pct_change()
    bench_ret = bench_df['Close'].pct_change()
    
    aligned = pd.concat([stock_ret, bench_ret], axis=1, keys=['stock', 'bench']).dropna()
    
    downside_beta_list = []
    
    for i in range(len(stock_df)):
        if i < lookback:
            downside_beta_list.append(1.0)
            continue
        
        window_end = stock_df.index[i]
        window_start = stock_df.index[max(0, i - lookback)]
        
        window = aligned.loc[window_start:window_end]
        down_days = window[window['bench'] < 0]
        
        if len(down_days) < 10:
            downside_beta_list.append(1.0)
            continue
        
        # Simple beta calculation
        cov = down_days['stock'].cov(down_days['bench'])
        var = down_days['bench'].var()
        
        if var == 0:
            downside_beta_list.append(1.0)
        else:
            downside_beta_list.append(cov / var)
    
    return pd.Series(downside_beta_list, index=stock_df.index)

def add_defense_features(df, bench_df):
    """Add standard + defense-specific features."""
    df = df.copy()
    
    # Standard Features
    df['Returns'] = df['Close'].pct_change()
    
    delta = df['Close'].diff()
    up, down = delta.clip(lower=0), -1 * delta.clip(upper=0)
    rs = up.ewm(com=13, adjust=False).mean() / down.ewm(com=13, adjust=False).mean()
    df['RSI_14'] = 100 - (100 / (1 + rs))
    
    ema12 = df['Close'].ewm(span=12).mean()
    ema26 = df['Close'].ewm(span=26).mean()
    df['MACD'] = ema12 - ema26
    
    df['RSI_Slope'] = df['RSI_14'].diff(3)
    df['MACD_Slope'] = df['MACD'].diff(3)
    df['RSI_Accel'] = df['RSI_Slope'].diff(3)
    
    df['Vol_20'] = df['Returns'].rolling(20).std()
    df['Vol_60'] = df['Returns'].rolling(60).std()
    df['Vol_Regime'] = df['Vol_20'] / (df['Vol_60'] + 0.001)
    
    for i in range(1, 21):
        df[f'Ret_Lag_{i}'] = df['Returns'].shift(i)
    
    # [DEFENSE] Crisis Alpha Features
    if bench_df is not None and len(bench_df) > 0:
        crisis_alpha, crisis_win_rate = calculate_crisis_alpha(df, bench_df)
        df['Crisis_Alpha'] = crisis_alpha
        df['Crisis_Win_Rate'] = crisis_win_rate
        
        df['Downside_Beta'] = calculate_downside_beta(df, bench_df)
    else:
        df['Crisis_Alpha'] = 0.0
        df['Crisis_Win_Rate'] = 0.5
        df['Downside_Beta'] = 1.0
    
    # Target: Did stock OUTPERFORM market in next 20 days?
    # For defense model, we care about relative performance (alpha), not absolute
    if bench_df is not None:
        stock_future = df['Close'].shift(-20) / df['Close'] - 1
        bench_future = bench_df['Close'].reindex(df.index).shift(-20) / bench_df['Close'].reindex(df.index) - 1
        df['Future_Alpha'] = stock_future - bench_future
    else:
        df['Future_Alpha'] = df['Close'].shift(-20) / df['Close'] - 1
    
    # Classification Target: 1 = Outperform, 0 = Underperform
    df['Target_Outperform'] = (df['Future_Alpha'] > 0).astype(int)
    
    return df.dropna()

def prepare_defense_dataset():
    """Prepare dataset focused on bear market periods."""
    print("Step 1: Preparing Defense Dataset (Bear Market Focus)")
    
    # Get benchmarks
    bench_us = get_benchmark_data(is_kr=False)
    bench_kr = get_benchmark_data(is_kr=True)
    
    all_data = []
    
    for t in TRAIN_TICKERS:
        print(f"  Processing {t}...")
        df = get_data(t)
        if df is None: 
            continue
        
        # Select appropriate benchmark
        is_kr = '.KS' in t or '.KQ' in t
        bench = bench_kr if is_kr else bench_us
        
        # Add features including Crisis Alpha
        df = add_defense_features(df, bench)
        
        if len(df) < 100:
            continue
        
        # Filter to bear periods ONLY (specialization)
        df_bear = filter_bear_periods(df)
        
        if len(df_bear) < 50:
            # If not enough bear data, use full data but oversample bear periods
            df['is_bear'] = 0
            for start, end in BEAR_PERIODS:
                df.loc[(df.index >= start) & (df.index <= end), 'is_bear'] = 1
            
            # Keep bear samples + subsample non-bear
            bear_samples = df[df['is_bear'] == 1]
            nonbear_samples = df[df['is_bear'] == 0].sample(frac=0.3, random_state=42)
            df_balanced = pd.concat([bear_samples, nonbear_samples])
            all_data.append(df_balanced)
        else:
            all_data.append(df_bear)
    
    full_df = pd.concat(all_data)
    full_df = full_df.sort_index()
    print(f"Total Defense Samples: {len(full_df)}")
    return full_df

def train_defense_model(X, y):
    """Train defense-specialized ensemble."""
    tscv = TimeSeriesSplit(n_splits=3)
    
    # Identify Lag Columns for PCA
    lag_cols = [c for c in X.columns if 'Ret_Lag_' in c]
    
    preprocessor = ColumnTransformer(
        transformers=[('pca', PCA(n_components=5), lag_cols)],
        remainder='passthrough'
    )
    
    # Use ExtraTrees with balanced class weights
    base_model = ExtraTreesClassifier(
        n_jobs=-1, 
        random_state=42, 
        class_weight='balanced'
    )
    
    params = {
        'model__n_estimators': [100, 200, 300],
        'model__max_depth': [10, 20, None],
        'model__min_samples_split': [2, 5, 10]
    }
    
    pipeline = Pipeline([
        ('preprocessor', preprocessor),
        ('model', base_model)
    ])
    
    search = RandomizedSearchCV(
        pipeline, params, n_iter=5, cv=tscv,
        scoring='f1_weighted',
        n_jobs=1, random_state=42, verbose=1
    )
    
    search.fit(X, y)
    print(f"Best Score: {search.best_score_:.4f}")
    return search.best_estimator_

def main():
    print("=" * 50)
    print("DEFENSE MODEL TRAINING (Bear Market Specialist)")
    print("=" * 50)
    
    df = prepare_defense_dataset()
    
    # Feature Selection (including Defense Features)
    lag_cols = [f'Ret_Lag_{i}' for i in range(1, 21)]
    tech_cols = [
        'RSI_14', 'MACD', 'RSI_Slope', 'MACD_Slope', 'RSI_Accel',
        'Vol_20', 'Vol_60', 'Vol_Regime'
    ]
    defense_cols = ['Crisis_Alpha', 'Crisis_Win_Rate', 'Downside_Beta']
    
    feature_cols = tech_cols + defense_cols + lag_cols
    
    print("\nStep 2: Training Defense Model")
    X = df[feature_cols]
    y = df['Target_Outperform']
    
    model = train_defense_model(X, y)
    
    # Save Model
    print("\nStep 3: Saving Defense Model...")
    model_path = os.path.join(MODEL_DIR, "defense_model.pkl")
    with open(model_path, "wb") as f:
        pickle.dump(model, f)
    
    # Save feature list for inference
    feature_path = os.path.join(MODEL_DIR, "defense_features.pkl")
    with open(feature_path, "wb") as f:
        pickle.dump(feature_cols, f)
    
    print(f"✅ Defense Model saved to {model_path}")
    print("=" * 50)

if __name__ == "__main__":
    main()
