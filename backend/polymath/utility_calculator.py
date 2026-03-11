# -*- coding: utf-8 -*-
"""
Utility Calculator V1
=====================
Multi-Objective Utility Function for Strategy Evaluation.

Formula:
    U = CAGR - λ·MDD - μ·Turnover - ν·TailLoss(p10) - κ·Cost

This is the SINGLE source of truth for evaluating:
- Strategy performance
- Champion-Challenger comparison
- Parameter optimization
- Promotion decisions

Reference: User Blueprint Section 2(C)
"""

import numpy as np
from typing import Dict, List, Optional, Any
from dataclasses import dataclass

@dataclass
class UtilityConfig:
    """
    Utility function coefficients.
    These are OPERATIONAL CONSTANTS - change rarely.
    
    Formula (Unified V2):
        U = (Sharpe×0.4 + (1-MDD)×0.4 + (1-CVaR)×0.2)    # Base KPI
          - λ_pr × progress_rate_penalty                  # 찌질 억제
          - λ_eff × efficiency_penalty                    # 효율성 (vol 대비 수익)
          - λ_cost × cost_penalty                         # 거래비용
          - λ_worst × worst_month_penalty                 # 최악월 손실
    """
    # Base penalties (V1)
    lambda_mdd: float = 2.0        # MDD penalty weight
    mu_turnover: float = 0.5       # Turnover penalty weight
    nu_tail: float = 1.5           # Tail loss (p10) penalty weight
    kappa_cost: float = 1.0        # Cost penalty weight
    
    # Extended penalties (V2 - 찌질 억제)
    lambda_progress: float = 0.5   # Progress rate penalty weight
    lambda_efficiency: float = 0.3 # Efficiency penalty weight  
    lambda_worst: float = 1.0      # Worst month penalty weight
    
    # Thresholds for penalties
    progress_rate_threshold: float = 0.5   # Below this = penalty
    efficiency_threshold: float = 0.3      # Below this = penalty
    worst_month_limit: float = -0.15       # Beyond this = severe penalty
    
    # Regime-specific adjustments
    risk_off_multiplier: float = 1.5   # Increase penalties in RISK_OFF
    crisis_multiplier: float = 2.0     # Increase penalties in CRISIS


class UtilityCalculator:
    """
    Production-grade multi-objective utility calculator.
    
    SSOT (Single Source of Truth) for:
    - Champion-Challenger comparison
    - Committee proposal evaluation
    - LLM Proposer optimization target
    - Gate promotion decisions
    """
    
    DEFAULT_CONFIG = UtilityConfig()
    VERSION = "2.1"  # Increment when formula changes
    
    def __init__(self, config: UtilityConfig = None, deployment_config: dict = None):
        self.config = config or self.DEFAULT_CONFIG
        self._deployment_config = deployment_config
        
        # Load from deployment_config if provided
        if deployment_config:
            self._apply_deployment_config(deployment_config)
    
    @classmethod
    def from_config(cls, config_path: str = 'deployment_config.json') -> 'UtilityCalculator':
        """
        Load UtilityCalculator from deployment_config.json (SSOT)
        """
        import json
        from pathlib import Path
        
        try:
            with open(config_path, 'r', encoding='utf-8') as f:
                config = json.load(f)
            return cls(deployment_config=config)
        except Exception as e:
            print(f"[Utility] Config load failed: {e}, using defaults")
            return cls()
    
    def _apply_deployment_config(self, config: dict):
        """Apply settings from deployment_config.json"""
        # Cost model
        cost_model = config.get('cost_model', {})
        if cost_model:
            self.config.kappa_cost = (cost_model.get('fee_bps', 1.5) + 
                                       cost_model.get('slippage_bps', 12.5)) / 100
        
        # Progress rate penalty settings
        pr_penalty = config.get('v37_defense_bucket', {}).get('progress_rate_penalty', {})
        if pr_penalty.get('enabled', False):
            self.config.lambda_progress = pr_penalty.get('bear_low_penalty', 15) / 100
        
        # Gate hard spec
        gate_spec = config.get('gate_hard_spec', {})
        if gate_spec:
            oos = gate_spec.get('oos_validation', {})
            self.config.worst_month_limit = -oos.get('max_oos_mdd', 0.15)
    
    def get_version_hash(self) -> str:
        """
        Return hash of current utility formula for tracking.
        If formula changes, hash changes → old comparisons invalid.
        """
        import hashlib
        formula_str = (
            f"V{self.VERSION}_"
            f"mdd{self.config.lambda_mdd}_"
            f"turn{self.config.mu_turnover}_"
            f"tail{self.config.nu_tail}_"
            f"cost{self.config.kappa_cost}_"
            f"prog{self.config.lambda_progress}_"
            f"eff{self.config.lambda_efficiency}_"
            f"worst{self.config.lambda_worst}"
        )
        return hashlib.md5(formula_str.encode()).hexdigest()[:8]
        
    def calculate(self, 
                  returns: List[float],
                  mdd: float = None,
                  turnover: float = 0.0,
                  cost_pct: float = 0.0,
                  regime: str = 'NORMAL',
                  # V2 Extended Parameters
                  progress_rate: float = None,
                  efficiency_ratio: float = None,
                  worst_month: float = None) -> Dict[str, float]:
        """
        Calculate unified utility score (V2).
        
        Args:
            returns: List of period returns (daily or per-trade)
            mdd: Maximum drawdown (0-1). If None, calculated from returns
            turnover: Annual turnover ratio (e.g., 2.0 = 200% turnover)
            cost_pct: Total cost as percentage of portfolio (e.g., 0.01 = 1%)
            regime: Market regime ('NORMAL', 'RISK_OFF', 'CRISIS')
            progress_rate: 진행률 (0~1). None이면 자동 계산
            efficiency_ratio: 효율성 (return/volatility). None이면 자동 계산
            worst_month: 최악월 수익률 (e.g., -0.15). None이면 자동 계산
            
        Returns:
            Dict with unified utility score and all components
        """
        if not returns or len(returns) < 5:
            return {
                'utility': -999.0,
                'error': 'Insufficient data'
            }
        
        returns_arr = np.array(returns)
        
        # 1. CAGR (annualized)
        total_return = np.prod(1 + returns_arr) - 1
        n_periods = len(returns_arr)
        # Assume daily returns -> annualize
        cagr = (1 + total_return) ** (252 / n_periods) - 1 if n_periods > 0 else 0
        
        # 2. MDD (calculate if not provided)
        if mdd is None:
            cumulative = np.cumprod(1 + returns_arr)
            peak = np.maximum.accumulate(cumulative)
            drawdowns = (peak - cumulative) / peak
            mdd = np.max(drawdowns) if len(drawdowns) > 0 else 0
        
        # 3. Tail Loss (p10)
        p10 = np.percentile(returns_arr, 10)
        tail_loss = abs(min(p10, 0))  # Only penalize negative tail
        
        # 4. CVaR (for KPI formula)
        var_95 = np.percentile(returns_arr, 5)
        cvar = np.mean(returns_arr[returns_arr <= var_95]) if np.any(returns_arr <= var_95) else var_95
        cvar_abs = abs(min(cvar, 0))
        
        # 5. Sharpe Ratio (for KPI formula)
        if len(returns_arr) > 1:
            vol = np.std(returns_arr) * np.sqrt(252)
            sharpe = (cagr - 0.02) / vol if vol > 0 else 0  # Assume 2% risk-free
        else:
            sharpe = 0
            vol = 0
        
        # 6. Progress Rate (자동 계산: 상승일 비율)
        if progress_rate is None:
            up_days = np.sum(returns_arr > 0)
            progress_rate = up_days / len(returns_arr)
        
        # 7. Efficiency Ratio (자동 계산: 누적 변화 / 총 변화)
        if efficiency_ratio is None:
            total_change = abs(cumulative[-1] - 1) if len(returns_arr) > 0 else 0
            total_path = np.sum(np.abs(returns_arr))
            efficiency_ratio = total_change / total_path if total_path > 0 else 0
        
        # 8. Worst Month (자동 계산)
        if worst_month is None:
            # Approximate monthly returns (21 trading days)
            if len(returns_arr) >= 21:
                monthly_returns = []
                for i in range(0, len(returns_arr) - 20, 21):
                    monthly_ret = np.prod(1 + returns_arr[i:i+21]) - 1
                    monthly_returns.append(monthly_ret)
                worst_month = min(monthly_returns) if monthly_returns else np.min(returns_arr)
            else:
                worst_month = np.min(returns_arr)
        
        # 9. Get regime multiplier
        try:
            from regime_constants import normalize_regime, get_utility_multiplier
            normalized_regime = normalize_regime(regime)
            multiplier = get_utility_multiplier(normalized_regime)
        except ImportError:
            if regime in ['CRISIS']:
                multiplier = self.config.crisis_multiplier
            elif regime in ['RISK_OFF', 'BEAR']:
                multiplier = self.config.risk_off_multiplier
            else:
                multiplier = 1.0
            normalized_regime = regime
        
        # ==========================================
        # UNIFIED UTILITY CALCULATION (V2)
        # ==========================================
        
        # Base KPI (헌법 공식)
        kpi_score = (
            sharpe * 0.4 +
            (1 - mdd) * 0.4 +
            (1 - cvar_abs) * 0.2
        )
        
        # V1 Penalties (기존)
        penalty_mdd = self.config.lambda_mdd * mdd * multiplier
        penalty_turnover = self.config.mu_turnover * turnover * multiplier
        penalty_tail = self.config.nu_tail * tail_loss * multiplier
        penalty_cost = self.config.kappa_cost * cost_pct * multiplier
        
        # V2 Penalties (찌질 억제)
        # Progress Rate Penalty: 진행률이 threshold 미만일 때 감점
        if progress_rate < self.config.progress_rate_threshold:
            penalty_progress = self.config.lambda_progress * (
                self.config.progress_rate_threshold - progress_rate
            ) * multiplier
        else:
            penalty_progress = 0
        
        # Efficiency Penalty: 효율성이 낮을 때 감점
        if efficiency_ratio < self.config.efficiency_threshold:
            penalty_efficiency = self.config.lambda_efficiency * (
                self.config.efficiency_threshold - efficiency_ratio
            ) * multiplier
        else:
            penalty_efficiency = 0
        
        # Worst Month Penalty: 최악월이 limit 초과 시 감점
        if worst_month < self.config.worst_month_limit:
            penalty_worst = self.config.lambda_worst * abs(
                worst_month - self.config.worst_month_limit
            ) * multiplier
        else:
            penalty_worst = 0
        
        # Total Penalty
        total_penalty_v1 = penalty_mdd + penalty_turnover + penalty_tail + penalty_cost
        total_penalty_v2 = penalty_progress + penalty_efficiency + penalty_worst
        total_penalty = total_penalty_v1 + total_penalty_v2
        
        # Final Utility = KPI - Penalties (normalized to ~0-1 scale)
        utility = kpi_score - total_penalty
        
        return {
            'utility': float(utility),
            'kpi_score': float(kpi_score),
            'cagr': float(cagr),
            'sharpe': float(sharpe),
            'mdd': float(mdd),
            'cvar': float(cvar_abs),
            'turnover': float(turnover),
            'tail_loss_p10': float(tail_loss),
            'cost_pct': float(cost_pct),
            'progress_rate': float(progress_rate),
            'efficiency_ratio': float(efficiency_ratio),
            'worst_month': float(worst_month),
            'regime': regime,
            'multiplier': float(multiplier),
            'penalties': {
                'mdd': float(penalty_mdd),
                'turnover': float(penalty_turnover),
                'tail': float(penalty_tail),
                'cost': float(penalty_cost),
                'progress': float(penalty_progress),
                'efficiency': float(penalty_efficiency),
                'worst_month': float(penalty_worst),
                'total_v1': float(total_penalty_v1),
                'total_v2': float(total_penalty_v2),
                'total': float(total_penalty)
            }
        }
    
    def compare(self, 
                champion_returns: List[float],
                challenger_returns: List[float],
                champion_meta: Dict = None,
                challenger_meta: Dict = None,
                regime: str = 'NORMAL') -> Dict[str, Any]:
        """
        Compare two strategies using utility function.
        
        Args:
            champion_returns: Return series for champion
            challenger_returns: Return series for challenger
            champion_meta: Optional {turnover, cost_pct} for champion
            challenger_meta: Optional {turnover, cost_pct} for challenger
            regime: Market regime
            
        Returns:
            Comparison result with winner and delta
        """
        champ_meta = champion_meta or {}
        chall_meta = challenger_meta or {}
        
        champ_util = self.calculate(
            champion_returns,
            turnover=champ_meta.get('turnover', 0),
            cost_pct=champ_meta.get('cost_pct', 0),
            regime=regime
        )
        
        chall_util = self.calculate(
            challenger_returns,
            turnover=chall_meta.get('turnover', 0),
            cost_pct=chall_meta.get('cost_pct', 0),
            regime=regime
        )
        
        if 'error' in champ_util or 'error' in chall_util:
            return {
                'valid': False,
                'error': champ_util.get('error') or chall_util.get('error')
            }
        
        delta = chall_util['utility'] - champ_util['utility']
        
        return {
            'valid': True,
            'champion': champ_util,
            'challenger': chall_util,
            'delta': float(delta),
            'winner': 'challenger' if delta > 0 else 'champion',
            'improvement_pct': float(delta / abs(champ_util['utility']) * 100) if champ_util['utility'] != 0 else 0
        }
    
    def calculate_from_metrics(self, metrics: Dict) -> float:
        """
        Calculate utility from pre-computed metrics dict.
        
        Args:
            metrics: Dict with 'cagr', 'mdd', 'turnover', 'p10', 'cost_pct', 'regime'
            
        Returns:
            Utility score
        """
        cagr = metrics.get('cagr', 0)
        mdd = metrics.get('mdd', 0)
        turnover = metrics.get('turnover', 0)
        p10 = metrics.get('p10', 0)
        cost_pct = metrics.get('cost_pct', 0)
        regime = metrics.get('regime', 'NORMAL')
        
        # Get regime multiplier
        if regime == 'CRISIS':
            multiplier = self.config.crisis_multiplier
        elif regime == 'RISK_OFF':
            multiplier = self.config.risk_off_multiplier
        else:
            multiplier = 1.0
        
        tail_loss = abs(min(p10, 0))
        
        utility = cagr - (
            self.config.lambda_mdd * mdd * multiplier +
            self.config.mu_turnover * turnover * multiplier +
            self.config.nu_tail * tail_loss * multiplier +
            self.config.kappa_cost * cost_pct * multiplier
        )
        
        return float(utility)


# Singleton instance for easy import
UTILITY = UtilityCalculator()


if __name__ == "__main__":
    # Test
    calc = UtilityCalculator()
    
    # Mock returns
    good_returns = [0.01, 0.02, -0.005, 0.015, 0.01] * 20  # 100 days
    bad_returns = [0.005, -0.02, 0.01, -0.01, 0.005] * 20
    
    result_good = calc.calculate(good_returns, turnover=1.5, cost_pct=0.01)
    result_bad = calc.calculate(bad_returns, turnover=2.5, cost_pct=0.02)
    
    print("Good Strategy:", result_good)
    print("Bad Strategy:", result_bad)
    
    comparison = calc.compare(bad_returns, good_returns)
    print("Comparison:", comparison)
    
    print("\n[OK] Utility Calculator Ready")
