# -*- coding: utf-8 -*-
"""
Regime Champion Manager v42
===========================
레짐별 챔피언 관리 - 시장 상황에 따라 최적 전략 선택

"하나의 챔피언이 모든 레짐에서 잘할 수 없다"는 원칙 반영
- RISK_ON: 공격적 전략
- RISK_OFF: 방어적 전략  
- CRISIS: 극보수 전략
"""

import json
from datetime import datetime
from pathlib import Path
from typing import Optional, Dict


class RegimeChampionManager:
    """
    레짐별 챔피언 관리자
    
    각 레짐(RISK_ON, RISK_OFF, CRISIS)별로 독립적인 챔피언을 관리하고,
    현재 레짐에 맞는 챔피언을 자동 선택
    """
    
    REGIMES = ['RISK_ON', 'RISK_OFF', 'CRISIS']
    
    # 레짐별 기본 설정 프로파일
    DEFAULT_PROFILES = {
        'RISK_ON': {
            'exposure_cap': 1.0,
            'target_vol': 0.20,
            'description': '공격적 - 시장 상승기'
        },
        'RISK_OFF': {
            'exposure_cap': 0.50,
            'target_vol': 0.12,
            'description': '방어적 - 시장 불확실'
        },
        'CRISIS': {
            'exposure_cap': 0.20,
            'target_vol': 0.08,
            'description': '극보수 - 위기 구간'
        }
    }
    
    def __init__(self, state_path: str = 'regime_champions.json'):
        self.state_path = Path(state_path)
        self.champions = {}  # {regime: {config_id, metrics, ...}}
        self.current_regime = 'RISK_ON'
        
        # [P1-4] 레짐별 챌린저 풀
        self.challengers = {
            'RISK_ON': {},   # {challenger_id: {...}}
            'RISK_OFF': {},
            'CRISIS': {}
        }
        
        self._load_state()
    
    def _load_state(self):
        from atomic_file_ops import safe_load_json
        
        try:
            data = safe_load_json(str(self.state_path), required=False)
            if data:
                self.champions = data.get('champions', {})
                self.current_regime = data.get('current_regime', 'RISK_ON')
                self.challengers = data.get('challengers', {
                    'RISK_ON': {}, 'RISK_OFF': {}, 'CRISIS': {}
                })
        except Exception as e:
            print(f"[RegimeChampion] State load failed: {e}")
    
    def _save_state(self):
        from atomic_file_ops import atomic_save_json
        
        try:
            atomic_save_json(str(self.state_path), {
                'champions': self.champions,
                'current_regime': self.current_regime,
                'challengers': self.challengers,
                'updated_at': datetime.now().isoformat()
            })
        except Exception as e:
            print(f"[RegimeChampion] State save failed: {e}")
    
    def register_challenger(self, regime: str, challenger_id: str, 
                           config: dict) -> bool:
        """
        [P1-4] 레짐별 챌린저 등록
        
        각 레짐은 독립적인 챌린저 풀을 가짐
        """
        if regime not in self.REGIMES:
            return False
        
        if regime not in self.challengers:
            self.challengers[regime] = {}
        
        self.challengers[regime][challenger_id] = {
            'config': config,
            'stage': 'PAPER',
            'start_date': datetime.now().isoformat(),
            'metrics': {'returns': [], 'mdd': 0, 'sharpe': 0}
        }
        
        self._save_state()
        print(f"[RegimeChampion] Challenger {challenger_id} registered for {regime}")
        return True
    
    def promote_challenger(self, regime: str, challenger_id: str) -> bool:
        """
        [P1-4] 챌린저를 레짐별 챔피언으로 승격
        """
        if regime not in self.challengers:
            return False
        
        if challenger_id not in self.challengers[regime]:
            print(f"[RegimeChampion] Challenger {challenger_id} not found in {regime}")
            return False
        
        challenger = self.challengers[regime][challenger_id]
        
        # 챔피언으로 등록
        self.champions[regime] = {
            'config_id': challenger_id,
            'config': challenger.get('config', {}),
            'metrics': challenger.get('metrics', {}),
            'promoted_at': datetime.now().isoformat(),
            'profile': self.DEFAULT_PROFILES.get(regime, {})
        }
        
        # 챌린저 풀에서 제거
        del self.challengers[regime][challenger_id]
        
        self._save_state()
        print(f"[RegimeChampion] ✅ {challenger_id} promoted to {regime} CHAMPION")
        return True
    
    def get_challengers_for_regime(self, regime: str) -> dict:
        """[P1-4] 특정 레짐의 챌린저 목록"""
        return self.challengers.get(regime, {})
    
    def set_regime(self, regime: str) -> bool:
        """현재 레짐 설정"""
        if regime not in self.REGIMES:
            print(f"[RegimeChampion] Invalid regime: {regime}")
            return False
        
        old_regime = self.current_regime
        self.current_regime = regime
        self._save_state()
        
        if old_regime != regime:
            print(f"[RegimeChampion] Regime changed: {old_regime} → {regime}")
            
        return True
    
    def register_champion(self, regime: str, config_id: str, 
                          config: dict, metrics: dict = None) -> bool:
        """
        특정 레짐의 챔피언 등록/업데이트
        
        Args:
            regime: 레짐 (RISK_ON, RISK_OFF, CRISIS)
            config_id: 설정 ID
            config: 전략 설정
            metrics: 성과 지표
        """
        if regime not in self.REGIMES:
            return False
        
        self.champions[regime] = {
            'config_id': config_id,
            'config': config,
            'metrics': metrics or {},
            'registered_at': datetime.now().isoformat(),
            'profile': self.DEFAULT_PROFILES.get(regime, {})
        }
        
        self._save_state()
        print(f"[RegimeChampion] Registered {config_id} as {regime} champion")
        return True
    
    def get_current_champion(self) -> Optional[dict]:
        """
        현재 레짐에 맞는 챔피언 반환
        
        Returns:
            dict: 챔피언 정보 또는 None
        """
        champion = self.champions.get(self.current_regime)
        
        if not champion:
            # 폴백: RISK_OFF → RISK_ON 순서로 시도
            for fallback in ['RISK_OFF', 'RISK_ON']:
                if fallback in self.champions:
                    print(f"[RegimeChampion] No {self.current_regime} champion, falling back to {fallback}")
                    return self.champions[fallback]
            return None
        
        return champion
    
    def get_champion_for_regime(self, regime: str) -> Optional[dict]:
        """특정 레짐의 챔피언 조회"""
        return self.champions.get(regime)
    
    def update_metrics(self, regime: str, metrics: dict):
        """레짐별 챔피언 성과 업데이트"""
        if regime in self.champions:
            self.champions[regime]['metrics'].update(metrics)
            self.champions[regime]['updated_at'] = datetime.now().isoformat()
            self._save_state()
    
    def compare_champions(self) -> dict:
        """전 레짐 챔피언 성과 비교"""
        comparison = {}
        for regime in self.REGIMES:
            champ = self.champions.get(regime)
            if champ:
                comparison[regime] = {
                    'config_id': champ.get('config_id'),
                    'sharpe': champ.get('metrics', {}).get('sharpe', 0),
                    'mdd': champ.get('metrics', {}).get('mdd', 0),
                }
            else:
                comparison[regime] = None
        return comparison
    
    def get_status(self) -> dict:
        """현재 상태 요약"""
        return {
            'current_regime': self.current_regime,
            'active_champion': self.get_current_champion(),
            'all_champions': self.compare_champions()
        }
    
    def auto_select_champion(self, vix: float, spy_vs_ma200: float) -> dict:
        """
        시장 지표 기반 자동 레짐/챔피언 선택
        
        Args:
            vix: 현재 VIX
            spy_vs_ma200: SPY 현재가 / MA200 비율 (1.0 = 동일)
            
        Returns:
            dict: 선택된 챔피언 정보
        """
        # 레짐 판단
        if vix > 35 or spy_vs_ma200 < 0.90:
            regime = 'CRISIS'
        elif vix > 25 or spy_vs_ma200 < 0.98:
            regime = 'RISK_OFF'
        else:
            regime = 'RISK_ON'
        
        self.set_regime(regime)
        return self.get_current_champion()


# === Test ===
if __name__ == "__main__":
    print("=" * 60)
    print("Regime Champion Manager v42 - Test")
    print("=" * 60)
    
    manager = RegimeChampionManager()
    
    # 레짐별 챔피언 등록
    print("\n[1] Registering champions:")
    manager.register_champion('RISK_ON', 'aggressive_v1', 
                              {'exposure_cap': 1.0}, 
                              {'sharpe': 1.5, 'mdd': 0.12})
    manager.register_champion('RISK_OFF', 'defensive_v1', 
                              {'exposure_cap': 0.5}, 
                              {'sharpe': 0.8, 'mdd': 0.05})
    manager.register_champion('CRISIS', 'crisis_v1', 
                              {'exposure_cap': 0.2}, 
                              {'sharpe': 0.3, 'mdd': 0.03})
    
    # 레짐 전환 테스트
    print("\n[2] Regime switching:")
    manager.set_regime('RISK_ON')
    print(f"   Current champion: {manager.get_current_champion().get('config_id')}")
    
    manager.set_regime('CRISIS')
    print(f"   Current champion: {manager.get_current_champion().get('config_id')}")
    
    # 자동 선택 테스트
    print("\n[3] Auto-select (VIX=40, SPY/MA200=0.85):")
    champ = manager.auto_select_champion(vix=40, spy_vs_ma200=0.85)
    print(f"   Selected: {champ.get('config_id')} (regime: {manager.current_regime})")
    
    # 비교
    print("\n[4] Champion comparison:")
    print(f"   {manager.compare_champions()}")
    
    print("\n[OK] Regime Champion Manager Ready")
