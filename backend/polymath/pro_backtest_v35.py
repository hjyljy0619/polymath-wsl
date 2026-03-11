"""
PRO BACKTEST V35 - Defensive Logic
===================================
Core Portfolio (80%): 5 Safety Filters
Satellite Portfolio (20%): Leader Management
"""

import pandas as pd
import numpy as np
import yfinance as yf
from datetime import datetime, timedelta
import warnings
import json
import os

warnings.filterwarnings("ignore")

# ============================================
# LOAD CONFIGURATION FROM deployment_config.json
# ============================================

def _load_deployment_config():
    """Load config from deployment_config.json with fallback defaults"""
    config_path = os.path.join(os.path.dirname(__file__), 'deployment_config.json')
    
    defaults = {
        'vol_cap': 0.40,
        'sector_limit': 0.40,
        'trailing_stop': -0.15,
        'min_eps': 0,
        'max_debt_equity': 1.5,
        'satellite_pct': 0.20,
        'leader_vol_min': 0.35,
        'vix_exit': 30,
        'profit_tier_1': 0.30,
        'profit_tier_2': 0.60,
        'target_port_vol': 0.15,
        # From regime_rules
        'caution_max_exposure': 0.75,
        'caution_min_score': 65,
        'risk_off_max_exposure': 0.55,
        'risk_off_min_score': 75,
        # From defense_ratios
        'caution_stocks_ratio': 0.5,
        'risk_off_stocks_ratio': 0.3,
    }
    
    try:
        with open(config_path, 'r', encoding='utf-8') as f:
            dc = json.load(f)
        
        # Map values from deployment_config.json
        regime_rules = dc.get('regime_rules', {})
        defense = dc.get('v37_defense_bucket', {}).get('defense_ratios', {})
        v36 = dc.get('v36_adaptive', {})
        
        # Regime Rules
        if 'CAUTION' in regime_rules:
            defaults['caution_max_exposure'] = regime_rules['CAUTION'].get('max_exposure', 0.75)
            defaults['caution_min_score'] = regime_rules['CAUTION'].get('min_score', 65)
        if 'RISK_OFF' in regime_rules:
            defaults['risk_off_max_exposure'] = regime_rules['RISK_OFF'].get('max_exposure', 0.55)
            defaults['risk_off_min_score'] = regime_rules['RISK_OFF'].get('min_score', 75)
        
        # Defense Ratios
        if 'CAUTION' in defense:
            defaults['caution_stocks_ratio'] = defense['CAUTION'].get('stocks', 0.5)
        if 'RISK_OFF' in defense:
            defaults['risk_off_stocks_ratio'] = defense['RISK_OFF'].get('stocks', 0.3)
        
        # Adaptive filters
        if 'adaptive_vol_cap' in v36:
            defaults['vol_cap'] = v36['adaptive_vol_cap'].get('base_cap', 0.40)
        
        print(f"[Backtest] Loaded config from {config_path}")
        print(f"  CAUTION: exposure={defaults['caution_max_exposure']}, stocks={defaults['caution_stocks_ratio']}")
        print(f"  RISK_OFF: exposure={defaults['risk_off_max_exposure']}, stocks={defaults['risk_off_stocks_ratio']}")
        
    except Exception as e:
        print(f"[Backtest] Using defaults (config load failed: {e})")
    
    return defaults

CONFIG = _load_deployment_config()

# Sector Mapping (Simplified)
SECTOR_MAP = {
    # Technology
    'AAPL': 'Tech', 'MSFT': 'Tech', 'NVDA': 'Tech', 'GOOGL': 'Tech', 
    'META': 'Tech', 'AMZN': 'Tech', 'AMD': 'Tech', 'AVGO': 'Tech',
    'QCOM': 'Tech', 'TXN': 'Tech', 'TSLA': 'Tech', 'CRM': 'Tech',
    
    # Finance
    'JPM': 'Finance', 'BAC': 'Finance', 'V': 'Finance', 'MA': 'Finance',
    'GS': 'Finance', 'MS': 'Finance', 'BRK.B': 'Finance',
    
    # Healthcare
    'UNH': 'Health', 'LLY': 'Health', 'JNJ': 'Health', 'MRK': 'Health',
    'PFE': 'Health', 'ABBV': 'Health',
    
    # Energy
    'XOM': 'Energy', 'CVX': 'Energy', 'COP': 'Energy',
    
    # Consumer Staples
    'PG': 'Staples', 'KO': 'Staples', 'PEP': 'Staples', 
    'COST': 'Staples', 'WMT': 'Staples',
    
    # ETFs / Safe Haven
    'SPY': 'ETF', 'QQQ': 'ETF', 'IWM': 'ETF',
    'TLT': 'Safe', 'GLD': 'Safe', 'UUP': 'Safe', 'SHV': 'Safe',
}

class ProBacktesterV35:
    def __init__(self):
        # Universe: High Quality US Stocks
        self.tickers = [
            # Market ETFs
            'SPY', 'QQQ', 'IWM',
            # Tech
            'AAPL', 'MSFT', 'NVDA', 'GOOGL', 'AMZN', 'META', 'TSLA',
            'AMD', 'AVGO', 'QCOM', 'TXN', 'CRM',
            # Finance
            'JPM', 'BAC', 'V', 'MA', 'GS',
            # Health
            'UNH', 'LLY', 'JNJ', 'MRK', 'PFE', 'ABBV',
            # Energy
            'XOM', 'CVX',
            # Staples
            'PG', 'KO', 'PEP', 'COST', 'WMT',
            # Safe Haven
            'TLT', 'GLD', 'UUP', 'SHV',
            # VIX for signals
            '^VIX'
        ]
        self.all_data = None
        self.holdings = {}  # Track holdings for trailing stop
        self.entry_prices = {}  # Track entry for profit taking
        self.high_watermarks = {}  # Track high for trailing stop
    
    def _detect_regime(self, vix):
        """
        Detect market regime based on VIX
        Returns: (regime_name, stocks_ratio, defense_ratio)
        """
        if vix >= 35:
            return ('CRISIS', 0.0, 1.0)
        elif vix >= 23:
            return ('RISK_OFF', CONFIG.get('risk_off_stocks_ratio', 0.3), 
                    1.0 - CONFIG.get('risk_off_stocks_ratio', 0.3))
        elif vix >= 18:
            return ('CAUTION', CONFIG.get('caution_stocks_ratio', 0.5),
                    1.0 - CONFIG.get('caution_stocks_ratio', 0.5))
        else:
            return ('RISK_ON', 0.8, 0.2)
        
    def fetch_data(self):
        print(f"Fetching data for {len(self.tickers)} tickers...")
        start_date = "2007-01-01"
        end_date = datetime.now().strftime("%Y-%m-%d")
        
        try:
            data = yf.download(self.tickers, start=start_date, end=end_date, 
                             progress=False, auto_adjust=True)
            if isinstance(data.columns, pd.MultiIndex):
                self.all_data = data['Close']
            else:
                self.all_data = data
            print(f"  Data loaded: {len(self.all_data)} rows")
        except Exception as e:
            print(f"Error: {e}")
            self.all_data = pd.DataFrame()

    def _calculate_volatility(self, ticker, date, lookback=60):
        """Annualized volatility"""
        hist = self.all_data[ticker].loc[:date]
        if len(hist) < lookback:
            return 1.0  # High default = exclude
        
        daily_ret = hist.pct_change().tail(lookback)
        return daily_ret.std() * np.sqrt(252)

    def _get_momentum_score(self, ticker, date, period=60):
        """Return over period"""
        hist = self.all_data[ticker].loc[:date]
        if len(hist) < period:
            return -999
        return (hist.iloc[-1] / hist.iloc[-period]) - 1

    def _is_above_ma(self, ticker, date, period=20):
        """Check if price > MA"""
        hist = self.all_data[ticker].loc[:date]
        if len(hist) < period:
            return False
        ma = hist.rolling(period).mean().iloc[-1]
        return hist.iloc[-1] > ma

    def _check_trailing_stop(self, ticker, curr_price):
        """Check if trailing stop triggered"""
        if ticker not in self.high_watermarks:
            return False
        
        high = self.high_watermarks[ticker]
        drawdown = (curr_price / high) - 1
        return drawdown < CONFIG['trailing_stop']

    def _update_high_watermark(self, ticker, price):
        """Update high watermark for trailing stop"""
        if ticker not in self.high_watermarks:
            self.high_watermarks[ticker] = price
        else:
            self.high_watermarks[ticker] = max(self.high_watermarks[ticker], price)

    def _apply_sector_limit(self, candidates, max_pct=0.40):
        """Limit sector concentration"""
        sector_weights = {}
        filtered = []
        
        for ticker, score, vol in candidates:
            sector = SECTOR_MAP.get(ticker, 'Other')
            current_sector_weight = sector_weights.get(sector, 0)
            
            if current_sector_weight < max_pct:
                filtered.append((ticker, score, vol))
                # Assume equal weight for now
                sector_weights[sector] = current_sector_weight + (1 / len(candidates))
        
        return filtered

    def _calculate_risk_parity_weights(self, tickers, date):
        """Weight inversely proportional to volatility"""
        vols = {}
        for t in tickers:
            vol = self._calculate_volatility(t, date)
            vols[t] = vol if vol > 0.01 else 0.01
        
        # Inverse volatility
        inv_vols = {t: 1/v for t, v in vols.items()}
        total_inv = sum(inv_vols.values())
        
        weights = {t: iv/total_inv for t, iv in inv_vols.items()}
        return weights

    def _select_core_portfolio(self, date, vix):
        """
        Core Portfolio (80%): Apply all 5 safety filters
        Returns: list of (ticker, weight)
        """
        candidates = []
        
        # Exclude ETFs and Safe Havens from core selection
        selection_pool = [t for t in self.tickers 
                        if t not in ['SPY', 'QQQ', 'IWM', 'TLT', 'GLD', 'UUP', 'SHV', '^VIX']]
        
        for t in selection_pool:
            if t not in self.all_data.columns:
                continue
                
            hist = self.all_data[t].loc[:date]
            if len(hist) < 200:
                continue
            
            price = hist.iloc[-1]
            
            # Filter 1: Volatility Cap
            vol = self._calculate_volatility(t, date)
            if vol > CONFIG['vol_cap']:
                continue  # Skip high-vol stocks
            
            # Filter 2: Must be in uptrend (Price > MA200)
            ma200 = hist.rolling(200).mean().iloc[-1]
            if price < ma200:
                continue
            
            # Filter 3: Check Trailing Stop (if holding)
            if t in self.holdings:
                if self._check_trailing_stop(t, price):
                    del self.holdings[t]  # Exit position
                    if t in self.high_watermarks:
                        del self.high_watermarks[t]
                    continue
            
            # Filter 4: Momentum Score
            mom = self._get_momentum_score(t, date, 60)
            if mom <= 0:
                continue
            
            # Score = Momentum / Volatility (Risk-adjusted return)
            score = mom / (vol + 0.01)
            candidates.append((t, score, vol))
        
        # Filter 5: Sector Limit
        candidates = self._apply_sector_limit(candidates, CONFIG['sector_limit'])
        
        # Sort by score, pick top 5
        candidates.sort(key=lambda x: x[1], reverse=True)
        top_picks = [x[0] for x in candidates[:5]]
        
        # Apply Risk Parity Weighting
        if top_picks:
            weights = self._calculate_risk_parity_weights(top_picks, date)
            # Scale to 80% (core allocation)
            scaled = [(t, w * 0.80) for t, w in weights.items()]
            
            # Update holdings and watermarks
            for t in top_picks:
                self.holdings[t] = True
                self._update_high_watermark(t, self.all_data[t].loc[:date].iloc[-1])
            
            return scaled
        
        return []

    def _select_satellite_portfolio(self, date, vix):
        """
        Satellite Portfolio (20%): High-beta leaders with special rules
        Returns: list of (ticker, weight)
        """
        # Exit if VIX too high
        if vix > CONFIG['vix_exit']:
            return []
        
        candidates = []
        
        # Look for high-momentum, high-volatility stocks
        selection_pool = [t for t in self.tickers 
                        if t not in ['SPY', 'QQQ', 'IWM', 'TLT', 'GLD', 'UUP', 'SHV', '^VIX']]
        
        for t in selection_pool:
            if t not in self.all_data.columns:
                continue
                
            hist = self.all_data[t].loc[:date]
            if len(hist) < 60:
                continue
            
            vol = self._calculate_volatility(t, date)
            mom = self._get_momentum_score(t, date, 60)
            
            # Leader = High momentum AND High volatility
            if vol >= CONFIG['leader_vol_min'] and mom > 0.10:  # > 10% 60d return
                # Trend confirmation: must be above 20MA
                if self._is_above_ma(t, date, 20):
                    candidates.append((t, mom, vol))
        
        # Sort by momentum, pick top 2 leaders
        candidates.sort(key=lambda x: x[1], reverse=True)
        top_leaders = candidates[:2]
        
        if not top_leaders:
            return []
        
        # Equal weight within satellite allocation
        leader_weight = 0.20 / len(top_leaders)
        
        # Apply partial profit taking (simulation - reduce weight if up big)
        result = []
        for t, mom, vol in top_leaders:
            if t in self.entry_prices:
                entry = self.entry_prices[t]
                curr = self.all_data[t].loc[:date].iloc[-1]
                gain = (curr / entry) - 1
                
                # Tiered profit taking
                if gain > CONFIG['profit_tier_2']:
                    leader_weight *= 0.33  # Only 1/3 remaining
                elif gain > CONFIG['profit_tier_1']:
                    leader_weight *= 0.67  # 2/3 remaining
            else:
                # New entry - record price
                self.entry_prices[t] = self.all_data[t].loc[:date].iloc[-1]
            
            result.append((t, leader_weight))
        
        return result

    def run_scenario(self, name, start_date, end_date):
        print(f"\n>>> {name} ({start_date} ~ {end_date})")
        
        # Reset state
        self.holdings = {}
        self.entry_prices = {}
        self.high_watermarks = {}
        
        # Data
        scenario_data = self.all_data.loc[start_date:end_date]
        if scenario_data.empty:
            return None
        
        # Benchmark
        spy_ret = 0.0
        if 'SPY' in scenario_data.columns:
            spy_ret = (scenario_data['SPY'].iloc[-1] / scenario_data['SPY'].iloc[0]) - 1
        
        # Rebalance every 20 business days
        dates = pd.date_range(start=start_date, end=end_date, freq='20B')
        portfolio_value = 1.0
        max_value = 1.0
        
        core_returns = []
        sat_returns = []
        
        for i in range(len(dates) - 1):
            curr_date = dates[i]
            next_date = dates[i + 1]
            
            # Get VIX
            vix = 20.0
            if '^VIX' in self.all_data.columns:
                vix_hist = self.all_data['^VIX'].loc[:curr_date]
                if not vix_hist.empty:
                    vix = vix_hist.iloc[-1]
            
            # [NEW] Detect regime and get allocation ratios
            regime, stocks_ratio, defense_ratio = self._detect_regime(vix)
            
            # Select portfolios with regime-adjusted weights
            core_picks = self._select_core_portfolio(curr_date, vix)
            sat_picks = self._select_satellite_portfolio(curr_date, vix)
            
            # [NEW] Scale stock picks by regime stock ratio
            scaled_core = [(t, w * stocks_ratio / 0.8) for t, w in core_picks]  # Rescale from 80%
            scaled_sat = [(t, w * stocks_ratio / 0.2) for t, w in sat_picks] if stocks_ratio > 0.3 else []
            
            # [NEW] Select safe haven for defense portion
            safe_haven_picks = []
            extra_cash_from_defense = 0.0  # Track cash allocation from defense
            
            if defense_ratio > 0.1:
                # Pick best performing safe haven (TLT, GLD, UUP, SHV)
                safe_assets = ['TLT', 'GLD', 'UUP', 'SHV']
                safe_returns = {}
                for sa in safe_assets:
                    if sa in self.all_data.columns:
                        mom = self._get_momentum_score(sa, curr_date, 20)
                        safe_returns[sa] = mom
                
                # [IMPROVED] Allocate defense: prefer cash when all safe assets falling
                if safe_returns:
                    best_safe = max(safe_returns, key=safe_returns.get)
                    
                    # Count how many safe assets have positive momentum
                    positive_count = sum(1 for v in safe_returns.values() if v > 0)
                    
                    if positive_count >= 2:
                        # Multiple assets rising - allocate 60% to best, 40% cash
                        safe_haven_picks = [(best_safe, defense_ratio * 0.6)]
                        extra_cash_from_defense = defense_ratio * 0.4
                    elif positive_count == 1:
                        # Only one asset rising - be more cautious, 40% to asset, 60% cash
                        safe_haven_picks = [(best_safe, defense_ratio * 0.4)]
                        extra_cash_from_defense = defense_ratio * 0.6
                    else:
                        # ALL safe assets falling (like 2022) - 100% cash
                        extra_cash_from_defense = defense_ratio  # 100% cash
            
            # Calculate returns
            period_ret = 0.0
            
            # Core returns (scaled by regime)
            for ticker, weight in scaled_core:
                t_data = self.all_data[ticker].loc[curr_date:next_date]
                if len(t_data) > 0:
                    r = (t_data.iloc[-1] / t_data.iloc[0]) - 1
                    period_ret += r * weight
            
            # Satellite returns
            for ticker, weight in scaled_sat:
                t_data = self.all_data[ticker].loc[curr_date:next_date]
                if len(t_data) > 0:
                    r = (t_data.iloc[-1] / t_data.iloc[0]) - 1
                    period_ret += r * weight
            
            # [NEW] Safe haven returns
            for ticker, weight in safe_haven_picks:
                t_data = self.all_data[ticker].loc[curr_date:next_date]
                if len(t_data) > 0:
                    r = (t_data.iloc[-1] / t_data.iloc[0]) - 1
                    period_ret += r * weight
            
            # Cash (remaining allocation)
            total_invested = (sum(w for _, w in scaled_core) + 
                             sum(w for _, w in scaled_sat) + 
                             sum(w for _, w in safe_haven_picks))
            cash_weight = max(0, 1.0 - total_invested)  # Ensure non-negative
            cash_ret = 0.001 * cash_weight  # ~0.1%/month for cash
            
            # If no investments, period_ret is just cash return (avoid NaN)
            if total_invested == 0:
                period_ret = cash_ret
            else:
                period_ret += cash_ret
            
            # Handle NaN (shouldn't happen, but safety net)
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
    tester = ProBacktesterV35()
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
    
    # Summary
    with open("backtest_report_v35.txt", "w", encoding="utf-8") as f:
        f.write("=== PRO BACKTEST V35 RESULTS (Defensive Logic) ===\n")
        f.write("Core (80%): VolCap + SectorLimit + TrailingStop + RiskParity\n")
        f.write("Satellite (20%): Leader Momentum + VIX Exit + Trend Filter\n\n")
        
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
    
    print("\nResults saved to backtest_report_v35.txt")


if __name__ == "__main__":
    main()
