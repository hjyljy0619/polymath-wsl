import os
import sys
import pandas as pd
import numpy as np
import logging
import yaml
from datetime import datetime
from pathlib import Path
from typing import Optional, List

# Standardize path
backend_root = str(Path(__file__).parent.parent.parent.absolute())
if backend_root not in sys.path:
    sys.path.insert(0, backend_root)

# Internal Imports
from polymath.v34_logger import get_logger
from polymath.screener.config import ScreenerConfig, get_default_config
from polymath.screener.utils import normalize_ticker, detect_market
from polymath.screener.processor import process_single_stock
from polymath.screener.data_loader import MarketDataLoader

try:
    from polymath.circuit_breaker_v34 import CircuitBreaker
    from polymath.model_weight_controller import ModelWeightController
    from polymath.crisis_alpha_v34 import CrisisAlphaTrader
    from polymath.trading_rules_v34 import DefenseMomentumTrader
except ImportError:
    pass

logger = get_logger()

class ScreenerEngine:
    def __init__(self, config: Optional[ScreenerConfig] = None):
        self.config = config or get_default_config()
        self.output_dir = os.path.join(backend_root, "polymath", "screen_output")
        os.makedirs(self.output_dir, exist_ok=True)
        self.data_loader = MarketDataLoader()
        self.context = {}

    def _load_config(self):
        # Deprecated: Using ScreenerConfig dataclass now
        return self.config

    def load_tickers(self) -> List[str]:
        """Loads ticker list and normalizes them."""
        try:
            us_path = os.path.join(backend_root, "polymath", "tickers_us_v34.csv")
            kr_path = os.path.join(backend_root, "polymath", "tickers_kr_v34.csv")
            
            us = pd.read_csv(us_path, header=None)[0].tolist()
            kr = pd.read_csv(kr_path, header=None)[0].tolist()
            
            # [P0] Normalize all tickers
            normalized = []
            for t in set(us): normalized.append(normalize_ticker(t, "US"))
            for t in set(kr): normalized.append(normalize_ticker(t, "KR"))
            
            tickers = list(set(normalized))
            print(f"[OK] {len(tickers)} normalized tickers loaded.")
            return tickers
        except Exception as e:
            print(f"[FAIL] Ticker load error: {e}")
            return ['AAPL', 'MSFT', 'NVDA', '005930.KS']

    def calculate_regime_score(self, df_price, df_vol_idx=None, is_kr=False):
        """Calculates Market Regime Score (0~100) based on config settings."""
        try:
            if df_price is None or len(df_price) < 200: 
                return 0, 2, "Data Insufficient (<200d)"
            
            score = 0
            details = []
            
            # 1. Trend Signal (Pydantic-ready)
            ma200 = df_price['Close'].rolling(200).mean().iloc[-1]
            ma200_prev = df_price['Close'].rolling(200).mean().iloc[-21]
            curr = df_price['Close'].iloc[-1]
            
            if curr > ma200:
                score += 30
                details.append("Bull(Price>MA200)")
            if ma200 > ma200_prev:
                score += 20
                details.append("Bull(Slope+)")
                
            # 2. Volatility Signal
            vol_score = 0
            if not is_kr and df_vol_idx is not None and not df_vol_idx.empty:
                vix = df_vol_idx['Close'].iloc[-1]
                # Fail-Closed: If VIX is too high, strictly penalize
                if vix < 20.0: vol_score = 50
                elif vix < 25.0: vol_score = 25
                elif vix > 35.0: score -= 20 # [V10] Extra penalty for extreme volatility
            elif is_kr:
                rets = df_price['Close'].pct_change()
                vol_val = rets.rolling(60).std().iloc[-1] * np.sqrt(252) * 100
                if vol_val < 15.0: vol_score = 50
                elif vol_val < 20.0: vol_score = 25
            
            score += vol_score
            details.append(f"VolScore({vol_score})")
            
            # Regime Code: 0=Bull, 1=Neutral, 2=Bear
            if score >= 80: regime = 0
            elif score >= 50: regime = 1
            else: regime = 2
            
            return score, regime, f"Regime {regime} ({', '.join(details)})"
        except Exception as e:
            logger.error(f"[Regime] Error: {e}")
            return 0, 2, "Regime Error (Fail-Closed Default)"

    def run(self, is_watchlist_mode=False):
        """
        Orchestration logic for the screener.
        P0 Refactored for Stability.
        """
        from polymath.screener.reporting import load_previous_picks, check_system_health # Late import to avoid cycles
        
        # 1. Initialize Tickers & Data
        tickers = self.load_tickers()
        self.data_loader.load_all()
        
        # 2. Market Regime Diagnostic (using yfinance)
        try:
            import yfinance as yf
            df_spy = yf.download("SPY", period="2y", progress=False, auto_adjust=True)
            df_vix = yf.download("^VIX", period="1y", progress=False, auto_adjust=True)
            df_ks = yf.download("^KS11", period="2y", progress=False, auto_adjust=True)
            
            for d in [df_spy, df_vix, df_ks]:
                if isinstance(d.columns, pd.MultiIndex): d.columns = d.columns.get_level_values(0)

            score_us, regime_us, detail_us = self.calculate_regime_score(df_spy, df_vix, is_kr=False)
            score_kr, regime_kr, detail_kr = self.calculate_regime_score(df_ks, None, is_kr=True)
            print(f" [Regime] US: {detail_us} | KR: {detail_kr}")
            
            vix = df_vix['Close'].iloc[-1] if not df_vix.empty else 20.0
            if hasattr(vix, 'item'): vix = vix.item()
        except Exception as e:
            print(f"[!] Regime Diagnostic Error: {e}")
            score_us, regime_us, detail_us = 0, 2, "Error"
            score_kr, regime_kr, detail_kr = 0, 2, "Error"
            vix = 25.0

        ts_full = datetime.now().strftime("%Y%m%d_%H%M")
        
        self.context = {
            'regime_us': regime_us, 'regime_kr': regime_kr,
            'score_us': score_us, 'score_kr': score_kr,
            'vix': vix,
            'prev_picks': load_previous_picks(output_dir=self.output_dir),
            'CONFIG': self.config, # Dataclass instance
            'last_date': datetime.now().strftime('%Y-%m-%d'),
            'data_loader': self.data_loader,
            'bench_us': df_spy, 'bench_kr': df_ks
        }

        # [STAGE 0] Determine Risk Budget
        from polymath.exposure_controller_v34 import ExposureController
        exp_ctrl = ExposureController()
        health_report = check_system_health(output_dir=self.output_dir)
        
        max_exposure = exp_ctrl.determine_exposure(
            port_vol=0.20,
            target_vol=self.config.max_position_size * 5, # Estimate
            regime=regime_us,
            health_status=health_report.get('status', 'PASS')
        )
        print(f" [RiskControl] Final Exposure Budget: {max_exposure*100:.0f}%")

        # 3. Main Processing Loop (Memory-Safe Batch Processing)
        BATCH_SIZE = 50 
        processed_candidates = []
        near_misses = []
        
        full_scan = tickers 
        total_tickers = len(full_scan)
        
        print(f"\n[Phase 1 & 2] Scanning {total_tickers} tickers in batches of {BATCH_SIZE}...")
        
        for batch_idx in range(0, total_tickers, BATCH_SIZE):
            batch_tickers = full_scan[batch_idx : batch_idx + BATCH_SIZE]
            batch_raw_data = []
            
            print(f" [Batch {batch_idx//BATCH_SIZE + 1}] Processing {len(batch_tickers)} tickers...")
            
            # --- Phase 1: Raw Data Collection ---
            for t in batch_tickers:
                try:
                    # [P0] Ticker Normalization
                    nt = normalize_ticker(t)
                    df = yf.download(nt, period="1y", progress=False, auto_adjust=True)
                    if df is None or len(df) < 60: continue
                    if isinstance(df.columns, pd.MultiIndex): df.columns = df.columns.get_level_values(0)
                    
                    # [P0] Config-based Universe Filters
                    last_price = df['Close'].iloc[-1]
                    if hasattr(last_price, 'item'): last_price = last_price.item()
                    avg_vol = df['Volume'].tail(20).mean()
                    
                    is_kr = detect_market(nt) == "KR"
                    min_cap = self.config.min_market_cap_kr if is_kr else self.config.min_market_cap_us
                    
                    # Hard Filters (P1: Layer 1)
                    if is_kr and last_price < 1000: # Penny stocks KR
                        near_misses.append({'ticker': nt, 'Reason': 'Penny Stock (KR)', 'Score': 0})
                        continue
                    if not is_kr and last_price < 1.0: # Penny stocks US
                        near_misses.append({'ticker': nt, 'Reason': 'Penny Stock (US)', 'Score': 0})
                        continue
                        
                    if avg_vol < self.config.min_avg_volume_20d:
                        near_misses.append({'ticker': nt, 'Reason': 'Low Liquidity', 'Score': 0})
                        continue
                    
                    # Feature Engineering (Encapsulated)
                    from polymath.screener.features import add_features_v31, calculate_trend_quality, calculate_relative_strength
                    from polymath.screener.risk_models import calculate_cvar, calculate_mdd
                    
                    df = add_features_v31(df)
                    slope, r2, t_stat = calculate_trend_quality(df, period=40)
                    bench_df = df_ks if is_kr else df_spy
                    rs_data = calculate_relative_strength(df, bench_df, periods=[60])
                    
                    batch_raw_data.append({
                        'ticker': nt, 'df': df,
                        'slope': slope, 'r2': r2, 't_stat': t_stat,
                        'rs_60': rs_data.get(60, 0),
                        'cvar': calculate_cvar(df),
                        'mdd': calculate_mdd(df),
                        'ann_vol': df['Returns'].tail(20).std() * np.sqrt(252),
                        'last_price': last_price,
                        'last_date': df.index[-1].strftime('%Y-%m-%d'),
                        'is_tracked': nt in self.context['prev_picks'],
                        'pred_ret': slope / 100.0,
                        'prob': 0.5 + (r2 * 0.2)
                    })
                except Exception as e:
                    logger.warning(f"[Screener] Error skipping {t}: {e}")
                    continue
            
            # --- Phase 2: Refined Processing ---
            for row in batch_raw_data:
                bench = df_ks if detect_market(row['ticker']) == "KR" else df_spy
                res = process_single_stock(row, bench, self.context)
                if res['status'] == 'candidate':
                    processed_candidates.append(res['data'])
            
            # Memory Cleanup
            del batch_raw_data
            import gc
            gc.collect()

        print(f"\n [Complete] Survivors: {len(processed_candidates)}")
        
        # 5. Phase 3: Z-Score Normalization & Portfolio Optimization
        df_fin = pd.DataFrame(processed_candidates)
        
        if not df_fin.empty:
            from scipy.stats import zscore
            print(" [Scoring] Applying Z-Score Normalization...")
            for col in ['Raw_Trend', 'Raw_Return', 'Raw_Risk']:
                df_fin[col] = pd.to_numeric(df_fin[col], errors='coerce').fillna(0)
                # [Fix] Handle numpy array from zscore (no .fillna method)
                z_vals = zscore(df_fin[col], nan_policy='omit')
                z_vals = np.clip(z_vals, -3, 3)
                df_fin[f'Z_{col}'] = np.nan_to_num(z_vals, nan=0.0)
            
            # Final Score Logic
            df_fin['Total_Score'] = 50 + (df_fin['Z_Raw_Trend'] * 15 + df_fin['Z_Raw_Return'] * 15 - df_fin['Z_Raw_Risk'] * 10)
            df_fin['Total_Score'] = df_fin['Total_Score'].clip(0, 100)
            df_fin['Grand_Score'] = df_fin['Total_Score']
            
            # [RESTORED] Portfolio Manager Integration
            from polymath.portfolio_manager_v34 import PortfolioManager
            # [Fix] ScreenerConfig is a dataclass, not a dict. pm_settings is not in schema, using default.
            target_vol = 0.20 
            pm = PortfolioManager(target_vol=target_vol)
            
            # Optimize for Top 7
            print(" [Portfolio] Optimizing for Top 7 Diversified Picks...")
            df_top7, pm_meta = pm.optimize(df_fin, max_stocks=7, exposure_cap=max_exposure)
            
            # [RESTORED] Final Weight Scaling by Exposure
            if not df_top7.empty:
                df_top7['Weight'] = df_top7['Weight'] * max_exposure * 100
                df_fin = df_top7 # Use optimized list as main result
            else:
                df_fin = pd.DataFrame() # optimizing failed or empty

        # [RESTORED] Cash Parking Logic (The "Safe Haven" Filler)
        # If < 7 stocks or total weight < 100%, fill remainder with Cash/Bond ETF
        stock_w_sum = df_fin['Weight'].sum() if not df_fin.empty else 0.0
        cash_needed = 100.0 - stock_w_sum
        
        if cash_needed > 1.0: # If more than 1% cash needed
            print(f" [Cash Parking] Allocating {cash_needed:.1f}% to Safe Assets...")
            # Detect dominant market (US vs KR) to choose safe asset
            us_cnt = sum(1 for t in df_fin['ticker'] if ".KS" not in t and ".KQ" not in t) if not df_fin.empty else 0
            kr_cnt = len(df_fin) - us_cnt if not df_fin.empty else 0
            
            if kr_cnt > us_cnt:
                safe_ticker = "130730.KS" # KOSEF Short Term Funds
                safe_name = "Cash (KOSEF Short Term)"
            else:
                safe_ticker = "SHV" # iShares Short Treasury
                safe_name = "Cash (US Treasury)"
                
            cash_row = {
                'ticker': safe_ticker,
                'Total_Score': 0,
                'Weight': cash_needed,
                'Investment_Point': safe_name,
                'Reason': 'Risk Control / Cash Parking',
                'Type': 'Cash',
                'Regime': 0,
                'Stock_Regime': 0,
                'Date': datetime.now().strftime('%Y-%m-%d')
            }
            df_cash = pd.DataFrame([cash_row])
            df_fin = pd.concat([df_fin, df_cash], ignore_index=True)

        # 6. Reporting & Watchlist Fallback
        report_name = f"SuperScreener_v34_ProAI_{ts_full}.xlsx"
        report_path = os.path.join(self.output_dir, report_name)
        
        # [Fallback] If empty (should trigger cash parking above, but just in case)
        if df_fin.empty and near_misses:
            print("\n [Fallback] No candidates found. Generating Watchlist from near-misses...")
            df_fin = pd.DataFrame(near_misses)
            df_fin['Weight'] = 0.0
            df_fin['Investment_Point'] = "[Watchlist] Near-miss candidate"
            is_watchlist_mode = True

        with pd.ExcelWriter(report_path, engine='openpyxl') as writer:
            if not df_fin.empty:
                df_top = df_fin.head(7).copy()
                df_top.to_excel(writer, sheet_name='Top_Picks', index=False)
                df_fin.to_excel(writer, sheet_name='All_Results', index=False)
            
            summary_df = pd.DataFrame([
                {'Category': 'System', 'Item': 'Exposure', 'Value': f"{max_exposure*100}%"},
                {'Category': 'Regime', 'Item': 'US_Status', 'Value': detail_us},
                {'Category': 'Regime', 'Item': 'KR_Status', 'Value': detail_kr},
                {'Category': 'Risk', 'Item': 'VIX', 'Value': f"{vix:.1f}"},
                {'Category': 'Diagnostic', 'Item': 'Scan_Depth', 'Value': len(full_scan)},
                {'Category': 'Diagnostic', 'Item': 'Candidates_Found', 'Value': len(processed_candidates)}
            ])
            summary_df.to_excel(writer, sheet_name='Portfolio_Summary', index=False)
            
        print(f"\n[OK] Main Report Saved: {report_path}")
        
        # Verify Sheet Existence
        try:
            xls = pd.ExcelFile(report_path)
            print(f" [V] Verified Sheets: {xls.sheet_names}")
        except Exception as e:
            print(f" [!] Verification Failed: {e}")

        # [4] Launch AI Deep Dive (Original Pattern)
        # This generates 3 additional files: AI_DeepDive_...{json, html, xlsx}
        # and appends 'AI_Report', 'AI_One_Pick' sheets to the original Excel.
        try:
            from polymath.ai_analysis_runner import run_ai_analysis
            print("\n [AI Module] Launching Deep Dive Analyst...")
            run_ai_analysis()
        except ImportError:
            print("[Warning] ai_analysis_runner.py not found. Skipping AI analysis.")
        except Exception as e:
            print(f"[Error] AI Analysis failed: {e}")

        logger.info(f"Screener Engine complete. Output dir: {self.output_dir}")
        return True

if __name__ == "__main__":
    engine = ScreenerEngine()
    engine.run()
