# -*- coding: utf-8 -*-
"""
Defense Momentum Trader v39
===========================
방어자산 적극 운용: 파킹이 아닌 모멘텀 기반 트레이딩

핵심 철학:
- 인버스 없이 하락장 수익
- 안전자산(TLT/GLD/UUP)의 모멘텀 추적
- 상승 추세 자산에 비중 확대
"""

import pandas as pd
import numpy as np
import yfinance as yf
from datetime import datetime, timedelta

class DefenseMomentumTrader:
    """
    방어자산 모멘텀 트레이더
    
    기능:
    - 각 안전자산의 모멘텀/추세 계산
    - 모멘텀 점수 기반 비중 배분
    - 추세가 살아있는 자산에 집중
    """
    
    # 안전자산 목록 (인버스 제외)
    SAFE_ASSETS = {
        'TLT': {'name': '장기국채 20Y+', 'type': 'bond'},
        'IEF': {'name': '중기국채 7-10Y', 'type': 'bond'},
        'SHY': {'name': '단기국채 1-3Y', 'type': 'cash'},
        'GLD': {'name': '금', 'type': 'commodity'},
        'UUP': {'name': '달러', 'type': 'currency'},
        'BND': {'name': '종합채권', 'type': 'bond'},
        'TIP': {'name': '물가연동채', 'type': 'bond'}
    }
    
    # 한국 시장용
    SAFE_ASSETS_KR = {
        'KOSEF국고채10년': {'ticker': '148070.KS', 'name': '국고채10년', 'type': 'bond'},
        'KODEX골드선물': {'ticker': '132030.KS', 'name': '금선물', 'type': 'commodity'},
        'KOSEF달러선물': {'ticker': '261240.KS', 'name': '달러선물', 'type': 'currency'}
    }
    
    def __init__(self, 
                 momentum_window: int = 20,
                 vol_window: int = 20,
                 min_momentum: float = 0.0):
        """
        Args:
            momentum_window: 모멘텀 계산 기간 (일)
            vol_window: 변동성 계산 기간 (일)
            min_momentum: 최소 모멘텀 (이하면 제외)
        """
        self.momentum_window = momentum_window
        self.vol_window = vol_window
        self.min_momentum = min_momentum
        self.cache = {}
        
    def get_asset_data(self, ticker: str, days: int = 60) -> pd.DataFrame:
        """자산 가격 데이터 조회"""
        cache_key = f"{ticker}_{days}"
        
        if cache_key in self.cache:
            return self.cache[cache_key]
        
        try:
            end = datetime.now()
            start = end - timedelta(days=days + 30)  # 여유 있게
            
            df = yf.download(ticker, start=start, end=end, progress=False, auto_adjust=True)
            
            if isinstance(df.columns, pd.MultiIndex):
                df.columns = df.columns.get_level_values(0)
            
            if len(df) > 0:
                self.cache[cache_key] = df
                return df
                
        except Exception as e:
            print(f"[DefMom] Failed to get {ticker}: {e}")
        
        return pd.DataFrame()
    
    def calculate_momentum_score(self, ticker: str) -> dict:
        """
        자산의 모멘텀 점수 계산
        
        Returns:
            dict: {
                'ticker': str,
                'momentum_20d': float,  # 20일 수익률
                'momentum_5d': float,   # 5일 수익률 (단기 추세)
                'volatility': float,    # 변동성
                'sharpe_adj': float,    # 변동성 조정 모멘텀
                'slope': float,         # 가격 기울기
                'score': float          # 종합 점수
            }
        """
        df = self.get_asset_data(ticker)
        
        if df.empty or len(df) < self.momentum_window:
            return {
                'ticker': ticker,
                'momentum_20d': 0,
                'momentum_5d': 0,
                'volatility': 0.01,
                'sharpe_adj': 0,
                'slope': 0,
                'score': 0
            }
        
        close = df['Close']
        
        # 20일 모멘텀
        if len(close) >= self.momentum_window:
            mom_20d = (close.iloc[-1] / close.iloc[-self.momentum_window] - 1)
        else:
            mom_20d = 0
        
        # 5일 모멘텀 (단기)
        if len(close) >= 5:
            mom_5d = (close.iloc[-1] / close.iloc[-5] - 1)
        else:
            mom_5d = 0
        
        # 변동성 (연환산)
        returns = close.pct_change().dropna()
        if len(returns) >= self.vol_window:
            vol = returns.iloc[-self.vol_window:].std() * np.sqrt(252)
        else:
            vol = returns.std() * np.sqrt(252) if len(returns) > 0 else 0.01
        
        vol = max(vol, 0.01)  # 0 방지
        
        # 변동성 조정 모멘텀 (Sharpe-like)
        sharpe_adj = mom_20d / vol if vol > 0 else 0
        
        # 가격 기울기 (선형 회귀)
        if len(close) >= 20:
            y = close.iloc[-20:].values
            x = np.arange(len(y))
            slope = np.polyfit(x, y, 1)[0] / y.mean()  # 정규화된 기울기
        else:
            slope = 0
        
        # 종합 점수
        # = 모멘텀(50%) + 변동성조정(30%) + 기울기(20%)
        score = (mom_20d * 50) + (sharpe_adj * 30) + (slope * 20)
        
        # 단기 모멘텀 보너스/패널티
        if mom_5d > 0 and mom_20d > 0:
            score *= 1.1  # 단기+중기 둘 다 양수면 보너스
        elif mom_5d < 0 and mom_20d > 0:
            score *= 0.9  # 단기 꺾이면 패널티
        
        return {
            'ticker': ticker,
            'momentum_20d': round(mom_20d, 4),
            'momentum_5d': round(mom_5d, 4),
            'volatility': round(vol, 4),
            'sharpe_adj': round(sharpe_adj, 4),
            'slope': round(slope, 6),
            'score': round(score, 2)
        }
    
    def rank_safe_assets(self, is_kr: bool = False) -> list:
        """
        안전자산 순위 계산
        
        Returns:
            list: [{'ticker', 'name', 'score', 'weight', ...}, ...] 점수순 정렬
        """
        assets = self.SAFE_ASSETS_KR if is_kr else self.SAFE_ASSETS
        results = []
        
        for key, info in assets.items():
            ticker = info.get('ticker', key)
            score_data = self.calculate_momentum_score(ticker)
            
            results.append({
                'ticker': ticker,
                'name': info['name'],
                'type': info['type'],
                **score_data
            })
        
        # 점수순 정렬
        results.sort(key=lambda x: x['score'], reverse=True)
        
        return results
    
    def allocate_defense_budget(self, 
                               total_pct: float = 50.0,
                               min_cash_pct: float = 20.0,
                               is_kr: bool = False) -> list:
        """
        방어 예산을 모멘텀 기반으로 배분
        
        Args:
            total_pct: 총 방어 비중 (%)
            min_cash_pct: 최소 현금성 비중 (%)
            is_kr: 한국 시장 여부
            
        Returns:
            list: [(ticker, name, weight), ...]
        """
        ranked = self.rank_safe_assets(is_kr=is_kr)
        
        # 최소 현금성 자산 확보
        cash_types = ['cash']
        cash_assets = [a for a in ranked if a['type'] in cash_types]
        other_assets = [a for a in ranked if a['type'] not in cash_types]
        
        allocations = []
        remaining = total_pct
        
        # 1. 현금성 최소 비중 배분
        if cash_assets and min_cash_pct > 0:
            best_cash = cash_assets[0]
            cash_weight = min(min_cash_pct, remaining)
            allocations.append((best_cash['ticker'], best_cash['name'], cash_weight))
            remaining -= cash_weight
        
        # 2. 나머지는 모멘텀 기반 배분
        positive_mom = [a for a in other_assets if a['score'] > 0]
        
        if positive_mom and remaining > 0:
            # 점수 합계로 비중 계산
            total_score = sum(a['score'] for a in positive_mom)
            
            for asset in positive_mom:
                if remaining <= 0:
                    break
                
                if total_score > 0:
                    weight = (asset['score'] / total_score) * remaining
                else:
                    weight = remaining / len(positive_mom)
                
                weight = round(weight, 1)
                
                if weight > 1.0:  # 최소 1% 이상만 배분
                    allocations.append((asset['ticker'], asset['name'], weight))
        
        # 3. 모멘텀 양수 자산 없으면 현금성으로
        if not positive_mom and remaining > 0:
            if cash_assets:
                best_cash = cash_assets[0]
                # 기존 현금에 추가
                for i, (t, n, w) in enumerate(allocations):
                    if t == best_cash['ticker']:
                        allocations[i] = (t, n, w + remaining)
                        remaining = 0
                        break
                
                if remaining > 0:
                    allocations.append((best_cash['ticker'], best_cash['name'], remaining))
        
        # 비중 합계 조정
        total_allocated = sum(w for _, _, w in allocations)
        if total_allocated > 0 and abs(total_allocated - total_pct) > 0.1:
            scale = total_pct / total_allocated
            allocations = [(t, n, round(w * scale, 1)) for t, n, w in allocations]
        
        return allocations
    
    def get_defense_signal(self) -> dict:
        """
        방어 신호 종합
        
        Returns:
            dict: {
                'mode': 'aggressive'|'neutral'|'defensive',
                'best_asset': str,
                'allocations': list
            }
        """
        ranked = self.rank_safe_assets()
        
        if not ranked:
            return {'mode': 'neutral', 'best_asset': 'SHY', 'allocations': []}
        
        top = ranked[0]
        positive_count = sum(1 for a in ranked if a['score'] > 0)
        
        # 모드 결정
        if positive_count >= 3 and top['momentum_20d'] > 0.02:
            mode = 'aggressive'  # 여러 방어자산 상승 중 → 적극 배분
        elif positive_count >= 1:
            mode = 'neutral'
        else:
            mode = 'defensive'  # 전부 하락 → 현금 위주
        
        # 배분 계산
        if mode == 'aggressive':
            allocations = self.allocate_defense_budget(total_pct=100, min_cash_pct=10)
        elif mode == 'neutral':
            allocations = self.allocate_defense_budget(total_pct=100, min_cash_pct=30)
        else:

            # Defensive mode (2018 scenario): All assets falling or weak
            # Force 100% Cash/Short-term Bonds (SHY/BIL) logic handles this via allocate_defense_budget
            # if no positive momentum assets exist.
            allocations = self.allocate_defense_budget(total_pct=100, min_cash_pct=100)
        
        return {
            'mode': mode,
            'best_asset': top['ticker'],
            'positive_count': positive_count,
            'allocations': allocations,
            'rankings': ranked[:5]  # 상위 5개
        }


# === Standalone Test ===
if __name__ == "__main__":
    print("=" * 60)
    print("Defense Momentum Trader v39 - Test")
    print("=" * 60)
    
    trader = DefenseMomentumTrader()
    
    # 개별 자산 점수
    print("\n[1] Safe Asset Momentum Scores:")
    rankings = trader.rank_safe_assets()
    for r in rankings:
        print(f"   {r['ticker']:5} ({r['name']:12}): Mom={r['momentum_20d']*100:+5.1f}%, "
              f"Vol={r['volatility']*100:4.1f}%, Score={r['score']:+6.1f}")
    
    # 방어 예산 배분
    print("\n[2] Defense Budget Allocation (50%):")
    allocations = trader.allocate_defense_budget(total_pct=50, min_cash_pct=10)
    for ticker, name, weight in allocations:
        print(f"   {ticker}: {weight:.1f}% ({name})")
    
    # 종합 신호
    print("\n[3] Defense Signal:")
    signal = trader.get_defense_signal()
    print(f"   Mode: {signal['mode']}")
    print(f"   Best Asset: {signal['best_asset']}")
    print(f"   Positive Count: {signal['positive_count']}/{len(rankings)}")
    
    print("\n[OK] Defense Momentum Trader Ready")
