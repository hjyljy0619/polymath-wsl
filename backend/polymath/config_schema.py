# -*- coding: utf-8 -*-
"""
Config Schema Validator v1.0 (ADD-5)
====================================
[ADD-5] JSON Schema 검증

목적:
- config 로딩 시 스키마 검증
- fail-closed: 스키마 실패 시 실행 중단
- 운영사고 급감

사용:
    validator = ConfigSchemaValidator()
    is_valid, errors = validator.validate_config('deployment_config.json')
    
    if not is_valid:
        raise ValueError(f"Config schema validation failed: {errors}")
"""

import json
from pathlib import Path
from typing import Dict, List, Tuple, Any, Optional


class ConfigSchemaValidator:
    """
    [ADD-5] Config 스키마 검증기
    
    deployment_config.json의 필수 필드와 타입을 검증합니다.
    Fail-Closed 원칙: 검증 실패 시 실행 중단.
    """
    
    # 필수 스키마 정의
    REQUIRED_SCHEMA = {
        # 필수 최상위 키
        'required_keys': [
            'regime_rules',
            'tunable_params',
            'evolution_settings',
            'cost_model',
        ],
        
        # 키별 타입 및 하위 필수 키
        'key_schemas': {
            'regime_rules': {
                'type': 'dict',
                'required_subkeys': ['RISK_ON', 'CAUTION', 'RISK_OFF'],
            },
            'tunable_params': {
                'type': 'dict',
                'subkey_schema': {
                    'required_fields': ['min', 'max', 'step', 'current'],
                    'field_types': {'min': (int, float), 'max': (int, float), 
                                    'step': (int, float), 'current': (int, float)}
                }
            },
            'evolution_settings': {
                'type': 'dict',
                'required_subkeys': ['enabled', 'change_budget_monthly'],
            },
            'cost_model': {
                'type': 'dict',
                'required_subkeys': ['fee_bps', 'slippage_bps'],
            },
        },
        
        # 값 범위 검증
        'value_constraints': {
            'cost_model.fee_bps': {'min': 0, 'max': 100},
            'cost_model.slippage_bps': {'min': 0, 'max': 200},
            'evolution_settings.change_budget_monthly': {'min': 0, 'max': 10},
        }
    }
    
    def __init__(self, schema: dict = None):
        self.schema = schema or self.REQUIRED_SCHEMA
    
    def validate_config(self, config_path: str) -> Tuple[bool, List[str]]:
        """
        Config 파일 스키마 검증
        
        Args:
            config_path: config 파일 경로
            
        Returns:
            (is_valid, error_messages)
        """
        errors = []
        
        # 1. 파일 존재 확인
        path = Path(config_path)
        if not path.exists():
            return False, [f"Config file not found: {config_path}"]
        
        # 2. JSON 파싱
        try:
            with open(path, 'r', encoding='utf-8') as f:
                config = json.load(f)
        except json.JSONDecodeError as e:
            return False, [f"Invalid JSON: {e}"]
        
        # 3. 필수 키 확인
        for key in self.schema.get('required_keys', []):
            if key not in config:
                errors.append(f"Missing required key: {key}")
        
        # 4. 키별 스키마 검증
        for key, key_schema in self.schema.get('key_schemas', {}).items():
            if key not in config:
                continue  # 이미 required_keys에서 체크됨
            
            value = config[key]
            expected_type = key_schema.get('type')
            
            # 타입 검증
            if expected_type == 'dict' and not isinstance(value, dict):
                errors.append(f"{key} must be a dict, got {type(value).__name__}")
                continue
            
            # 하위 필수 키 검증
            required_subkeys = key_schema.get('required_subkeys', [])
            for subkey in required_subkeys:
                if subkey not in value:
                    errors.append(f"{key}.{subkey} is required")
            
            # 하위 키 스키마 검증 (tunable_params 등)
            subkey_schema = key_schema.get('subkey_schema')
            if subkey_schema and isinstance(value, dict):
                for subkey, subvalue in value.items():
                    if subkey.startswith('_'):  # _note 등 메타키 스킵
                        continue
                    if not isinstance(subvalue, dict):
                        continue
                    
                    # 필수 필드 확인
                    for field in subkey_schema.get('required_fields', []):
                        if field not in subvalue:
                            errors.append(f"{key}.{subkey}.{field} is required")
                    
                    # 필드 타입 확인
                    for field, expected_types in subkey_schema.get('field_types', {}).items():
                        if field in subvalue and not isinstance(subvalue[field], expected_types):
                            errors.append(f"{key}.{subkey}.{field} has wrong type")
        
        # 5. 값 범위 검증
        for path, constraints in self.schema.get('value_constraints', {}).items():
            parts = path.split('.')
            value = config
            valid = True
            
            for part in parts:
                if isinstance(value, dict) and part in value:
                    value = value[part]
                else:
                    valid = False
                    break
            
            if valid and isinstance(value, (int, float)):
                if 'min' in constraints and value < constraints['min']:
                    errors.append(f"{path} = {value} < minimum {constraints['min']}")
                if 'max' in constraints and value > constraints['max']:
                    errors.append(f"{path} = {value} > maximum {constraints['max']}")
        
        return len(errors) == 0, errors
    
    def validate_and_raise(self, config_path: str):
        """
        [Fail-Closed] 검증 실패 시 예외 발생
        
        Args:
            config_path: config 파일 경로
            
        Raises:
            ValueError: 스키마 검증 실패 시
        """
        is_valid, errors = self.validate_config(config_path)
        
        if not is_valid:
            error_msg = (
                "\n" + "=" * 60 + "\n"
                "🚨 CONFIG SCHEMA VALIDATION FAILED 🚨\n"
                "=" * 60 + "\n"
                "The following errors were found:\n\n"
            )
            for i, err in enumerate(errors[:10], 1):  # 최대 10개
                error_msg += f"  {i}. {err}\n"
            
            if len(errors) > 10:
                error_msg += f"\n  ... and {len(errors) - 10} more errors\n"
            
            error_msg += (
                "\n" + "=" * 60 + "\n"
                "ACTION REQUIRED: Fix the configuration file before proceeding.\n"
                "=" * 60
            )
            
            raise ValueError(error_msg)
        
        print(f"[ConfigSchema] ✅ Validation passed: {config_path}")
    
    def get_schema_summary(self) -> dict:
        """스키마 요약 반환"""
        return {
            'required_keys': self.schema.get('required_keys', []),
            'key_count': len(self.schema.get('key_schemas', {})),
            'constraint_count': len(self.schema.get('value_constraints', {}))
        }


def validate_deployment_config(config_path: str = 'deployment_config.json') -> bool:
    """
    편의 함수: deployment_config.json 검증
    
    Returns:
        bool: 검증 성공 여부
    """
    validator = ConfigSchemaValidator()
    is_valid, errors = validator.validate_config(config_path)
    
    if not is_valid:
        print("[ConfigSchema] ❌ Validation FAILED:")
        for err in errors[:5]:
            print(f"   - {err}")
        return False
    
    print("[ConfigSchema] ✅ Config is valid")
    return True


# === Test ===
if __name__ == "__main__":
    print("=" * 60)
    print("Config Schema Validator v1.0 - Test")
    print("=" * 60)
    
    validator = ConfigSchemaValidator()
    
    # 1. 스키마 요약
    print("\n[1] Schema Summary:")
    summary = validator.get_schema_summary()
    for k, v in summary.items():
        print(f"   {k}: {v}")
    
    # 2. 실제 config 검증
    print("\n[2] Validating deployment_config.json:")
    is_valid, errors = validator.validate_config('deployment_config.json')
    print(f"   Valid: {is_valid}")
    if errors:
        print("   Errors:")
        for err in errors[:5]:
            print(f"   - {err}")
    
    print("\n[OK] Config Schema Validator Ready")
