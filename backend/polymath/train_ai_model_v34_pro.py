# ============================================
# TRAIN AI MODEL v34 (Pro: Smart Tuning)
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
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor, ExtraTreesClassifier, ExtraTreesRegressor
from sklearn.model_selection import RandomizedSearchCV, TimeSeriesSplit
from sklearn.metrics import accuracy_score, mean_squared_error
from sklearn.pipeline import Pipeline
from sklearn.pipeline import Pipeline
from sklearn.compose import ColumnTransformer
import logging

# Force UTF-8 Encoding
try:
    if sys.stdout.encoding != 'utf-8':
        sys.stdout.reconfigure(encoding='utf-8')
    if sys.stderr.encoding != 'utf-8':
        sys.stderr.reconfigure(encoding='utf-8')
except:
    pass

# Settings
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MODEL_DIR = os.path.join(BASE_DIR, "models")
if not os.path.exists(MODEL_DIR): os.makedirs(MODEL_DIR)

# Logging Setup
def setup_logging():
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s',
        handlers=[
            logging.StreamHandler(sys.stdout)
        ]
    )

# Tickers for Training
TRAIN_TICKERS = [
    # US Mega/Tech
    "AAPL", "NVDA", "MSFT", "AMZN", "TSLA", "GOOGL", "AMD", "META", "AVGO", "COST",
    # US Sectors/Value
    "JPM", "UNH", "XOM", "RTX", "LMT", "CAT", "DE", "JNJ", "PG", "KO",
    # US ETFs
    "SPY", "QQQ", "IWM", "SOXX", "XBI", "XLE", "XLF", "XLV", "XLI", "ARKK",
    # US Growth/Mid
    "PLTR", "SMCI", "NET", "CRWD", "UBER", 
    # KR Mega
    "005930.KS", "000660.KS", "005380.KS", "051910.KS", "035420.KS", "000270.KS", "006400.KS",
    # KR Sectors/Value
    "035720.KS", "010140.KS", "068270.KS", "000810.KS", "015760.KS", "086520.KQ"
]

HORIZONS = [5, 10, 20, 60]

class suppress_output:
    def __enter__(self):
        # Save original file descriptors
        self.stdout_fd = sys.stdout.fileno()
        self.stderr_fd = sys.stderr.fileno()
        self.saved_stdout_fd = os.dup(self.stdout_fd)
        self.saved_stderr_fd = os.dup(self.stderr_fd)
        
        # Open devnull
        self.devnull = os.open(os.devnull, os.O_RDWR)
        
        # Replace stdout/stderr with devnull
        os.dup2(self.devnull, self.stdout_fd)
        os.dup2(self.devnull, self.stderr_fd)
        
    def __exit__(self, exc_type, exc_val, exc_tb):
        # Restore stdout/stderr
        os.dup2(self.saved_stdout_fd, self.stdout_fd)
        os.dup2(self.saved_stderr_fd, self.stderr_fd)
        
        # Close saved fds and devnull
        os.close(self.saved_stdout_fd)
        os.close(self.saved_stderr_fd)
        os.close(self.devnull)

def get_data(ticker, period="3y"):
    try:
        with suppress_output():
            df = yf.download(ticker, period=period, progress=False, auto_adjust=True)
        if isinstance(df.columns, pd.MultiIndex): df.columns = df.columns.droplevel(1)
        if len(df) < 300: return None
        return df.dropna()
    except: return None

def add_features(df):
    df = df.copy()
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
    df['Vol_Regime'] = df['Vol_20'] / df['Vol_60']
    
    for i in range(1, 21):
        df[f'Ret_Lag_{i}'] = df['Returns'].shift(i)
        
    return df.dropna()

def prepare_dataset():
    print("Step 1: Preparing Dataset")
    all_data = []
    
    for t in TRAIN_TICKERS:
        # print(f"Processing {t}") 
        # Commented out to avoid any risk
        df = get_data(t)
        if df is None: continue
        
        df = add_features(df)
        
        # [NEW] Volatility Adjusted Targets
        # Base logic: 'Normal' move over h days is Vol_20 * sqrt(h)
        # We set thresholds as multiples of this expected move.
        # But we previously used fixed 5%/10%.
        # Let's use specific Code for 'Target_Class'
        
        for h in HORIZONS:
            df[f'Target_{h}d_Reg'] = df['Close'].shift(-h) / df['Close'] - 1
            
            # [NEW] Volatility Adjusted Targets (For 20d Class)
            if h == 20:
             # Calculate expected move (1-sigma)
             sigma = df['Vol_20'] * np.sqrt(20)
             future_ret = df['Close'].shift(-20) / df['Close'] - 1.0
             
             # Dynamic Labeling
             # Strong Buy (3): > 1.0 sigma (Outperform)
             # Buy (2): > 0.3 sigma (Slight Outperform)
             # Hold (1): -0.3 ~ 0.3 sigma (Noise)
             # Sell (0): < -0.3 sigma (Underperform)
             
             conditions = [
                 (future_ret > 1.0 * sigma), # Strong Buy
                 (future_ret > 0.3 * sigma), # Buy
                 (future_ret > -0.3 * sigma) # Hold
             ]
             choices = [3, 2, 1]
             # Default 0 (Sell)
             
             df['Target_Class'] = np.select(conditions, choices, default=0)
             
             # Also Regression Target
             df['Target_Ret'] = future_ret
        
        # Vol-Adjusted Classification
        # [FIX G] Removed Fixed Thresholds (5%/10%) that overwrote Dynamic Labels.
        # Now we trust the Sigma-based labeling done above (Target_Class).
        
        # t_buy = 0.05
        # t_strong = 0.10 ... (Removed to prevent overwrite)
        
        df = df.dropna()
        all_data.append(df)
        
    full_df = pd.concat(all_data)
    # [Fix] Sort by Date to prevent TimeSeriesSplit leakage
    full_df = full_df.sort_index()
    print(f"Total Samples: {len(full_df)}")
    return full_df



def tune_and_train(X, y, model_type, task_type):
    tscv = TimeSeriesSplit(n_splits=3)
    
    # Identify Lag Columns for PCA
    lag_cols = [c for c in X.columns if 'Ret_Lag_' in c]
    
    # Define Preprocessor: PCA on Lags, Pass others
    preprocessor = ColumnTransformer(
        transformers=[('pca', PCA(n_components=5), lag_cols)],
        remainder='passthrough'
    )
    
    if model_type == 'xgb':
        if task_type == 'clf':
            base_model = xgb.XGBClassifier(n_jobs=-1, random_state=42, objective='multi:softprob', num_class=4)
        else:
            base_model = xgb.XGBRegressor(n_jobs=-1, random_state=42, objective='reg:squarederror')
            
        params = {
            'model__n_estimators': [100, 200],
            'model__max_depth': [3, 5, 7],
            'model__learning_rate': [0.01, 0.05, 0.1],
            'model__subsample': [0.8, 1.0],
            'model__colsample_bytree': [0.8, 1.0]
        }
        
    elif model_type == 'rf':
        if task_type == 'clf':
            base_model = RandomForestClassifier(n_jobs=-1, random_state=42, class_weight='balanced')
        else:
            base_model = RandomForestRegressor(n_jobs=-1, random_state=42)
            
        params = {
            'model__n_estimators': [100, 200],
            'model__max_depth': [10, 20, None],
            'model__min_samples_split': [2, 5, 10]
        }
        
    elif model_type == 'et':
        if task_type == 'clf':
            base_model = ExtraTreesClassifier(n_jobs=-1, random_state=42, class_weight='balanced')
        else:
            base_model = ExtraTreesRegressor(n_jobs=-1, random_state=42)
            
        params = {
            'model__n_estimators': [100, 200],
            'model__max_depth': [10, 20, None],
            'model__min_samples_split': [2, 5, 10]
        }
        
    # Create Pipeline
    pipeline = Pipeline([
        ('preprocessor', preprocessor),
        ('model', base_model)
    ])

    # [FIX E] Change Scoring Metric (Accuracy -> Precision/F1)
    # User Request: "Precision of StrongBuy" or "Macro F1".
    # We use 'f1_weighted' to balance Precision/Recall across unbalanced classes.
    # 'precision_weighted' is also good but might be too conservative (predicting 0 buys).
    target_metric = 'f1_weighted' if task_type == 'clf' else 'neg_mean_squared_error'

    search = RandomizedSearchCV(
        pipeline, params, n_iter=3, cv=tscv, 
        scoring=target_metric, 
        n_jobs=1, random_state=42, verbose=0
    )
    with suppress_output():
        # [FIX] Handle Class Imbalance
        # For RF/ET, we can pass class_weight='balanced' in init (already added generally if supported)
        # For this function, we rely on the model init.
        # But let's adding fit_params for sample_weight is complex in Pipeline.
        # Best bet: Ensure model definition above includes class_weight='balanced' for RF/ET
        search.fit(X, y)
    return search.best_estimator_

def train_optimized_ensemble():
    df = prepare_dataset()
    
    print("Step 2: Training Hybrid System (Classifier + Regressor)")
    start_time = time.time()
    
    # Feature Selection (Same for both)
    lag_cols = [f'Ret_Lag_{i}' for i in range(1, 21)]
    tech_cols = [
        'RSI_14', 'MACD', 'RSI_Slope', 'MACD_Slope', 'RSI_Accel',
        'Vol_20', 'Vol_60', 'Vol_Regime'
    ]
    feature_cols = tech_cols + lag_cols
    
    # 1. Train Classifier (Target_Class)
    print("\n[Training Classifier] Target: Class (StrongBuy, Buy, Hold, Sell)")
    X = df[feature_cols]
    y_clf = df['Target_Class']
    clf_model = tune_and_train(X, y_clf, 'et', 'clf')
    
    # 2. Train Regressor (Target_Ret)
    print("\n[Training Regressor] Target: Future Return (20d)")
    y_reg = df['Target_Ret']
    # Filter NaNs in Reg Target (Class might handle them, but Reg needs clean y)
    mask = ~y_reg.isna()
    reg_model = tune_and_train(X[mask], y_reg[mask], 'et', 'reg')
    
    return clf_model, reg_model

if __name__ == "__main__":
    setup_logging()
    
    try:
        clf, reg = train_optimized_ensemble()
        
        # Save Models
        print(f"\nStep 3: Saving Models to {MODEL_DIR}...")
        
        p_clf = os.path.join(MODEL_DIR, "ai_model_v34_clf.pkl")
        with open(p_clf, "wb") as f:
            pickle.dump(clf, f)
            
        p_reg = os.path.join(MODEL_DIR, "ai_model_v34_reg.pkl")
        with open(p_reg, "wb") as f:
            pickle.dump(reg, f)
            
        print("✅ Hybrid AI Training Complete!")
        
    except Exception as e:
        print(f"❌ Error: {e}")
        import traceback
        traceback.print_exc()

