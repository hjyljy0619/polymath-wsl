# -*- coding: utf-8 -*-
"""
Immutable Safety Layer v39
==========================
진화 엔진이 절대 변경할 수 없는 안전 파라미터

핵심 철학:
- "인간도 본능적으로 위험을 회피하듯"
- 시스템도 아무리 최적화해도 넘지 못하는 선이 있어야 함
- 이 레이어는 코드 수준에서 하드코딩되어 설정 파일로 변경 불가
"""

from dataclasses import dataclass
from typing import Tuple, Dict, Any
import json


@dataclass(frozen=True)
class ImmutableSafetyParams:
    """
    불변 안전 파라미터 (frozen=True로 변경 불가)
    
    이 값들은 진화 엔진의 탐색 공간에서 완전히 제외됨
    """
    # === 포지션/레버리지 한도 ===
    MAX_LEVERAGE: float = 1.0           # 레버리지 사용 안함
    MAX_SINGLE_POSITION: float = 0.25   # 단일 종목 최대 25%
    MAX_SECTOR_EXPOSURE: float = 0.40   # 섹터 최대 40%
    MAX_CORRELATION_CLUSTER: int = 3    # 상관관계 클러스터 최대 3종목
    
    # === 손실 제한 (킬스위치) ===
    DAILY_LOSS_LIMIT: float = -0.05     # 일일 -5% 시 전량 청산
    WEEKLY_LOSS_LIMIT: float = -0.10    # 주간 -10% 시 신규 진입 금지
    MAX_MDD_ALLOWED: float = 0.20       # 최대 허용 MDD 20%
    
    # === 거래 비용 최소 추정치 ===
    MIN_SLIPPAGE_BPS: int = 10          # 슬리피지 최소 10bp
    MIN_FEE_BPS: int = 15               # 수수료 최소 15bp
    MIN_CVAR_ESTIMATE: float = 0.03     # CVaR 최소 3% 추정
    
    # === 데이터 안전 마진 ===
    MIN_DATA_DAYS: int = 60             # 최소 60일 데이터 필요
    MAX_MISSING_RATIO: float = 0.05     # 결측치 5% 초과 시 제외


# 싱글톤 인스턴스
SAFETY = ImmutableSafetyParams()


class ImmutableSafetyLayer:
    """
    불변 안전 레이어 - 진화 엔진 보호막
    
    역할:
    1. 진화 대상 파라미터에서 안전 파라미터 제외 확인
    2. 포트폴리오 구성 시 안전 한도 강제 적용
    3. 데이터 누수/미래정보 사용 패턴 탐지
    """
    
    # 진화 엔진이 절대 건드릴 수 없는 파라미터 이름들
    # [P0-3] 리스크 한도 계열(레버리지/단일비중/섹터/상관/총익스포저/비용)은 모두 불변
    FORBIDDEN_PARAMS = frozenset([
        'max_leverage',
        'max_single_position', 
        'max_sector_exposure',
        'daily_loss_limit',
        'weekly_loss_limit',
        'max_mdd_allowed',
        'min_slippage_bps',
        'min_fee_bps',
        'min_cvar_estimate',
        'min_data_days',
        'max_missing_ratio',
        # [P0-3] 추가된 불변 파라미터
        'max_correlation_cluster',   # 상관 클러스터 한도
        'max_total_exposure',        # 총 익스포저 한도
        'min_transaction_cost',      # 최소 거래비용 (조작 방지)
        'max_drawdown_trigger',      # 드로다운 트리거 한도
        'min_holding_period'         # 최소 보유 기간
    ])
    
    def __init__(self):
        self.params = SAFETY
        
    def validate_tunable_params(self, tunable_params: dict) -> Tuple[bool, str]:
        """
        [P0-1] tunable_params에 금지된 파라미터가 있는지 검사
        
        deployment_config.json의 구조 지원:
        - 단순값: {'param': 0.5}
        - 스펙dict: {'param': {'current': 0.5, 'min': 0.1, 'max': 1.0}}
        
        Args:
            tunable_params: 진화 대상 파라미터 딕셔너리
            
        Returns:
            (is_valid, error_message)
        """
        forbidden_found = []
        
        for param_name, value in tunable_params.items():
            # 정규화된 이름으로 비교
            normalized = param_name.lower().replace('-', '_')
            if normalized in self.FORBIDDEN_PARAMS:
                forbidden_found.append(param_name)
        
        if forbidden_found:
            return False, f"SAFETY VIOLATION: Forbidden params in tunable_params: {forbidden_found}"
        
        return True, "OK"
    
    def _extract_current_value(self, value) -> float:
        """
        [P0-1] 값 추출 헬퍼 - dict 구조면 'current' 키 추출
        """
        if isinstance(value, dict):
            return value.get('current', value.get('value', 0))
        return value
    
    def validate_candidate(self, candidate_params: dict) -> Tuple[bool, str]:
        """
        [P0-1] 진화 후보 파라미터가 안전 범위 내인지 검사
        
        Args:
            candidate_params: 진화 후보 파라미터 (flat dict 또는 변이된 params)
            
        Returns:
            (is_valid, error_message)
        """
        # 레버리지 체크 (혹시라도 포함되어 있다면)
        if 'leverage' in str(candidate_params).lower():
            lev_raw = candidate_params.get('max_leverage', candidate_params.get('leverage', 1.0))
            lev = self._extract_current_value(lev_raw)
            if lev > self.params.MAX_LEVERAGE:
                return False, f"Leverage {lev} exceeds max {self.params.MAX_LEVERAGE}"
        
        # 포지션 사이즈 체크
        if 'max_weight' in candidate_params:
            weight = self._extract_current_value(candidate_params['max_weight'])
            if weight > self.params.MAX_SINGLE_POSITION:
                return False, f"max_weight {weight} exceeds safety limit {self.params.MAX_SINGLE_POSITION}"
        
        # [P0-1] 추가: min_score, sector 관련 안전 체크
        for key, val in candidate_params.items():
            current_val = self._extract_current_value(val)
            
            # 음수 비중 방지
            if 'weight' in key.lower() and isinstance(current_val, (int, float)):
                if current_val < 0:
                    return False, f"Negative weight not allowed: {key}={current_val}"
            
            # 극단값 방지 (100 이상 또는 -100 이하)
            if isinstance(current_val, (int, float)):
                if abs(current_val) > 100 and 'score' not in key.lower():
                    return False, f"Extreme value detected: {key}={current_val}"
        
        return True, "OK"
    
    def enforce_portfolio_limits(self, weights: Dict[str, float], 
                                  sector_map: Dict[str, str] = None) -> Dict[str, float]:
        """
        포트폴리오 비중에 안전 한도 강제 적용
        
        Args:
            weights: {ticker: weight} 딕셔너리
            sector_map: [P1-2] {ticker: sector_name} 매핑 (선택)
            
        Returns:
            안전 한도가 적용된 weights
        """
        enforced = {}
        
        for ticker, weight in weights.items():
            # 단일 종목 한도
            capped_weight = min(weight, self.params.MAX_SINGLE_POSITION)
            
            # 음수 방지
            capped_weight = max(0.0, capped_weight)
            
            enforced[ticker] = round(capped_weight, 4)
        
        # 총합이 1을 초과하지 않도록 (레버리지 방지)
        total = sum(enforced.values())
        if total > self.params.MAX_LEVERAGE:
            scale = self.params.MAX_LEVERAGE / total
            enforced = {t: round(w * scale, 4) for t, w in enforced.items()}
        
        # [P1-2] 섹터 노출 제한
        if sector_map:
            enforced = self._enforce_sector_limits(enforced, sector_map)
        
        return enforced
    
    def _enforce_sector_limits(self, weights: Dict[str, float], 
                                sector_map: Dict[str, str]) -> Dict[str, float]:
        """
        [P1-2] 섹터별 노출 한도 강제
        
        Args:
            weights: 종목별 비중
            sector_map: {ticker: sector_name}
            
        Returns:
            섹터 한도가 적용된 weights
        """
        # 섹터별 합계 계산
        sector_exposure = {}
        for ticker, weight in weights.items():
            sector = sector_map.get(ticker, 'OTHER')
            sector_exposure[sector] = sector_exposure.get(sector, 0) + weight
        
        # 한도 초과 섹터 스케일 다운
        enforced = dict(weights)
        max_sector = self.params.MAX_SECTOR_EXPOSURE
        
        for sector, exposure in sector_exposure.items():
            if exposure > max_sector:
                scale = max_sector / exposure
                print(f"[Safety] ⚠️ Sector {sector} exposure {exposure:.1%} > {max_sector:.0%}, scaling down")
                for ticker in weights:
                    if sector_map.get(ticker) == sector:
                        enforced[ticker] = round(enforced[ticker] * scale, 4)
        
        return enforced
    
    def check_correlation_cluster(self, weights: Dict[str, float],
                                   correlation_matrix: dict = None) -> Tuple[bool, str]:
        """
        [P1-2] 상관 클러스터 한도 검사
        
        Args:
            weights: 종목별 비중
            correlation_matrix: {(ticker1, ticker2): correlation}
            
        Returns:
            (is_safe, warning_message)
        """
        if not correlation_matrix:
            return True, "No correlation data"
        
        max_cluster = self.params.MAX_CORRELATION_CLUSTER
        warnings = []
        
        # 단순화: 상관계수 > 0.8인 종목 쌍의 합산 비중 체크
        for (t1, t2), corr in correlation_matrix.items():
            if corr > 0.8:
                combined = weights.get(t1, 0) + weights.get(t2, 0)
                if combined > max_cluster:
                    warnings.append(f"{t1}+{t2} (corr={corr:.2f}): {combined:.1%} > {max_cluster:.0%}")
        
        if warnings:
            return False, "; ".join(warnings[:3])
        
        return True, "Correlation clusters OK"
    
    def check_daily_loss_trigger(self, daily_return: float) -> Tuple[bool, str]:
        """
        일일 손실 한도 초과 여부 확인
        
        Args:
            daily_return: 당일 수익률 (음수면 손실)
            
        Returns:
            (should_liquidate, message)
        """
        if daily_return <= self.params.DAILY_LOSS_LIMIT:
            return True, f"KILL SWITCH: Daily loss {daily_return*100:.1f}% exceeds limit {self.params.DAILY_LOSS_LIMIT*100:.0f}%"
        
        return False, "OK"
    
    def check_weekly_loss_trigger(self, weekly_return: float) -> Tuple[bool, str]:
        """
        주간 손실 한도 초과 여부 확인
        
        Args:
            weekly_return: 주간 수익률
            
        Returns:
            (should_stop_new_entries, message)
        """
        if weekly_return <= self.params.WEEKLY_LOSS_LIMIT:
            return True, f"WEEKLY LIMIT: {weekly_return*100:.1f}% loss. New entries blocked."
        
        return False, "OK"
    
    def check_mdd_trigger(self, current_mdd: float) -> Tuple[bool, str]:
        """
        MDD 한도 초과 여부 확인
        
        Args:
            current_mdd: 현재 MDD (양수로 표현)
            
        Returns:
            (should_reduce_exposure, message)
        """
        if current_mdd >= self.params.MAX_MDD_ALLOWED:
            return True, f"MDD LIMIT: {current_mdd*100:.1f}% exceeds {self.params.MAX_MDD_ALLOWED*100:.0f}%"
        
        return False, "OK"
    
    def get_min_cost_assumptions(self) -> dict:
        """
        거래 비용 최소 추정치 반환
        
        진화 엔진이 비용을 과소평가하지 못하도록 함
        """
        return {
            'slippage_bps': self.params.MIN_SLIPPAGE_BPS,
            'fee_bps': self.params.MIN_FEE_BPS,
            'cvar_floor': self.params.MIN_CVAR_ESTIMATE
        }
    
    def validate_data_quality(self, df, ticker: str) -> Tuple[bool, str]:
        """
        데이터 품질 검사
        
        Args:
            df: 주가 데이터 DataFrame
            ticker: 종목 코드
            
        Returns:
            (is_valid, message)
        """
        if df is None or len(df) == 0:
            return False, f"{ticker}: No data"
        
        if len(df) < self.params.MIN_DATA_DAYS:
            return False, f"{ticker}: Only {len(df)} days (min: {self.params.MIN_DATA_DAYS})"
        
        missing_ratio = df.isnull().sum().sum() / df.size
        if missing_ratio > self.params.MAX_MISSING_RATIO:
            return False, f"{ticker}: Missing ratio {missing_ratio*100:.1f}% exceeds limit"
        
        return True, "OK"
    
    def detect_leakage_patterns(self, signal_date, data_dates) -> Tuple[bool, str]:
        """
        데이터 누수 패턴 탐지
        
        신호 생성일 이후의 데이터가 사용되었는지 확인
        
        Args:
            signal_date: 신호 생성일
            data_dates: 사용된 데이터의 날짜들
            
        Returns:
            (has_leakage, message)
        """
        import pandas as pd
        
        signal_date = pd.Timestamp(signal_date)
        
        for d in data_dates:
            d = pd.Timestamp(d)
            if d > signal_date:
                return True, f"LEAKAGE DETECTED: Using future data {d} for signal on {signal_date}"
        
        return False, "OK"
    
    def __repr__(self):
        return f"ImmutableSafetyLayer(MAX_LEVERAGE={self.params.MAX_LEVERAGE}, MAX_SINGLE_POSITION={self.params.MAX_SINGLE_POSITION})"


# === Standalone Test ===
if __name__ == "__main__":
    print("=" * 60)
    print("Immutable Safety Layer v39 - Test")
    print("=" * 60)
    
    safety = ImmutableSafetyLayer()
    
    # 1. 안전 파라미터 출력
    print("\n[1] Safety Parameters:")
    print(f"   MAX_LEVERAGE: {safety.params.MAX_LEVERAGE}")
    print(f"   MAX_SINGLE_POSITION: {safety.params.MAX_SINGLE_POSITION}")
    print(f"   DAILY_LOSS_LIMIT: {safety.params.DAILY_LOSS_LIMIT}")
    print(f"   MAX_MDD_ALLOWED: {safety.params.MAX_MDD_ALLOWED}")
    
    # 2. 금지 파라미터 검사
    print("\n[2] Forbidden Param Detection:")
    bad_params = {'max_leverage': {'min': 1, 'max': 3, 'current': 1.5}}
    valid, msg = safety.validate_tunable_params(bad_params)
    print(f"   Bad params test: valid={valid}, msg={msg}")
    
    good_params = {'time_stop_days': {'min': 10, 'max': 30, 'current': 20}}
    valid, msg = safety.validate_tunable_params(good_params)
    print(f"   Good params test: valid={valid}, msg={msg}")
    
    # 3. 포트폴리오 한도 적용
    print("\n[3] Portfolio Limit Enforcement:")
    raw_weights = {'AAPL': 0.40, 'MSFT': 0.35, 'GOOGL': 0.30}
    print(f"   Before: {raw_weights}")
    enforced = safety.enforce_portfolio_limits(raw_weights)
    print(f"   After:  {enforced}")
    
    # 4. 킬스위치 테스트
    print("\n[4] Kill Switch Test:")
    trigger, msg = safety.check_daily_loss_trigger(-0.06)
    print(f"   -6% daily loss: trigger={trigger}, msg={msg}")
    trigger, msg = safety.check_daily_loss_trigger(-0.03)
    print(f"   -3% daily loss: trigger={trigger}")
    
    print("\n[OK] Immutable Safety Layer Ready")
