# ============================================
# PERFORMANCE MONITOR v34 (Multi-Horizon)
# ============================================
# 1. Scans 'screen_output/' for past recommendations
# 2. Tracks performance for specific horizons: 10, 20, 60 days
# 3. Filters "Mature" samples only (e.g., 60d return only if >60 days passed)
# 4. Provides Strategic Interpretation (Strategy Personality)
# ============================================

import os
import sys
import glob
import pandas as pd
import yfinance as yf
import numpy as np
from datetime import datetime, timedelta
import logging

# Silence yfinance
logger = logging.getLogger('yfinance')
logger.disabled = True
logger.propagate = False


# Settings
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
OUTPUT_DIR = os.path.join(BASE_DIR, "screen_output")

# Force UTF-8 Encoding
try:
    if sys.stdout.encoding != 'utf-8':
        sys.stdout.reconfigure(encoding='utf-8')
    if sys.stderr.encoding != 'utf-8':
        sys.stderr.reconfigure(encoding='utf-8')
except:
    pass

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

def get_price_range(ticker, start_date_str, lookahead_days=100):
    """
    Fetches price data starting from the recommendation date for efficiency.
    Returns the full dataframe to slicing locally.
    """
    try:
        dt = datetime.strptime(start_date_str, "%Y%m%d")
        start = dt.strftime("%Y-%m-%d")
        
        # Fetch enough data to cover the longest horizon (60 days) + buffer
        # Using a fixed end date of today + small buffer is also fine, 
        # but fetching too much might be slow.
        # Let's fetch from start to TODAY.
        end = (datetime.now() + timedelta(days=5)).strftime("%Y-%m-%d")
        
        with suppress_output():
            df = yf.download(ticker, start=start, end=end, progress=False)
        
        if df is None or df.empty: return None
        return df
    except: return None

def get_return_at_horizon(start_price, df, start_date, horizon_days):
    """
    Calculates return after exactly 'horizon_days' BUSINESS days (approx)
    or just calendar days using index.
    
    Since we want to be practical:
    10 days -> 10 Business Days (approx 2 weeks)
    20 days -> 20 Business Days (approx 1 month)
    60 days -> 60 Business Days (approx 3 months)
    """
    try:
        # Get location of start date
        # df index is DatetimeIndex
        
        # Logic: Find the row for start date or nearest after
        # Since we fetched start=date, row 0 should be it or close.
        # But yfinance 'start' is inclusive.
        
        # We need the 'start price' to be fixed as per the recommendation date (or T+1 open/close)
        # In v32, we heavily relied on `get_price_on_date` which got T+0 or T+1 close.
        # We will use the provided start_price (which is calculated once per file).
        
        # Find index of the start_date in df
        # The df starts from start_date.
        
        if len(df) <= horizon_days:
            # Not enough data passed yet.
            # Example: 10 days horizon, but we only have 5 rows.
            return None 
            
        # Get price at horizon index
        # We assume 1 row = 1 trading day.
        # So horizon_days=10 means the 10th row AFTER the start.
        
        target_idx = horizon_days
        if target_idx >= len(df):
            return None # Future
            
        end_price = df['Close'].iloc[target_idx].item()
        
        ret = (end_price - start_price) / start_price
        return ret
    except:
        return None

def analyze_strategy_personality(results):
    """
    Generates strategic insight text based on horizon performance.
    results = {
      10: {'win_rate': ..., 'avg_ret': ...},
      20: {'win_rate': ..., 'avg_ret': ...},
      60: {'win_rate': ..., 'avg_ret': ...}
    }
    """
    
    # Check if we have data
    if not results[10]['valid'] or not results[60]['valid']:
        return "데이터가 부족하여 전략 성향을 분석할 수 없습니다."
        
    r10 = results[10]['avg_ret']
    r20 = results[20]['avg_ret']
    r60 = results[60]['avg_ret']
    
    w10 = results[10]['win_rate']
    w60 = results[60]['win_rate']
    
    # Logic for interpretation
    # 1. Early Profit vs Late Profit
    if r10 > 2.0 and r60 < 0:
        return "Typical 'Pop and Drop'. 단기(10일)에는 강하지만, 60일 뒤에는 상승분을 반납하는 경향이 있습니다. 짧게 끊어먹는 전략이 유리합니다."
        
    if r10 < 0.5 and r60 > 5.0:
        return "Slow Starter. 초반(10일) 수익률은 미미하지만, 60일 스윙 관점에서는 큰 수익을 주는 뒷심 있는 전략입니다."
        
    if r10 > 1.0 and r20 > 1.0 and r60 > 1.0:
        if r60 > r10 * 1.5:
            return "Solid Growth. 단기부터 장기까지 꾸준히 우상향하며, 시간이 지날수록 수익이 커지는 매우 안정적인 전략입니다."
        else:
            return "Consistent Performer. 기간에 상관없이 준수한 수익을 내지만, 장기 보유의 추가 이익은 크지 않을 수 있습니다."
            
    if r10 < 0 and r60 < 0:
        return "Underperformer. 단기와 장기 모두 손실 구간입니다. 전략의 전면적인 수정이 필요해 보입니다."
        
    # Default fallback
    trend = "상승" if r60 > r10 else "하락"
    return f"단기 성과({r10:.1f}%) 대비 장기 성과({r60:.1f}%)가 {trend}하는 추세입니다. {('장기 보유가 유리합니다.' if r60 > r10 else '단기 대응이 유리합니다.')}"

def calculate_horizon_stats(verbose=True):
    """
    Core function to calculate multi-horizon stats from past reports.
    Returns: dictionary of stats by horizon.
    """
    if verbose: print("Starting Performance Monitor v34 (Multi-Horizon Analysis)...")
    
    files = glob.glob(os.path.join(OUTPUT_DIR, "SuperScreener_v34_ProAI_*.xlsx"))
    files.sort(reverse=True)
    
    if not files:
        if verbose: print("No past recommendation files found.")
        return None

    if verbose: print(f"Found {len(files)} past reports. Calculating Horizon Returns...\n")
    
    # Storage for stats
    stats = {
        10: {'wins': 0, 'total': 0, 'sum_ret': 0, 'sum_gain': 0, 'sum_loss': 0, 'count_gain': 0, 'count_loss': 0},
        20: {'wins': 0, 'total': 0, 'sum_ret': 0, 'sum_gain': 0, 'sum_loss': 0, 'count_gain': 0, 'count_loss': 0},
        60: {'wins': 0, 'total': 0, 'sum_ret': 0, 'sum_gain': 0, 'sum_loss': 0, 'count_gain': 0, 'count_loss': 0}
    }
    
    processed_files = 0
    
    for f in files:
        filename = os.path.basename(f)
        try:
            parts = filename.split('_')
            date_part = parts[-2]
            if len(date_part) != 8: continue
        except: continue
        
        try:
            df_recs = pd.read_excel(f)
            top_10 = df_recs.head(10)
        except: continue
        
        processed_files += 1
        
        for idx, row in top_10.iterrows():
            if 'ticker' not in row: continue
            ticker = row['ticker']
            
            # Fetch History
            hist_df = get_price_range(ticker, date_part)
            if hist_df is None or len(hist_df) < 2: continue 
            
            # Entry: Next Day (T+1) Open
            try:
                start_price = hist_df['Open'].iloc[1].item()
                # start_date_obj = hist_df.index[1]
            except: continue
            
            for h in [10, 20, 60]:
                target_idx = 1 + h
                if target_idx < len(hist_df):
                    end_price = hist_df['Close'].iloc[target_idx].item()
                    ret = (end_price - start_price) / start_price
                    
                    stats[h]['total'] += 1
                    stats[h]['sum_ret'] += ret
                    
                    if ret > 0:
                        stats[h]['wins'] += 1
                        stats[h]['sum_gain'] += ret
                        stats[h]['count_gain'] += 1
                    else:
                        stats[h]['sum_loss'] += ret
                        stats[h]['count_loss'] += 1

    if verbose: print(f"Processed {processed_files} files.")
    return stats

def check_health_and_strategy():
    """
    API for Super Screener to get Health Status and Strategy Hints.
    Returns: dict {
        'status': 'PASS'|'WARNING'|'FAIL',
        'strategy_mode': 'NORMAL'|'POP_AND_DROP'|'SLOW_STARTER'|'DEFENSIVE',
        'insight': str (Summary text)
    }
    """
    stats = calculate_horizon_stats(verbose=False)
    
    result = {
        'status': 'PASS',
        'strategy_mode': 'NORMAL',
        'insight': 'Data insufficient for analysis.'
    }
    
    if not stats: return result
    
    # Calculate Aggregates
    final_results = {}
    for h in [10, 20, 60]:
        s = stats[h]
        n = s['total']
        if n > 0:
            final_results[h] = {
                'valid': True, 
                'win_rate': (s['wins'] / n) * 100, 
                'avg_ret': (s['sum_ret'] / n) * 100
            }
        else:
            final_results[h] = {'valid': False, 'win_rate': 0, 'avg_ret': 0}
            
    # 1. Health Logic (Kill Switch)
    # Use short term (10d) or medium (20d) for immediate health
    r10 = final_results[10]['avg_ret']
    w10 = final_results[10]['win_rate']
    
    # Fail Condition: Recent performance is disastrous
    if final_results[10]['valid'] and r10 < -5.0: # Avg -5% loss in 10 days
        result['status'] = 'FAIL'
        result['strategy_mode'] = 'DEFENSIVE'
        result['insight'] = "CRITICAL: Short-term performance is disastrous (Avg -5%). Kill Switch Recommended."
        return result
        
    if final_results[10]['valid'] and r10 < -2.0: # Avg -2% loss
        result['status'] = 'WARNING'
        result['strategy_mode'] = 'DEFENSIVE'
        
    # 2. Strategy Adaptation Logic
    # Call analyze_strategy_personality logic internally or reimplement simply
    
    insight_text = analyze_strategy_personality(final_results)
    result['insight'] = insight_text
    
    # Determine Mode Key
    if "Pop and Drop" in insight_text:
        result['strategy_mode'] = 'POP_AND_DROP'
    elif "Slow Starter" in insight_text:
        result['strategy_mode'] = 'SLOW_STARTER'
    elif "Solid Growth" in insight_text:
        result['strategy_mode'] = 'NORMAL' # Or AGGRESSIVE?
    
    return result

def run_monitor():
    stats = calculate_horizon_stats(verbose=True)
    if not stats: return
    
    print("\n" + "="*80)
    print(f"{'Horizon':<10} | {'Samples':<8} | {'Win Rate':<10} | {'Avg Ret':<10} | {'Avg Gain':<10} | {'Avg Loss':<10}")
    print("-" * 80)
    
    results_for_insight = {}
    
    for h in [10, 20, 60]:
        s = stats[h]
        n = s['total']
        
        if n > 0:
            win_rate = (s['wins'] / n) * 100
            avg_ret = (s['sum_ret'] / n) * 100
            avg_gain = (s['sum_gain'] / s['count_gain'] * 100) if s['count_gain'] > 0 else 0.0
            avg_loss = (s['sum_loss'] / s['count_loss'] * 100) if s['count_loss'] > 0 else 0.0
            
            print(f"{h:<2} Days    | {n:<8} | {win_rate:>6.1f}%    | {avg_ret:>6.2f}%    | {avg_gain:>6.2f}%    | {avg_loss:>6.2f}%")
            results_for_insight[h] = {'valid': True, 'win_rate': win_rate, 'avg_ret': avg_ret}
        else:
            print(f"{h:<2} Days    | {0:<8} | {'-':>6}     | {'-':>6}     | {'-':>6}     | {'-':>6}")
            results_for_insight[h] = {'valid': False, 'win_rate': 0, 'avg_ret': 0}
            
    print("="*80)
    print("\n[AI Strategy Insight]")
    print(f"[Insight] {analyze_strategy_personality(results_for_insight)}")
    print("\nNOTE: 위 결과는 추천일로부터 정확히 10/20/60 '거래일'이 경과한 데이터만 집계했습니다.")

if __name__ == "__main__":
    run_monitor()
