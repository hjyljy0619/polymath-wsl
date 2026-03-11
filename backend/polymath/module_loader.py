# -*- coding: utf-8 -*-
"""
Module Loader v1.0
==================
[P0-A Fix] CRITICAL/OPTIONAL 모듈 분리 로더

Fail-Closed 철학:
- CRITICAL 모듈: 안전/검증 모듈 - 없으면 즉시 중단
- OPTIONAL 모듈: 알파/편의 기능 - 없으면 기능 비활성화

사용법:
    from polymath.module_loader import load_modules, MODULES
    
    modules = load_modules(production_mode=True)
    if modules['safety_layer']:
        modules['safety_layer'].validate(...)
"""

import sys
import importlib
from pathlib import Path

# Add backend root to path for package-style imports
backend_root = str(Path(__file__).parent.parent.absolute())
if backend_root not in sys.path:
    sys.path.insert(0, backend_root)

from typing import Dict, Any, Optional
from dataclasses import dataclass


@dataclass
class ModuleInfo:
    """모듈 정보"""
    name: str
    import_path: str
    class_name: str
    critical: bool  # True = 없으면 중단, False = 없으면 비활성화
    description: str


# =========================================================================
# [P0-A] CRITICAL vs OPTIONAL 모듈 정의
# =========================================================================

CRITICAL_MODULES = [
    ModuleInfo(
        name='safety_layer',
        import_path='polymath.immutable_safety',
        class_name='ImmutableSafetyLayer',
        critical=True,
        description='불변 안전 레이어 - 레버리지/포지션/손실 한도 강제'
    ),
    ModuleInfo(
        name='walk_forward_validator',
        import_path='polymath.walk_forward_validator',
        class_name='WalkForwardValidator',
        critical=True,
        description='Walk-Forward OOS 검증기'
    ),
    ModuleInfo(
        name='meta_policy_validator',
        import_path='polymath.meta_policy_validator',
        class_name='MetaPolicyValidator',
        critical=True,
        description='메타 정책 검증기'
    ),
    ModuleInfo(
        name='config_version_manager',
        import_path='polymath.config_version_manager',
        class_name='ConfigVersionManager',
        critical=True,
        description='설정 버전/롤백 관리자'
    ),
]

OPTIONAL_MODULES = [
    ModuleInfo(
        name='alpha_experts',
        import_path='polymath.alpha_experts',
        class_name='AlphaExpertEnsemble',
        critical=False,
        description='알파 전문가 앙상블'
    ),
    ModuleInfo(
        name='defense_trader',
        import_path='polymath.defense_momentum_trader',
        class_name='DefenseMomentumTrader',
        critical=False,
        description='방어 모멘텀 트레이더'
    ),
    ModuleInfo(
        name='qualitative_learner',
        import_path='polymath.qualitative_learner',
        class_name='QualitativeLearner',
        critical=False,
        description='정성적 학습기'
    ),
    ModuleInfo(
        name='belief_updater',
        import_path='polymath.belief_updater',
        class_name='BeliefUpdater',
        critical=False,
        description='베이지안 신뢰 업데이터'
    ),
    ModuleInfo(
        name='adaptive_filters',
        import_path='polymath.v36_adaptive_filters',
        class_name='V36AdaptiveFilters',
        critical=False,
        description='V36 적응형 필터'
    ),
    ModuleInfo(
        name='weekly_evolution',
        import_path='polymath.weekly_evolution_check',
        class_name='run_weekly_evolution_cycle',
        critical=False,
        description='주간 진화 체크'
    ),
]


class ModuleLoader:
    """
    모듈 로더 - Fail-Closed 원칙 적용
    """
    
    def __init__(self, production_mode: bool = True):
        """
        Args:
            production_mode: True=CRITICAL 누락 시 중단, False=경고만
        """
        self.production_mode = production_mode
        self.loaded_modules: Dict[str, Any] = {}
        self.failed_modules: Dict[str, str] = {}
        self.feature_flags: Dict[str, bool] = {}
    
    def load_all(self) -> Dict[str, Any]:
        """
        모든 모듈 로드
        
        Returns:
            dict: {module_name: module_instance_or_None}
        
        Raises:
            RuntimeError: production_mode에서 CRITICAL 모듈 누락 시
        """
        print("\n" + "=" * 60)
        print("[ModuleLoader] Loading modules...")
        print("=" * 60)
        
        critical_failures = []
        
        # 1. CRITICAL 모듈 로드
        print("\n[CRITICAL MODULES]")
        for mod_info in CRITICAL_MODULES:
            success = self._load_module(mod_info)
            if not success:
                critical_failures.append(mod_info.name)
        
        # 2. CRITICAL 실패 시 처리
        if critical_failures:
            msg = f"CRITICAL modules missing: {critical_failures}"
            if self.production_mode:
                print(f"\n🚨 [FATAL] {msg}")
                print("   Production mode: System HALTED")
                print("   Please install missing modules before running.")
                raise RuntimeError(msg)
            else:
                print(f"\n⚠️ [WARNING] {msg} (DEV MODE - continuing)")
        
        # 3. OPTIONAL 모듈 로드
        print("\n[OPTIONAL MODULES]")
        for mod_info in OPTIONAL_MODULES:
            self._load_module(mod_info)
        
        # 4. 요약 출력
        self._print_summary()
        
        return self.loaded_modules
    
    def _load_module(self, mod_info: ModuleInfo) -> bool:
        """
        단일 모듈 로드
        
        Returns:
            bool: 성공 여부
        """
        try:
            # 동적 import (dotted path 지원을 위해 importlib 사용)
            module = importlib.import_module(mod_info.import_path)
            
            # 클래스/함수 가져오기
            if hasattr(module, mod_info.class_name):
                target = getattr(module, mod_info.class_name)
                self.loaded_modules[mod_info.name] = target
                self.feature_flags[mod_info.name] = True
                
                status = "✅" if mod_info.critical else "✓"
                print(f"   {status} {mod_info.name}: Loaded")
                return True
            else:
                raise ImportError(f"{mod_info.class_name} not found in {mod_info.import_path}")
            
        except ImportError as e:
            self.loaded_modules[mod_info.name] = None
            self.failed_modules[mod_info.name] = str(e)
            self.feature_flags[mod_info.name] = False
            
            status = "❌" if mod_info.critical else "○"
            print(f"   {status} {mod_info.name}: Not available ({e})")
            return False
        
        except Exception as e:
            self.loaded_modules[mod_info.name] = None
            self.failed_modules[mod_info.name] = str(e)
            self.feature_flags[mod_info.name] = False
            
            print(f"   ❌ {mod_info.name}: Error ({e})")
            return False
    
    def _print_summary(self):
        """로드 결과 요약"""
        total = len(CRITICAL_MODULES) + len(OPTIONAL_MODULES)
        loaded = sum(1 for v in self.loaded_modules.values() if v is not None)
        
        print(f"\n[Summary] {loaded}/{total} modules loaded")
        
        if self.failed_modules:
            print(f"   Failed: {list(self.failed_modules.keys())}")
    
    def get(self, name: str) -> Optional[Any]:
        """모듈 가져오기 (없으면 None)"""
        return self.loaded_modules.get(name)
    
    def is_available(self, name: str) -> bool:
        """모듈 사용 가능 여부"""
        return self.feature_flags.get(name, False)
    
    def require(self, name: str) -> Any:
        """
        모듈 필수 요청 (없으면 예외)
        
        Raises:
            RuntimeError: 모듈 없을 시
        """
        module = self.loaded_modules.get(name)
        if module is None:
            raise RuntimeError(f"Required module '{name}' is not available")
        return module


# =========================================================================
# 싱글톤 인스턴스 및 편의 함수
# =========================================================================

_loader: Optional[ModuleLoader] = None


def load_modules(production_mode: bool = True) -> Dict[str, Any]:
    """
    모듈 로드 (싱글톤)
    
    Args:
        production_mode: True=CRITICAL 필수, False=개발 모드
        
    Returns:
        dict: 로드된 모듈 딕셔너리
    """
    global _loader
    if _loader is None:
        _loader = ModuleLoader(production_mode=production_mode)
        _loader.load_all()
    return _loader.loaded_modules


def get_module(name: str) -> Optional[Any]:
    """모듈 가져오기"""
    global _loader
    if _loader is None:
        return None
    return _loader.get(name)


def is_module_available(name: str) -> bool:
    """모듈 사용 가능 여부"""
    global _loader
    if _loader is None:
        return False
    return _loader.is_available(name)


# =========================================================================
# 테스트
# =========================================================================

if __name__ == "__main__":
    print("=" * 60)
    print("Module Loader v1.0 - Test")
    print("=" * 60)
    
    # 개발 모드로 테스트 (CRITICAL 누락 시에도 계속)
    try:
        modules = load_modules(production_mode=False)
        
        print("\n[Test] Checking modules:")
        for name in ['safety_layer', 'alpha_experts', 'qualitative_learner']:
            available = is_module_available(name)
            print(f"   {name}: {'Available' if available else 'Not available'}")
        
        print("\n[OK] Module Loader Ready")
        
    except RuntimeError as e:
        print(f"\n[FATAL] {e}")
