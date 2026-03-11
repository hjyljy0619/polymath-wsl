"""
PRO BACKTEST V36 - Adaptive Defensive Logic
============================================
Improvements over V35:
1. Adaptive Vol Cap (VIX-based)
2. Momentum Decay Exit (20d momentum check)
3. Dynamic Satellite Allocation (trend-based)
4. Sector Leadership Tracking
"""

import pandas as pd
import numpy as np
import yfinance as yf
from datetime import datetime
import warnings

warnings.filterwarnings("ignore")

# ============================================
# CONFIGURATION
# ============================================

CONFIG = {
    # Core Portfolio Filters
    'vol_cap_base': 0.40,      # Base volatility cap (40%)
    'vol_cap_relaxed': 0.55,   # Relaxed cap when VIX < 18
    'vix_low_threshold': 18,   # VIX threshold for relaxed mode
    'sector_limit_base': 0.40, # Base sector limit
    'sector_limit_leader': 0.55, # Limit for leading sector
    'trailing_stop': -0.15,
    
    # Momentum Decay Exit (NEW)
    'mom_decay_threshold': -0.02,  # If 20d mom < -2%, reduce position
    'mom_decay_reduction': 0.5,    # Reduce by 50%
    
    # Dynamic Satellite (NEW)
    'satellite_min': 0.0,      # Bear market
    'satellite_normal': 0.20,  # Normal
    'satellite_max': 0.35,     # Strong uptrend
    
    # Leader Exit
    'vix_exit': 30,
    'profit_tier_1': 0.30,
    'profit_tier_2': 0.60,
}

# Sector Mapping
SECTOR_MAP = {
    'AAPL': 'Tech', 'MSFT': 'Tech', 'NVDA': 'Tech', 'GOOGL': 'Tech', 
    'META': 'Tech', 'AMZN': 'Tech', 'AMD': 'Tech', 'AVGO': 'Tech',
    'QCOM': 'Tech', 'TXN': 'Tech', 'TSLA': 'Tech', 'CRM': 'Tech',
    'JPM': 'Finance', 'BAC': 'Finance', 'V': 'Finance', 'MA': 'Finance',
    'GS': 'Finance', 'MS': 'Finance',
    'UNH': 'Health', 'LLY': 'Health', 'JNJ': 'Health', 'MRK': 'Health',
    'PFE': 'Health', 'ABBV': 'Health',
    'XOM': 'Energy', 'CVX': 'Energy',
    'PG': 'Staples', 'KO': 'Staples', 'PEP': 'Staples', 
    'COST': 'Staples', 'WMT': 'Staples',
    'SPY': 'ETF', 'QQQ': 'ETF', 'IWM': 'ETF',
    'TLT': 'Safe', 'GLD': 'Safe', 'UUP': 'Safe', 'SHV': 'Safe',
}

class ProBacktesterV36:
    def __init__(self):
        self.tickers = [
            'SPY', 'QQQ', 'IWM',
            'AAPL', 'MSFT', 'NVDA', 'GOOGL', 'AMZN', 'META', 'TSLA',
            'AMD', 'AVGO', 'QCOM', 'TXN', 'CRM',
            'JPM', 'BAC', 'V', 'MA', 'GS',
            'UNH', 'LLY', 'JNJ', 'MRK', 'PFE', 'ABBV',
            'XOM', 'CVX',
            'PG', 'KO', 'PEP', 'COST', 'WMT',
            'TLT', 'GLD', 'UUP', 'SHV',
            '^VIX'
        ]
        self.all_data = None
        self.holdings = {}
        self.entry_prices = {}
        self.high_watermarks = {}
        self.position_weights = {}  # Track current weights for decay
        
    def fetch_data(self):
        print(f"Fetching data for {len(self.tickers)} tickers...")
        try:
            data = yf.download(self.tickers, start="2007-01-01", 
                             end=datetime.now().strftime("%Y-%m-%d"),
                             progress=False, auto_adjust=True)
            self.all_data = data['Close'] if isinstance(data.columns, pd.MultiIndex) else data
            print(f"  Data loaded: {len(self.all_data)} rows")
        except Exception as e:
            print(f"Error: {e}")
            self.all_data = pd.DataFrame()

    def _get_vol(self, ticker, date, lookback=60):
        hist = self.all_data[ticker].loc[:date]
        if len(hist) < lookback:
            return 1.0
        return hist.pct_change().tail(lookback).std() * np.sqrt(252)

    def _get_momentum(self, ticker, date, period=60):
        hist = self.all_data[ticker].loc[:date]
        if len(hist) < period:
            return -999
        return (hist.iloc[-1] / hist.iloc[-period]) - 1

    def _get_momentum_20d(self, ticker, date):
        """Short-term momentum for decay check"""
        hist = self.all_data[ticker].loc[:date]
        if len(hist) < 20:
            return 0
        return (hist.iloc[-1] / hist.iloc[-20]) - 1

    def _is_above_ma(self, ticker, date, period=20):
        hist = self.all_data[ticker].loc[:date]
        if len(hist) < period:
            return False
        return hist.iloc[-1] > hist.rolling(period).mean().iloc[-1]

    def _check_trailing_stop(self, ticker, price):
        if ticker not in self.high_watermarks:
            return False
        return (price / self.high_watermarks[ticker]) - 1 < CONFIG['trailing_stop']

    def _update_watermark(self, ticker, price):
        if ticker not in self.high_watermarks:
            self.high_watermarks[ticker] = price
        else:
            self.high_watermarks[ticker] = max(self.high_watermarks[ticker], price)

    def _get_market_regime(self, date):
        """
        Determine market regime for dynamic satellite allocation
        Returns: 'bull', 'neutral', 'bear'
        """
        if 'SPY' not in self.all_data.columns:
            return 'neutral'
        
        spy = self.all_data['SPY'].loc[:date]
        if len(spy) < 200:
            return 'neutral'
        
        price = spy.iloc[-1]
        ma50 = spy.rolling(50).mean().iloc[-1]
        ma200 = spy.rolling(200).mean().iloc[-1]
        
        # Strong Bull: Price > MA50 > MA200
        if price > ma50 and ma50 > ma200:
            return 'bull'
        # Bear: Price < MA200
        elif price < ma200:
            return 'bear'
        else:
            return 'neutral'

    def _get_leading_sector(self, date, lookback=60):
        """Find the leading sector by 60d return"""
        sector_returns = {}
        
        for ticker in self.tickers:
            if ticker in ['^VIX', 'SPY', 'QQQ', 'IWM', 'TLT', 'GLD', 'UUP', 'SHV']:
                continue
            if ticker not in self.all_data.columns:
                continue
                
            hist = self.all_data[ticker].loc[:date]
            if len(hist) < lookback:
                continue
            
            ret = (hist.iloc[-1] / hist.iloc[-lookback]) - 1
            sector = SECTOR_MAP.get(ticker, 'Other')
            
            if sector not in sector_returns:
                sector_returns[sector] = []
            sector_returns[sector].append(ret)
        
        # Average return per sector
        sector_avg = {s: np.mean(rets) for s, rets in sector_returns.items() if rets}
        
        if not sector_avg:
            return None
        
        return max(sector_avg, key=sector_avg.get)

    def _get_adaptive_vol_cap(self, vix):
        """Adaptive Vol Cap based on VIX"""
        if vix < CONFIG['vix_low_threshold']:
            return CONFIG['vol_cap_relaxed']  # 55% in calm markets
        else:
            return CONFIG['vol_cap_base']  # 40% in stressed markets

    def _get_satellite_allocation(self, regime, vix):
        """Dynamic satellite allocation based on regime"""
        if vix > CONFIG['vix_exit']:
            return 0.0  # Exit all leaders in high VIX
        
        if regime == 'bull':
            return CONFIG['satellite_max']  # 35%
        elif regime == 'bear':
            return CONFIG['satellite_min']  # 0%
        else:
            return CONFIG['satellite_normal']  # 20%

    def _select_core_portfolio(self, date, vix, leading_sector):
        """Core Portfolio with adaptive filters"""
        candidates = []
        vol_cap = self._get_adaptive_vol_cap(vix)
        
        selection_pool = [t for t in self.tickers 
                        if t not in ['SPY', 'QQQ', 'IWM', 'TLT', 'GLD', 'UUP', 'SHV', '^VIX']]
        
        for t in selection_pool:
            if t not in self.all_data.columns:
                continue
            
            hist = self.all_data[t].loc[:date]
            if len(hist) < 200:
                continue
            
            price = hist.iloc[-1]
            vol = self._get_vol(t, date)
            
            # Adaptive Vol Cap
            if vol > vol_cap:
                continue
            
            # MA200 Trend
            ma200 = hist.rolling(200).mean().iloc[-1]
            if price < ma200:
                continue
            
            # Trailing Stop
            if t in self.holdings and self._check_trailing_stop(t, price):
                del self.holdings[t]
                if t in self.high_watermarks:
                    del self.high_watermarks[t]
                continue
            
            # Momentum Decay Check (NEW)
            mom_20d = self._get_momentum_20d(t, date)
            weight_multiplier = 1.0
            if mom_20d < CONFIG['mom_decay_threshold']:
                weight_multiplier = CONFIG['mom_decay_reduction']  # 50% reduction
            
            # 60d Momentum Score
            mom = self._get_momentum(t, date, 60)
            if mom <= 0:
                continue
            
            score = mom / (vol + 0.01)
            candidates.append((t, score, vol, weight_multiplier))
        
        # Sector Limit with Leadership Bonus
        sector_weights = {}
        filtered = []
        
        for ticker, score, vol, mult in candidates:
            sector = SECTOR_MAP.get(ticker, 'Other')
            limit = CONFIG['sector_limit_leader'] if sector == leading_sector else CONFIG['sector_limit_base']
            
            current = sector_weights.get(sector, 0)
            if current < limit:
                filtered.append((ticker, score, vol, mult))
                sector_weights[sector] = current + 0.1
        
        # Sort and pick top 5
        filtered.sort(key=lambda x: x[1], reverse=True)
        top_picks = filtered[:5]
        
        if not top_picks:
            return []
        
        # Risk Parity with Momentum Decay adjustment
        vols = {t: max(v, 0.01) for t, s, v, m in top_picks}
        inv_vols = {t: 1/v for t, v in vols.items()}
        total = sum(inv_vols.values())
        
        result = []
        for t, s, v, mult in top_picks:
            base_weight = (inv_vols[t] / total) * 0.80
            final_weight = base_weight * mult  # Apply decay reduction
            result.append((t, final_weight))
            
            self.holdings[t] = True
            self._update_watermark(t, self.all_data[t].loc[:date].iloc[-1])
        
        return result

    def _select_satellite_portfolio(self, date, vix, satellite_pct):
        """Satellite with dynamic allocation"""
        if satellite_pct <= 0 or vix > CONFIG['vix_exit']:
            return []
        
        # Relaxed vol requirement in satellite (allow high-beta)
        candidates = []
        selection_pool = [t for t in self.tickers 
                        if t not in ['SPY', 'QQQ', 'IWM', 'TLT', 'GLD', 'UUP', 'SHV', '^VIX']]
        
        for t in selection_pool:
            if t not in self.all_data.columns:
                continue
            
            hist = self.all_data[t].loc[:date]
            if len(hist) < 60:
                continue
            
            vol = self._get_vol(t, date)
            mom = self._get_momentum(t, date, 60)
            
            # Leaders = High momentum (>15% 60d) AND above 20MA
            if mom > 0.15 and self._is_above_ma(t, date, 20):
                candidates.append((t, mom, vol))
        
        candidates.sort(key=lambda x: x[1], reverse=True)
        top_leaders = candidates[:2]
        
        if not top_leaders:
            return []
        
        leader_weight = satellite_pct / len(top_leaders)
        
        result = []
        for t, mom, vol in top_leaders:
            # Tiered profit taking
            if t in self.entry_prices:
                gain = (self.all_data[t].loc[:date].iloc[-1] / self.entry_prices[t]) - 1
                if gain > CONFIG['profit_tier_2']:
                    leader_weight *= 0.33
                elif gain > CONFIG['profit_tier_1']:
                    leader_weight *= 0.67
            else:
                self.entry_prices[t] = self.all_data[t].loc[:date].iloc[-1]
            
            result.append((t, leader_weight))
        
        return result

    def run_scenario(self, name, start_date, end_date):
        print(f"\n>>> {name} ({start_date} ~ {end_date})")
        
        self.holdings = {}
        self.entry_prices = {}
        self.high_watermarks = {}
        
        scenario_data = self.all_data.loc[start_date:end_date]
        if scenario_data.empty:
            return None
        
        spy_ret = 0.0
        if 'SPY' in scenario_data.columns:
            spy_ret = (scenario_data['SPY'].iloc[-1] / scenario_data['SPY'].iloc[0]) - 1
        
        dates = pd.date_range(start=start_date, end=end_date, freq='20B')
        portfolio_value = 1.0
        max_value = 1.0
        
        for i in range(len(dates) - 1):
            curr_date = dates[i]
            next_date = dates[i + 1]
            
            # Get VIX
            vix = 20.0
            if '^VIX' in self.all_data.columns:
                vix_hist = self.all_data['^VIX'].loc[:curr_date]
                if not vix_hist.empty:
                    vix = vix_hist.iloc[-1]
            
            # Adaptive parameters
            regime = self._get_market_regime(curr_date)
            leading_sector = self._get_leading_sector(curr_date)
            satellite_pct = self._get_satellite_allocation(regime, vix)
            
            # Select portfolios
            core_picks = self._select_core_portfolio(curr_date, vix, leading_sector)
            sat_picks = self._select_satellite_portfolio(curr_date, vix, satellite_pct)
            
            # Calculate returns
            period_ret = 0.0
            
            for ticker, weight in core_picks:
                t_data = self.all_data[ticker].loc[curr_date:next_date]
                if len(t_data) > 0:
                    r = (t_data.iloc[-1] / t_data.iloc[0]) - 1
                    period_ret += r * weight
            
            for ticker, weight in sat_picks:
                t_data = self.all_data[ticker].loc[curr_date:next_date]
                if len(t_data) > 0:
                    r = (t_data.iloc[-1] / t_data.iloc[0]) - 1
                    period_ret += r * weight
            
            total_invested = sum(w for _, w in core_picks) + sum(w for _, w in sat_picks)
            cash_weight = max(0, 1.0 - total_invested)
            cash_ret = 0.001 * cash_weight
            
            if total_invested == 0:
                period_ret = cash_ret
            else:
                period_ret += cash_ret
            
            if np.isnan(period_ret):
                period_ret = 0.0
            
            portfolio_value *= (1 + period_ret)
            max_value = max(max_value, portfolio_value)
        
        total_ret = portfolio_value - 1
        mdd = (portfolio_value / max_value) - 1 if max_value > 0 else 0
        
        print(f"  Strategy: {total_ret*100:.1f}% | SPY: {spy_ret*100:.1f}% | Diff: {(total_ret-spy_ret)*100:+.1f}%")
        
        return {
            'Scenario': name,
            'Strategy': total_ret,
            'Benchmark': spy_ret,
            'Outperformance': total_ret - spy_ret,
            'MDD': mdd
        }


def main():
    tester = ProBacktesterV36()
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
        if res:
            results.append(res)
    
    with open("backtest_report_v36.txt", "w", encoding="utf-8") as f:
        f.write("=== PRO BACKTEST V36 RESULTS (Adaptive Logic) ===\n")
        f.write("NEW: Adaptive VolCap + MomDecay + Dynamic Satellite + Sector Leadership\n\n")
        
        header = f"{'Scenario':<25} | {'Strategy':>10} | {'Benchmark':>10} | {'Diff':>10} | {'MDD':>8}"
        print("\n" + "=" * 80)
        print(header)
        print("-" * 80)
        f.write(header + "\n")
        f.write("-" * 80 + "\n")
        
        for r in results:
            line = f"{r['Scenario']:<25} | {r['Strategy']*100:>9.1f}% | {r['Benchmark']*100:>9.1f}% | {r['Outperformance']*100:>+9.1f}% | {r['MDD']*100:>7.1f}%"
            print(line)
            f.write(line + "\n")
        
        print("=" * 80)
        f.write("=" * 80 + "\n")
    
    print("\nResults saved to backtest_report_v36.txt")


if __name__ == "__main__":
    main()
