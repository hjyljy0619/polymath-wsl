# -*- coding: utf-8 -*-
"""
Period Strategies v40
=====================
단기/중기/장기 3가지 기간별 전략

핵심 철학:
- 단기: 빠른 진입/청산, 변동성 활용
- 중기: 추세 탑승, 섹터 로테이션
- 장기: 가치+퀄리티, 복리 성장
"""

import numpy as np
import pandas as pd
from typing import Dict, List, Tuple, Optional
from dataclasses import dataclass
from abc import ABC, abstractmethod


@dataclass
class StrategySignal:
    """전략 신호 결과"""
    ticker: str
    score: float           # 0-100 점수
    action: str            # 'BUY', 'HOLD', 'SELL'
    weight: float          # 추천 비중 (0-1)
    reason: str            # 이유 설명
    stop_loss: float       # 손절가 (%)
    take_profit: float     # 익절가 (%)


class BaseStrategy(ABC):
    """전략 베이스 클래스"""
    
    def __init__(self, name: str, rebalance_days: int):
        self.name = name
        self.rebalance_days = rebalance_days
        
    @abstractmethod
    def generate_signals(self, 
                        price_data: Dict[str, pd.DataFrame],
                        market_state: dict) -> List[StrategySignal]:
        """신호 생성"""
        pass
    
    @abstractmethod
    def get_default_params(self) -> dict:
        """기본 파라미터"""
        pass


class ShortTermStrategy(BaseStrategy):
    """
    단기 전략 (5-20일)
    
    특징:
    - RSI 과매수/과매도 활용
    - 단기 모멘텀 (5-10일)
    - 빠른 손절 (3%)
    - 적당한 익절 (8%)
    """
    
    def __init__(self):
        super().__init__(name="SHORT_TERM", rebalance_days=5)
        self.params = self.get_default_params()
    
    def get_default_params(self) -> dict:
        return {
            'rsi_period': 14,
            'rsi_oversold': 30,
            'rsi_overbought': 70,
            'momentum_days': 10,
            'min_momentum': 0.02,      # 2% 최소 모멘텀
            'stop_loss': 0.03,         # 3% 손절
            'take_profit': 0.08,       # 8% 익절
            'max_holding_days': 20,    # 최대 보유일
        }
    
    def generate_signals(self, 
                        price_data: Dict[str, pd.DataFrame],
                        market_state: dict) -> List[StrategySignal]:
        """단기 신호 생성"""
        signals = []
        
        for ticker, df in price_data.items():
            if df is None or len(df) < 20:
                continue
            
            try:
                signal = self._analyze_ticker(ticker, df, market_state)
                if signal:
                    signals.append(signal)
            except Exception as e:
                continue
        
        # 점수 순 정렬
        signals.sort(key=lambda x: x.score, reverse=True)
        return signals
    
    def _analyze_ticker(self, ticker: str, df: pd.DataFrame, 
                       market_state: dict) -> Optional[StrategySignal]:
        """개별 종목 분석"""
        close = df['Close']
        
        # RSI 계산
        rsi = self._calculate_rsi(close, self.params['rsi_period'])
        if rsi is None:
            return None
        
        # 단기 모멘텀
        mom_days = self.params['momentum_days']
        if len(close) < mom_days:
            return None
        momentum = float(close.iloc[-1]) / float(close.iloc[-mom_days]) - 1
        
        # 점수 계산
        score = 50  # 기본 점수
        reason_parts = []
        
        # RSI 신호
        if rsi < self.params['rsi_oversold']:
            score += 25
            reason_parts.append(f"RSI과매도({rsi:.0f})")
            action = 'BUY'
        elif rsi > self.params['rsi_overbought']:
            score -= 20
            reason_parts.append(f"RSI과열({rsi:.0f})")
            action = 'SELL'
        else:
            action = 'HOLD'
        
        # 모멘텀 신호
        if momentum > self.params['min_momentum']:
            score += 15
            reason_parts.append(f"단기모멘텀+{momentum*100:.1f}%")
        elif momentum < -self.params['min_momentum']:
            score -= 15
            reason_parts.append(f"단기모멘텀{momentum*100:.1f}%")
        
        # 시장 상태 반영 (리스크오프일 때 단기는 유리)
        if market_state.get('regime') == 'RISK_OFF':
            score += 10
            reason_parts.append("단기유리레짐")
        
        # 점수 클램핑
        score = max(0, min(100, score))
        
        # 비중 계산
        weight = (score / 100) * 0.15  # 단기는 최대 15%
        
        return StrategySignal(
            ticker=ticker,
            score=score,
            action=action,
            weight=round(weight, 4),
            reason=", ".join(reason_parts) if reason_parts else "중립",
            stop_loss=self.params['stop_loss'],
            take_profit=self.params['take_profit']
        )
    
    def _calculate_rsi(self, prices: pd.Series, period: int) -> Optional[float]:
        """RSI 계산"""
        if len(prices) < period + 1:
            return None
        
        delta = prices.diff()
        gain = delta.where(delta > 0, 0).rolling(window=period).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(window=period).mean()
        
        rs = gain / loss.replace(0, 0.0001)
        rsi = 100 - (100 / (1 + rs))
        
        return float(rsi.iloc[-1]) if not pd.isna(rsi.iloc[-1]) else None


class MidTermStrategy(BaseStrategy):
    """
    중기 전략 (20-60일)
    
    특징:
    - 추세 추종 (MA 크로스)
    - 섹터 로테이션
    - 중간 손절 (8%)
    - 넓은 익절 (20%)
    """
    
    def __init__(self):
        super().__init__(name="MID_TERM", rebalance_days=20)
        self.params = self.get_default_params()
    
    def get_default_params(self) -> dict:
        return {
            'fast_ma': 20,
            'slow_ma': 50,
            'trend_strength_min': 0.02,  # 추세 강도 최소
            'momentum_days': 40,
            'min_momentum': 0.05,        # 5% 최소 모멘텀
            'stop_loss': 0.08,           # 8% 손절
            'take_profit': 0.20,         # 20% 익절
            'max_holding_days': 60,      # 최대 보유일
        }
    
    def generate_signals(self, 
                        price_data: Dict[str, pd.DataFrame],
                        market_state: dict) -> List[StrategySignal]:
        """중기 신호 생성"""
        signals = []
        
        # [Smart Sensitivity]
        # VIX < 12 (Very Calm): Lower thresholds to capture slow bulls (e.g. 2017)
        current_vix = market_state.get('vix', 20)
        effective_params = self.params.copy()
        
        if current_vix < 12.0:
            effective_params['min_momentum'] = 0.02      # 5% -> 2%
            effective_params['trend_strength_min'] = 0.01 # 2% -> 1%
            # print(f"[Strategy] Smart Sensitivity Active (VIX={current_vix:.1f})")

        for ticker, df in price_data.items():
            if df is None or len(df) < 60:
                continue
            
            try:
                # Pass effective_params to analysis
                signal = self._analyze_ticker(ticker, df, market_state, effective_params)
                if signal:
                    signals.append(signal)
            except Exception as e:
                continue
        
        signals.sort(key=lambda x: x.score, reverse=True)
        return signals
    
    def _analyze_ticker(self, ticker: str, df: pd.DataFrame,
                       market_state: dict, params: dict = None) -> Optional[StrategySignal]:
        """개별 종목 분석"""
        # Use passed params or default self.params
        p = params if params else self.params

        close = df['Close']
        
        # 이동평균 계산
        fast_ma = close.rolling(p['fast_ma']).mean()
        slow_ma = close.rolling(p['slow_ma']).mean()
        
        if pd.isna(fast_ma.iloc[-1]) or pd.isna(slow_ma.iloc[-1]):
            return None
        
        # 추세 강도
        trend_strength = (float(fast_ma.iloc[-1]) / float(slow_ma.iloc[-1])) - 1
        
        # 중기 모멘텀
        mom_days = p['momentum_days']
        momentum = float(close.iloc[-1]) / float(close.iloc[-mom_days]) - 1
        
        # 점수 계산
        score = 50
        reason_parts = []
        
        # 추세 신호
        if trend_strength > p['trend_strength_min']:
            score += 20
            reason_parts.append(f"상승추세({trend_strength*100:.1f}%)")
            action = 'BUY'
        elif trend_strength < -p['trend_strength_min']:
            score -= 20
            reason_parts.append(f"하락추세({trend_strength*100:.1f}%)")
            action = 'SELL'
        else:
            action = 'HOLD'
            reason_parts.append("횡보")
        
        # 모멘텀 신호
        if momentum > p['min_momentum']:
            score += 20
            reason_parts.append(f"중기모멘텀+{momentum*100:.1f}%")
        elif momentum < -p['min_momentum']:
            score -= 15
            reason_parts.append(f"중기모멘텀{momentum*100:.1f}%")
        
        # 시장 상태 반영 (RISK_ON일 때 중기 유리)
        if market_state.get('regime') == 'RISK_ON':
            score += 10
            reason_parts.append("중기유리레짐")
        
        score = max(0, min(100, score))
        weight = (score / 100) * 0.20  # 중기는 최대 20%
        
        return StrategySignal(
            ticker=ticker,
            score=score,
            action=action,
            weight=round(weight, 4),
            reason=", ".join(reason_parts) if reason_parts else "중립",
            stop_loss=p['stop_loss'],
            take_profit=p['take_profit']
        )


class LongTermStrategy(BaseStrategy):
    """
    장기 전략 (60일+)
    
    특징:
    - 가치 (PER, PBR)
    - 퀄리티 (ROE, 부채비율)
    - 넓은 손절 (15%)
    - 복리 성장 목표
    """
    
    def __init__(self):
        super().__init__(name="LONG_TERM", rebalance_days=60)
        self.params = self.get_default_params()
    
    def get_default_params(self) -> dict:
        return {
            'momentum_days': 120,
            'min_momentum': 0.0,         # 장기는 모멘텀 제약 낮음
            'max_per': 25,               # PER 상한
            'max_pbr': 5,                # PBR 상한
            'min_roe': 0.10,             # ROE 하한 10%
            'stop_loss': 0.15,           # 15% 손절
            'take_profit': None,         # 익절 없음 (장기 보유)
            'min_holding_days': 60,      # 최소 보유일
        }
    
    def generate_signals(self, 
                        price_data: Dict[str, pd.DataFrame],
                        market_state: dict) -> List[StrategySignal]:
        """장기 신호 생성"""
        signals = []
        
        for ticker, df in price_data.items():
            if df is None or len(df) < 120:
                continue
            
            try:
                signal = self._analyze_ticker(ticker, df, market_state)
                if signal:
                    signals.append(signal)
            except Exception as e:
                continue
        
        signals.sort(key=lambda x: x.score, reverse=True)
        return signals
    
    def _analyze_ticker(self, ticker: str, df: pd.DataFrame,
                       market_state: dict) -> Optional[StrategySignal]:
        """개별 종목 분석"""
        close = df['Close']
        
        # 장기 모멘텀 (120일)
        mom_days = self.params['momentum_days']
        if len(close) < mom_days:
            return None
        momentum = float(close.iloc[-1]) / float(close.iloc[-mom_days]) - 1
        
        # 연율화 모멘텀
        annual_momentum = (1 + momentum) ** (252 / mom_days) - 1
        
        # 변동성 (안정성)
        returns = close.pct_change().dropna()
        volatility = float(returns.std()) * np.sqrt(252) if len(returns) > 20 else 0.3
        
        # 점수 계산
        score = 50
        reason_parts = []
        
        # 장기 추세
        if momentum > 0:
            score += min(25, momentum * 100)
            reason_parts.append(f"장기상승{momentum*100:.0f}%")
            action = 'BUY'
        else:
            score += max(-20, momentum * 50)
            reason_parts.append(f"장기하락{momentum*100:.0f}%")
            action = 'HOLD'  # 장기는 쉽게 팔지 않음
        
        # 안정성 보너스 (낮은 변동성)
        if volatility < 0.25:
            score += 10
            reason_parts.append("저변동성")
        elif volatility > 0.40:
            score -= 10
            reason_parts.append("고변동성")
        
        # 시장 상태 (CRISIS가 아니면 장기 유리)
        if market_state.get('regime') not in ['CRISIS', 'RISK_OFF']:
            score += 5
        
        score = max(0, min(100, score))
        weight = (score / 100) * 0.25  # 장기는 최대 25%
        
        return StrategySignal(
            ticker=ticker,
            score=score,
            action=action,
            weight=round(weight, 4),
            reason=", ".join(reason_parts) if reason_parts else "중립",
            stop_loss=self.params['stop_loss'],
            take_profit=self.params['take_profit']
        )


class PeriodStrategyManager:
    """
    기간별 전략 통합 관리자
    """
    
    def __init__(self):
        self.strategies = {
            'short': ShortTermStrategy(),
            'mid': MidTermStrategy(),
            'long': LongTermStrategy()
        }
    
    def get_strategy(self, period: str) -> BaseStrategy:
        """특정 기간 전략 반환"""
        return self.strategies.get(period)
    
    def generate_all_signals(self, 
                            price_data: Dict[str, pd.DataFrame],
                            market_state: dict) -> Dict[str, List[StrategySignal]]:
        """모든 전략의 신호 생성"""
        all_signals = {}
        
        for period, strategy in self.strategies.items():
            signals = strategy.generate_signals(price_data, market_state)
            all_signals[period] = signals
            print(f"[{strategy.name}] Generated {len(signals)} signals")
        
        return all_signals
    
    def get_strategy_summary(self) -> dict:
        """전략 요약"""
        return {
            period: {
                'name': s.name,
                'rebalance_days': s.rebalance_days,
                'params': s.params
            }
            for period, s in self.strategies.items()
        }


# === Standalone Test ===
if __name__ == "__main__":
    print("=" * 60)
    print("Period Strategies v40 - Test")
    print("=" * 60)
    
    manager = PeriodStrategyManager()
    
    # 전략 요약 출력
    print("\n[1] Strategy Summary:")
    for period, info in manager.get_strategy_summary().items():
        print(f"   {period.upper()}: {info['name']} (Rebalance: {info['rebalance_days']}d)")
        print(f"      Stop Loss: {info['params'].get('stop_loss', 'N/A')}")
    
    # 테스트 데이터 생성
    print("\n[2] Testing with dummy data...")
    import yfinance as yf
    
    try:
        test_tickers = ['AAPL', 'MSFT', 'GOOGL']
        price_data = {}
        
        for ticker in test_tickers:
            df = yf.download(ticker, period='1y', progress=False)
            if isinstance(df.columns, pd.MultiIndex):
                df.columns = df.columns.get_level_values(0)
            price_data[ticker] = df
        
        market_state = {'regime': 'RISK_ON', 'vix': 15}
        
        # 신호 생성
        all_signals = manager.generate_all_signals(price_data, market_state)
        
        print("\n[3] Top Signals by Period:")
        for period, signals in all_signals.items():
            print(f"\n   {period.upper()}:")
            for sig in signals[:2]:  # 상위 2개만
                print(f"      {sig.ticker}: {sig.score:.0f}점 | {sig.action} | {sig.reason}")
    except Exception as e:
        print(f"   Test skipped: {e}")
    
    print("\n[OK] Period Strategies v40 Ready")
