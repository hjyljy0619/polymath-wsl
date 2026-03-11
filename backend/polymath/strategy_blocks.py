# -*- coding: utf-8 -*-
"""
Strategy Blocks v41 (DSL)
=========================
재사용 가능한 전략 블록 정의

각 블록은 `generate_signal(df) -> float` 인터페이스를 가짐.
EvolutionEngine이 이 블록들의 조합을 진화시킴.

"완전한 코드 자동 변경은 위험합니다. 
 대신 안전한 블록(프리미티브) 조합으로 새 규칙을 만들어도 충분히 놀랍게 나옵니다."
"""

import numpy as np
import pandas as pd
from abc import ABC, abstractmethod
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass, field


@dataclass
class BlockConfig:
    """블록 설정"""
    name: str
    params: Dict = field(default_factory=dict)
    weight: float = 1.0


class StrategyBlock(ABC):
    """전략 블록 추상 기반 클래스"""
    
    NAME = "base"
    DEFAULT_PARAMS = {}
    
    def __init__(self, params: Dict = None):
        self.params = {**self.DEFAULT_PARAMS, **(params or {})}
    
    @abstractmethod
    def generate_signal(self, df: pd.DataFrame) -> float:
        """
        신호 생성
        
        Args:
            df: OHLCV 데이터 (최소 20일 이상)
            
        Returns:
            -1.0 ~ 1.0 사이 신호 (음수: 매도, 양수: 매수, 0: 중립)
        """
        pass
    
    def get_config(self) -> BlockConfig:
        """현재 설정 반환"""
        return BlockConfig(name=self.NAME, params=self.params)


# === 개별 전략 블록 구현 ===

class TrendFollowBlock(StrategyBlock):
    """
    추세 추종 블록
    
    이평선 정배열을 기반으로 추세 방향 판단
    """
    
    NAME = "trend_follow"
    DEFAULT_PARAMS = {
        'fast_period': 20,
        'slow_period': 60,
        'strength_threshold': 0.02,
    }
    
    def generate_signal(self, df: pd.DataFrame) -> float:
        if len(df) < self.params['slow_period']:
            return 0.0
        
        close = df['Close']
        ma_fast = close.rolling(self.params['fast_period']).mean()
        ma_slow = close.rolling(self.params['slow_period']).mean()
        
        # 추세 강도: (단기MA - 장기MA) / 장기MA
        trend_strength = (ma_fast.iloc[-1] - ma_slow.iloc[-1]) / ma_slow.iloc[-1]
        
        threshold = self.params['strength_threshold']
        
        if trend_strength > threshold:
            return min(1.0, trend_strength / (threshold * 2))
        elif trend_strength < -threshold:
            return max(-1.0, trend_strength / (threshold * 2))
        else:
            return 0.0


class MeanRevertBlock(StrategyBlock):
    """
    역추세 블록
    
    과매수/과매도 상태에서 반전을 기대
    """
    
    NAME = "mean_revert"
    DEFAULT_PARAMS = {
        'rsi_period': 14,
        'oversold': 30,
        'overbought': 70,
    }
    
    def generate_signal(self, df: pd.DataFrame) -> float:
        if len(df) < self.params['rsi_period'] + 1:
            return 0.0
        
        close = df['Close']
        delta = close.diff()
        
        gain = delta.where(delta > 0, 0)
        loss = -delta.where(delta < 0, 0)
        
        avg_gain = gain.rolling(self.params['rsi_period']).mean()
        avg_loss = loss.rolling(self.params['rsi_period']).mean()
        
        rs = avg_gain / (avg_loss + 1e-10)
        rsi = 100 - (100 / (1 + rs))
        
        current_rsi = rsi.iloc[-1]
        
        if current_rsi < self.params['oversold']:
            # 과매도 → 매수 신호 (바닥 탈출 기대)
            return (self.params['oversold'] - current_rsi) / self.params['oversold']
        elif current_rsi > self.params['overbought']:
            # 과매수 → 매도 신호
            return -(current_rsi - self.params['overbought']) / (100 - self.params['overbought'])
        else:
            return 0.0


class MomentumBlock(StrategyBlock):
    """
    모멘텀 블록
    
    최근 수익률 기반 모멘텀 측정
    """
    
    NAME = "momentum"
    DEFAULT_PARAMS = {
        'lookback': 20,
        'threshold': 0.05,
    }
    
    def generate_signal(self, df: pd.DataFrame) -> float:
        if len(df) < self.params['lookback']:
            return 0.0
        
        close = df['Close']
        ret = (close.iloc[-1] / close.iloc[-self.params['lookback']] - 1)
        
        threshold = self.params['threshold']
        
        if abs(ret) < threshold / 2:
            return 0.0
        
        # 신호 강도: 수익률을 임계값으로 정규화
        return np.clip(ret / threshold, -1.0, 1.0)


class VolatilityBreakoutBlock(StrategyBlock):
    """
    변동성 돌파 블록
    
    전일 레인지 대비 돌파 감지
    """
    
    NAME = "vol_breakout"
    DEFAULT_PARAMS = {
        'k': 0.5,  # 돌파 계수
        'atr_period': 14,
    }
    
    def generate_signal(self, df: pd.DataFrame) -> float:
        if len(df) < self.params['atr_period'] + 1:
            return 0.0
        
        high = df['High']
        low = df['Low']
        close = df['Close']
        
        # 전일 레인지
        prev_range = high.iloc[-2] - low.iloc[-2]
        
        # 오늘 목표가
        target_up = close.iloc[-2] + prev_range * self.params['k']
        target_down = close.iloc[-2] - prev_range * self.params['k']
        
        current = close.iloc[-1]
        
        if current > target_up:
            return 0.7  # 상방 돌파
        elif current < target_down:
            return -0.7  # 하방 돌파
        else:
            return 0.0


class DefenseBlock(StrategyBlock):
    """
    방어 블록
    
    변동성이 높거나 손실 구간에서 신호 차단/약화
    """
    
    NAME = "defense"
    DEFAULT_PARAMS = {
        'vol_threshold': 0.3,  # 연환산 변동성 임계값
        'mdd_threshold': -0.1,  # MDD 임계값
    }
    
    def generate_signal(self, df: pd.DataFrame) -> float:
        if len(df) < 20:
            return 0.0
        
        close = df['Close']
        returns = close.pct_change().dropna()
        
        # 변동성 확인
        vol = returns.tail(20).std() * np.sqrt(252)
        
        # MDD 확인
        cummax = close.cummax()
        drawdown = (close / cummax - 1).iloc[-1]
        
        # 방어 신호 (음수 = 포지션 축소 권고)
        defense_score = 0.0
        
        if vol > self.params['vol_threshold']:
            defense_score -= (vol - self.params['vol_threshold']) * 2
        
        if drawdown < self.params['mdd_threshold']:
            defense_score -= abs(drawdown - self.params['mdd_threshold']) * 3
        
        return np.clip(defense_score, -1.0, 0.0)


class QualityBlock(StrategyBlock):
    """
    품질 블록
    
    효율적 상승인지 (리스크 대비 수익) 확인
    """
    
    NAME = "quality"
    DEFAULT_PARAMS = {
        'sharpe_threshold': 0.5,
        'lookback': 60,
    }
    
    def generate_signal(self, df: pd.DataFrame) -> float:
        if len(df) < self.params['lookback']:
            return 0.0
        
        close = df['Close']
        returns = close.pct_change().dropna().tail(self.params['lookback'])
        
        if len(returns) < 20:
            return 0.0
        
        # 간이 Sharpe
        mean_ret = returns.mean() * 252
        vol = returns.std() * np.sqrt(252)
        
        if vol < 0.01:
            return 0.0
        
        sharpe = mean_ret / vol
        
        threshold = self.params['sharpe_threshold']
        
        if sharpe > threshold:
            return min(1.0, sharpe / (threshold * 2))
        elif sharpe < -threshold:
            return max(-1.0, sharpe / (threshold * 2))
        else:
            return 0.0


# === 블록 레지스트리 ===

BLOCK_REGISTRY: Dict[str, type] = {
    'trend_follow': TrendFollowBlock,
    'mean_revert': MeanRevertBlock,
    'momentum': MomentumBlock,
    'vol_breakout': VolatilityBreakoutBlock,
    'defense': DefenseBlock,
    'quality': QualityBlock,
}


def create_block(name: str, params: Dict = None) -> StrategyBlock:
    """블록 생성 팩토리"""
    if name not in BLOCK_REGISTRY:
        raise ValueError(f"Unknown block: {name}. Available: {list(BLOCK_REGISTRY.keys())}")
    return BLOCK_REGISTRY[name](params)


class StrategyComposition:
    """
    전략 조합
    
    여러 블록을 조합하여 최종 신호 생성
    "전략 레고" 개념
    """
    
    def __init__(self, blocks: List[Tuple[str, Dict, float]] = None):
        """
        Args:
            blocks: [(block_name, params, weight), ...]
        """
        self.blocks: List[Tuple[StrategyBlock, float]] = []
        
        if blocks:
            for name, params, weight in blocks:
                block = create_block(name, params)
                self.blocks.append((block, weight))
    
    def add_block(self, name: str, params: Dict = None, weight: float = 1.0):
        """블록 추가"""
        block = create_block(name, params)
        self.blocks.append((block, weight))
    
    def generate_signal(self, df: pd.DataFrame) -> float:
        """
        조합된 신호 생성
        
        각 블록의 신호를 가중 평균
        """
        if not self.blocks:
            return 0.0
        
        total_weight = sum(w for _, w in self.blocks)
        if total_weight == 0:
            return 0.0
        
        weighted_signal = 0.0
        for block, weight in self.blocks:
            signal = block.generate_signal(df)
            weighted_signal += signal * weight
        
        return weighted_signal / total_weight
    
    def get_config(self) -> List[BlockConfig]:
        """현재 구성 반환"""
        return [(b.get_config(), w) for b, w in self.blocks]
    
    def to_dict(self) -> List[Dict]:
        """직렬화용 딕셔너리 변환"""
        result = []
        for block, weight in self.blocks:
            config = block.get_config()
            result.append({
                'name': config.name,
                'params': config.params,
                'weight': weight
            })
        return result
    
    @classmethod
    def from_dict(cls, data: List[Dict]) -> 'StrategyComposition':
        """딕셔너리에서 복원"""
        blocks = [(d['name'], d.get('params', {}), d.get('weight', 1.0)) for d in data]
        return cls(blocks)


# === 사전 정의된 조합 (Templates) ===

COMPOSITION_TEMPLATES = {
    'aggressive': [
        ('trend_follow', {'fast_period': 10, 'slow_period': 30}, 1.5),
        ('momentum', {'lookback': 10}, 1.2),
        ('vol_breakout', {'k': 0.6}, 1.0),
    ],
    'balanced': [
        ('trend_follow', {}, 1.0),
        ('momentum', {}, 1.0),
        ('quality', {}, 0.8),
        ('defense', {}, 0.5),
    ],
    'defensive': [
        ('quality', {'sharpe_threshold': 0.8}, 1.5),
        ('defense', {'vol_threshold': 0.25}, 2.0),
        ('mean_revert', {'oversold': 25}, 0.8),
    ],
    'momentum_hunter': [
        ('momentum', {'lookback': 10}, 2.0),
        ('momentum', {'lookback': 20}, 1.5),
        ('trend_follow', {'fast_period': 5, 'slow_period': 20}, 1.0),
    ],
}


def create_composition_from_template(template_name: str) -> StrategyComposition:
    """템플릿에서 조합 생성"""
    if template_name not in COMPOSITION_TEMPLATES:
        raise ValueError(f"Unknown template: {template_name}. Available: {list(COMPOSITION_TEMPLATES.keys())}")
    return StrategyComposition(COMPOSITION_TEMPLATES[template_name])


# === Standalone Test ===
if __name__ == "__main__":
    print("=" * 60)
    print("Strategy Blocks v41 (DSL) - Test")
    print("=" * 60)
    
    import yfinance as yf
    
    # 샘플 데이터
    print("\n[1] Fetching sample data (AAPL)...")
    df = yf.download("AAPL", period="6mo", progress=False, auto_adjust=True)
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    
    print(f"   Data shape: {df.shape}")
    
    # 개별 블록 테스트
    print("\n[2] Individual Block Signals:")
    for name, BlockClass in BLOCK_REGISTRY.items():
        block = BlockClass()
        signal = block.generate_signal(df)
        print(f"   {name:15} : {signal:+.3f}")
    
    # 조합 테스트
    print("\n[3] Composition Signals:")
    for template_name in COMPOSITION_TEMPLATES:
        comp = create_composition_from_template(template_name)
        signal = comp.generate_signal(df)
        print(f"   {template_name:15} : {signal:+.3f}")
    
    # 직렬화 테스트
    print("\n[4] Serialization Test:")
    comp = create_composition_from_template('balanced')
    config = comp.to_dict()
    print(f"   Config: {config}")
    
    restored = StrategyComposition.from_dict(config)
    print(f"   Restored signal: {restored.generate_signal(df):+.3f}")
    
    print("\n[OK] Strategy Blocks v41 Ready")
