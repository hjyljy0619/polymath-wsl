# -*- coding: utf-8 -*-
"""
Safety Constants v1.0
=====================
[단일 소스 오브 트루스] 안전/정책 제약 상수 통합

문제:
- MetaPolicyValidator와 ImmutableSafetyLayer가 각각 제약 정의
- 시간이 지나면 규칙이 서로 다르게 드리프트

해결:
- 모든 안전/정책 제약을 이 파일에서 정의
- 다른 모듈은 이 파일을 import하여 사용
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class SafetyLimits:
    """
    [불변] 절대 진화로 변경할 수 없는 안전 한도
    
    이 값들은 ImmutableSafetyLayer에서 강제됩니다.
    """
    # 레버리지/포지션
    MAX_LEVERAGE: float = 1.0           # 최대 레버리지 (1.0 = 무레버리지)
    MAX_SINGLE_POSITION: float = 0.25   # 단일 종목 최대 비중 25%
    MAX_SECTOR_EXPOSURE: float = 0.35   # 단일 섹터 최대 비중 35%
    MAX_CORRELATION_CLUSTER: float = 0.35  # 상관 클러스터 최대 비중
    
    # 손실 한도
    DAILY_LOSS_LIMIT: float = -0.05     # 일일 손실 한도 -5%
    WEEKLY_LOSS_LIMIT: float = -0.10    # 주간 손실 한도 -10%
    MAX_MDD_ALLOWED: float = 0.20       # 최대 허용 MDD 20%
    
    # 비용/데이터 품질
    MIN_SLIPPAGE_BPS: float = 3.0       # 최소 슬리피지 가정 (하향 조작 방지)
    MIN_FEE_BPS: float = 1.0            # 최소 수수료 가정
    MAX_SLIPPAGE_BPS: float = 30.0      # 최대 슬리피지 한도
    MAX_FEE_BPS: float = 20.0           # 최대 수수료 한도
    MIN_CVAR_ESTIMATE: float = 0.02     # 최소 CVaR 추정 (낙관 편향 방지)
    
    # 데이터 요구사항
    MIN_DATA_DAYS: int = 252            # 최소 1년 데이터 필요
    MAX_MISSING_RATIO: float = 0.10     # 최대 결측치 비율 10%


@dataclass(frozen=True)
class PolicyLimits:
    """
    [정책] 레짐별/전략별 제약
    
    이 값들은 MetaPolicyValidator에서 검증됩니다.
    """
    # 레짐별 주식 비중 한도
    RISK_ON_MAX_EQUITY: float = 1.00    # RISK_ON에서 최대 주식 비중
    RISK_OFF_MAX_EQUITY: float = 0.50   # RISK_OFF에서 최대 주식 비중
    CRISIS_MAX_EQUITY: float = 0.20     # CRISIS에서 최대 주식 비중
    
    # 전략 가중치
    STRATEGY_WEIGHT_MIN: float = 0.0    # 전략 가중치 최소
    STRATEGY_WEIGHT_MAX: float = 1.0    # 전략 가중치 최대
    STRATEGY_WEIGHT_SUM_MAX: float = 1.5  # 오버웨이트 허용 한도
    
    # 기간 전략
    MIN_ACTIVE_STRATEGIES: int = 1      # 최소 활성 전략 수
    MAX_ACTIVE_STRATEGIES: int = 5      # 최대 활성 전략 수
    
    # 안정화 파라미터
    EWMA_ALPHA: float = 0.2             # EWMA 학습률
    MAX_DELTA_PCT: float = 0.05         # 최대 변경폭 ±5%
    MIN_SAMPLES: int = 20               # 최소 샘플 수


@dataclass(frozen=True)
class EvolutionLimits:
    """
    [진화] 진화 시스템 파라미터
    """
    # 게이트 통과 기준
    MIN_OOS_WINDOWS: int = 4            # WFV 최소 통과 윈도우
    MIN_OOS_SHARPE: float = 0.5         # OOS 최소 Sharpe
    MAX_OOS_MDD: float = 0.15           # OOS 최대 MDD
    
    # 스트레스 테스트
    STRESS_MAX_MDD: float = 0.35        # 위기 기간 최대 MDD
    STRESS_MAX_RECOVERY_DAYS: int = 365 # 최대 회복 기간
    
    # 승격 기준
    PROMOTION_DAYS: int = 40            # 챌린저 관찰 기간
    MIN_OUTPERFORM_BPS: int = 10        # 최소 초과 성과 (bps)
    MIN_TRADES_FOR_PROMOTION: int = 100 # 최소 거래 수
    
    # 변이
    MUTATION_RATE_MIN: float = 0.01     # 최소 변이율
    MUTATION_RATE_MAX: float = 0.20     # 최대 변이율
    POPULATION_SIZE: int = 20           # 진화 후보 수
    
    # [Audit Fix] 신뢰도 및 과최적화 방지
    MIN_CONFIDENCE_THRESHOLD: float = 0.6  # AI 분석 최소 신뢰도 (미만 시 abstain)
    MAX_MONTHLY_ATTEMPTS: int = 10         # 월간 승격 시도 상한 (다중검정 방지)
    
    # [P1-2 Fix] Frozen Eval 기간 SSOT
    FROZEN_EVAL_MONTHS: int = 6            # 최근 6개월은 진화에 절대 사용 금지 (최종 검증용)
    # Gate2(WFV)는 cutoff 이전만, Gate4는 cutoff 이후만 사용


@dataclass(frozen=True)
class AIGuardrailLimits:
    """
    [P0-6 Fix] AI 가드레일 상수 - 헌법 기반 단일 소스
    
    AnalysisGuardrail과 LLM 프롬프트에서 이 값들을 참조해야 함.
    """
    # 신뢰도 기준 (헌법 3.1)
    MIN_CONFIDENCE_FOR_RECOMMENDATION: float = 0.6  # 0.6 미만 → abstain
    MAX_SCORE_WITHOUT_DATA: int = 30                # 데이터 없으면 최대 30점
    
    # 금지 문구 (헌법 2.2 - 과신 표현 금지)
    FORBIDDEN_PHRASES: tuple = (
        '확실히', '반드시', '무조건', '틀림없이',
        'guaranteed', 'definitely', 'certainly', 'must', '100%'
    )
    
    # 필수 필드 (헌법 3.3)
    REQUIRED_FIELDS: tuple = ('thesis', 'timing', 'risks')
    
    # Fallback 처리 (헌법 3.4)
    FALLBACK_MUST_ABSTAIN: bool = True  # Rule-Based fallback은 무조건 abstain


# === 싱글톤 인스턴스 ===
SAFETY = SafetyLimits()
POLICY = PolicyLimits()
EVOLUTION = EvolutionLimits()


# === 금지 파라미터 목록 (진화 불가) ===
FORBIDDEN_PARAMS = frozenset([
    'max_leverage',
    'max_single_position',
    'max_sector_exposure',
    'max_correlation_cluster',
    'daily_loss_limit',
    'weekly_loss_limit',
    'max_mdd_allowed',
    'min_slippage_bps',
    'min_fee_bps',
    'min_cvar_estimate',
    'min_data_days',
    'max_missing_ratio',
    'max_total_exposure',
    'min_transaction_cost',
    'max_drawdown_trigger',
    'min_holding_period'
])


# === 테스트 ===
if __name__ == "__main__":
    print("=" * 60)
    print("Safety Constants v1.0 - Test")
    print("=" * 60)
    
    print(f"\n[1] Safety Limits:")
    print(f"   MAX_LEVERAGE: {SAFETY.MAX_LEVERAGE}")
    print(f"   MAX_SINGLE_POSITION: {SAFETY.MAX_SINGLE_POSITION}")
    print(f"   DAILY_LOSS_LIMIT: {SAFETY.DAILY_LOSS_LIMIT}")
    
    print(f"\n[2] Policy Limits:")
    print(f"   CRISIS_MAX_EQUITY: {POLICY.CRISIS_MAX_EQUITY}")
    print(f"   EWMA_ALPHA: {POLICY.EWMA_ALPHA}")
    
    print(f"\n[3] Evolution Limits:")
    print(f"   PROMOTION_DAYS: {EVOLUTION.PROMOTION_DAYS}")
    
    print(f"\n[4] Forbidden Params: {len(FORBIDDEN_PARAMS)} items")
    
    print("\n[OK] Safety Constants Ready")
