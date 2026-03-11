# -*- coding: utf-8 -*-
"""
Meta Policy Validator v42
=========================
운영용 메타 정책 검증기 - Evolution Engine에서 import하여 사용

기존 verify_meta_policy_system.py는 스크립트 형태라 import 불가.
이 모듈은 클래스 형태로 입력(config) → 출력(pass/fail) 구조 제공.
"""

from typing import Tuple, Dict, Any, Optional
import json


class MetaPolicyValidator:
    """
    메타 정책 제약 검증기
    
    Purpose:
    - 진화 후보 설정이 메타 정책 제약을 만족하는지 검증
    - Evolution Engine의 Gate 시스템에 통합
    
    Validates:
    - 전략 가중치 범위
    - 레짐별 파라미터 일관성
    - 위험 한도 초과 여부
    """
    
    # [P0-2] 정책 제약을 safety_constants에서 가져옴 (단일 소스)
    @property
    def POLICY_CONSTRAINTS(self):
        """safety_constants.POLICY에서 동적으로 제약 조회"""
        try:
            from safety_constants import POLICY
            return {
                'strategy_weight_min': POLICY.STRATEGY_WEIGHT_MIN,
                'strategy_weight_max': POLICY.STRATEGY_WEIGHT_MAX,
                'strategy_weight_sum_max': POLICY.STRATEGY_WEIGHT_SUM_MAX,
                'risk_on_max_equity': POLICY.RISK_ON_MAX_EQUITY,
                'risk_off_max_equity': POLICY.RISK_OFF_MAX_EQUITY,
                'crisis_max_equity': POLICY.CRISIS_MAX_EQUITY,
                'min_active_strategies': POLICY.MIN_ACTIVE_STRATEGIES,
                'max_active_strategies': POLICY.MAX_ACTIVE_STRATEGIES,
            }
        except ImportError:
            # fallback (safety_constants 없을 경우)
            return {
                'strategy_weight_min': 0.0,
                'strategy_weight_max': 1.0,
                'strategy_weight_sum_max': 1.5,
                'risk_on_max_equity': 1.0,
                'risk_off_max_equity': 0.50,
                'crisis_max_equity': 0.20,
                'min_active_strategies': 1,
                'max_active_strategies': 5,
            }
    
    def __init__(self, config_path: str = 'deployment_config.json'):
        """
        Args:
            config_path: 설정 파일 경로
        """
        self.config_path = config_path
        self.config = self._load_config()
        
    def _load_config(self) -> dict:
        """설정 파일 로드"""
        try:
            with open(self.config_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception:
            return {}
    
    def validate(self, candidate_config: dict) -> Tuple[bool, str]:
        """
        후보 설정이 메타 정책 제약을 만족하는지 검증
        
        Args:
            candidate_config: 검증할 후보 설정 딕셔너리
            
        Returns:
            (passed: bool, reason: str)
        """
        violations = []
        
        # 1. 전략 가중치 검증
        strategy_weights = candidate_config.get('strategy_weights', {})
        if strategy_weights:
            weight_violations = self._validate_strategy_weights(strategy_weights)
            violations.extend(weight_violations)
        
        # 2. 레짐별 파라미터 검증
        regime_params = candidate_config.get('regime_params', {})
        if regime_params:
            regime_violations = self._validate_regime_params(regime_params)
            violations.extend(regime_violations)
        
        # 3. 기간 전략 검증
        period_strategies = candidate_config.get('period_strategies', [])
        if period_strategies:
            period_violations = self._validate_period_strategies(period_strategies)
            violations.extend(period_violations)
        
        # 4. 튜닝 가능 파라미터 검증
        tunable_params = candidate_config.get('tunable_params', {})
        if tunable_params:
            param_violations = self._validate_tunable_params(tunable_params)
            violations.extend(param_violations)
        
        if violations:
            return False, "; ".join(violations[:3])  # 처음 3개만 표시
        
        return True, "All meta policy constraints satisfied"
    
    def _validate_strategy_weights(self, weights: dict) -> list:
        """전략 가중치 검증"""
        violations = []
        
        total_weight = 0
        for strategy, weight in weights.items():
            if weight < self.POLICY_CONSTRAINTS['strategy_weight_min']:
                violations.append(f"Strategy '{strategy}' weight {weight} < min")
            if weight > self.POLICY_CONSTRAINTS['strategy_weight_max']:
                violations.append(f"Strategy '{strategy}' weight {weight} > max")
            total_weight += weight
        
        if total_weight > self.POLICY_CONSTRAINTS['strategy_weight_sum_max']:
            violations.append(f"Total strategy weight {total_weight:.2f} > limit")
        
        return violations
    
    def _validate_regime_params(self, regime_params: dict) -> list:
        """레짐별 파라미터 검증"""
        violations = []
        
        # RISK_OFF 레짐에서 주식 비중 한도
        risk_off = regime_params.get('RISK_OFF', {})
        if risk_off.get('max_equity', 0) > self.POLICY_CONSTRAINTS['risk_off_max_equity']:
            violations.append(f"RISK_OFF max_equity exceeds {self.POLICY_CONSTRAINTS['risk_off_max_equity']*100:.0f}%")
        
        # CRISIS 레짐에서 주식 비중 한도
        crisis = regime_params.get('CRISIS', {})
        if crisis.get('max_equity', 0) > self.POLICY_CONSTRAINTS['crisis_max_equity']:
            violations.append(f"CRISIS max_equity exceeds {self.POLICY_CONSTRAINTS['crisis_max_equity']*100:.0f}%")
        
        return violations
    
    def _validate_period_strategies(self, strategies: list) -> list:
        """기간 전략 검증"""
        violations = []
        
        active_count = len([s for s in strategies if s.get('enabled', True)])
        
        if active_count < self.POLICY_CONSTRAINTS['min_active_strategies']:
            violations.append(f"Only {active_count} active strategies (min: {self.POLICY_CONSTRAINTS['min_active_strategies']})")
        
        if active_count > self.POLICY_CONSTRAINTS['max_active_strategies']:
            violations.append(f"{active_count} active strategies (max: {self.POLICY_CONSTRAINTS['max_active_strategies']})")
        
        return violations
    
    def _validate_tunable_params(self, tunable_params: dict) -> list:
        """튜닝 가능 파라미터가 범위 내인지 검증"""
        violations = []
        
        for param_name, spec in tunable_params.items():
            if not isinstance(spec, dict):
                continue
            
            current = spec.get('current')
            min_val = spec.get('min')
            max_val = spec.get('max')
            
            if current is not None and min_val is not None and max_val is not None:
                if current < min_val or current > max_val:
                    violations.append(f"Param '{param_name}' value {current} out of range [{min_val}, {max_val}]")
        
        return violations
    
    def quick_validate(self, params: dict) -> bool:
        """
        빠른 검증 (통과/실패만 반환)
        
        Args:
            params: 검증할 파라미터
            
        Returns:
            bool: 통과 여부
        """
        passed, _ = self.validate(params)
        return passed


# === Standalone Test ===
if __name__ == "__main__":
    print("=" * 60)
    print("Meta Policy Validator v42 - Test")
    print("=" * 60)
    
    validator = MetaPolicyValidator()
    
    # 1. 정상 케이스
    print("\n[1] Valid config test:")
    valid_config = {
        'strategy_weights': {'momentum': 0.4, 'value': 0.3, 'quality': 0.3},
        'tunable_params': {
            'time_stop_days': {'min': 10, 'max': 30, 'current': 20}
        }
    }
    passed, reason = validator.validate(valid_config)
    print(f"   Result: {'PASS' if passed else 'FAIL'} - {reason}")
    
    # 2. 위반 케이스
    print("\n[2] Invalid config test:")
    invalid_config = {
        'strategy_weights': {'momentum': 0.8, 'value': 0.8, 'quality': 0.5},  # 합 > 1.5
        'regime_params': {
            'CRISIS': {'max_equity': 0.50}  # > 0.20 한도
        }
    }
    passed, reason = validator.validate(invalid_config)
    print(f"   Result: {'PASS' if passed else 'FAIL'} - {reason}")
    
    print("\n[OK] Meta Policy Validator Ready")
