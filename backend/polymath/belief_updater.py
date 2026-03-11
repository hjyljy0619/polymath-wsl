# -*- coding: utf-8 -*-
"""
Belief Updater v40
==================
시장 상태 추정 + 믿음 갱신기

"어제까지의 내용 + 오늘 새 정보"를 결합해 시장 상태 믿음을 갱신

포함되는 지표:
1. 정량 지표: VIX, 추세 강도, 변동성 레짐, 모멘텀 폭
2. 시장 분위기: 크레딧 스프레드 (HYG-LQD), 달러 강세 (UUP), 금리 (TLT)
3. 센티먼트 프록시: Fear & Greed 대용 지표
"""

import numpy as np
import pandas as pd
import yfinance as yf
from datetime import datetime, timedelta
from typing import Dict, Tuple, Optional
from dataclasses import dataclass, asdict
import json
from pathlib import Path


@dataclass
class MarketState:
    """시장 상태 벡터"""
    # 레짐
    regime: str = 'CAUTION'
    
    # 변동성
    vix: float = 20.0
    vix_percentile: float = 0.5      # 과거 대비 VIX 위치 (0-1)
    realized_vol: float = 0.15       # 실현 변동성
    
    # 추세
    trend_strength: float = 0.0      # SPY 추세 강도
    trend_direction: str = 'NEUTRAL' # UP, DOWN, NEUTRAL
    momentum_breadth: float = 0.5    # 상승 종목 비율
    
    # 시장 분위기 (Market Sentiment)
    credit_spread: float = 0.0       # HYG - LQD 수익률 차이
    dollar_trend: float = 0.0        # UUP 추세
    rate_trend: float = 0.0          # TLT 추세 (금리 역방향)
    
    # 종합 센티먼트
    sentiment_score: float = 0.5     # 0: 극도 공포, 1: 극도 탐욕
    
    # 메타데이터
    timestamp: str = ""
    data_quality: float = 1.0        # 데이터 품질 (0-1)


class BeliefUpdater:
    """
    시장 상태 믿음 갱신기
    
    "인간처럼" 어제까지의 정보 + 오늘 정보를 결합해 
    시장에 대한 믿음(belief)을 점진적으로 업데이트
    """
    
    # 주요 지표 티커
    INDICATORS = {
        'vix': '^VIX',
        'spy': 'SPY',
        'hyg': 'HYG',        # 하이일드 채권 (리스크온)
        'lqd': 'LQD',        # 투자등급 채권 (안전)
        'uup': 'UUP',        # 달러 인덱스
        'tlt': 'TLT',        # 장기 국채 (금리 역)
        'gld': 'GLD',        # 금 (안전자산)
    }
    
    # 레짐 임계값
    REGIME_THRESHOLDS = {
        'vix_crisis': 35,
        'vix_fear': 25,
        'vix_calm': 15,
        'trend_strong': 0.05,
        'trend_weak': -0.03,
    }
    
    def __init__(self, 
                 state_path: str = 'market_belief_state.json',
                 lookback_days: int = 252):
        self.state_path = Path(state_path)
        self.lookback_days = lookback_days
        self.current_state: Optional[MarketState] = None
        self.history: list = []
        
        self._load_state()
    
    def _load_state(self):
        """저장된 상태 로드"""
        if self.state_path.exists():
            try:
                with open(self.state_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    if 'current_state' in data:
                        self.current_state = MarketState(**data['current_state'])
                    self.history = data.get('history', [])
                print("[BeliefUpdater] State loaded")
            except Exception as e:
                print(f"[BeliefUpdater] Failed to load state: {e}")
    
    def _save_state(self):
        """상태 저장"""
        try:
            data = {
                'current_state': asdict(self.current_state) if self.current_state else None,
                'history': self.history[-100:]  # 최근 100개만 보관
            }
            with open(self.state_path, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
        except Exception as e:
            print(f"[BeliefUpdater] Failed to save state: {e}")
    
    def update(self, force_refresh: bool = False) -> MarketState:
        """
        시장 상태 업데이트
        
        Args:
            force_refresh: True면 캐시 무시하고 새로 불러옴
            
        Returns:
            MarketState: 현재 시장 상태
        """
        # 오늘 이미 업데이트했으면 스킵 (force가 아닌 경우)
        if self.current_state and not force_refresh:
            last_update = self.current_state.timestamp
            if last_update and last_update.startswith(datetime.now().strftime('%Y-%m-%d')):
                print("[BeliefUpdater] Already updated today")
                return self.current_state
        
        print("[BeliefUpdater] Fetching market data...")
        
        # 데이터 수집
        data = self._fetch_indicator_data()
        
        if not data:
            print("[BeliefUpdater] Failed to fetch data")
            return self.current_state or MarketState()
        
        # 상태 계산
        new_state = self._calculate_state(data)
        
        # 이전 상태와 블렌딩 (점진적 업데이트)
        if self.current_state:
            new_state = self._blend_states(self.current_state, new_state, alpha=0.3)
        
        # 저장
        self.current_state = new_state
        self.history.append({
            'timestamp': new_state.timestamp,
            'regime': new_state.regime,
            'vix': new_state.vix,
            'sentiment': new_state.sentiment_score
        })
        self._save_state()
        
        print(f"[BeliefUpdater] Updated: Regime={new_state.regime}, "
              f"VIX={new_state.vix:.1f}, Sentiment={new_state.sentiment_score:.2f}")
        
        return new_state
    
    def _fetch_indicator_data(self) -> Dict[str, pd.DataFrame]:
        """지표 데이터 수집"""
        data = {}
        end_date = datetime.now()
        start_date = end_date - timedelta(days=self.lookback_days + 30)
        
        for name, ticker in self.INDICATORS.items():
            try:
                df = yf.download(ticker, start=start_date, end=end_date, 
                               progress=False, auto_adjust=True)
                if isinstance(df.columns, pd.MultiIndex):
                    df.columns = df.columns.get_level_values(0)
                
                if len(df) > 10:
                    data[name] = df
            except Exception as e:
                print(f"   Failed to fetch {ticker}: {e}")
        
        return data
    
    def _calculate_state(self, data: Dict[str, pd.DataFrame]) -> MarketState:
        """시장 상태 계산"""
        state = MarketState()
        state.timestamp = datetime.now().isoformat()
        
        quality_checks = 0
        quality_pass = 0
        
        # === VIX ===
        if 'vix' in data:
            vix_df = data['vix']
            state.vix = float(vix_df['Close'].iloc[-1])
            
            # VIX 백분위
            vix_history = vix_df['Close'].dropna()
            if len(vix_history) > 20:
                state.vix_percentile = float((vix_history < state.vix).mean())
            
            quality_checks += 1
            quality_pass += 1
        
        # === SPY 추세 ===
        if 'spy' in data:
            spy_df = data['spy']
            close = spy_df['Close']
            
            # 추세 강도: 20일 vs 60일 MA
            ma20 = close.rolling(20).mean()
            ma60 = close.rolling(60).mean()
            
            if not pd.isna(ma20.iloc[-1]) and not pd.isna(ma60.iloc[-1]):
                state.trend_strength = float(ma20.iloc[-1] / ma60.iloc[-1]) - 1
                
                if state.trend_strength > self.REGIME_THRESHOLDS['trend_strong']:
                    state.trend_direction = 'UP'
                elif state.trend_strength < self.REGIME_THRESHOLDS['trend_weak']:
                    state.trend_direction = 'DOWN'
                else:
                    state.trend_direction = 'NEUTRAL'
            
            # 실현 변동성
            returns = close.pct_change().dropna()
            if len(returns) > 20:
                state.realized_vol = float(returns.tail(20).std() * np.sqrt(252))
            
            quality_checks += 1
            quality_pass += 1
        
        # === 크레딧 스프레드 (HYG - LQD) ===
        if 'hyg' in data and 'lqd' in data:
            hyg_ret = float(data['hyg']['Close'].pct_change(20).iloc[-1])
            lqd_ret = float(data['lqd']['Close'].pct_change(20).iloc[-1])
            state.credit_spread = hyg_ret - lqd_ret  # 양수면 리스크온
            
            quality_checks += 1
            quality_pass += 1
        
        # === 달러 추세 ===
        if 'uup' in data:
            uup_ret = float(data['uup']['Close'].pct_change(20).iloc[-1])
            state.dollar_trend = uup_ret  # 양수면 달러 강세
            
            quality_checks += 1
            quality_pass += 1
        
        # === 금리 추세 (TLT: 채권 가격, 금리 역) ===
        if 'tlt' in data:
            tlt_ret = float(data['tlt']['Close'].pct_change(20).iloc[-1])
            state.rate_trend = -tlt_ret  # 채권 가격 하락 = 금리 상승
            
            quality_checks += 1
            quality_pass += 1
        
        # === 레짐 결정 ===
        state.regime = self._determine_regime(state)
        
        # === 종합 센티먼트 ===
        state.sentiment_score = self._calculate_sentiment(state)
        
        # 데이터 품질
        state.data_quality = quality_pass / max(quality_checks, 1)
        
        return state
    
    def _determine_regime(self, state: MarketState) -> str:
        """레짐 결정"""
        vix = state.vix
        trend = state.trend_strength
        
        if vix >= self.REGIME_THRESHOLDS['vix_crisis']:
            return 'CRISIS'
        elif vix >= self.REGIME_THRESHOLDS['vix_fear']:
            return 'RISK_OFF'
        elif vix <= self.REGIME_THRESHOLDS['vix_calm'] and trend > 0:
            return 'RISK_ON'
        else:
            return 'CAUTION'
    
    def _calculate_sentiment(self, state: MarketState) -> float:
        """
        종합 센티먼트 계산 (0: 극도 공포 ~ 1: 극도 탐욕)
        
        Fear & Greed Index의 간이 버전
        """
        score = 0.5  # 중립 시작
        
        # VIX 영향 (낮으면 탐욕, 높으면 공포)
        if state.vix < 15:
            score += 0.15
        elif state.vix < 20:
            score += 0.05
        elif state.vix > 30:
            score -= 0.20
        elif state.vix > 25:
            score -= 0.10
        
        # 추세 영향
        if state.trend_direction == 'UP':
            score += 0.15
        elif state.trend_direction == 'DOWN':
            score -= 0.15
        
        # 크레딧 스프레드 영향 (HYG > LQD면 리스크온)
        if state.credit_spread > 0.02:
            score += 0.10
        elif state.credit_spread < -0.02:
            score -= 0.10
        
        # 달러 영향 (달러 강세면 위험회피 심리)
        if state.dollar_trend > 0.02:
            score -= 0.05
        elif state.dollar_trend < -0.02:
            score += 0.05
        
        # 범위 제한
        return max(0.0, min(1.0, score))
    
    def _blend_states(self, old: MarketState, new: MarketState, 
                     alpha: float = 0.3) -> MarketState:
        """
        이전 상태와 새 상태 블렌딩 (점진적 업데이트)
        
        "어제 믿음 + 오늘 정보"를 결합하는 베이지안 스타일 업데이트
        
        Args:
            old: 이전 상태
            new: 새 상태
            alpha: 새 정보 가중치 (0.3 = 30% 새 정보, 70% 기존 유지)
        """
        blended = MarketState()
        
        # 수치는 가중 평균
        blended.vix = (1 - alpha) * old.vix + alpha * new.vix
        blended.vix_percentile = (1 - alpha) * old.vix_percentile + alpha * new.vix_percentile
        blended.realized_vol = (1 - alpha) * old.realized_vol + alpha * new.realized_vol
        blended.trend_strength = (1 - alpha) * old.trend_strength + alpha * new.trend_strength
        blended.credit_spread = (1 - alpha) * old.credit_spread + alpha * new.credit_spread
        blended.dollar_trend = (1 - alpha) * old.dollar_trend + alpha * new.dollar_trend
        blended.rate_trend = (1 - alpha) * old.rate_trend + alpha * new.rate_trend
        blended.sentiment_score = (1 - alpha) * old.sentiment_score + alpha * new.sentiment_score
        blended.momentum_breadth = (1 - alpha) * old.momentum_breadth + alpha * new.momentum_breadth
        
        # 범주형은 새 값 사용
        blended.regime = new.regime
        blended.trend_direction = new.trend_direction
        blended.timestamp = new.timestamp
        blended.data_quality = new.data_quality
        
        return blended
    
    def get_state(self) -> MarketState:
        """현재 상태 반환 (없으면 업데이트)"""
        if self.current_state is None:
            return self.update()
        return self.current_state
    
    def get_state_dict(self) -> dict:
        """현재 상태를 딕셔너리로 반환"""
        state = self.get_state()
        return asdict(state)
    
    def get_regime_history(self, n_days: int = 30) -> list:
        """최근 레짐 이력"""
        return self.history[-n_days:]
    
    def get_regime_probabilities(self) -> Dict[str, float]:
        """
        [v41] 레짐 확률 분포 반환
        
        이분법적 레짐 대신 각 레짐에 대한 확률을 반환하여
        경계선에서 부드러운 전환이 가능하도록 함
        
        Returns:
            {'RISK_ON': 0.6, 'CAUTION': 0.3, 'RISK_OFF': 0.08, 'CRISIS': 0.02}
        """
        state = self.get_state()
        
        # VIX 기반 점수 (낮을수록 RISK_ON)
        vix = state.vix
        trend = state.trend_strength
        
        # 각 레짐에 대한 "적합도 점수" 계산
        scores = {
            'RISK_ON': 0.0,
            'CAUTION': 0.0,
            'RISK_OFF': 0.0,
            'CRISIS': 0.0,
        }
        
        # VIX 기반 점수
        if vix < 15:
            scores['RISK_ON'] += 2.0
            scores['CAUTION'] += 0.5
        elif vix < 20:
            scores['RISK_ON'] += 1.0
            scores['CAUTION'] += 1.5
        elif vix < 25:
            scores['CAUTION'] += 1.5
            scores['RISK_OFF'] += 1.0
        elif vix < 35:
            scores['RISK_OFF'] += 2.0
            scores['CAUTION'] += 0.5
        else:  # VIX >= 35
            scores['CRISIS'] += 2.5
            scores['RISK_OFF'] += 1.0
        
        # 추세 기반 점수
        if trend > 0.05:  # 강한 상승
            scores['RISK_ON'] += 1.5
        elif trend > 0:  # 약한 상승
            scores['RISK_ON'] += 0.5
            scores['CAUTION'] += 0.5
        elif trend > -0.03:  # 횡보
            scores['CAUTION'] += 1.0
        else:  # 하락
            scores['RISK_OFF'] += 1.0
            scores['CRISIS'] += 0.5
        
        # Softmax로 확률 변환
        max_score = max(scores.values())
        exp_scores = {k: np.exp(v - max_score) for k, v in scores.items()}  # numerical stability
        total = sum(exp_scores.values())
        
        probs = {k: v / total for k, v in exp_scores.items()}
        
        # 엔트로피 계산 (불확실성 지표)
        entropy = -sum(p * np.log(p + 1e-10) for p in probs.values())
        max_entropy = np.log(4)  # 4개 레짐의 최대 엔트로피
        normalized_entropy = entropy / max_entropy
        
        print(f"[v41 Regime Probs] " + ", ".join(f"{k}={v:.0%}" for k, v in probs.items()) +
              f" (Uncertainty: {normalized_entropy:.0%})")
        
        return probs
    
    def get_regime_uncertainty(self) -> float:
        """레짐 불확실성 반환 (0: 확실, 1: 완전 불확실)"""
        probs = self.get_regime_probabilities()
        entropy = -sum(p * np.log(p + 1e-10) for p in probs.values())
        max_entropy = np.log(4)
        return entropy / max_entropy


# === Standalone Test ===
if __name__ == "__main__":
    print("=" * 60)
    print("Belief Updater v40 - Test")
    print("=" * 60)
    
    updater = BeliefUpdater()
    
    # 상태 업데이트
    print("\n[1] Updating Market State...")
    state = updater.update(force_refresh=True)
    
    # 상태 출력
    print("\n[2] Current Market State:")
    print(f"   Regime: {state.regime}")
    print(f"   VIX: {state.vix:.1f} (percentile: {state.vix_percentile:.0%})")
    print(f"   Trend: {state.trend_direction} (strength: {state.trend_strength:.2%})")
    print(f"   Realized Vol: {state.realized_vol:.1%}")
    print(f"   Credit Spread: {state.credit_spread:.2%}")
    print(f"   Dollar Trend: {state.dollar_trend:.2%}")
    print(f"   Sentiment: {state.sentiment_score:.2f} (0=Fear, 1=Greed)")
    print(f"   Data Quality: {state.data_quality:.0%}")
    
    # 딕셔너리 형태
    print("\n[3] State as Dict (for meta_policy):")
    state_dict = updater.get_state_dict()
    for key in ['regime', 'vix', 'trend_strength', 'sentiment_score']:
        print(f"   {key}: {state_dict[key]}")
    
    print("\n[OK] Belief Updater v40 Ready")
