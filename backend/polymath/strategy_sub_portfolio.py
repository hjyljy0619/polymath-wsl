# -*- coding: utf-8 -*-
"""
Strategy Sub-Portfolio v1.0 (P1-3)
==================================
[P1-3] Meta Policy Credit Assignment 개선

목적:
- 전략별 가상 서브포트폴리오 (Short/Mid/Long)
- 개별 PnL 산출 및 Thompson Sampling 업데이트
- 정확한 성과 귀속 (Credit Assignment)

사용:
    tracker = StrategySubPortfolio()
    tracker.record_daily_returns({
        'short': 0.02,
        'mid': 0.01,
        'long': -0.005
    })
    updated_weights = tracker.update_thompson_weights()
"""

import json
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple
import numpy as np


class StrategySubPortfolio:
    """
    [P1-3] 전략별 서브포트폴리오 추적기
    
    각 전략(Short/Mid/Long)의 독립적인 PnL을 추적하고
    Thompson Sampling으로 가중치를 업데이트합니다.
    """
    
    STATE_PATH = Path('strategy_sub_portfolio_state.json')
    
    # 기본 전략 설정
    DEFAULT_STRATEGIES = {
        'short': {'initial_weight': 0.2, 'alpha': 1.0, 'beta': 1.0},
        'mid': {'initial_weight': 0.5, 'alpha': 1.0, 'beta': 1.0},
        'long': {'initial_weight': 0.3, 'alpha': 1.0, 'beta': 1.0},
    }
    
    def __init__(self, state_path: str = None, forgetting_factor: float = 0.95):
        """
        Args:
            state_path: 상태 저장 경로
            forgetting_factor: 과거 성과 가중치 감쇠 계수 (0.95 = 20일 반감기)
        """
        self.state_path = Path(state_path) if state_path else self.STATE_PATH
        self.forgetting_factor = forgetting_factor
        self.state = self._load_state()
    
    def _load_state(self) -> dict:
        """상태 로드"""
        if self.state_path.exists():
            try:
                with open(self.state_path, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except (json.JSONDecodeError, IOError) as e:
                print(f"[StrategySubPortfolio] State load error: {e}")
        
        # 초기 상태
        return {
            'strategies': {
                name: {
                    'weight': cfg['initial_weight'],
                    'alpha': cfg['alpha'],
                    'beta': cfg['beta'],
                    'cumulative_return': 0.0,
                    'success_count': 0,
                    'total_count': 0,
                }
                for name, cfg in self.DEFAULT_STRATEGIES.items()
            },
            'daily_history': [],
            'created_at': datetime.now().isoformat(),
            'last_update': None
        }
    
    def _save_state(self):
        """상태 저장"""
        self.state['last_update'] = datetime.now().isoformat()
        try:
            with open(self.state_path, 'w', encoding='utf-8') as f:
                json.dump(self.state, f, indent=2, ensure_ascii=False)
        except Exception as e:
            print(f"[StrategySubPortfolio] Save error: {e}")
    
    def record_daily_returns(self, returns: Dict[str, float], date: str = None):
        """
        일별 전략별 수익률 기록
        
        Args:
            returns: {'short': 0.02, 'mid': 0.01, 'long': -0.005}
            date: 기록 날짜 (기본: 오늘)
        """
        date = date or datetime.now().strftime('%Y-%m-%d')
        
        for strategy, ret in returns.items():
            if strategy not in self.state['strategies']:
                continue
            
            strat = self.state['strategies'][strategy]
            strat['cumulative_return'] += ret
            strat['total_count'] += 1
            
            # 양수 수익 = 성공
            if ret > 0:
                strat['success_count'] += 1
        
        # 이력 저장
        self.state['daily_history'].append({
            'date': date,
            'returns': returns
        })
        
        # 최근 252일만 유지 (1년)
        if len(self.state['daily_history']) > 252:
            self.state['daily_history'] = self.state['daily_history'][-252:]
        
        self._save_state()
        print(f"[StrategySubPortfolio] Recorded returns for {date}")
    
    def update_thompson_weights(self) -> Dict[str, float]:
        """
        [P1-3] Thompson Sampling으로 전략 가중치 업데이트
        
        각 전략의 성공률(양수 수익 비율)을 기반으로
        Beta 분포에서 샘플링하여 가중치를 결정합니다.
        
        Returns:
            업데이트된 가중치 {'short': 0.25, 'mid': 0.45, 'long': 0.30}
        """
        sampled_values = {}
        
        for name, strat in self.state['strategies'].items():
            # [P1-3] Forgetting Factor 적용
            # 과거 성과에 감쇠 적용하여 최근 성과에 더 높은 가중치
            effective_alpha = strat['alpha'] + strat['success_count'] * self.forgetting_factor
            effective_beta = strat['beta'] + (strat['total_count'] - strat['success_count']) * self.forgetting_factor
            
            # Beta 분포에서 샘플링
            sample = np.random.beta(max(effective_alpha, 0.1), max(effective_beta, 0.1))
            sampled_values[name] = sample
        
        # 샘플 값을 가중치로 정규화 (합 = 1)
        total = sum(sampled_values.values())
        if total > 0:
            new_weights = {name: val / total for name, val in sampled_values.items()}
        else:
            new_weights = {name: 1.0 / len(sampled_values) for name in sampled_values}
        
        # 상태 업데이트
        for name, weight in new_weights.items():
            self.state['strategies'][name]['weight'] = round(weight, 4)
        
        self._save_state()
        
        print(f"[StrategySubPortfolio] Thompson Sampling weights: {new_weights}")
        return new_weights
    
    def get_current_weights(self) -> Dict[str, float]:
        """현재 전략 가중치 조회"""
        return {
            name: strat['weight'] 
            for name, strat in self.state['strategies'].items()
        }
    
    def get_strategy_stats(self) -> Dict[str, dict]:
        """전략별 통계 조회"""
        stats = {}
        
        for name, strat in self.state['strategies'].items():
            total = strat['total_count']
            success = strat['success_count']
            
            stats[name] = {
                'weight': strat['weight'],
                'total_days': total,
                'success_days': success,
                'win_rate': success / total if total > 0 else 0.5,
                'cumulative_return': strat['cumulative_return'],
                'avg_daily_return': strat['cumulative_return'] / total if total > 0 else 0.0
            }
        
        return stats
    
    def decay_history(self):
        """
        [P1-3] 이력에 Forgetting Factor 적용
        
        모든 alpha/beta 값에 감쇠 적용하여
        과거 성과의 영향력을 줄입니다.
        """
        for name, strat in self.state['strategies'].items():
            strat['alpha'] *= self.forgetting_factor
            strat['beta'] *= self.forgetting_factor
            strat['success_count'] *= self.forgetting_factor
            strat['total_count'] *= self.forgetting_factor
            
            # 최소값 유지
            strat['alpha'] = max(strat['alpha'], 0.5)
            strat['beta'] = max(strat['beta'], 0.5)
        
        self._save_state()
        print("[StrategySubPortfolio] Applied forgetting factor decay")
    
    def simulate_sub_portfolio_returns(self, 
                                        portfolio_return: float,
                                        regime: str = 'NORMAL') -> Dict[str, float]:
        """
        포트폴리오 총 수익률에서 전략별 가상 수익률 추정
        
        실제로는 각 전략이 독립적으로 운용되어야 하지만,
        데이터 부족 시 이 방법으로 근사 가능합니다.
        
        Args:
            portfolio_return: 포트폴리오 일간 수익률
            regime: 시장 레짐
            
        Returns:
            전략별 추정 수익률
        """
        weights = self.get_current_weights()
        
        # 레짐별 전략 성과 특성 (경험적 가정)
        regime_adjustments = {
            'RISK_ON': {'short': 1.2, 'mid': 1.0, 'long': 0.8},
            'CAUTION': {'short': 0.8, 'mid': 1.0, 'long': 1.1},
            'RISK_OFF': {'short': 0.5, 'mid': 0.8, 'long': 1.3},
            'NORMAL': {'short': 1.0, 'mid': 1.0, 'long': 1.0},
        }
        
        adjustments = regime_adjustments.get(regime, regime_adjustments['NORMAL'])
        
        # 가중치 × 조정계수로 기여도 계산
        contributions = {
            name: weights[name] * adjustments.get(name, 1.0)
            for name in weights
        }
        total_contrib = sum(contributions.values())
        
        # 포트폴리오 수익률을 기여도 비례로 분배
        if total_contrib > 0:
            strategy_returns = {
                name: portfolio_return * (contrib / total_contrib)
                for name, contrib in contributions.items()
            }
        else:
            strategy_returns = {name: portfolio_return / len(weights) for name in weights}
        
        return strategy_returns


# === Test ===
if __name__ == "__main__":
    print("=" * 60)
    print("Strategy Sub-Portfolio v1.0 - Test")
    print("=" * 60)
    
    tracker = StrategySubPortfolio()
    
    # 1. 일별 수익률 기록
    print("\n[1] Recording daily returns...")
    for i in range(10):
        returns = {
            'short': np.random.normal(0.001, 0.02),
            'mid': np.random.normal(0.0008, 0.015),
            'long': np.random.normal(0.0005, 0.01)
        }
        tracker.record_daily_returns(returns)
    
    # 2. Thompson Sampling 업데이트
    print("\n[2] Updating Thompson weights...")
    new_weights = tracker.update_thompson_weights()
    
    # 3. 통계 조회
    print("\n[3] Strategy Stats:")
    stats = tracker.get_strategy_stats()
    for name, stat in stats.items():
        print(f"   {name}: weight={stat['weight']:.2%}, win_rate={stat['win_rate']:.1%}")
    
    print("\n[OK] Strategy Sub-Portfolio Ready")
