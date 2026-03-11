
import pandas as pd
import numpy as np
import yfinance as yf
import traceback

class PortfolioManager:
    def __init__(self, target_vol=0.20, corr_threshold=0.70, max_sector_exposure=0.40, downside_corr_threshold=0.80):  # [FIX] 0.85 -> 0.70 통일
        self.target_vol = target_vol # Annualized Target Volatility (20%)
        self.corr_threshold = corr_threshold
        self.downside_corr_threshold = downside_corr_threshold  # [NEW] 하락일 상관 임계값
        self.max_sector_exposure = max_sector_exposure # Max 40% per sector

    def get_correlation_matrix(self, tickers):
        # Fetch 60d history for correlation
        data = {}
        for t in tickers:
            try:
                # Optimized: Fetch just enough for 60d correlation
                df = yf.download(t, period="3mo", progress=False, auto_adjust=True)
                if isinstance(df.columns, pd.MultiIndex): df.columns = df.columns.get_level_values(0)
                if len(df) > 30:
                    data[t] = df['Close'].pct_change().fillna(0)
            except: pass
        if not data: return None
        return pd.DataFrame(data).corr()

    def get_downside_correlation_matrix(self, tickers, bench_ticker='SPY'):
        """
        [NEW] 벤치마크 하락일에만 상관 계산 (하락장 방어력 측정)
        평시 상관이 낮아도 하락일에 동반 급락하면 분산 효과 없음
        
        Returns: 하락일 기준 상관행렬
        """
        try:
            # 1. 벤치마크 데이터 로드
            bench_df = yf.download(bench_ticker, period="3mo", progress=False, auto_adjust=True)
            if isinstance(bench_df.columns, pd.MultiIndex):
                bench_df.columns = bench_df.columns.get_level_values(0)
            
            if len(bench_df) < 30:
                return None
                
            bench_ret = bench_df['Close'].pct_change().dropna()
            
            # 2. 하락일 마스크 (벤치마크 -1% 이상 하락)
            down_mask = bench_ret < -0.01
            down_days = bench_ret[down_mask].index
            
            if len(down_days) < 5:
                print(f"    [DownCorr] 하락일 부족 ({len(down_days)}일) - 일반 상관 사용")
                return None
            
            # 3. 각 종목의 하락일 수익률만 추출
            data = {}
            for t in tickers:
                try:
                    df = yf.download(t, period="3mo", progress=False, auto_adjust=True)
                    if isinstance(df.columns, pd.MultiIndex):
                        df.columns = df.columns.get_level_values(0)
                    if len(df) > 30:
                        t_ret = df['Close'].pct_change().dropna()
                        # 하락일에 해당하는 수익률만
                        common_days = t_ret.index.intersection(down_days)
                        if len(common_days) >= 5:
                            data[t] = t_ret.loc[common_days]
                except:
                    pass
            
            if len(data) < 2:
                return None
            
            # 4. 하락일 상관행렬 계산
            df_combined = pd.DataFrame(data).dropna()
            if len(df_combined) < 5:
                return None
                
            print(f"    [DownCorr] 하락일 {len(down_days)}일 기준 상관 계산 완료")
            return df_combined.corr()
            
        except Exception as e:
            print(f"    [DownCorr] 계산 실패: {e}")
            return None

    def get_sector_info(self, tickers):
        # Fetch Sector Map
        sectors = {}
        for t in tickers:
            try:
                # KR stocks might need mapping, but yfinance often has it
                # Fallback to 'Unknown' if not found
                info = yf.Ticker(t).info
                s = info.get('sector', 'Unknown')
                sectors[t] = s
            except: 
                sectors[t] = 'Unknown'
        return sectors
    
    def get_earnings_soon(self, tickers, days_threshold=7):
        """
        Check if US stocks have earnings announcement within N days.
        Returns dict: {ticker: True/False}
        Korean stocks (.KS, .KQ) are skipped (no yfinance calendar).
        """
        from datetime import datetime, timedelta
        earnings_soon = {}
        
        for t in tickers:
            # Skip Korean stocks (no calendar data in yfinance)
            if '.KS' in t or '.KQ' in t:
                earnings_soon[t] = False
                continue
            
            try:
                cal = yf.Ticker(t).calendar
                if cal is not None and not cal.empty:
                    # calendar returns DataFrame with 'Earnings Date' row
                    if 'Earnings Date' in cal.index:
                        earn_date = cal.loc['Earnings Date'].iloc[0]
                        if earn_date is not None:
                            # Check if within threshold
                            days_until = (earn_date - datetime.now()).days
                            if 0 <= days_until <= days_threshold:
                                earnings_soon[t] = True
                                print(f"    [Earnings Alert] {t}: Earnings in {days_until} days")
                                continue
                earnings_soon[t] = False
            except:
                earnings_soon[t] = False
        
        return earnings_soon


    def optimize(self, df_candidates, max_stocks=7, exposure_cap=1.0):
        print("\n[Phase 3] 포트폴리오 리스크 엔진 가동...")
        print(f"  - 관리 모드: Max Stocks {max_stocks}, Exposure Cap {exposure_cap*100:.0f}%")
        
        # 1. Sort by Score
        df = df_candidates.sort_values('Total_Score', ascending=False).copy()
        
        # [FIX] Greedy Correlation Selection (Constraint: max_corr < 0.75)
        # We need correlation matrix for Top N (e.g. Top 30) to have enough pool
        pool_size = min(len(df), 30)
        pool = df.head(pool_size).copy()
        pool_tickers = pool['ticker'].tolist()
        
        print(f"  - 상관계수 기반 분산 최적화 (Pool: {len(pool)}개)...")
        
        corr_matrix = None
        try:
            corr_matrix = self.get_correlation_matrix(pool_tickers)
        except Exception as e:
            print(f"    [Warn] Correlation Calc Failed: {e}")
            
        selected_tickers = []
        dropped_tickers = [] # For reporting
        sector_drop_tickers = []
        
        if corr_matrix is not None and not corr_matrix.empty:
            # Fill NaNs
            corr_matrix = corr_matrix.fillna(0)
            
            # [NEW] P1-6: Greedy Clustering Selection (HRP-Lite) - Top 2 per Cluster
            # Strategy:
            # 1. Pick highest score (already sorted)
            # 2. Track cluster membership (max 2 per cluster)
            # 3. Kill clones only if cluster is full
            
            candidates_pool = pool_tickers[:] # Copy list
            cluster_map = {} # {cluster_head: [member1, member2]}
            
            # [4. Sector Cap] Fetch sector info for pool
            print(f"  - 섹터 캡 적용 (섹터당 최대 2개)...")
            sector_map = self.get_sector_info(candidates_pool[:15])  # Top 15만 섹터 조회 (속도)
            sector_count = {}  # {sector: count}
            MAX_PER_SECTOR = 2
            
            # [5. Earnings Event Risk] Check for upcoming earnings (US stocks only)
            print(f"  - 실적 발표 리스크 체크 (7일 이내)...")
            # Only check US stocks in Top 30 pool for speed
            us_tickers = [t for t in candidates_pool[:30] if '.KS' not in t and '.KQ' not in t]
            earnings_map = self.get_earnings_soon(us_tickers, days_threshold=7)
            
            # [6. Downside Correlation] 하락일 상관 체크 (NEW)
            # 평시 상관이 낮아도 하락장에서 동반 급락하면 분산 효과 없음
            print(f"  - 하락일 상관 체크 (하락장 방어)...")
            # 벤치마크 결정: KR 종목이 있으면 ^KS11, 없으면 SPY
            has_kr = any('.KS' in t or '.KQ' in t for t in candidates_pool[:15])
            bench_for_down_corr = '^KS11' if has_kr else 'SPY'
            downside_corr_matrix = self.get_downside_correlation_matrix(candidates_pool[:15], bench_for_down_corr)
            
            while len(selected_tickers) < max_stocks and candidates_pool:
                # 1. Pick Top (First in sorted pool)
                pick = candidates_pool.pop(0)
                
                # [4. Sector Cap Check]
                # [UPGRADE] Now also limits Unknown sector to prevent concentration
                pick_sector = sector_map.get(pick, 'Unknown')
                MAX_UNKNOWN = 3  # Unknown 섹터도 최대 3개 제한
                
                if pick_sector == 'Unknown':
                    # Apply cap to Unknown sector too (especially for KR stocks)
                    unknown_count = sector_count.get('Unknown', 0)
                    if unknown_count >= MAX_UNKNOWN:
                        dropped_tickers.append(f"{pick} (Unknown Sector Full)")
                        print(f"    [Unknown Full] Dropped {pick} (Unknown has {MAX_UNKNOWN} stocks)")
                        continue
                    sector_count['Unknown'] = unknown_count + 1
                else:
                    # Normal sector cap
                    current_sector_count = sector_count.get(pick_sector, 0)
                    if current_sector_count >= MAX_PER_SECTOR:
                        dropped_tickers.append(f"{pick} (Sector Full: {pick_sector})")
                        print(f"    [Sector Full] Dropped {pick} ({pick_sector} has {MAX_PER_SECTOR} stocks)")
                        continue
                
                # [5. Earnings Event Risk Check]
                if earnings_map.get(pick, False):
                    dropped_tickers.append(f"{pick} (Earnings Soon)")
                    print(f"    [Earnings Risk] Dropped {pick} - Earnings within 7 days")
                    continue
                
                # 2. Find if 'pick' belongs to an existing cluster
                # [UPGRADE] 평시 상관 + 하락일 상관 모두 체크
                belongs_to_cluster = None
                for head, members in cluster_map.items():
                    if head in corr_matrix.index and pick in corr_matrix.columns:
                        try:
                            c = corr_matrix.loc[head, pick]
                            
                            # Case 1: 평시 상관 > 70% → 같은 클러스터
                            if c > 0.70:
                                belongs_to_cluster = head
                                break
                            
                            # Case 2: 평시 상관은 낮지만 하락일 상관 > 80% → 숨은 동조화
                            # 하락장에서 같이 빠지면 분산 효과 없음
                            if downside_corr_matrix is not None:
                                if head in downside_corr_matrix.index and pick in downside_corr_matrix.columns:
                                    dc = downside_corr_matrix.loc[head, pick]
                                    if dc > self.downside_corr_threshold:
                                        belongs_to_cluster = head
                                        print(f"    [DownCorr Alert] {pick} ↔ {head}: 평시 {c*100:.0f}% 하락일 {dc*100:.0f}%")
                                        break
                        except: pass
                
                # 3. Check if cluster is full (max 2)
                if belongs_to_cluster:
                    if len(cluster_map[belongs_to_cluster]) >= 2:
                        # Cluster full, drop this stock
                        dropped_tickers.append(f"{pick} (Cluster Full: {belongs_to_cluster})")
                        print(f"    [Cluster Full] Dropped {pick} (Cluster {belongs_to_cluster} has 2 members)")
                        continue
                    else:
                        # Add to existing cluster
                        cluster_map[belongs_to_cluster].append(pick)
                        selected_tickers.append(pick)
                        # Update sector count
                        if pick_sector != 'Unknown':
                            sector_count[pick_sector] = sector_count.get(pick_sector, 0) + 1
                        print(f"    [Cluster Add] {pick} -> Cluster {belongs_to_cluster} ({len(cluster_map[belongs_to_cluster])}/2)")
                else:
                    # New cluster head
                    cluster_map[pick] = [pick]
                    selected_tickers.append(pick)
                    # Update sector count
                    if pick_sector != 'Unknown':
                        sector_count[pick_sector] = sector_count.get(pick_sector, 0) + 1
                    print(f"    [New Cluster] {pick} (Head, Sector: {pick_sector})")
                
            print(f"  [Cluster Summary] {len(cluster_map)} clusters formed, {len(selected_tickers)} stocks selected")
            if sector_count:
                print(f"  [Sector Summary] {sector_count}")
                
        else:
            # Fallback
            print(f"    [Info] Correlation Matrix unavailable. Selecting Top {max_stocks} by Score.")
            selected_tickers = pool_tickers[:max_stocks]
            
        # 2. Score Weighting (Risk Parity approach simplified)
        # We use 'raw_weight' from Phase 2 (which was Score^2 / Vol)
        # Re-normalize for selected 7
        df_top = df[df['ticker'].isin(selected_tickers)].copy()
        
        if df_top.empty:
            return pd.DataFrame(), {'avg_vol': 0, 'scalar': 1.0, 'dropped': []}
            
        # 3. Calculate Volatility (Ann_Vol)
        # [UPGRADE C] Hybrid: max(ATR-based, Realized Vol) for swing trading
        # - ATR: measures intraday range (better for day trading)
        # - Realized Vol: measures close-to-close changes (better for swing trading)
        # - Using max() gives conservative risk estimate
        def get_ann_vol(row):
            # ATR-based (original)
            atr_vol = (row['ATR'] / row['Close']) * 15.87 if row['Close'] > 0 else 0.02
            
            # Realized Vol (new) - prefer Vol_20 if available
            realized_vol = 0.0
            if 'Vol_20' in row.index and pd.notna(row['Vol_20']) and row['Vol_20'] > 0:
                realized_vol = row['Vol_20'] * 15.87  # 20d daily std * sqrt(252)
            elif 'Vol_60' in row.index and pd.notna(row['Vol_60']) and row['Vol_60'] > 0:
                realized_vol = row['Vol_60'] * 15.87
            
            # Hybrid: use max for conservative estimate (swing trading safety)
            result = max(atr_vol, realized_vol, 0.02)  # Floor at 2%
            return result
            
        df_top['Ann_Vol'] = df_top.apply(get_ann_vol, axis=1)
        
        # 4. Inverse Volatility Weighting (Raw)
        # Weight ~ 1/Vol * Quality
        # Quality score is in 'quality_score' (from previous step) or 1.0
        
        raw_weights = []
        for idx, row in df_top.iterrows():
            vol = max(row['Ann_Vol'], 0.10) # Floor vol for weighting
            qual = row.get('quality_score', 1.0)
            w = (1.0 / vol) * qual
            raw_weights.append(w)
            
        # Normalize to 1.0 (Initial Allocation)
        total_raw = sum(raw_weights)
        if total_raw > 0:
            weights = [w / total_raw for w in raw_weights]
        else:
            weights = [1.0/len(raw_weights)] * len(raw_weights)
        
        # [NEW 6] Per-Stock Weight Cap (집중 방지)
        # 단일 종목 최대 20% 비중
        MAX_SINGLE_WEIGHT = 0.20
        capped = False
        for i in range(len(weights)):
            if weights[i] > MAX_SINGLE_WEIGHT:
                weights[i] = MAX_SINGLE_WEIGHT
                capped = True
        
        # Re-normalize if any was capped
        if capped:
            total_w = sum(weights)
            if total_w > 0:
                weights = [w / total_w for w in weights]
            print(f"    [Weight Cap] Applied {MAX_SINGLE_WEIGHT*100:.0f}% per-stock limit")
            
        df_top['Weight'] = weights
        
        # 5. Volatility Targeting & Scaling
        # [FIX] Modern Portfolio Theory (Covariance Based)
        # Old: sum(w * v) -> Simple Weighted Avg (Ignores Diversification)
        # New: sqrt(w.T @ Sigma @ w) -> Real Portfolio Risk
        
        port_vol = 0.0
        
        # We need the correlation matrix of SELECTED tickers in same order
        # corr_matrix usually covers the 'pool' (Top 30).
        # We need to subset it for 'selected_tickers'.
        
        can_use_cov = False
        if corr_matrix is not None and not corr_matrix.empty:
             try:
                 # Filter Matrix
                 sub_corr = corr_matrix.loc[selected_tickers, selected_tickers]
                 if sub_corr.shape[0] == len(selected_tickers):
                     # Construct Diagonal Vol Matrix
                     # vol_vector: annualized vol for each ticker
                     vol_list = df_top['Ann_Vol'].tolist()
                     w_vector = np.array(weights)
                     v_vector = np.array(vol_list)
                     
                     # Sigma = diag(v) @ Corr @ diag(v)
                     # Or element wise: Sigma_ij = Corr_ij * v_i * v_j
                     # Efficient way: Sigma = outer(v, v) * Corr
                     sigma = np.outer(v_vector, v_vector) * sub_corr.values
                     
                     # Variance = w.T @ Sigma @ w
                     port_var = w_vector.T @ sigma @ w_vector
                     port_vol = np.sqrt(port_var)
                     can_use_cov = True
                     print(f"  [Risk Calc] Covariance Matrix Used. Port Vol: {port_vol*100:.1f}%")
             except Exception as e:
                 print(f"    [Warn] Covariance Calc Error: {e}")
                 
        if not can_use_cov:
             # Fallback to Weighted Avg
             # [P1-1 FIX] Apply 1.2x conservative multiplier since weighted avg
             # ignores diversification effects and typically UNDERESTIMATES true portfolio risk
             port_vol = sum([w * v for w, v in zip(weights, df_top['Ann_Vol'])]) * 1.2
             print(f"  [Risk Calc] Fallback to Weighted Avg (1.2x Conservative). Port Vol: {port_vol*100:.1f}%")
        
        # [FIX] Safety Floor for port_vol (Prevent Zero Volatility HARD STOP)
        # Minimum 1% annual volatility is a reasonable assumption for any equity portfolio
        if port_vol < 0.01:
            print(f"  [Warn] Port Vol too low ({port_vol*100:.2f}%). Setting floor at 1%.")
            port_vol = 0.01
        
        # [REFACTOR] Scalar calculation REMOVED
        # Old: Applied scalar here, causing conflict with super_screener re-normalization
        # New: Return relative weights (sum=1.0) and let ExposureController handle final exposure
        
        # df_top['Weight'] already normalized to 1.0 from lines 149-152
        # DO NOT apply scalar here - ExposureController will determine final exposure
        
        print(f"  [Info] Relative Weights Sum: {df_top['Weight'].sum()*100:.1f}% (To be scaled by ExposureController)")

        # Return Metadata (port_vol passed for ExposureController to use)
        meta = {
            'avg_vol': port_vol,
            'scalar': 1.0,  # Deprecated, kept for compatibility
            'dropped': dropped_tickers + sector_drop_tickers,
            'target_vol': self.target_vol
        }
        
        return df_top, meta
