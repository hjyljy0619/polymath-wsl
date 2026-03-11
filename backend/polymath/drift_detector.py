# -*- coding: utf-8 -*-
"""
Drift Detector v38
==================
라이브 성과 vs 기대치 비교, 이탈 시 방어모드 전환

핵심:
- 최근 N일 성과가 기대치에서 이탈하면 감지
- 이탈 시 ExposureController에 방어 신호 전달
- 재튜닝 트리거 활성화
"""

import json
import numpy as np
from datetime import datetime
from pathlib import Path
from enum import Enum


# [P2-2 Fix] 헌법 기반 상태 머신
class DriftState(Enum):
    """
    시스템 상태 (V35_ARCHITECTURE_CONSTITUTION 준수)
    
    상태 전이:
    - NORMAL → WARNING: drift_detected and severity='warning'
    - WARNING → CRITICAL: severity='critical' or 2+ windows drifted
    - CRITICAL → DEFENSE: evolution_frozen or manual trigger
    - DEFENSE → WARNING: stable 20+ days
    - WARNING → NORMAL: stable 10+ days without drift
    """
    NORMAL = "NORMAL"       # 정상 운영
    WARNING = "WARNING"     # 경고 (드리프트 감지)
    CRITICAL = "CRITICAL"   # 위험 (심각한 드리프트, 진화 후보 50% 감소)
    DEFENSE = "DEFENSE"     # 방어 (진화 완전 차단, 수동 해제 필요)

class DriftDetector:
    """
    [v42+] 성과 드리프트 감지기 (진화 동결 기능 추가)
    
    감지 기준:
    1. 성과 이탈: 최근 수익률 < 기대 - 2σ
    2. MDD 초과: 최근 MDD > 허용 한도
    3. 연속 손실: N일 연속 마이너스
    
    [v42+] 드리프트 시 진화 동결:
    - evolution_frozen=True 시 모든 진화/승격 중단
    - 수동 unfreeze_evolution() 호출 필요
    """
    
    def __init__(self, 
                 lookback_days: int = 20,
                 threshold_sigma: float = 2.0,
                 max_mdd_pct: float = 0.15,
                 max_consecutive_loss: int = 5,
                 config_path: str = 'deployment_config.json'):
        """
        Args:
            lookback_days: 성과 체크 기간
            threshold_sigma: 이탈 판정 σ 배수
            max_mdd_pct: 허용 최대 MDD
            max_consecutive_loss: 허용 연속 손실일
        """
        self.lookback_days = lookback_days
        self.threshold_sigma = threshold_sigma
        self.max_mdd_pct = max_mdd_pct
        self.max_consecutive_loss = max_consecutive_loss
        
        self.last_detection = None
        self.drift_history = []
        self.defense_mode_active = False
        
        # [P2-2 Fix] 상태 머신
        self.current_state = DriftState.NORMAL
        
        # [v42+] 진화 동결 상태
        self.evolution_frozen = False
        self.freeze_reason = None
        self.freeze_timestamp = None
        
        
        # [P1-2] 멀티 윈도우 & 히스테리시스 설정
        self.lookback_windows = [20, 60]  # 단기/중기 윈도우
        self.stable_counts_needed = 10    # 해제 필요 안정일 수
        self.stable_counter = 0           # 현재 안정일 수
        
        # [P1-3] 상태 파일 경로
        self.state_path = Path('drift_detector_state.json')
        
        self._load_config(config_path)
        self._load_drift_state()  # [P1-3] 재시작 시 상태 복원
    
    def _load_drift_state(self):
        """
        [P1-3] 저장된 드리프트 상태 복원
        """
        from atomic_file_ops import safe_load_json
        
        try:
            data = safe_load_json(str(self.state_path), required=False)
            if data:
                self.evolution_frozen = data.get('evolution_frozen', False)
                self.freeze_reason = data.get('freeze_reason')
                self.freeze_timestamp = data.get('freeze_timestamp')
                self.last_detection = data.get('last_detection')
                self.stable_counter = data.get('stable_counter', 0)
                
                # 히스토리는 최근 30개만
                history = data.get('drift_history', [])
                self.drift_history = history[-30:] if len(history) > 30 else history
                
                if self.evolution_frozen:
                    print(f"[Drift] ⚠️ Evolution frozen (restored from disk)")
                    print(f"   Reason: {self.freeze_reason}")
        except Exception as e:
            print(f"[Drift] Failed to load state: {e}")
    
    def _save_drift_state(self):
        """
        [P1-3] 드리프트 상태 영속 저장
        """
        from atomic_file_ops import atomic_save_json
        
        try:
            atomic_save_json(str(self.state_path), {
                'evolution_frozen': self.evolution_frozen,
                'freeze_reason': self.freeze_reason,
                'freeze_timestamp': self.freeze_timestamp,
                'last_detection': self.last_detection,
                'stable_counter': self.stable_counter,
                'drift_history': self.drift_history[-30:],  # 최근 30개만
                'saved_at': datetime.now().isoformat()
            })
        except Exception as e:
            print(f"[Drift] Failed to save state: {e}")
    
    def _load_config(self, config_path):
        """설정에서 임계값 로드"""
        try:
            with open(config_path, 'r', encoding='utf-8') as f:
                config = json.load(f)
                evo = config.get('evolution_settings', {})
                self.auto_rollback_threshold = evo.get('auto_rollback_threshold', -5.0)
        except:
            self.auto_rollback_threshold = -5.0
    
    def detect(self, 
              live_returns: list, 
              expected_return: float = 0.0,
              expected_std: float = 0.01) -> dict:
        """
        [P1-2] 멀티 윈도우 드리프트 감지 (히스테리시스 포함)
        
        개선점:
        1. 20일(단기) / 60일(중기) 이중 체크
        2. 히스테리시스: 해제하려면 N일 연속 안정 필요
        
        Args:
            live_returns: 최근 일별 수익률 리스트
            expected_return: 기대 수익률
            expected_std: 기대 표준편차
            
        Returns:
            감지 결과 dict
        """
        if not live_returns or len(live_returns) < 20:
            return {
                'drift_detected': False,
                'severity': 'none',
                'reason': 'Insufficient data',
                'action': 'continue'
            }
        
        reasons = []
        severity = 'none'
        
        # 1. 멀티 윈도우 체크
        windows = [w for w in self.lookback_windows if len(live_returns) >= w]
        drift_scores = []
        
        for lookback in windows:
            recent = live_returns[-lookback:]
            
            # 수익률 드리프트 (Z-score)
            avg = np.mean(recent)
            z_score = (avg - expected_return) / expected_std
            
            if avg < expected_return - self.threshold_sigma * expected_std:
                drift_scores.append(f"{lookback}d_return")
                reasons.append(f"{lookback}일 수익률 이탈 (Z={z_score:.2f})")
        
        # 2. MDD 체크 (전체 기간)
        cumulative = np.cumprod(1 + np.array(live_returns[-120:]))  # 최대 6개월
        peak = np.maximum.accumulate(cumulative)
        drawdown = (cumulative - peak) / peak
        current_mdd = abs(np.min(drawdown))
        
        if current_mdd > self.max_mdd_pct:
            drift_scores.append("mdd_breach")
            reasons.append(f"MDD {current_mdd:.1%} > {self.max_mdd_pct:.0%}")
            severity = 'critical'
        elif drift_scores:
            severity = 'warning'
        
        # 3. 연속 손실 체크 (단기)
        recent_20 = live_returns[-20:]
        consecutive_loss = 0
        for r in reversed(recent_20):
            if r < 0: consecutive_loss += 1
            else: break
            
        if consecutive_loss >= self.max_consecutive_loss:
            drift_scores.append("loss_streak")
            reasons.append(f"연속 {consecutive_loss}일 손실")
            if severity != 'critical': severity = 'warning'
        
        # === 판정 및 액션 ===
        drift_detected = len(drift_scores) > 0
        
        # 4. 히스테리시스 로직
        if drift_detected:
            # 드리프트 발생 시 즉시 카운터 리셋
            self.stable_counter = 0
            self.defense_mode_active = True
            
            # Critical 조건: MDD 초과 또는 2개 이상 윈도우 동시 이탈
            if severity == 'critical' or len(drift_scores) >= 2:
                action = 'rollback'
                # 진화 동결 (이미 동결 상태가 아니면)
                if not self.evolution_frozen:
                    self.freeze_evolution(f"Drift detected: {', '.join(reasons)}")
            else:
                action = 'reduce_exposure'
        
        else:
            # 안정 상태 - defense_mode_active일 때만 히스테리시스 적용
            if self.defense_mode_active:
                # 방어 모드에서 회복 중
                self.stable_counter += 1
                if self.stable_counter >= self.stable_counts_needed:
                    # 충분히 안정화됨 -> 방어 모드 해제
                    print(f"[Drift] Stabilized ({self.stable_counter} days) -> Exiting defense mode")
                    self.defense_mode_active = False
                    
                    if self.evolution_frozen and self.stable_counter >= 20:  # 진화 재개는 더 보수적
                        self.unfreeze_evolution("System stabilized for 20+ days")
                    
                    action = 'continue'
                else:
                    # 아직 안정화 중 (방어 모드 해제 대기)
                    action = 'stabilizing'
                    reasons.append(f"Stabilizing ({self.stable_counter}/{self.stable_counts_needed})")
            else:
                # 평상시 - 드리프트 없고 방어 모드도 아님
                self.stable_counter = 0  # 카운터 리셋 (의미 없음)
                action = 'continue'
        
        result = {
            'drift_detected': drift_detected,
            'severity': severity,
            'reason': ' | '.join(reasons) if reasons else 'OK',
            'action': action,
            'stats': {
                'avg_return_20': np.mean(live_returns[-20:]),
                'current_mdd': current_mdd,
                'stable_days': self.stable_counter
            }
        }
        
        self.last_detection = result
        self._log_detection(result)
        
        # 상태 저장 (카운터 업데이트 반영)
        self._save_drift_state()
        
        return result
    
    def detect_feature_drift(self, 
                            baseline_features: dict, 
                            current_features: dict,
                            psi_threshold: float = 0.2) -> dict:
        """
        [P1-2] 피처 드리프트 감지 - 성과 하락 전 조기 경보
        
        PSI (Population Stability Index) 사용:
        - PSI < 0.1: 변화 없음
        - 0.1 <= PSI < 0.2: 약간의 변화
        - PSI >= 0.2: 유의미한 드리프트
        
        Args:
            baseline_features: 학습/기준 시점의 피처 통계
                               {'vix': [mean, std], 'momentum': [mean, std], ...}
            current_features: 현재 시점의 피처 통계
            psi_threshold: PSI 임계값 (기본 0.2)
            
        Returns:
            dict: {'drift_detected': bool, 'psi_scores': {...}, 'drifted_features': [...]}
        """
        import numpy as np
        
        psi_scores = {}
        drifted_features = []
        
        for feature_name in baseline_features:
            if feature_name not in current_features:
                continue
            
            baseline = baseline_features[feature_name]
            current = current_features[feature_name]
            
            # PSI 계산 (간소화 버전 - 평균/표준편차 기반)
            psi = self._calculate_psi_simple(baseline, current)
            psi_scores[feature_name] = round(psi, 4)
            
            if psi >= psi_threshold:
                drifted_features.append(feature_name)
        
        drift_detected = len(drifted_features) > 0
        max_psi = max(psi_scores.values()) if psi_scores else 0
        
        result = {
            'drift_detected': drift_detected,
            'psi_scores': psi_scores,
            'max_psi': max_psi,
            'drifted_features': drifted_features,
            'severity': 'warning' if drift_detected else 'none'
        }
        
        if drift_detected:
            print(f"[Drift] ⚠️ Feature drift detected: {drifted_features}")
            print(f"   Max PSI: {max_psi:.3f} (threshold: {psi_threshold})")
            
            # 심각하면 진화 동결 권고
            if max_psi >= 0.5:
                result['severity'] = 'critical'
                result['action'] = 'freeze_evolution'
                print(f"   [CRITICAL] PSI >= 0.5 → Evolution freeze recommended")
        
        return result
    
    def _calculate_psi_simple(self, baseline: list, current: list) -> float:
        """
        간소화된 PSI 계산
        
        정규분포 가정, 평균/표준편차 비교
        
        Args:
            baseline: [mean, std]
            current: [mean, std]
            
        Returns:
            float: PSI 값
        """
        import numpy as np
        
        if len(baseline) < 2 or len(current) < 2:
            return 0.0
        
        b_mean, b_std = baseline[0], max(baseline[1], 0.001)
        c_mean, c_std = current[0], max(current[1], 0.001)
        
        # 평균 이동 (표준화)
        mean_shift = abs(c_mean - b_mean) / b_std
        
        # 분산 변화
        var_ratio = c_std / b_std
        var_change = abs(np.log(var_ratio)) if var_ratio > 0 else 0
        
        # 간소화된 PSI = 평균 이동 + 분산 변화
        psi = mean_shift * 0.1 + var_change * 0.2
        
        return float(psi)
    
    def _log_detection(self, result: dict):
        """감지 결과 로깅"""
        entry = {
            'timestamp': datetime.now().isoformat(),
            'result': result
        }
        self.drift_history.append(entry)
        
        # 최근 100개만 유지
        if len(self.drift_history) > 100:
            self.drift_history = self.drift_history[-100:]
    
    def trigger_defense_mode(self, exposure_controller=None) -> bool:
        """
        방어 모드 트리거
        
        Args:
            exposure_controller: ExposureController 인스턴스 (옵션)
            
        Returns:
            bool: 방어 모드 활성화 여부
        """
        if not self.defense_mode_active:
            return False
        
        print(f"[Drift] 🚨 Defense Mode Triggered")
        print(f"   Reason: {self.last_detection.get('reason', 'Unknown')}")
        print(f"   Action: {self.last_detection.get('action', 'Unknown')}")
        
        # ExposureController가 있으면 직접 제어
        if exposure_controller:
            # max_exposure를 강제로 낮춤
            exposure_controller.max_exposure = 0.3
            print(f"   -> ExposureController max_exposure set to 30%")
        
        return True
    
    def request_rollback(self) -> tuple:
        """
        [P0-3] 롤백 권고 반환 (실행은 하지 않음)
        
        DriftDetector는 "권고자" 역할만 수행.
        실제 롤백은 ConfigVersionManager가 단일 책임으로 실행.
        
        Returns:
            (should_rollback, reason, severity)
        """
        if not self.last_detection:
            return False, "No drift detected", "none"
        
        stats = self.last_detection.get('stats', {})
        avg_return = stats.get('avg_return', 0)
        severity = self.last_detection.get('severity', 'none')
        reason = self.last_detection.get('reason', 'Unknown')
        
        # 자동 롤백 임계값 체크 (기본: -5%)
        annualized = avg_return * 252  # 연간화
        if annualized < self.auto_rollback_threshold / 100:
            return True, f"Annualized return {annualized*100:.1f}% < threshold", severity
        
        if self.last_detection.get('action') == 'rollback':
            return True, reason, severity
        
        return False, "Drift detected but rollback not recommended", severity
    
    # [P0-3] 기존 should_rollback은 호환성을 위해 유지하되 deprecation 표시
    def should_rollback(self) -> bool:
        """
        [DEPRECATED] request_rollback() 사용 권장
        
        Returns:
            bool: 롤백 필요 시 True
        """
        should, _, _ = self.request_rollback()
        return should
    
    def freeze_evolution(self, reason: str = "Drift detected"):
        """
        [v42+] 진화 동결 - 모든 진화/승격 중단
        
        드리프트 심각 시 자동 호출되거나 수동 호출 가능
        """
        self.evolution_frozen = True
        self.freeze_reason = reason
        self.freeze_timestamp = datetime.now().isoformat()
        
        print(f"\n[Drift] ❄️ EVOLUTION FROZEN")
        print(f"   Reason: {reason}")
        print(f"   Time: {self.freeze_timestamp}")
        print(f"   To resume: call unfreeze_evolution()")
        
        self._save_drift_state()  # [P1-3] 영속 저장
    
    def unfreeze_evolution(self, approval_note: str = "") -> bool:
        """
        [v42+] 진화 동결 해제 - 수동 승인 필요
        
        Args:
            approval_note: 해제 사유 기록
            
        Returns:
            bool: 해제 성공 여부
        """
        if not self.evolution_frozen:
            print("[Drift] Evolution is not frozen")
            return False
        
        self.evolution_frozen = False
        unfreeze_time = datetime.now().isoformat()
        
        print(f"\n[Drift] 🔓 EVOLUTION UNFROZEN")
        print(f"   Was frozen: {self.freeze_timestamp}")
        print(f"   Unfrozen: {unfreeze_time}")
        print(f"   Note: {approval_note or 'No note provided'}")
        
        # 히스토리 기록
        self.drift_history.append({
            'event': 'unfreeze',
            'timestamp': unfreeze_time,
            'freeze_reason': self.freeze_reason,
            'approval_note': approval_note
        })
        
        self.freeze_reason = None
        self.freeze_timestamp = None
        
        return True
    
    def is_evolution_allowed(self) -> tuple:
        """
        [v42+] 진화 허용 여부 확인
        
        Returns:
            (allowed, reason): 허용 여부와 이유
        """
        if self.evolution_frozen:
            return False, f"Evolution frozen since {self.freeze_timestamp}: {self.freeze_reason}"
        
        if self.defense_mode_active:
            if self.last_detection and self.last_detection.get('severity') == 'critical':
                return False, "Critical drift detected - evolution blocked"
        
        return True, "OK"
    
    def get_status(self) -> dict:
        """현재 상태 조회"""
        return {
            'defense_mode': self.defense_mode_active,
            'last_detection': self.last_detection,
            'history_count': len(self.drift_history),
            # [v42+] 동결 상태
            'evolution_frozen': self.evolution_frozen,
            'freeze_reason': self.freeze_reason,
            'freeze_timestamp': self.freeze_timestamp
        }


# === Standalone Test ===
if __name__ == "__main__":
    print("=" * 60)
    print("Drift Detector v38 - Test")
    print("=" * 60)
    
    detector = DriftDetector()
    
    # 테스트 시나리오
    print("\n[1] Normal Performance:")
    normal_returns = [0.002, 0.001, -0.001, 0.003, 0.002, 0.001, -0.002, 0.001, 0.002, 0.001]
    result = detector.detect(normal_returns)
    print(f"   Drift: {result['drift_detected']}, Severity: {result['severity']}")
    
    print("\n[2] MDD Breach:")
    bad_returns = [-0.02, -0.03, -0.02, -0.01, -0.02, -0.03, -0.02, -0.01, 0.01, 0.01]
    result = detector.detect(bad_returns)
    print(f"   Drift: {result['drift_detected']}, Severity: {result['severity']}")
    print(f"   Reason: {result['reason']}")
    
    print("\n[3] Consecutive Loss:")
    loss_streak = [0.01, 0.01, -0.01, -0.01, -0.01, -0.01, -0.01, -0.01]
    result = detector.detect(loss_streak)
    print(f"   Drift: {result['drift_detected']}, Severity: {result['severity']}")
    print(f"   Reason: {result['reason']}")
    
    print("\n[4] Should Rollback:")
    print(f"   Result: {detector.should_rollback()}")
    
    print("\n[OK] Drift Detector Ready")
