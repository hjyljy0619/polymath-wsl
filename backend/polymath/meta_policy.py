# -*- coding: utf-8 -*-
"""
Meta Policy v40 (Thompson Sampling)
===================================
단기/중기/장기 전략 중 어떤 것을 선택할지 학습

핵심:
- 각 전략의 성공/실패를 Beta 분포로 추적
- Thompson Sampling으로 탐색과 활용 균형
- 시장 상태에 따라 적응적 선택
"""

import json
import numpy as np
from datetime import datetime
from pathlib import Path
from typing import Dict, Tuple, Optional
from dataclasses import dataclass, field, asdict


@dataclass
class StrategyBelief:
    """전략에 대한 믿음 (Beta 분포)"""
    alpha: float = 1.0      # 성공 카운트 + 1
    beta: float = 1.0       # 실패 카운트 + 1
    total_reward: float = 0.0
    n_selections: int = 0
    last_selected: str = ""
    
    @property
    def mean(self) -> float:
        """베타 분포의 평균 (성공 확률 추정)"""
        return self.alpha / (self.alpha + self.beta)
    
    @property
    def variance(self) -> float:
        """베타 분포의 분산 (불확실성)"""
        ab = self.alpha + self.beta
        return (self.alpha * self.beta) / (ab * ab * (ab + 1))
    
    def sample(self) -> float:
        """베타 분포에서 샘플링"""
        return np.random.beta(self.alpha, self.beta)
    
    def update(self, reward: float, threshold: float = 0.0, weight: float = 1.0,
                volatility: float = None, forgetting_factor: float = 0.99):
        """
        [P1-B Fix] 결과에 따라 믿음 업데이트 (리스크 조정 + 감쇠)
        
        Args:
            reward: 결과 보상 (raw return)
            threshold: 성공 기준
            weight: 해당 전략의 실행 비중 (Attribution)
            volatility: 수익률 표준편차 (있으면 Sharpe proxy 사용)
            forgetting_factor: 감쇠 계수 (0.99 = 1% 하루 감쇠, 레짐 적응용)
        """
        self.n_selections += 1
        self.total_reward += reward
        self.last_selected = datetime.now().isoformat()
        
        # [P1-B Fix 1] Forgetting Factor - 과거 학습 감쇠 (레짐 변화 적응)
        # alpha/beta가 커지면 새 정보의 영향이 줄어드는 문제 해결
        self.alpha *= forgetting_factor
        self.beta *= forgetting_factor
        
        # 최소값 유지 (완전히 0 방지)
        self.alpha = max(self.alpha, 1.0)
        self.beta = max(self.beta, 1.0)
        
        # [P1-B Fix 2] Sharpe Proxy - 리스크 조정 보상
        # raw return 대신 변동성 조정된 값 사용
        if volatility is not None and volatility > 0.001:
            risk_adjusted_reward = reward / volatility  # Sharpe-like
            # 스케일 조정 (일반적인 Sharpe는 연간화하지만 여기선 일별 기준)
            risk_adjusted_reward = risk_adjusted_reward * 0.1  # 스케일 다운
        else:
            risk_adjusted_reward = reward
        
        # 가중치만큼 업데이트 강도 조절 (최소 0.1)
        scale = max(0.1, weight)
        
        # 보상이 임계값 이상이면 성공, 아니면 실패
        if risk_adjusted_reward > threshold:
            # 성공: alpha 증가
            increase = (1 + min(abs(risk_adjusted_reward) * 10, 2)) * scale
            self.alpha += increase
        else:
            # 실패: beta 증가
            increase = (1 + min(abs(risk_adjusted_reward) * 10, 2)) * scale
            self.beta += increase


class MetaPolicy:
    """
    메타 정책 - Thompson Sampling 기반 전략 선택기
    
    "인간처럼" 좋았던 전략을 더 자주 쓰되, 
    가끔은 다른 전략도 시도하는 탐색-활용 균형
    """
    
    STRATEGIES = ['short', 'mid', 'long']
    
    def __init__(self, state_path: str = 'meta_policy_state.json'):
        self.state_path = Path(state_path)
        self.beliefs: Dict[str, StrategyBelief] = {}
        
        # 레짐별 보너스 (레짐에 따라 특정 전략 선호)
        self.regime_bonus = {
            'RISK_ON': {'short': 0.0, 'mid': 0.1, 'long': 0.15},
            'CAUTION': {'short': 0.05, 'mid': 0.1, 'long': 0.0},
            'RISK_OFF': {'short': 0.15, 'mid': 0.0, 'long': -0.1},
            'CRISIS': {'short': 0.2, 'mid': -0.1, 'long': -0.2},
        }
        
        self.last_weights = {} # [P2-3] 마지막 실행 가중치 (Attribution용)
        
        self._load_state()
    
    def _load_state(self):
        """저장된 상태 로드"""
        if self.state_path.exists():
            try:
                with open(self.state_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    for strategy in self.STRATEGIES:
                        if strategy in data:
                            self.beliefs[strategy] = StrategyBelief(**data[strategy])
                        else:
                            self.beliefs[strategy] = StrategyBelief()
                    
                    self.last_weights = data.get('last_weights', {})
                print("[MetaPolicy] State loaded")
            except Exception as e:
                print(f"[MetaPolicy] Failed to load state: {e}")
                self._init_beliefs()
        else:
            self._init_beliefs()
    
    def _init_beliefs(self):
        """초기 믿음 설정"""
        for strategy in self.STRATEGIES:
            self.beliefs[strategy] = StrategyBelief()
        print("[MetaPolicy] Initialized with uniform beliefs")
    
    def save_state(self):
        """상태 저장 (Atomic + Attribution Info)"""
        try:
            from atomic_file_ops import atomic_save_json
            data = {name: asdict(belief) for name, belief in self.beliefs.items()}
            data['last_weights'] = self.last_weights
            atomic_save_json(str(self.state_path), data)
        except Exception as e:
            print(f"[MetaPolicy] Failed to save state: {e}")

    def update_feedback(self, daily_return: float):
        """
        [New] 피드백 루프: 일일 수익률로 Thompson Sampling 업데이트
        가장 비중이 높았던 전략(주력 전략)에 대해 보상/처벌 적용
        
        Args:
            daily_return: 하루 포트폴리오 수익률 (예: 0.01 = 1%)
        """
        # 현재 가장 확률이 높은 전략 식별 (비중이 가장 큰 것)
        # 주의: select_weights 호출 시 저장된 마지막 state가 없으므로 
        # 여기서는 가장 최근에 선택된(sample값이 가장 컸던) 전략을 추정하거나
        # 단순히 모든 전략에 대해 가중치만큼 보상을 분배할 수도 있음.
        # 여기서는 "Soft Voting"이므로 가중치 비례 업데이트가 더 적절함.
        
        # 하지만 단순화를 위해, 가중치 상위 1개 전략에 대해서만 업데이트
        # (혹은 저장된 가중치 정보를 로드해야 함)
        
        # [P2-3] Attribution 기반 업데이트
        # 지난번 실행 시 부여한 가중치(Realized Weights)만큼 보상 분배
        
        if not self.last_weights:
            # 정보가 없으면 가장 유력한 전략 하나만 업데이트 (fallback)
            best_strategy = max(self.beliefs, key=lambda k: self.beliefs[k].mean)
            self.beliefs[best_strategy].update(reward=daily_return, threshold=0.0, weight=1.0)
            print(f"  [Meta Feedback] Updated '{best_strategy}' (Fallback) with return {daily_return*100:.2f}%")
        else:
            # 가중치가 있었던 모든 전략 업데이트
            print(f"  [Meta Feedback] Attribution Update (R={daily_return*100:.2f}%):")
            for strategy, weight in self.last_weights.items():
                if strategy in self.beliefs and weight > 0.01:
                    self.beliefs[strategy].update(reward=daily_return, threshold=0.0, weight=weight)
                    
                    b = self.beliefs[strategy]
                    print(f"    - {strategy} (w={weight:.2f}): a={b.alpha:.2f}, b={b.beta:.2f}")
        
        self.save_state()
    
    def update_feedback_with_shadow_pnl(self, strategy_signals: dict, price_change: float):
        """
        [R2] 섀도우 포트폴리오 기반 Attribution
        
        각 전략의 신호가 독립적으로 실행되었다면 얻었을 PnL로 업데이트.
        이 방식이 단순 가중치 비례보다 정확한 기여도 추정 제공.
        
        Args:
            strategy_signals: 전략별 신호
                {
                    'short': {'exposure': 0.3, 'direction': 1},
                    'mid': {'exposure': 0.5, 'direction': 1},
                    'long': {'exposure': 0.2, 'direction': -1}
                }
            price_change: 당일 가격 변화율 (예: 0.02 = +2%)
        """
        print(f"  [Meta] Shadow PnL Attribution (price change: {price_change*100:.2f}%)")
        
        for strategy, signal in strategy_signals.items():
            if strategy not in self.beliefs:
                continue
            
            exposure = signal.get('exposure', 0)
            direction = signal.get('direction', 1)  # 1=long, -1=short
            
            # 섀도우 PnL: 해당 전략이 독립 실행 시 얻었을 수익
            shadow_pnl = exposure * direction * price_change
            
            # 업데이트 (weight=1.0으로 귀속 비율 적용하지 않음)
            old_mean = self.beliefs[strategy].mean
            self.beliefs[strategy].update(reward=shadow_pnl, threshold=0.0, weight=1.0)
            new_mean = self.beliefs[strategy].mean
            
            print(f"    {strategy}: shadow_pnl={shadow_pnl*100:.3f}%, mean {old_mean:.3f} -> {new_mean:.3f}")
        
        self.save_state()
    
    def is_update_allowed(self) -> tuple:
        """
        [R5] 업데이트 허용 여부 확인 (쿨다운 체크)
        
        승격 직후에는 가중치 업데이트도 금지하여 안정화 기간 보장.
        
        Returns:
            (allowed, reason)
        """
        from pathlib import Path
        import json
        from datetime import datetime
        
        cooldown_file = Path('evolution_cycle_state.json')
        cooldown_days = 7  # 기본 7일 쿨다운
        
        if cooldown_file.exists():
            try:
                with open(cooldown_file, 'r', encoding='utf-8') as f:
                    state = json.load(f)
                
                last_promotion = state.get('last_promotion')
                if last_promotion:
                    promo_date = datetime.fromisoformat(last_promotion)
                    days_since = (datetime.now() - promo_date).days
                    
                    if days_since < cooldown_days:
                        remaining = cooldown_days - days_since
                        return False, f"Cooldown: {remaining} days remaining since last promotion"
            except Exception as e:
                print(f"[MetaPolicy] Cooldown check failed: {e}")
        
        return True, "OK"
    
    def select(self, market_state: dict = None) -> str:
        """
        Thompson Sampling으로 전략 선택
        
        Args:
            market_state: 시장 상태 {'regime': 'RISK_ON', 'vix': 15, ...}
            
        Returns:
            선택된 전략 ('short', 'mid', 'long')
        """
        regime = market_state.get('regime', 'CAUTION') if market_state else 'CAUTION'
        
        # 각 전략에서 샘플링
        samples = {}
        for strategy in self.STRATEGIES:
            # 베타 분포에서 샘플
            base_sample = self.beliefs[strategy].sample()
            
            # 레짐 보너스 적용
            bonus = self.regime_bonus.get(regime, {}).get(strategy, 0)
            
            samples[strategy] = base_sample + bonus
        
        # 가장 높은 샘플의 전략 선택
        selected = max(samples, key=samples.get)
        
        print(f"[MetaPolicy] Selected: {selected.upper()} "
              f"(samples: {', '.join(f'{k}={v:.3f}' for k,v in samples.items())})")
        
        return selected
    
    def select_weights(self, market_state: dict = None) -> Dict[str, float]:
        """
        각 전략의 가중치 반환 (소프트 선택)
        
        Thompson Sampling의 확률적 특성을 활용해
        여러 전략을 동시에 사용하되 비중을 다르게 함
        
        Returns:
            {'short': 0.2, 'mid': 0.5, 'long': 0.3}
        """
        regime = market_state.get('regime', 'CAUTION') if market_state else 'CAUTION'
        
        # 여러 번 샘플링해서 선택 빈도로 가중치 결정
        n_samples = 100
        selection_counts = {s: 0 for s in self.STRATEGIES}
        
        for _ in range(n_samples):
            samples = {}
            for strategy in self.STRATEGIES:
                base_sample = self.beliefs[strategy].sample()
                bonus = self.regime_bonus.get(regime, {}).get(strategy, 0)
                samples[strategy] = base_sample + bonus
            
            best = max(samples, key=samples.get)
            selection_counts[best] += 1
        
        # 빈도를 가중치로 변환
        weights = {s: count / n_samples for s, count in selection_counts.items()}
        
        print(f"[MetaPolicy] Weights: {', '.join(f'{k}={v:.2f}' for k,v in weights.items())}")
        
        # [P2-3] 선택된 가중치 저장 (다음날 피드백용)
        self.last_weights = weights
        self.save_state()
        
        return weights
    
    def update(self, strategy: str, reward: float, 
               success_threshold: float = 0.0):
        """
        전략 결과로 믿음 업데이트
        
        Args:
            strategy: 사용한 전략 ('short', 'mid', 'long')
            reward: 결과 보상 (예: 수익률)
            success_threshold: 성공/실패 기준
        """
        if strategy not in self.beliefs:
            print(f"[MetaPolicy] Unknown strategy: {strategy}")
            return
        
        old_mean = self.beliefs[strategy].mean
        self.beliefs[strategy].update(reward, success_threshold)
        new_mean = self.beliefs[strategy].mean
        
        print(f"[MetaPolicy] Updated {strategy}: "
              f"mean {old_mean:.3f} -> {new_mean:.3f} "
              f"(reward: {reward*100:.2f}%)")
        
        self.save_state()  # [Audit Fix] Was _save_state() - unified to save_state()
    
    def get_summary(self) -> dict:
        """현재 믿음 요약"""
        summary = {}
        for strategy, belief in self.beliefs.items():
            summary[strategy] = {
                'mean': round(belief.mean, 4),
                'variance': round(belief.variance, 6),
                'n_selections': belief.n_selections,
                'total_reward': round(belief.total_reward, 4),
                'alpha': round(belief.alpha, 2),
                'beta': round(belief.beta, 2),
            }
        return summary
    
    def reset(self):
        """믿음 초기화"""
        self._init_beliefs()
        self.save_state()  # [Audit Fix] Was _save_state() - unified to save_state()
        print("[MetaPolicy] Reset to uniform beliefs")


class AdaptiveMetaPolicy(MetaPolicy):
    """
    적응형 메타 정책 - 시장 지표 기반 추가 조정
    """
    
    def __init__(self, state_path: str = 'meta_policy_state.json'):
        super().__init__(state_path)
        
        # 시장 지표별 전략 선호도 조정
        self.indicator_adjustments = {
            'high_vix': {'short': 0.1, 'mid': -0.05, 'long': -0.1},
            'low_vix': {'short': -0.05, 'mid': 0.05, 'long': 0.1},
            'strong_trend': {'short': -0.1, 'mid': 0.15, 'long': 0.1},
            'weak_trend': {'short': 0.1, 'mid': -0.05, 'long': -0.05},
            'high_sentiment': {'short': 0.05, 'mid': 0.1, 'long': 0.05},
            'low_sentiment': {'short': 0.1, 'mid': -0.1, 'long': -0.15},
        }
    
    def select(self, market_state: dict = None) -> str:
        """시장 지표를 반영한 전략 선택"""
        if not market_state:
            return super().select(market_state)
        
        regime = market_state.get('regime', 'CAUTION')
        
        # 기본 샘플링
        samples = {}
        for strategy in self.STRATEGIES:
            base_sample = self.beliefs[strategy].sample()
            bonus = self.regime_bonus.get(regime, {}).get(strategy, 0)
            samples[strategy] = base_sample + bonus
        
        # 시장 지표 기반 추가 조정
        vix = market_state.get('vix', 20)
        trend_strength = market_state.get('trend_strength', 0)
        sentiment = market_state.get('sentiment', 0.5)
        
        # VIX 조정
        if vix > 25:
            adj = self.indicator_adjustments['high_vix']
        elif vix < 15:
            adj = self.indicator_adjustments['low_vix']
        else:
            adj = {s: 0 for s in self.STRATEGIES}
        
        for s in self.STRATEGIES:
            samples[s] += adj.get(s, 0)
        
        # 추세 강도 조정
        if trend_strength > 0.05:
            adj = self.indicator_adjustments['strong_trend']
        elif trend_strength < -0.02:
            adj = self.indicator_adjustments['weak_trend']
        else:
            adj = {s: 0 for s in self.STRATEGIES}
        
        for s in self.STRATEGIES:
            samples[s] += adj.get(s, 0)
        
        # 센티먼트 조정 (있을 경우)
        if sentiment > 0.6:
            adj = self.indicator_adjustments['high_sentiment']
        elif sentiment < 0.4:
            adj = self.indicator_adjustments['low_sentiment']
        else:
            adj = {s: 0 for s in self.STRATEGIES}
        
        for s in self.STRATEGIES:
            samples[s] += adj.get(s, 0)
        
        # 최종 선택
        selected = max(samples, key=samples.get)
        
        print(f"[AdaptiveMetaPolicy] Selected: {selected.upper()} "
              f"(VIX={vix:.0f}, trend={trend_strength:.2f})")
        
        return selected


# === Standalone Test ===
if __name__ == "__main__":
    print("=" * 60)
    print("Meta Policy v40 (Thompson Sampling) - Test")
    print("=" * 60)
    
    policy = AdaptiveMetaPolicy()
    
    # 1. 초기 상태
    print("\n[1] Initial Beliefs:")
    for strategy, info in policy.get_summary().items():
        print(f"   {strategy}: mean={info['mean']:.3f}, n={info['n_selections']}")
    
    # 2. 다양한 시장 상태에서 선택
    print("\n[2] Selection in Different Regimes:")
    test_states = [
        {'regime': 'RISK_ON', 'vix': 12, 'trend_strength': 0.08},
        {'regime': 'RISK_OFF', 'vix': 30, 'trend_strength': -0.05},
        {'regime': 'CRISIS', 'vix': 45, 'trend_strength': -0.15},
    ]
    
    for state in test_states:
        print(f"\n   State: {state}")
        selected = policy.select(state)
        weights = policy.select_weights(state)
    
    # 3. 학습 시뮬레이션
    print("\n[3] Learning Simulation:")
    
    # 단기 전략이 좋은 결과
    policy.update('short', reward=0.05)  # +5%
    policy.update('short', reward=0.03)  # +3%
    
    # 장기 전략이 나쁜 결과
    policy.update('long', reward=-0.08)  # -8%
    
    # 중기 전략 중간 결과
    policy.update('mid', reward=0.02)   # +2%
    
    print("\n[4] Updated Beliefs:")
    for strategy, info in policy.get_summary().items():
        print(f"   {strategy}: mean={info['mean']:.3f}, "
              f"alpha={info['alpha']:.1f}, beta={info['beta']:.1f}")
    
    # 5. 학습 후 선택 변화
    print("\n[5] Selection After Learning:")
    state = {'regime': 'CAUTION', 'vix': 20, 'trend_strength': 0}
    for _ in range(3):
        policy.select(state)
    
    print("\n[OK] Meta Policy v40 Ready")
