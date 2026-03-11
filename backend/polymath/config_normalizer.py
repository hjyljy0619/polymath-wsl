# -*- coding: utf-8 -*-
"""
Config Normalizer v1.0
======================
[P0-B Fix] SSOT 중복 해소 + 설정 정규화

문제:
- deployment_config.json에 regime_rules.min_score와 tunable_params.min_score_* 중복 존재
- 진화엔진이 A를 바꾸는데 스크리너가 B를 읽으면 미스매치 발생

해결:
- tunable_params를 단일 진실원(SSOT)으로 지정
- regime_rules는 런타임에 tunable_params로부터 파생
- 중복 키 검출 및 경고

사용법:
    from config_normalizer import normalize_config, validate_ssot
    
    config = normalize_config('deployment_config.json')
    issues = validate_ssot(config)
"""

import json
from pathlib import Path
from typing import Dict, List, Tuple, Any
from datetime import datetime


# =========================================================================
# [P0-B] SSOT 정의 - 어떤 키가 어디서 정의되어야 하는지
# =========================================================================

SSOT_RULES = {
    # (중복 가능 키, SSOT 위치, 폐기될 위치)
    'min_score': ('tunable_params.min_score_risk_on', 'regime_rules.min_score'),
    'min_efficiency': ('tunable_params.min_efficiency', 'pro_features.min_efficiency'),
    'max_sector_exposure': ('safety_constants.py', 'immutable_safety.max_sector_exposure'),
    'fee_bps': ('safety_constants.py', 'edge_calculation.fee_bps'),
    'slippage_bps': ('safety_constants.py', 'edge_calculation.slippage_bps'),
}

# tunable_params가 SSOT인 키들
TUNABLE_PARAMS_SSOT_KEYS = [
    'min_score_risk_on',
    'min_score_risk_off',
    'min_score_crisis',
    'min_efficiency',
    'max_vol_ann',
    'min_sharpe',
    'vol_penalty_per_10pct',
]


class ConfigNormalizer:
    """
    설정 정규화기 - SSOT 강제
    """
    
    def __init__(self, config_path: str = 'deployment_config.json'):
        self.config_path = Path(config_path)
        self.config: Dict = {}
        self.issues: List[str] = []
        self.warnings: List[str] = []
    
    def load(self) -> Dict:
        """설정 로드"""
        if not self.config_path.exists():
            raise FileNotFoundError(f"Config not found: {self.config_path}")
        
        with open(self.config_path, 'r', encoding='utf-8') as f:
            self.config = json.load(f)
        
        return self.config
    
    def normalize(self) -> Dict:
        """
        설정 정규화 - SSOT에서 파생 값 생성
        
        Returns:
            dict: 정규화된 설정
        """
        if not self.config:
            self.load()
        
        print("\n[ConfigNormalizer] Normalizing config...")
        
        # 1. tunable_params 기반으로 regime_rules 파생
        self._derive_regime_rules()
        
        # 2. 중복 키 검출
        self._detect_duplicates()
        
        # 3. 이슈 출력
        if self.issues:
            print(f"\n⚠️ Found {len(self.issues)} SSOT violations:")
            for issue in self.issues:
                print(f"   - {issue}")
        
        if self.warnings:
            print(f"\n📝 Warnings:")
            for warn in self.warnings:
                print(f"   - {warn}")
        
        return self.config
    
    def _derive_regime_rules(self):
        """tunable_params로부터 regime_rules 파생"""
        tunable = self.config.get('tunable_params', {})
        regime_rules = self.config.get('regime_rules', {})
        
        # SSOT: tunable_params → regime_rules
        derivations = [
            ('min_score_risk_on', 'min_score', 'RISK_ON'),
            ('min_score_risk_off', 'min_score', 'RISK_OFF'),
            ('min_score_crisis', 'min_score', 'CRISIS'),
            ('min_efficiency', 'min_efficiency', None),
        ]
        
        for tunable_key, regime_key, context in derivations:
            if tunable_key in tunable:
                ssot_value = tunable[tunable_key]
                
                # regime_rules에 다른 값이 있으면 경고 후 덮어쓰기
                if regime_key in regime_rules:
                    existing = regime_rules[regime_key]
                    if existing != ssot_value:
                        self.issues.append(
                            f"'{regime_key}' conflict: regime_rules={existing}, "
                            f"tunable_params.{tunable_key}={ssot_value} (SSOT wins)"
                        )
                
                # 파생 적용
                regime_rules[regime_key] = ssot_value
        
        self.config['regime_rules'] = regime_rules
    
    def _detect_duplicates(self):
        """중복 키 검출"""
        tunable = self.config.get('tunable_params', {})
        pro_features = self.config.get('pro_features', {})
        edge_calc = self.config.get('edge_calculation', {})
        
        # min_efficiency 중복 체크
        if 'min_efficiency' in tunable and 'min_efficiency' in pro_features:
            if tunable['min_efficiency'] != pro_features.get('min_efficiency'):
                self.issues.append(
                    f"'min_efficiency' duplicated: tunable_params={tunable['min_efficiency']}, "
                    f"pro_features={pro_features.get('min_efficiency')}"
                )
        
        # fee_bps, slippage_bps는 safety_constants.py에서만 정의되어야 함
        if 'fee_bps' in edge_calc:
            self.warnings.append(
                f"'fee_bps' in edge_calculation ({edge_calc['fee_bps']}) "
                "should be loaded from safety_constants.py at runtime"
            )
        
        if 'slippage_bps' in edge_calc:
            self.warnings.append(
                f"'slippage_bps' in edge_calculation ({edge_calc['slippage_bps']}) "
                "should be loaded from safety_constants.py at runtime"
            )
    
    def validate(self) -> Tuple[bool, List[str]]:
        """
        SSOT 검증
        
        Returns:
            (is_valid, issues): 검증 통과 여부와 이슈 목록
        """
        if not self.config:
            self.load()
        
        self._detect_duplicates()
        
        # 이슈가 있으면 실패
        is_valid = len(self.issues) == 0
        
        return is_valid, self.issues
    
    def save(self, output_path: str = None):
        """정규화된 설정 저장"""
        if not self.config:
            raise ValueError("No config to save. Call normalize() first.")
        
        output_path = output_path or str(self.config_path)
        
        # 백업
        backup_path = f"{output_path}.backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        if Path(output_path).exists():
            with open(output_path, 'r', encoding='utf-8') as f:
                backup_content = f.read()
            with open(backup_path, 'w', encoding='utf-8') as f:
                f.write(backup_content)
            print(f"[ConfigNormalizer] Backup saved: {backup_path}")
        
        # 저장
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(self.config, f, indent=2, ensure_ascii=False)
        
        print(f"[ConfigNormalizer] Normalized config saved: {output_path}")
    
    def remove_deprecated_keys(self) -> Dict:
        """
        [DEL-2] 폐기된 중복 키 제거
        
        Returns:
            dict: 제거된 키 목록
        """
        removed = {}
        
        # immutable_safety 섹션이 있으면 제거 (safety_constants.py가 SSOT)
        if 'immutable_safety' in self.config:
            removed['immutable_safety'] = self.config.pop('immutable_safety')
            print("[ConfigNormalizer] Removed 'immutable_safety' (SSOT: safety_constants.py)")
        
        return removed


# =========================================================================
# 편의 함수
# =========================================================================

def normalize_config(config_path: str = 'deployment_config.json') -> Dict:
    """
    설정 정규화 (편의 함수)
    
    Args:
        config_path: 설정 파일 경로
        
    Returns:
        dict: 정규화된 설정
    """
    normalizer = ConfigNormalizer(config_path)
    return normalizer.normalize()


def validate_ssot(config_path: str = 'deployment_config.json') -> Tuple[bool, List[str]]:
    """
    SSOT 검증 (편의 함수)
    
    Args:
        config_path: 설정 파일 경로
        
    Returns:
        (is_valid, issues)
    """
    normalizer = ConfigNormalizer(config_path)
    return normalizer.validate()


# =========================================================================
# 테스트
# =========================================================================

if __name__ == "__main__":
    print("=" * 60)
    print("Config Normalizer v1.0 - Test")
    print("=" * 60)
    
    try:
        normalizer = ConfigNormalizer()
        config = normalizer.normalize()
        
        print("\n[Test] Validation:")
        is_valid, issues = normalizer.validate()
        print(f"   Valid: {is_valid}")
        if issues:
            print(f"   Issues: {issues}")
        
        print("\n[OK] Config Normalizer Ready")
        
    except FileNotFoundError as e:
        print(f"\n[ERROR] {e}")
