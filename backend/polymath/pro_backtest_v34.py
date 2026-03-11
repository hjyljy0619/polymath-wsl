
import pandas as pd
import numpy as np
import yfinance as yf
from datetime import datetime
import warnings

warnings.filterwarnings("ignore")

class ProBacktesterV34:
    def __init__(self):
        # [UNIVERSE] Top 30 High Liquidity & Quality US Stocks + ETFs
        # Proxies for "Good Selection"
        self.tickers = [
            'SPY', 'QQQ', 'IWM', # Market
            'AAPL', 'MSFT', 'NVDA', 'GOOGL', 'AMZN', 'META', 'TSLA', # Mag 7 / Big Tech
            'AMD', 'AVGO', 'QCOM', 'TXN', # Semi
            'JPM', 'BAC', 'V', 'MA', # Finance
            'UNH', 'LLY', 'JNJ', 'MRK', # Bio/Health
            'XOM', 'CVX', # Energy
            'PG', 'KO', 'PEP', 'COST', 'WMT', # Staples
            'TLT', 'GLD', 'UUP', 'SHV', '^VIX' # Macro/Safe Haven
        ]
        self.data_cache = {}
        
    def fetch_data(self):
        print(f"Fetching data for {len(self.tickers)} tickers...")
        start_date = "2007-01-01"
        end_date = datetime.now().strftime("%Y-%m-%d")
        
        # Batch download for speed
        try:
            data = yf.download(self.tickers, start=start_date, end=end_date, progress=False, auto_adjust=True)
            if isinstance(data.columns, pd.MultiIndex):
                # Flatten or handle multiindex. Close is level 0 usually if simple download
                # But with multiple tickers, columns are (Price, Ticker)
                self.all_data = data['Close']
            else:
                self.all_data = data
        except Exception as e:
            print(f"Details data fetch error: {e}")
            self.all_data = pd.DataFrame()

    def run_scenario(self, name, start_date, end_date):
        print(f"\n>>> Running Scenario: {name} ({start_date} ~ {end_date})")
        
        # Prepare Data
        # Filter date range
        scenario_data = self.all_data.loc[start_date:end_date]
        if scenario_data.empty:
            print("No data for this period.")
            return None
            
        # Benchmark (SPY)
        spy_ret = 0.0
        if 'SPY' in scenario_data.columns:
            spy_start = scenario_data['SPY'].iloc[0]
            spy_end = scenario_data['SPY'].iloc[-1]
            spy_ret = (spy_end / spy_start) - 1
            
        # Strategy Simulation
        # Rebalance every 20 days
        dates = pd.date_range(start=start_date, end=end_date, freq='20B')
        
        portfolio_value = 1.0
        exposure_history = []
        
        for i in range(len(dates)-1):
            curr_date = dates[i]
            next_date = dates[i+1]
            
            # 1. Macro Awareness (The Shield)
            # VIX Check
            vix = 20.0
            if '^VIX' in self.all_data.columns:
                # Use data up to current date
                vix_series = self.all_data['^VIX'].loc[:curr_date]
                if not vix_series.empty:
                    vix = vix_series.iloc[-1]
            
            # Regime Check (SPY < MA200)
            is_bear = False
            if 'SPY' in self.all_data.columns:
                spy_hist = self.all_data['SPY'].loc[:curr_date]
                if len(spy_hist) > 200:
                    ma200 = spy_hist.rolling(200).mean().iloc[-1]
                    price = spy_hist.iloc[-1]
                    if price < ma200:
                        is_bear = True

            # Determine Exposure Cap
            exposure_cap = 1.0
            if is_bear: exposure_cap = 0.5 # Bear Cap
            
            # VIX Ladder
            if vix > 45: exposure_cap = min(exposure_cap, 0.0) # Full Cash
            elif vix > 35: exposure_cap = min(exposure_cap, 0.2)
            elif vix > 25: exposure_cap = min(exposure_cap, 0.5)
            
            # 2. Stock Selection (The Sword)
            # Logic: Top 5 by Risk-Adjusted Momentum (score = ret_60d / vol_60d)
            # Gate: Price > MA200 (Quality), Ret > 0
            
            candidates = []
            
            # Pool excluding Indices/Macro for selection
            selection_pool = [
                'AAPL', 'MSFT', 'NVDA', 'GOOGL', 'AMZN', 'META', 'TSLA',
                'AMD', 'AVGO', 'QCOM', 'TXN',
                'JPM', 'BAC', 'V', 'MA',
                'UNH', 'LLY', 'JNJ', 'MRK',
                'XOM', 'CVX',
                'PG', 'KO', 'PEP', 'COST', 'WMT'
            ]
            
            for t in selection_pool:
                if t not in self.all_data.columns: continue
                
                # Get history
                hist = self.all_data[t].loc[:curr_date]
                if len(hist) < 200: continue
                
                price = hist.iloc[-1]
                p60 = hist.iloc[-60]
                
                ret_60d = (price / p60) - 1
                
                # Volatility
                daily_ret = hist.pct_change().tail(60)
                vol = daily_ret.std() * np.sqrt(252)
                if vol == 0: vol = 1.0
                
                # MA200
                ma200 = hist.rolling(200).mean().iloc[-1]
                
                # GATES
                # 1. Trend Gate: Must be above MA200 (Quality Trend)
                # 2. Momentum Gate: Positive 60d Return
                if price > ma200 and ret_60d > 0:
                    score = ret_60d / vol # Sharpe-like score
                    candidates.append((t, score, ret_60d))
            
            # Sort & Pick Top 5
            candidates.sort(key=lambda x: x[1], reverse=True)
            top_picks = [x[0] for x in candidates[:5]]
            
            # 3. Calculate Period Return
            
            # Stock Portion
            stock_ret_sum = 0.0
            active_count = 0
            
            if top_picks:
                for t in top_picks:
                    t_data = self.all_data[t].loc[curr_date:next_date]
                    if len(t_data) > 0:
                        r = (t_data.iloc[-1] / t_data.iloc[0]) - 1
                        stock_ret_sum += r
                        active_count += 1
            
            avg_stock_ret = stock_ret_sum / active_count if active_count > 0 else 0.0
            
            # Safe Haven Logic
            # If Bear or VIX High -> SHV/GLD/TLT Rotation
            # Simple Proxy: SHV (Cash) returns ~0.3%/mo recently, near 0 before. Use SHV ticker if avail.
            safe_ret = 0.0
            safe_asset = 'SHV'
            if is_bear and 'GLD' in self.all_data.columns:
                # Basic Trend Following for Safe Haven
                # If GLD > MA200, use GLD. Else SHV.
                gld_hist = self.all_data['GLD'].loc[:curr_date]
                if len(gld_hist) > 200:
                    if gld_hist.iloc[-1] > gld_hist.rolling(200).mean().iloc[-1]:
                        safe_asset = 'GLD'
            
            # Calculate Safe Asset Return
            if safe_asset in self.all_data.columns:
                s_data = self.all_data[safe_asset].loc[curr_date:next_date]
                if len(s_data) > 0:
                    safe_ret = (s_data.iloc[-1] / s_data.iloc[0]) - 1
            
            # Portfolio Weighting
            # Exposure Cap determines Stock %
            # If no picks, Exposure = 0
            final_stock_weight = exposure_cap if top_picks else 0.0
            final_safe_weight = 1.0 - final_stock_weight
            
            period_ret = (avg_stock_ret * final_stock_weight) + (safe_ret * final_safe_weight)
            portfolio_value *= (1 + period_ret)
            
            exposure_history.append(final_stock_weight)

        total_ret = portfolio_value - 1
        avg_exposure = np.mean(exposure_history) if exposure_history else 0
        
        print(f" > Strategy: {total_ret*100:.2f}% (Avg Exp: {avg_exposure*100:.0f}%) | SPY: {spy_ret*100:.2f}%")
        
        return {
            'Scenario': name,
            'Strategy': total_ret,
            'Benchmark': spy_ret,
            'Outperformance': total_ret - spy_ret,
            'AvgExposure': avg_exposure
        }

def main():
    tester = ProBacktesterV34()
    tester.fetch_data()
    
    scenarios = [
        ("2008 Financial Crisis", "2008-01-01", "2009-03-01"),
        ("2018 Trade War", "2018-09-01", "2018-12-31"),
        ("2020 Covid Crash", "2020-02-01", "2020-04-01"),
        ("2022 Inflation Bear", "2022-01-01", "2022-12-31"),
        ("2023 AI Rally", "2023-01-01", "2024-01-01"),
        ("Full History (2010~)", "2010-01-01", "2024-12-01"),
    ]
    
    results = []
    for s in scenarios:
        res = tester.run_scenario(*s)
        if res: results.append(res)
        

    # Capture output to file
    with open("backtest_report_v34.txt", "w", encoding="utf-8") as f:
        f.write("=== PRO BACKTEST V34 RESULTS ===\n")
        f.write(f"Universe: {len(tester.tickers)} Quality Stocks (Proxies)\n\n")

        print("\n" + "="*80)
        print(f"{'Scenario':<25} | {'Strategy':>10} | {'Benchmark':>10} | {'Diff':>10} | {'AvgExp':>8}")
        print("-" * 80)
        
        f.write(f"{'Scenario':<25} | {'Strategy':>10} | {'Benchmark':>10} | {'Diff':>10} | {'AvgExp':>8}\n")
        f.write("-" * 80 + "\n")

        for r in results:
            line = f"{r['Scenario']:<25} | {r['Strategy']*100:>9.1f}% | {r['Benchmark']*100:>9.1f}% | {r['Outperformance']*100:>9.1f}% | {r['AvgExposure']*100:>7.0f}%"
            print(line)
            f.write(line + "\n")
        
        print("="*80)
        f.write("="*80 + "\n")
    
    print("Results saved to backtest_report_v34.txt")

if __name__ == "__main__":
    main()
