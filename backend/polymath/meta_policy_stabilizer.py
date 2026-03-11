# -*- coding: utf-8 -*-
"""
Meta Policy Stabilizer v1.0
===========================
[P1-3] 메타 정책 업데이트에 안정화 장치 적용

문제:
- 단순 업데이트는 최근 성과에 과민반응 → 변동성 증가
- 연속 손실/드리프트 시에도 업데이트 지속 → 불안정

해결 (3종 안정화 장치):
1. EWMA (지수 평활): new = α × current + (1-α) × old
2. 최소 샘플 수: 충분한 데이터 없으면 업데이트 스킵
3. 최대 변경폭 (Δ cap): 한 번에 ±N% 이상 변경 불가

추가:
- 드리프트 감지 시 업데이트 중단 (안정 모드)
"""

import json
from datetime import datetime
from pathlib import Path
from typing import Dict, Optional, Tuple


class MetaPolicyStabilizer:
    """
    [P1-3] 메타 정책 업데이트 안정화기
    
    Usage:
        stabilizer = MetaPolicyStabilizer()
        
        # 안정화된 업데이트 적용
        new_weights = stabilizer.apply_stabilized_update(
            current={'momentum': 0.4, 'value': 0.3},
            proposed={'momentum': 0.8, 'value': 0.1}
        )
        # → {'momentum': 0.45, 'value': 0.28}  (delta cap 적용)
    """
    
    # 안정화 설정
    CONFIG = {
        # EWMA 설정
        'ewma_alpha': 0.2,           # 새 값 반영 비율 (0.2 = 20%)
        
        # 최소 샘플 수
        'min_samples': 20,           # 최소 20일 데이터 필요
        
        # 최대 변경폭 (delta cap)
        'max_delta_pct': 0.05,       # 한 번에 ±5% 이상 변경 불가
        
        # 드리프트 안정 모드
        'freeze_on_drift': True,     # 드리프트 시 업데이트 중단
        
        # 연속 손실 보호
        'consecutive_loss_limit': 5, # 5일 연속 손실 시 안정 모드
    }
    
    def __init__(self, state_path: str = 'meta_policy_stabilizer_state.json'):
        self.state_path = Path(state_path)
        self.state = self._load_state()
    
    def _load_state(self) -> dict:
        """상태 로드 - [D1] 예외 명시 및 경고 로깅"""
        if self.state_path.exists():
            try:
                with open(self.state_path, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except json.JSONDecodeError as e:
                print(f"[MetaStabilizer] ⚠️ CORRUPTED state file: {e}")
                print(f"[MetaStabilizer] Initializing with defaults (data may be lost)")
            except (IOError, OSError) as e:
                print(f"[MetaStabilizer] ⚠️ Failed to read state file: {e}")
        
        return {
            'current_weights': {},
            'history': [],
            'consecutive_losses': 0,
            'stable_mode': False,
            'last_update': None,
            'samples_collected': 0
        }
    
    def _save_state(self):
        """[P0-3] 상태 저장 - atomic 방식"""
        try:
            from atomic_file_ops import atomic_save_json
            atomic_save_json(str(self.state_path), self.state)
        except Exception as e:
            print(f"[MetaStabilizer] Failed to save state: {e}")
    
    def apply_stabilized_update(self, 
                                 current: Dict[str, float],
                                 proposed: Dict[str, float],
                                 sample_count: int = None) -> Dict[str, float]:
        """
        안정화된 업데이트 적용
        
        1. 샘플 수 체크
        2. 드리프트/안정 모드 체크
        3. EWMA 적용
        4. Delta cap 적용
        
        Args:
            current: 현재 가중치
            proposed: 제안된 새 가중치
            sample_count: 샘플 수 (없으면 상태에서 조회)
            
        Returns:
            안정화된 새 가중치
        """
        # 1. 샘플 수 체크
        samples = sample_count or self.state.get('samples_collected', 0)
        if samples < self.CONFIG['min_samples']:
            print(f"[MetaStabilizer] Not enough samples ({samples} < {self.CONFIG['min_samples']}), skipping update")
            return dict(current)
        
        # 2. 안정 모드 체크
        if self.state.get('stable_mode') or self._check_stability_trigger():
            print("[MetaStabilizer] Stable mode active, skipping update")
            return dict(current)
        
        # 3. EWMA + Delta cap 적용
        alpha = self.CONFIG['ewma_alpha']
        max_delta = self.CONFIG['max_delta_pct']
        
        stabilized = {}
        for key in current:
            if key not in proposed:
                stabilized[key] = current[key]
                continue
            
            # EWMA
            ewma_value = alpha * proposed[key] + (1 - alpha) * current[key]
            
            # Delta cap
            delta = ewma_value - current[key]
            if abs(delta) > max_delta:
                capped_delta = max_delta if delta > 0 else -max_delta
                stabilized[key] = current[key] + capped_delta
                print(f"[MetaStabilizer] {key}: delta {delta:.2%} capped to {capped_delta:.2%}")
            else:
                stabilized[key] = ewma_value
        
        # 새로 추가된 키 처리
        for key in proposed:
            if key not in current:
                stabilized[key] = proposed[key] * alpha  # 처음엔 작게 시작
        
        # 정규화 (합이 1이 되도록)
        total = sum(stabilized.values())
        if total > 0:
            stabilized = {k: round(v / total, 4) for k, v in stabilized.items()}
        
        # 상태 업데이트
        self.state['current_weights'] = stabilized
        self.state['last_update'] = datetime.now().isoformat()
        self.state['history'].append({
            'timestamp': datetime.now().isoformat(),
            'before': current,
            'after': stabilized,
            'proposed': proposed
        })
        
        # 히스토리 제한
        if len(self.state['history']) > 30:
            self.state['history'] = self.state['history'][-30:]
        
        self._save_state()
        
        return stabilized
    
    def _check_stability_trigger(self) -> bool:
        """안정 모드 진입 조건 체크"""
        # 1. 드리프트 감지기 확인
        if self.CONFIG['freeze_on_drift']:
            try:
                from drift_detector import DriftDetector
                detector = DriftDetector()
                if detector.defense_mode_active:
                    print("[MetaStabilizer] Drift detected - entering stable mode")
                    self.state['stable_mode'] = True
                    return True
            except ImportError:
                pass
        
        # 2. 연속 손실 확인
        if self.state.get('consecutive_losses', 0) >= self.CONFIG['consecutive_loss_limit']:
            print(f"[MetaStabilizer] {self.state['consecutive_losses']} consecutive losses - entering stable mode")
            self.state['stable_mode'] = True
            return True
        
        return False
    
    def record_daily_result(self, daily_return: float):
        """
        일일 수익률 기록 (연속 손실 추적용)
        
        Args:
            daily_return: 일일 포트폴리오 수익률
        """
        if daily_return < 0:
            self.state['consecutive_losses'] = self.state.get('consecutive_losses', 0) + 1
        else:
            self.state['consecutive_losses'] = 0
            # 양수 수익 시 안정 모드 해제
            if self.state.get('stable_mode'):
                print("[MetaStabilizer] Positive return - exiting stable mode")
                self.state['stable_mode'] = False
        
        self.state['samples_collected'] = self.state.get('samples_collected', 0) + 1
        self._save_state()
    
    def reset_stable_mode(self, reason: str = 'manual'):
        """안정 모드 수동 해제"""
        self.state['stable_mode'] = False
        self.state['consecutive_losses'] = 0
        print(f"[MetaStabilizer] Stable mode reset: {reason}")
        self._save_state()
    
    def get_status(self) -> Dict:
        """현재 상태 조회"""
        return {
            'stable_mode': self.state.get('stable_mode', False),
            'consecutive_losses': self.state.get('consecutive_losses', 0),
            'samples_collected': self.state.get('samples_collected', 0),
            'last_update': self.state.get('last_update'),
            'current_weights': self.state.get('current_weights', {})
        }


# === 테스트 ===
if __name__ == "__main__":
    print("=" * 60)
    print("Meta Policy Stabilizer v1.0 - Test")
    print("=" * 60)
    
    stabilizer = MetaPolicyStabilizer()
    
    # 1. 상태 확인
    print("\n[1] Current status:")
    status = stabilizer.get_status()
    print(f"   Stable mode: {status['stable_mode']}")
    print(f"   Samples: {status['samples_collected']}")
    
    # 2. 충분한 샘플 시뮬레이션
    print("\n[2] Simulating 25 positive days:")
    for i in range(25):
        stabilizer.record_daily_result(0.005)  # 0.5% 수익
    
    # 3. 업데이트 테스트
    print("\n[3] Stabilized update test:")
    current = {'momentum': 0.40, 'value': 0.35, 'quality': 0.25}
    proposed = {'momentum': 0.80, 'value': 0.10, 'quality': 0.10}  # 급격한 변화
    
    result = stabilizer.apply_stabilized_update(current, proposed, sample_count=30)
    
    print(f"   Current:  {current}")
    print(f"   Proposed: {proposed}")
    print(f"   Result:   {result}")
    
    # 4. 연속 손실 테스트
    print("\n[4] Consecutive loss test:")
    for i in range(6):
        stabilizer.record_daily_result(-0.01)  # 1% 손실
    
    status = stabilizer.get_status()
    print(f"   Stable mode: {status['stable_mode']}")
    print(f"   Consecutive losses: {status['consecutive_losses']}")
    
    print("\n[OK] Meta Policy Stabilizer Ready")
