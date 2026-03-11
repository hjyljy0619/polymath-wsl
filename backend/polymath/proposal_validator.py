# -*- coding: utf-8 -*-
"""
Proposal Validator v1.0
=======================
AI 제안의 안전성 사전 검증

목적:
- AI 제안이 param_registry 범위 내인지 검증
- 안전 레이어 위반 여부 사전 체크
- Fail-closed: 검증 실패 시 제안 폐기

사용:
    validator = ProposalValidator(param_registry)
    is_valid, errors = validator.validate(proposal)
"""

import json
from typing import Dict, List, Tuple, Optional, Any


class ProposalValidator:
    """
    AI 제안 검증기
    
    LLM이 생성한 파라미터 변경 제안이
    시스템 제약 조건을 만족하는지 검증합니다.
    """
    
    def __init__(self, param_registry: dict, safety_layer=None):
        """
        Args:
            param_registry: 파라미터 레지스트리 (min, max, step, current)
            safety_layer: ImmutableSafetyLayer 인스턴스 (선택)
        """
        self.param_registry = param_registry
        self.safety_layer = safety_layer
    
    def validate(self, proposal: dict) -> Tuple[bool, List[str]]:
        """
        단일 제안 검증
        
        Args:
            proposal: {'param_name': ..., 'proposed_value': ..., 'rationale': ...}
            
        Returns:
            (is_valid, error_messages)
        """
        errors = []
        
        param_name = proposal.get('param_name')
        proposed_value = proposal.get('proposed_value')
        
        # 1. 필수 필드 확인
        if not param_name:
            errors.append("Missing 'param_name'")
            return False, errors
        
        if proposed_value is None:
            errors.append(f"Missing 'proposed_value' for {param_name}")
            return False, errors
        
        # 2. 파라미터 존재 확인
        if param_name not in self.param_registry:
            errors.append(f"Unknown parameter: {param_name}")
            return False, errors
        
        spec = self.param_registry[param_name]
        
        # 3. 범위 검증
        min_val = spec.get('min')
        max_val = spec.get('max')
        
        if min_val is not None and proposed_value < min_val:
            errors.append(f"{param_name}={proposed_value} < min ({min_val})")
        
        if max_val is not None and proposed_value > max_val:
            errors.append(f"{param_name}={proposed_value} > max ({max_val})")
        
        # 4. Step 정합성 (정수형 파라미터)
        step = spec.get('step', 1)
        current = spec.get('current')
        
        if isinstance(current, int) and not isinstance(proposed_value, int):
            # 정수 파라미터에 실수 제안
            errors.append(f"{param_name} should be integer, got {type(proposed_value).__name__}")
        
        # 5. 안전 레이어 검증
        if self.safety_layer:
            test_params = {param_name: proposed_value}
            try:
                is_safe, msg = self.safety_layer.validate_tunable_params(test_params)
                if not is_safe:
                    errors.append(f"Safety violation: {msg}")
            except Exception as e:
                errors.append(f"Safety check error: {e}")
        
        return len(errors) == 0, errors
    
    def validate_batch(self, proposals: List[dict]) -> Tuple[List[dict], List[dict]]:
        """
        여러 제안 일괄 검증
        
        Args:
            proposals: 제안 리스트
            
        Returns:
            (valid_proposals, rejected_proposals)
        """
        valid = []
        rejected = []
        
        for proposal in proposals:
            is_valid, errors = self.validate(proposal)
            
            if is_valid:
                valid.append(proposal)
            else:
                rejected.append({
                    'proposal': proposal,
                    'errors': errors
                })
        
        print(f"[ProposalValidator] {len(valid)} valid, {len(rejected)} rejected")
        return valid, rejected
    
    def sanitize(self, proposal: dict) -> Optional[dict]:
        """
        제안을 유효한 범위로 조정 (자동 수정)
        
        범위를 벗어난 값은 min/max로 클램핑합니다.
        
        Args:
            proposal: 원본 제안
            
        Returns:
            조정된 제안 (수정 불가능하면 None)
        """
        param_name = proposal.get('param_name')
        proposed_value = proposal.get('proposed_value')
        
        if not param_name or param_name not in self.param_registry:
            return None
        
        spec = self.param_registry[param_name]
        min_val = spec.get('min')
        max_val = spec.get('max')
        
        # 클램핑
        if min_val is not None:
            proposed_value = max(min_val, proposed_value)
        if max_val is not None:
            proposed_value = min(max_val, proposed_value)
        
        # 정수형 처리
        current = spec.get('current')
        if isinstance(current, int):
            proposed_value = int(round(proposed_value))
        
        return {
            **proposal,
            'proposed_value': proposed_value,
            'sanitized': True
        }
    
    def explain_rejection(self, proposal: dict) -> str:
        """거절 이유 상세 설명"""
        _, errors = self.validate(proposal)
        
        if not errors:
            return "Proposal is valid"
        
        param_name = proposal.get('param_name', 'unknown')
        spec = self.param_registry.get(param_name, {})
        
        explanation = f"Proposal for '{param_name}' rejected:\n"
        for error in errors:
            explanation += f"  - {error}\n"
        
        if spec:
            explanation += f"\nAllowed range: [{spec.get('min')} ~ {spec.get('max')}], step={spec.get('step')}"
        
        return explanation


# === Test ===
if __name__ == "__main__":
    print("=" * 60)
    print("Proposal Validator v1.0 - Test")
    print("=" * 60)
    
    # Mock param_registry
    param_registry = {
        'time_stop_days': {'min': 5, 'max': 60, 'step': 5, 'current': 20},
        'min_score_risk_on': {'min': 50, 'max': 90, 'step': 5, 'current': 65}
    }
    
    validator = ProposalValidator(param_registry)
    
    # 테스트 케이스
    test_proposals = [
        {'param_name': 'time_stop_days', 'proposed_value': 15, 'rationale': 'Test 1'},  # Valid
        {'param_name': 'time_stop_days', 'proposed_value': 100, 'rationale': 'Test 2'},  # Too high
        {'param_name': 'unknown_param', 'proposed_value': 10, 'rationale': 'Test 3'},  # Unknown
        {'param_name': 'min_score_risk_on', 'proposed_value': 70, 'rationale': 'Test 4'},  # Valid
    ]
    
    print("\n[1] Individual validation:")
    for p in test_proposals:
        is_valid, errors = validator.validate(p)
        status = "✅ VALID" if is_valid else "❌ INVALID"
        print(f"   {p['param_name']}: {status}")
        if errors:
            for e in errors:
                print(f"      - {e}")
    
    print("\n[2] Batch validation:")
    valid, rejected = validator.validate_batch(test_proposals)
    print(f"   Valid: {len(valid)}, Rejected: {len(rejected)}")
    
    print("\n[3] Sanitization:")
    bad_proposal = {'param_name': 'time_stop_days', 'proposed_value': 100}
    sanitized = validator.sanitize(bad_proposal)
    print(f"   Original: {bad_proposal['proposed_value']}")
    print(f"   Sanitized: {sanitized['proposed_value'] if sanitized else 'N/A'}")
    
    print("\n[OK] Proposal Validator Ready")
