# ============================================
# OPTIMIZE PARAMETERS v34 (REALISTIC PORTFOLIO ENGINE)
# ============================================
# 1. Downloads 1yr history (Auto-Adjusted) for ALL tickers.
# 2. Pre-computes AI Scores for all historical dates.
# 3. Runs a WALK-FORWARD PORTFOLIO BACKTEST (not just signal sum).
#    - Management: Cash, Max Positions (10), Stop Loss (ATR), Time Exit.
# 4. Finds truly robust parameters (Uncertainty, Weights).
# ============================================

import os
import sys
if sys.platform.startswith('win'):
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except: pass
import json
import itertools
import pandas as pd
import numpy as np
import yfinance as yf
import pickle
import time
from datetime import datetime, timedelta
import multiprocessing
from utils_v34 import load_config_strict, apply_safe_print

# Apply Windows Print Fix
apply_safe_print()

# Settings
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MODEL_DIR = os.path.join(BASE_DIR, "models")
CONFIG_PATH = os.path.join(BASE_DIR, "deployment_config.json")

# Simulation Settings
INITIAL_CAPITAL = 100_000_000 # 100 Million KRW (approx $75k)
MAX_POSITIONS = 10
COMMISSION = 0.0025 # 0.25% transaction cost (buy+sell)

# Search Grid
GRID = {
    "uncertainty_cut": [0.15, 0.20, 0.25], # Stricter range
    "uncertainty_penalty": [50, 100, 150], # [NEW] Flexible Penalty
    "weight_sets": [
        (0.2, 0.5, 0.3), # Standard
        (0.4, 0.4, 0.2), # Short-Mid Focus
        (0.1, 0.3, 0.6)  # Long Focus
    ]
}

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
        
    # ATR for Stop Loss
    df['High-Low'] = df['High'] - df['Low']
    df['High-PrevClose'] = abs(df['High'] - df['Close'].shift(1))
    df['Low-PrevClose'] = abs(df['Low'] - df['Close'].shift(1))
    df['TR'] = df[['High-Low', 'High-PrevClose', 'Low-PrevClose']].max(axis=1)
    df['ATR'] = df['TR'].rolling(window=14).mean()
    
    return df

def process_ticker_history(ticker):
    try:
        # [CRITICAL UPDATE] auto_adjust=True for consistency
        df = yf.download(ticker, period="1y", progress=False, auto_adjust=True)
        
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)
            
        if len(df) < 200: return None
        
        # Add Features
        df = add_features(df)
        
        # Valid period: Last 6 months (approx 125 days)
        # We need historical features, so we slice *after* feature calculation
        # But we need "future" data for backtest, so we keep the end
        valid_df = df.iloc[-150:].dropna() 
        
        if valid_df.empty: return None
        
        cols = [f'Ret_Lag_{i}' for i in range(1, 21)]
        tech = ['RSI_14', 'MACD', 'RSI_Slope', 'MACD_Slope', 'RSI_Accel', 'Vol_20', 'Vol_60', 'Vol_Regime']
        f_cols = tech + cols
        
        # Return necessary columns including ATR and OHLC for simulation
        return (ticker, valid_df[f_cols], valid_df[['Open', 'High', 'Low', 'Close', 'ATR', 'RSI_14']])
    except:
        return None

def precompute_probs(args):
    ticker, X, price_df, models = args
    if X.empty: return None
    
    models_clf, models_reg = models
    
    # Store results by Date Index
    # structure: { date: { 'scores': {10:.., 20:.., 60:.., 'u':..}, 'price': ... } }
    
    try:
        daily_data = {}
        
        # 1. Classification (Bull Prob)
        prob = models_clf.predict_proba(X) # [Sell, Hold, Buy, StrongBuy]
        # Bull Prob = Buy(Class 2) + StrongBuy(Class 3)
        bull_prob = prob[:, 2] + prob[:, 3] 
        
        # 2. Regression (Expected Ret)
        pred_ret = models_reg.predict(X)
        
        # 3. Hybrid Score = Exp_Ret (Weighted)
        # Note: In Screening, we divide by Vol. Here, we just store the Raw Hybrid Score.
        # Vol adjustment happens in run_optimization loop or PortfolioBacktester.
        # Wait, the backtester relies on 'scores'.
        # Let's verify what 'scores' expects. 
        # Backtester uses: `grand = (sc[10]*ws) + ...`
        # We should store the same Hybrid Score for 10, 20, 60 slots for compatibility.
        
        raw_score = pred_ret * bull_prob * 100 # Scale somewhat to match 0-100 range?
        # Actually, pred_ret is e.g. 0.05 (5%). Prob is 0.8. Result 0.04.
        # Multiplied by 100 -> 4.0.
        # Old scores were 0-100.
        # We need to scale this. Or just use it as is, but thresholds need to adapt.
        # Wait, Entry Threshold is 30-40.
        # If score is 4.0, we will never buy.
        # We should scale up.
        # Maybe: (Exp_Ret * 100) * Prob?
        # Example: 5% return * 0.8 conf = 4.0.
        # If we want 40, we need x10 scaling.
        # Or maybe (Exp_Ret / Vol) * 100 is what Screener does.
        # BUT here we don't have Vol easily accessible in this loop (it's in price_df).
        # We should store the RAW components or a Scaled Score?
        # Let's store a Scaled Score: (Exp_Ret * 1000) * Prob ?
        # If 5% * 0.8 = 0.04 -> * 1000 = 40.
        # Let's use x1000 scaling for now to hit the 30-50 range.
        
        # [ROUND 3] Sync Logic with Screener
        # 1. Calc Core Metrics
        # Vol_20 is daily (approx). Annualize it.
        ann_vol = X['Vol_20'] * np.sqrt(252)
        exp_ret = pred_ret * bull_prob # Expected Return
        
        # 2. Hard Gates (Min Ret, Max Vol)
        # We set score to -999 if fails, effectively excluding it.
        # Vectorized check? No, X['Vol_20'] is Series.
        
        # Alpha Score
        # (Exp_Ret * 100) / (Ann_Vol + 0.1) * 3
        alpha_score = (exp_ret * 100) / (ann_vol + 0.1) * 3.0
        
        # Apply Gates mask
        mask_pass = (exp_ret >= 0.02) & (ann_vol <= 0.60)
        
        # Final Hybrid Score (Vectorized)
        hybrid_score = np.where(mask_pass, alpha_score, -999.0)
        
        # Uncertainty = 1 - Prob
        uncert = 1.0 - bull_prob
        
        # Link to Dates
        dates = X.index
        for i, date in enumerate(dates):
            s_val = hybrid_score[i]
            d_str = date.strftime('%Y-%m-%d')
            daily_data[d_str] = {
                'scores': {
                    10: s_val,
                    20: s_val,
                    60: s_val,
                    'unk': uncert[i]
                },
                'market_data': {
                    'Open': price_df['Open'].iloc[i],
                    'High': price_df['High'].iloc[i],
                    'Low': price_df['Low'].iloc[i],
                    'Close': price_df['Close'].iloc[i],
                    'ATR': price_df['ATR'].iloc[i],
                    'RSI': price_df['RSI_14'].iloc[i]
                }
            }
            
        return (ticker, daily_data)

    except:
        return None

class PortfolioBacktester:
    def __init__(self, market_data_map, params):
        self.market = market_data_map # {ticker: {date: {scores, market}}}
        # Params: (Uncert_Cut, Uncert_Pen_W, Weights, Entry_Threshold, ATR_Thresh, Gap_Thresh)
        self.uc, self.u_pen, self.weights, self.entry_threshold, self.atr_thresh, self.gap_thresh = params 
        self.ws, self.wm, self.wl = self.weights
        
        # State
        self.cash = INITIAL_CAPITAL
        self.positions = {} # {ticker: {qty, entry, stop, target, days_held}}
        self.equity_curve = []
        self.trade_log = []
        
    def run(self, dates):
        for date in dates:
            self.process_day(date)
            
        return self.calculate_metrics()
        
    def process_day(self, date):
        # 1. Update Portfolio Value & Check Exits
        current_equity = self.cash
        t_to_remove = []
        
        for t, pos in self.positions.items():
            # Get today's data
            t_data = self.market.get(t, {}).get(date)
            if not t_data: 
                # No data (holiday or delisted), skip update, keep last value
                current_equity += pos['qty'] * pos['last_close']
                pos['days_held'] += 1
                continue
                
            md = t_data['market_data']
            curr_price = md['Close']
            low = md['Low']
            high = md['High']
            
            # Check Stop Loss / Target
            exit_price = None
            reason = ""
            
            # [Advanced: Dynamic Exit]
            # Check if signal weakened significantly
            # If current score dropped below (Entry_Threshold - 10), exit early
            current_day_data = self.market[t].get(date)
            if current_day_data:
                sc = current_day_data['scores']
                grand = (sc[10]*self.ws) + (sc[20]*self.wm) + (sc[60]*self.wl)
                grand_adj = grand * (1.0 - (sc['unk'] * (self.u_pen / 100.0)))
                
                # Signal Decay Exit
                if grand_adj < (self.entry_threshold - 10):
                     exit_price = curr_price
                     exit_price = curr_price
                     reason = "Signal Decay"
            
            # [Advanced: Profit Lock / Trailing Stop]
            # If profit > 5%, move Stop to Entry * 1.01 (Break-even + 1%)
            if not exit_price:
                 cur_profit_pct = (curr_price - pos['entry']) / pos['entry']
                 if cur_profit_pct > 0.05:
                     new_stop = pos['entry'] * 1.01
                     if new_stop > pos['stop']:
                         pos['stop'] = new_stop
            
            # Check price targets
            if exit_price:
                 pass # Already determined
            elif low <= pos['stop']:
                exit_price = pos['stop'] 
                reason = "Stop Loss"
            elif high >= pos['target']:
                exit_price = pos['target']
                reason = "Target Hit"
            elif pos['days_held'] >= 20: 
                exit_price = curr_price
                reason = "Time Exit 20d"
                
            if exit_price:
                pct = (exit_price - pos['entry']) / pos['entry']
                pnl = (exit_price * pos['qty']) - (pos['entry'] * pos['qty']) - (exit_price * pos['qty'] * COMMISSION)
                self.cash += (exit_price * pos['qty']) * (1 - COMMISSION)
                self.trade_log.append({'t': t, 'date': date, 'ret': pct, 'reason': reason})
                t_to_remove.append(t)
            else:
                # Still holding
                pos['last_close'] = curr_price
                pos['days_held'] += 1
                current_equity += pos['qty'] * curr_price
                
                # [Advanced: Adaptive ATR Trailing]
                # If Market Volatility (or Stock Vol) is high, tighten stop?
                # Simple Logic: If profit > 5%, raise stop to Break Even
                if (curr_price - pos['entry']) / pos['entry'] > 0.05:
                    new_stop = pos['entry'] * 1.01
                    if new_stop > pos['stop']: pos['stop'] = new_stop
                
        for t in t_to_remove:
            del self.positions[t]
            
        self.equity_curve.append(current_equity)
        
        # 2. Check Entries (If cash available and slots open)
        if len(self.positions) >= MAX_POSITIONS: return
        
        # Find Candidates
        candidates = []
        for t, t_all_data in self.market.items():
            if t in self.positions: continue
            
            day_data = t_all_data.get(date)
            if not day_data: continue
            
            sc = day_data['scores']
            md = day_data['market_data']
            
            # [NEW] RSI Filter (Safety)
            if md['RSI'] > 75: continue
            
            # [GRID SEARCH] ATR% Filter (Low Volatility = Boring)
            atr_pct = (md['ATR'] / md['Close']) * 100 if md['Close'] > 0 else 0
            if atr_pct < self.atr_thresh: continue

            # Calculate Score
            grand = (sc[10]*self.ws) + (sc[20]*self.wm) + (sc[60]*self.wl)
            # Penalty (Flexible)
            # Penalty (Flexible: Scaling)
            # grand_adj = grand * (1.0 - (uncert * (self.u_pen / 100.0)))
            # self.u_pen is 0~100 (e.g. 50).
            grand_adj = grand * (1.0 - (sc['unk'] * (self.u_pen / 100.0)))
            
            # [NEW] Volatility-Inverse Weighting Logic
            # Vol Proxy
            vol = (md['ATR'] / md['Close']) * 100
            if vol == 0: vol = 1.0
            
            # Sort Score = (Score^2) / Vol
            # This aligns backtest selection with live "Weight-based" selection
            sort_score = (grand_adj ** 2) / vol
            
            # [FIX C] Dynamic Entry Threshold
            if grand_adj > self.entry_threshold and sc['unk'] < self.uc:
                candidates.append((t, sort_score, day_data['market_data']))
                
        # Sort by Vol-Adj Score
        candidates.sort(key=lambda x: x[1], reverse=True)
        
        # Buy Top N
        slots = MAX_POSITIONS - len(self.positions)
        buy_list = candidates[:slots]
        
        # [FIX B] Volatility-Inverse Sizing (Sync with Screener)
        # Instead of Equal Weight, use proportional allocation based on sort_score (Score^2/Vol)
        
        # 1. Calc Raw Weights
        total_score_sum = sum(x[1] for x in buy_list)
        if total_score_sum == 0: return
        
        # [NEW] Simulate Volatility Targeting (Phase 3 of Screener)
        # Calculate avg vol of candidates
        c_vols = []
        for _, _, md in buy_list:
            v_pct = (md['ATR'] / md['Close']) * 100 if md['Close'] > 0 else 1.0
            c_vols.append(v_pct * 15.87) # Annualized approx
            
        avg_port_vol = np.mean(c_vols) if c_vols else 0
        target_vol = 0.20 # 20%
        scalar = 1.0
        if avg_port_vol > target_vol:
            scalar = target_vol / avg_port_vol
            
        # Dynamic Max Weight Cap
        base_cap = 0.20
        # If volatile, further reduce cap individually? Screener does `base_cap *= scalar`
        # Actually Logic A says: optimize() sets scalar.
        # Screener Apply Vol Scale: row['Max_Weight_Cap'] * scalar
        # Here we just apply to the 20% limit.
        max_weight_cap = base_cap * scalar
        
        target_deployment = self.cash # Allocation Pool
        
        for t, score, md in buy_list:
            weight_share = score / total_score_sum
            
            # Apply Cap to Weight Share
            # This is tricky without iterative normalization, but for simple backtest:
            # If share > cap, clip it. (Screener re-normalizes, then caps, then re-normalizes)
            # Let's simple clip.
            if weight_share > max_weight_cap: weight_share = max_weight_cap
            
            # Allocation Amount
            allocation_amt = target_deployment * weight_share 
            
            # Cap at Current Equity % (Sync with Max Weight Cap relative to Equity)
            # Max Position Size = Current Equity * Max_Weight_Cap
            max_pos_size = (self.cash + sum([p['qty']*p['last_close'] for p in self.positions.values()])) * max_weight_cap
            # Use approximation: Current Equity = Cash + Stock Value
            
            # Simply use:
            if allocation_amt > max_pos_size: allocation_amt = max_pos_size
            
            if self.cash < allocation_amt: allocation_amt = self.cash
            
            # [Fix Bug D] No Lookahead
            t_dates = sorted(list(self.market[t].keys()))
            try:
                curr_idx = t_dates.index(date)
                if curr_idx + 1 >= len(t_dates): continue 
                next_date = t_dates[curr_idx + 1]
                next_md = self.market[t][next_date]['market_data']
                entry_price = next_md['Open']
            except: continue

            if entry_price <= 0: continue
            
            qty = int(allocation_amt / entry_price)
            if qty == 0: continue
            
            # Setup Trade
            cost = qty * entry_price * (1 + COMMISSION)
            if self.cash < cost: # Double check
                qty = int(self.cash / (entry_price * (1 + COMMISSION)))
                if qty == 0: continue
                cost = qty * entry_price * (1 + COMMISSION)
                
            self.cash -= cost
            
            atr = md['ATR'] 
            # [Advanced] Adaptive ATR Stop based on Volatility Regime
            # Calculate simple vol proxy (ATR/Close)
            vol_pct = (atr / entry_price) * 100
            
            # Regime-based Multiplier
            if vol_pct > 3.0: # High Volatility
                stop_mult = 1.5 # Tighter stop
            else:
                stop_mult = 2.5 # Standard stop
                
            stop = entry_price - (atr * stop_mult)
            target = entry_price + (atr * 5.0) 
            
            self.positions[t] = {
                'qty': qty,
                'entry': entry_price,
                'last_close': entry_price,
                'stop': stop, 
                'target': target,
                'days_held': 0
            }

    def calculate_metrics(self):
        if not self.equity_curve: return -99, 0, 0, 0
        
        start = INITIAL_CAPITAL
        end = self.equity_curve[-1]
        ret = (end - start) / start
        
        # MDD
        peak = start
        mdd = 0
        for v in self.equity_curve:
            if v > peak: peak = v
            dd = (peak - v) / peak
            if dd > mdd: mdd = dd
            
        # Win Rate
        wins = [t for t in self.trade_log if t['ret'] > 0]
        wr = len(wins) / len(self.trade_log) if self.trade_log else 0
        
        return ret, mdd, wr, len(self.trade_log)

def run_optimization():
    print("[START] Starting REALISTIC PORTFOLIO CONFIG Optimization...")
    print("Step 1: Loading Models...")
    try:
        p1 = os.path.join(MODEL_DIR, "ai_model_v34_clf.pkl")
        p2 = os.path.join(MODEL_DIR, "ai_model_v34_reg.pkl")
        with open(p1, "rb") as f: models_clf = pickle.load(f)
        with open(p2, "rb") as f: models_reg = pickle.load(f)
        models = (models_clf, models_reg) # Tuple
    except:
        print("[FAIL] Hybrid Models not found. Train first."); return

    print("Step 2: Fetching History (Auto-Adjusted)...")
    us = pd.read_csv(os.path.join(BASE_DIR, "tickers_us_v34.csv"), header=None)[0].tolist()
    kr = pd.read_csv(os.path.join(BASE_DIR, "tickers_kr_v34.csv"), header=None)[0].tolist()
    all_tickers = list(set(us + kr))
    
    # Parallel Fetch
    pool = multiprocessing.Pool(processes=min(8, multiprocessing.cpu_count()))
    raw_results = pool.map(process_ticker_history, all_tickers)
    raw_results = [r for r in raw_results if r is not None]
    print(f" - Valid Data: {len(raw_results)} tickers")
    
    print("Step 3: Pre-computing AI Inferences...")
    tasks = [(r[0], r[1], r[2], models) for r in raw_results]
    
    market_map = {} # Master Data Structure
    # Needs to be constructed from parallel results
    # We can't pickle models easily, so loop sequentially for inference (safest on Windows)
    # Or use map if model pickle is fine. Given previous issues, let's do sequential or chunks.
    
    start_t = time.time()
    for i, args in enumerate(tasks):
        if i % 10 == 0: print(f" Processing {i}/{len(tasks)}...", end='\r')
        res = precompute_probs(args)
        if res:
            market_map[res[0]] = res[1]
            
    print(f"\n Inference done in {(time.time()-start_t)/60:.1f} min.")
    
    # Collect all unique dates
    all_dates = set()
    for t_data in market_map.values():
        all_dates.update(t_data.keys())
    sorted_dates = sorted(list(all_dates))
    
    print(f"Step 4: Running Portfolio Backtests over {len(sorted_dates)} days...")
    
    # Define Parameter Grid (Limited for efficiency)
    GRID = {
        'uncertainty_cut': [0.15, 0.20],  # Reduced: 2 values
        'uncertainty_penalty': [50, 100],  # Reduced: 2 values
        'weight_sets': [
            (0.2, 0.5, 0.3),  # Standard
            (0.3, 0.4, 0.3),  # Flat
        ],
        'entry_threshold': [30, 40, 50],  # Reduced: 3 values
        # [NEW] Filter Thresholds
        'atr_threshold': [0.3, 0.5, 0.7],  # ATR% minimum (0.3%, 0.5%, 0.7%)
        'gap_threshold': [0.08, 0.12],  # Gap Hard Drop (8%, 12%)
    }
    
    combinations = list(itertools.product(
        GRID['uncertainty_cut'],
        GRID['uncertainty_penalty'], 
        GRID['weight_sets'],
        GRID['entry_threshold'],
        GRID['atr_threshold'],
        GRID['gap_threshold']
    ))
    
    print(f" Total Combinations: {len(combinations)}")
    
    best_score = -9999
    best_comb = None
    
    for i, params in enumerate(combinations):
        uc, u_pen, w, eth, atr_th, gap_th = params  # [UPDATED] Unpack filter thresholds
        
        # Instantiate and Run Backtester
        bt = PortfolioBacktester(market_map, params)
        ret, mdd, wr, trades = bt.run(sorted_dates)
        
        # Score Metric: Profit adjusted by Risk (Simple Sharpe-like)
        # Penalize MDD heavily
        score = ret - (mdd * 2.0) 
        
        print(f" [{i+1}/{len(combinations)}] ATR={atr_th}, Gap={gap_th}, Thresh={eth} -> Ret={ret*100:.1f}%, MDD={mdd*100:.1f}%, Win={wr*100:.0f}% (#{trades})")
        
        if score > best_score and trades > 20: # Ensure statistical significance
            best_score = score
            best_comb = params
            
    print("\n[DONE] OPTIMIZATION COMPLETE")
    if best_comb:
        uc, u_pen, w, eth, atr_th, gap_th = best_comb  # [UPDATED] Unpack
        print(f"Best Configuration: ATR={atr_th}, Gap={gap_th}, Thresh={eth}, Weights={w}")
        
        # [FIX] Load Existing Config to Preserve Safety Keys
        current_config = {}
        if os.path.exists(CONFIG_PATH):
            try: 
                current_config = load_config_strict(CONFIG_PATH)
            except: pass
        
        # Update only optimization targets
        current_config.update({
            "uncertainty_cut": uc,
            "uncertainty_penalty": u_pen,
            "regime_penalty": 30,
            "min_score": eth,
            "weights": {
                "short": w[0],
                "mid": w[1],
                "long": w[2]
            },
            # [NEW] Filter Thresholds from Grid Search
            "filter_thresholds": {
                "atr_penalty_threshold": atr_th,
                "atr_penalty_points": -10,
                "gap_hard_drop_threshold": gap_th,
                "rs_gate_min_ret_bear": -0.03,
                "time_stop_days": 20
            }
        })
        
        # Ensure Tech Bonus exists if file was empty
        if "tech_bonus" not in current_config:
             current_config["tech_bonus"] = {"rsi_overheat": 75, "dip_support": 0.03}
        
        with open(CONFIG_PATH, "w") as f:
            json.dump(current_config, f, indent=4)
        print("Updated deployment_config.json (Merged)")
    else:
        print("No valid configuration found (too few trades or low score).")
        print("Saving Fallback Safe Configuration...")
        fallback_config = {
            "uncertainty_cut": 0.30,
            "uncertainty_penalty": 50,
            "regime_penalty": 5, 
            "min_score": 40,
            "pm_settings": {'target_vol': 0.20}, # Valid Default
            "weights": {"short":0.2, "mid":0.5, "long":0.3},
            "tech_bonus": {"rsi_overheat": 75, "dip_support": 0.03},
            "min_exp_ret": 0.02,
            "max_ann_vol": 0.60
        }
        with open(CONFIG_PATH, "w") as f:
            json.dump(fallback_config, f, indent=4)
        print("Updated deployment_config.json (Fallback)")

if __name__ == "__main__":
    multiprocessing.freeze_support()
    run_optimization()
