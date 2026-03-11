# -*- coding: utf-8 -*-
"""
Backtest Types v42
==================
표준 백테스트 결과 타입 정의

모든 백테스트 함수가 동일한 형식을 반환하도록 통일하여
WFV, EvolutionEngine, Fitness 계산이 "한 몸"으로 작동하게 함.
"""

from dataclasses import dataclass, asdict
from typing import Optional, Dict, Any


@dataclass
class BacktestResult:
    """
    [v42+] 표준 백테스트 결과 타입 (스키마 강제화)
    
    모든 백테스트 함수는 이 형식을 반환해야 함.
    WFV, EvolutionEngine, Rollback 등 모든 모듈이 이 키들을 기대함.
    """
    # === 필수 필드 ===
    total_return: float      # 총 수익률 (예: 0.15 = +15%)
    mdd: float               # 최대낙폭, 양수로 표현 (예: 0.12 = -12%)
    sharpe: float            # 샤프 비율 (연간화)
    
    # === 리스크 메트릭 ===
    cvar_5: float = 0.0      # 5% CVaR (좌측 꼬리 리스크)
    worst_month: float = 0.0 # 최악 월간 손실, 양수로 표현
    
    # === 운영 메트릭 ===
    turnover: float = 0.0          # 월간 평균 회전율
    avg_progress_rate: float = 0.5 # 평균 진행률 (ATR 대비)
    recovery_days: int = 0         # MDD 회복까지 걸린 기간
    
    # === 파생 필드 ===
    fitness: float = 0.0           # 적합도 점수 (EvolutionEngine에서 계산)
    
    # === 메타 정보 ===
    scenario_name: str = ""        # 시나리오 이름
    period: str = ""               # 기간 문자열
    benchmark_return: float = 0.0  # 벤치마크 수익률
    
    # === [v42+] 스키마 메타데이터 (강제 표준화) ===
    sharpe_basis: str = "daily_annualized"  # Sharpe 계산 기준
    mdd_period: str = "full"                # MDD 산출 기간 (full/1y/6m)
    turnover_basis: str = "monthly"         # 회전율 기준 (daily/monthly/annual)
    cost_included: bool = False             # 비용 포함 여부
    fitness_version: str = "v42"            # Fitness 계산 버전
    fitness_weights: str = ""               # Fitness 가중치 (JSON 문자열)
    
    def to_dict(self) -> Dict[str, Any]:
        """딕셔너리로 변환 (기존 코드 호환)"""
        return asdict(self)
    
    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> 'BacktestResult':
        """딕셔너리에서 생성 (기존 코드 호환)"""
        return cls(
            total_return=d.get('total_return', d.get('Strategy', 0.0)),
            mdd=abs(d.get('mdd', 0.0)),
            sharpe=d.get('sharpe', 0.0),
            cvar_5=d.get('cvar_5', 0.0),
            worst_month=abs(d.get('worst_month', 0.0)),
            turnover=d.get('turnover', 0.0),
            avg_progress_rate=d.get('avg_progress_rate', 0.5),
            recovery_days=d.get('recovery_days', 0),
            fitness=d.get('fitness', 0.0),
            scenario_name=d.get('scenario_name', d.get('Scenario', '')),
            period=d.get('period', d.get('Period', '')),
            benchmark_return=d.get('benchmark_return', d.get('Benchmark', 0.0)),
            # [v42+] 메타데이터
            sharpe_basis=d.get('sharpe_basis', 'daily_annualized'),
            mdd_period=d.get('mdd_period', 'full'),
            turnover_basis=d.get('turnover_basis', 'monthly'),
            cost_included=d.get('cost_included', False),
            fitness_version=d.get('fitness_version', 'v42'),
            fitness_weights=d.get('fitness_weights', '')
        )
    
    def is_valid_for_wfv(self) -> bool:
        """WFV 검증 통과 가능 여부 (기본 체크)"""
        return self.mdd < 0.15 and self.sharpe > 0.5
    
    def validate_schema(self) -> tuple:
        """
        [v42+] 스키마 유효성 검증
        
        Returns:
            (is_valid, errors): 유효성 여부와 오류 목록
        """
        errors = []
        
        # Sharpe 기준 검증
        valid_sharpe_bases = ['daily_annualized', 'monthly_annualized', 'raw']
        if self.sharpe_basis not in valid_sharpe_bases:
            errors.append(f"sharpe_basis '{self.sharpe_basis}' not in {valid_sharpe_bases}")
        
        # MDD 기간 검증
        valid_mdd_periods = ['full', '1y', '6m', '3m']
        if self.mdd_period not in valid_mdd_periods:
            errors.append(f"mdd_period '{self.mdd_period}' not in {valid_mdd_periods}")
        
        # 회전율 기준 검증
        valid_turnover_bases = ['daily', 'monthly', 'annual']
        if self.turnover_basis not in valid_turnover_bases:
            errors.append(f"turnover_basis '{self.turnover_basis}' not in {valid_turnover_bases}")
        
        # 값 범위 검증
        if self.mdd < 0:
            errors.append(f"mdd should be positive (got {self.mdd})")
        if self.mdd > 1:
            errors.append(f"mdd should be <= 1 (got {self.mdd})")
        
        # [P0-3] worst_month은 항상 양수 (손실 크기)
        if self.worst_month < 0:
            errors.append(f"worst_month should be positive (got {self.worst_month})")
        
        return len(errors) == 0, errors


def calculate_mdd(equity_curve) -> tuple:
    """
    Equity Curve에서 MDD와 회복 기간 계산
    
    Args:
        equity_curve: 누적 수익률 시리즈 또는 리스트
        
    Returns:
        (mdd, recovery_days)
    """
    import numpy as np
    import pandas as pd
    
    if isinstance(equity_curve, list):
        equity_curve = pd.Series(equity_curve)
    
    if len(equity_curve) < 2:
        return 0.0, 0
    
    # Rolling Maximum
    rolling_max = equity_curve.cummax()
    
    # Drawdown
    drawdown = (equity_curve - rolling_max) / rolling_max
    
    # MDD
    mdd = abs(drawdown.min())
    
    # Recovery Days (간단 버전: MDD 발생 후 회복까지)
    if mdd < 0.01:
        return 0.0, 0
    
    mdd_idx = drawdown.idxmin()
    recovery_section = equity_curve.loc[mdd_idx:]
    peak_before = rolling_max.loc[mdd_idx]
    
    recovered_mask = recovery_section >= peak_before
    if recovered_mask.any():
        recovery_idx = recovered_mask.idxmax()
        try:
            recovery_days = (recovery_idx - mdd_idx).days
        except:
            recovery_days = int(recovery_section.index.get_loc(recovery_idx) - 
                              recovery_section.index.get_loc(mdd_idx))
    else:
        recovery_days = len(recovery_section)
    
    return mdd, recovery_days


def calculate_sharpe(returns, risk_free_rate: float = 0.02) -> float:
    """
    연간화된 샤프 비율 계산
    
    Args:
        returns: 일간 수익률 시리즈
        risk_free_rate: 무위험 수익률 (연간, 기본 2%)
        
    Returns:
        float: 연간화된 샤프 비율
    """
    import numpy as np
    import pandas as pd
    
    if isinstance(returns, list):
        returns = pd.Series(returns)
    
    if len(returns) < 20:
        return 0.0
    
    # 일간 무위험 수익률
    daily_rf = risk_free_rate / 252
    
    excess_returns = returns - daily_rf
    
    mean_excess = excess_returns.mean()
    std_excess = excess_returns.std()
    
    if std_excess == 0 or np.isnan(std_excess):
        return 0.0
    
    # 연간화: √252
    sharpe = (mean_excess / std_excess) * np.sqrt(252)
    
    return float(sharpe)


def calculate_cvar(returns, percentile: float = 0.05) -> float:
    """
    CVaR (Conditional Value at Risk) 계산
    
    Args:
        returns: 일간 수익률 시리즈
        percentile: 퍼센타일 (기본 5%)
        
    Returns:
        float: CVaR (양수로 반환)
    """
    import numpy as np
    import pandas as pd
    
    if isinstance(returns, list):
        returns = pd.Series(returns)
    
    if len(returns) < 20:
        return 0.03  # 보수적 기본값
    
    # 하위 percentile%의 평균
    var_threshold = returns.quantile(percentile)
    tail_returns = returns[returns <= var_threshold]
    
    if len(tail_returns) == 0:
        return 0.03
    
    cvar = abs(tail_returns.mean())
    
    return float(cvar)


# === Test ===
if __name__ == "__main__":
    print("=" * 60)
    print("Backtest Types v42 - Test")
    print("=" * 60)
    
    # 1. BacktestResult 생성 테스트
    result = BacktestResult(
        total_return=0.15,
        mdd=0.12,
        sharpe=1.2,
        cvar_5=0.04,
        worst_month=0.08,
        scenario_name="Test Scenario"
    )
    
    print(f"\n[1] BacktestResult:")
    print(f"   Total Return: {result.total_return*100:.1f}%")
    print(f"   MDD: {result.mdd*100:.1f}%")
    print(f"   Sharpe: {result.sharpe:.2f}")
    print(f"   WFV Valid: {result.is_valid_for_wfv()}")
    
    # 2. Dict 변환 테스트
    d = result.to_dict()
    print(f"\n[2] to_dict(): {list(d.keys())[:5]}...")
    
    # 3. Dict에서 생성 테스트
    old_format = {'Strategy': 0.10, 'Benchmark': 0.08, 'Scenario': 'Old Test'}
    converted = BacktestResult.from_dict(old_format)
    print(f"\n[3] from_dict (legacy): total_return={converted.total_return}")
    
    print("\n[OK] Backtest Types Ready")
