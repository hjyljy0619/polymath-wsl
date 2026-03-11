import pandas as pd
import numpy as np
import yfinance as yf
from datetime import datetime, timedelta

class UnifiedBacktester:
    def __init__(self):
        # Balanced Pool: Market, Growth, Defense
        # Balanced Pool: Market, Growth, Defense + Safe Havens
        self.tickers = ['SPY', 'QQQ', 'AAPL', 'MSFT', 'NVDA', 'TLT', 'GLD', 'UUP', 'SHV', '^VIX']
        self.safe_havens = ['GLD', 'UUP', 'TLT', 'SHV']
        self.data_cache = {}
        
        # [P1-2] 실측 비용 캐시 (trade_logger에서 로드)
        self._real_cost_bps = None
    
    def _get_real_cost_bps(self) -> float:
        """
        [P1-2] trade_logger에서 실측 비용 로드
        
        Returns:
            float: 일 평균 비용 (bps) - 없으면 기본값 5bps
        """
        if self._real_cost_bps is not None:
            return self._real_cost_bps
        
        try:
            from trade_logger import get_cost_summary
            summary = get_cost_summary(days=60)
            
            if summary.get('trade_count', 0) > 10:
                # 충분한 데이터 있음 - 실측값 사용
                avg_cost = summary.get('avg_total_cost_bps', 10.0)
                self._real_cost_bps = avg_cost / 20  # 월→일 변환 (대략 20거래일)
                print(f"[Backtest] Using real cost from trade_logger: {self._real_cost_bps:.2f} bps/day")
            else:
                # 데이터 부족 - 보수적 기본값
                self._real_cost_bps = 5.0  # 일 5bps (연 ~12.6%)
                
        except Exception:
            # trade_logger 없음 - 기본값
            self._real_cost_bps = 5.0
        
        return self._real_cost_bps

    def fetch_data(self, start_date, end_date):
        print(f"Fetching data from {start_date} to {end_date}...")
        for t in self.tickers:
            try:
                # Extension for 200days lookback
                fetch_start = pd.to_datetime(start_date) - timedelta(days=365)
                df = yf.download(t, start=fetch_start, end=end_date, progress=False, auto_adjust=True)
                if isinstance(df.columns, pd.MultiIndex):
                    df.columns = df.columns.get_level_values(0)
                self.data_cache[t] = df
            except Exception as e:
                print(f"Error fetching {t}: {e}")

    def run_scenario(self, name, start_date, end_date):
        """
        [v42] 표준 BacktestResult 반환하도록 개선
        """
        print(f"\n>>> Running Scenario: {name} ({start_date} ~ {end_date})")
        
        # Data fetch
        self.data_cache = {}
        self.fetch_data(start_date, end_date)
        
        # SPY Benchmark
        spy_ret = 0.0
        if 'SPY' in self.data_cache:
            spy_df = self.data_cache['SPY'].loc[start_date:end_date]
            if not spy_df.empty:
                spy_ret = (spy_df['Close'].iloc[-1] / spy_df['Close'].iloc[0]) - 1
        
        # Strategy Simulation with Equity Curve Tracking
        dates = pd.date_range(start=start_date, end=end_date, freq='20B')
        portfolio_value = 1.0
        equity_curve = [1.0]
        monthly_returns = []
        
        for i in range(len(dates)-1):
            curr_date = dates[i]
            next_date = dates[i+1]
            
            # [CRISIS GATE] VIX Ladder Exposure & Regime Cap
            exposure_cap = 1.0
            
            # (A) Check Bear Regime (SPY < MA200)
            if 'SPY' in self.data_cache:
                spy_cl = self.data_cache['SPY']['Close'].loc[:curr_date]
                if len(spy_cl) > 200:
                    ma200 = spy_cl.rolling(200).mean().iloc[-1]
                    if spy_cl.iloc[-1] < ma200:
                        exposure_cap = 0.5
            
            # (B) VIX Ladder
            current_vix = 20.0
            if '^VIX' in self.data_cache:
                vix_df = self.data_cache['^VIX'].loc[:curr_date]
                if not vix_df.empty:
                    current_vix = vix_df['Close'].iloc[-1]
            
            if current_vix > 45:
                exposure_cap = min(exposure_cap, 0.05)
            elif current_vix > 35:
                exposure_cap = min(exposure_cap, 0.15)
            elif current_vix > 25:
                exposure_cap = min(exposure_cap, 0.30)
            
            # Select and calculate returns
            selected_tickers = self._select_tickers(curr_date)
            stock_ret = 0.0
            
            if selected_tickers:
                rets = []
                for t in selected_tickers:
                    if t in self.data_cache:
                        period_df = self.data_cache[t].loc[curr_date:next_date]
                        if len(period_df) > 1:
                            r = (period_df['Close'].iloc[-1] / period_df['Close'].iloc[0]) - 1
                            rets.append(r)
                if rets:
                    stock_ret = np.mean(rets)
            
            cash_ret = 0.001
            final_exposure = exposure_cap if selected_tickers else 0.0
            period_ret = (stock_ret * final_exposure) + (cash_ret * (1 - final_exposure))
            
            # [P1-2] 실거래 비용 피드백 (trade_logger에서 가져온 슬리피지/수수료)
            # [P2] Survivor Bias 페널티 (무료 데이터 보정)
            real_cost_bps = self._get_real_cost_bps()  # 실측 비용
            survivor_penalty_bps = 4.0  # 연 1% ≈ 일 4bps 페널티
            
            daily_penalty = (real_cost_bps + survivor_penalty_bps) / 10000
            period_ret -= daily_penalty
            
            portfolio_value *= (1 + period_ret)
            equity_curve.append(portfolio_value)
            monthly_returns.append(period_ret)
        
        total_ret = portfolio_value - 1
        
        # === [v42] Calculate Standard Metrics ===
        equity_series = pd.Series(equity_curve)
        returns_series = pd.Series(monthly_returns) if monthly_returns else pd.Series([0.0])
        
        # MDD & Recovery
        rolling_max = equity_series.cummax()
        drawdown = (equity_series - rolling_max) / rolling_max
        mdd = abs(drawdown.min()) if len(drawdown) > 0 else 0.0
        
        # Recovery days (simplified)
        recovery_days = 0
        if mdd > 0.01:
            mdd_idx = drawdown.idxmin()
            recovery_section = equity_series.loc[mdd_idx:]
            peak_before = rolling_max.loc[mdd_idx]
            recovered = recovery_section >= peak_before
            if recovered.any():
                recovery_days = recovered.idxmax() - mdd_idx
        
        # Sharpe (annualized from monthly)
        if len(returns_series) > 1 and returns_series.std() > 0:
            sharpe = (returns_series.mean() / returns_series.std()) * np.sqrt(12)
        else:
            sharpe = 0.0
        
        # CVaR (5%)
        if len(returns_series) > 3:
            var_threshold = returns_series.quantile(0.05)
            tail = returns_series[returns_series <= var_threshold]
            cvar_5 = abs(tail.mean()) if len(tail) > 0 else 0.03
        else:
            cvar_5 = 0.03
        
        # Worst month
        worst_month = abs(returns_series.min()) if len(returns_series) > 0 else 0.0
        
        print(f"[{name}] Strategy: {total_ret*100:.2f}% | MDD: {mdd*100:.1f}% | Sharpe: {sharpe:.2f}")
        
        # Return standard BacktestResult dict (compatible with dataclass)
        return {
            'total_return': total_ret,
            'mdd': mdd,
            'sharpe': sharpe,
            'cvar_5': cvar_5,
            'worst_month': worst_month,
            'turnover': 0.5,  # 월간 리밸런싱 가정
            'avg_progress_rate': 0.5,
            'recovery_days': int(recovery_days),
            'fitness': 0.0,  # EvolutionEngine에서 계산
            'scenario_name': name,
            'period': f"{start_date} ~ {end_date}",
            'benchmark_return': spy_ret,
            # Legacy keys for backward compatibility
            'Scenario': name,
            'Period': f"{start_date} ~ {end_date}",
            'Strategy': total_ret,
            'Benchmark': spy_ret,
            'Outperformance': total_ret - spy_ret
        }

    def _select_tickers(self, date):
        # V34 Logic: 60-day Momentum Score
        # Hard Gate: 60-day return > 0
        score_board = []
        
        # [FIX] Do NOT select Safe Havens as "Growth Stocks"
        # Only select actual growth stocks from the pool
        growth_pool = ['SPY', 'QQQ', 'AAPL', 'MSFT', 'NVDA']
        
        for t in growth_pool:
            if t not in self.data_cache: continue

            df = self.data_cache[t]
            # Get data up to date
            hist = df.loc[:date]
            if len(hist) < 60:
                continue
            
            close = hist['Close']
            ret_60d = (close.iloc[-1] / close.iloc[-60]) - 1
            
            # V34 Pro Logic:
            # Score = ret_60d * 100
            # Gate: ret_60d > 0
            
            if ret_60d > 0:
                score_board.append((t, ret_60d))
        
        # Sort by Score (Desc)
        score_board.sort(key=lambda x: x[1], reverse=True)
        
        # Pick Top 2
        top_picks = [x[0] for x in score_board[:2]]
        return top_picks

    def _select_safe_haven(self, date):
        # [DEPRECATED] Now handled by VIX Gate -> SHV
        pass

def main():
    backtester = UnifiedBacktester()
    results = []
    
    scenarios = [
        # Bear Markets (Crash)
        ("2008 Financial Crisis", "2008-01-01", "2009-03-01"),
        ("2020 Covid Crash", "2020-02-01", "2020-04-01"), # Short & Deep
        ("2022 Inflation Bear", "2022-01-01", "2022-12-31"),
        
        # Corrections (Mild)
        ("2011 Euro Crisis", "2011-05-01", "2011-10-01"),
        ("2015 Sideways", "2015-01-01", "2016-01-01"),
        ("2018 Trade War", "2018-09-01", "2018-12-31"),

        # Bull Markets (Rally)
        ("2013 Great Rally", "2013-01-01", "2014-01-01"),
        ("2017 Perfect Bull", "2017-01-01", "2018-01-01"),
        ("2020 Recovery", "2020-04-01", "2021-01-01"),
        ("2023 AI Rally", "2023-01-01", "2024-01-01"),
    ]
    
    print("=== UNIFIED HISTORICAL BACKTEST (V34 Logic) ===")
    print("Ticker Pool: SPY, QQQ, AAPL, MSFT, NVDA, TLT, GLD")
    
    for name, start, end in scenarios:
        res = backtester.run_scenario(name, start, end)
        results.append(res)
    
    print("\n=== FINAL SUMMARY ===")
    print(f"{'Scenario':<25} | {'Period':<25} | {'Strategy':>10} | {'Benchmark':>10} | {'Diff':>10}")
    print("-" * 90)
    for r in results:
        print(f"{r['Scenario']:<25} | {r['Period']:<25} | {r['Strategy']*100:>9.1f}% | {r['Benchmark']*100:>9.1f}% | {r['Outperformance']*100:>9.1f}%")

if __name__ == "__main__":
    main()
