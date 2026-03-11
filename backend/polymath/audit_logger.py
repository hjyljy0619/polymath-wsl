# -*- coding: utf-8 -*-
"""
Audit Logger V1.0
=================
단일 감사 로그 (append-only)

모든 진화 이벤트를 기록합니다:
- 파라미터 변경
- Champion/Challenger 승격
- 드리프트 감지
- 롤백

Usage:
    from audit_logger import AUDIT
    AUDIT.log_evolution_event('PROMOTION', {...})
"""

import json
import hashlib
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, Optional

class AuditLogger:
    """
    Append-only 진화 감사 로그
    
    Features:
    - 데이터 해시 + 설정 버전 + 이벤트 유형 기록
    - 역추적 가능한 단일 로그 파일
    - 원클릭 롤백을 위한 스냅샷 지원
    """
    
    def __init__(self, log_path: str = 'evolution_audit.jsonl'):
        self.log_path = Path(log_path)
        self.log_path.touch(exist_ok=True)
    
    def log_evolution_event(self, 
                            event_type: str,
                            data: Dict[str, Any],
                            config_version: str = None,
                            data_hash: str = None) -> str:
        """
        진화 이벤트 로깅
        
        Args:
            event_type: 이벤트 유형 (PROMOTION, PARAMETER_CHANGE, DRIFT, ROLLBACK, etc.)
            data: 이벤트 상세 데이터
            config_version: 현재 설정 버전
            data_hash: 데이터 해시 (재현성 검증용)
            
        Returns:
            event_id: 고유 이벤트 ID
        """
        timestamp = datetime.now().isoformat()
        event_id = f"{event_type}_{timestamp.replace(':', '').replace('-', '')}"
        
        record = {
            'event_id': event_id,
            'timestamp': timestamp,
            'event_type': event_type,
            'config_version': config_version or self._get_config_version(),
            'data_hash': data_hash or self._compute_data_hash(data),
            'data': data
        }
        
        # Append to log
        with open(self.log_path, 'a', encoding='utf-8') as f:
            f.write(json.dumps(record, ensure_ascii=False) + '\n')
        
        print(f"[Audit] {event_type}: {event_id}")
        return event_id
    
    def log_promotion(self, 
                      challenger_id: str,
                      new_params: Dict,
                      reason: str,
                      metrics: Dict = None) -> str:
        """Champion 승격 로깅"""
        return self.log_evolution_event('PROMOTION', {
            'challenger_id': challenger_id,
            'new_params': new_params,
            'reason': reason,
            'metrics': metrics or {}
        })
    
    def log_parameter_change(self,
                             param_name: str,
                             old_value: Any,
                             new_value: Any,
                             source: str = 'committee') -> str:
        """파라미터 변경 로깅"""
        return self.log_evolution_event('PARAMETER_CHANGE', {
            'param_name': param_name,
            'old_value': old_value,
            'new_value': new_value,
            'source': source
        })
    
    def log_drift(self,
                  drift_type: str,
                  severity: str,
                  details: Dict) -> str:
        """드리프트 감지 로깅"""
        return self.log_evolution_event('DRIFT', {
            'drift_type': drift_type,
            'severity': severity,
            'details': details
        })
    
    def log_rollback(self,
                     from_version: str,
                     to_version: str,
                     reason: str) -> str:
        """롤백 로깅"""
        return self.log_evolution_event('ROLLBACK', {
            'from_version': from_version,
            'to_version': to_version,
            'reason': reason
        })
    
    def log_auto_rollback(self,
                          days_since_promotion: int,
                          performance_drop: float,
                          reason: str) -> str:
        """자동 롤백 로깅"""
        return self.log_evolution_event('AUTO_ROLLBACK', {
            'days_since_promotion': days_since_promotion,
            'performance_drop': performance_drop,
            'reason': reason
        })
    
    def get_recent_events(self, n: int = 20, event_type: str = None) -> list:
        """최근 이벤트 조회"""
        events = []
        
        if not self.log_path.exists():
            return events
        
        with open(self.log_path, 'r', encoding='utf-8') as f:
            for line in f:
                try:
                    record = json.loads(line.strip())
                    if event_type is None or record.get('event_type') == event_type:
                        events.append(record)
                except:
                    pass
        
        return events[-n:]
    
    def get_promotion_history(self) -> list:
        """승격 히스토리 조회"""
        return self.get_recent_events(100, 'PROMOTION')
    
    def _get_config_version(self) -> str:
        """현재 설정 버전 조회"""
        try:
            with open('deployment_config.json', 'r', encoding='utf-8') as f:
                config = json.load(f)
                return config.get('evolution_constitution', {}).get('version', 'unknown')
        except:
            return 'unknown'
    
    def _compute_data_hash(self, data: Dict) -> str:
        """데이터 해시 계산"""
        try:
            data_str = json.dumps(data, sort_keys=True, ensure_ascii=False)
            return hashlib.md5(data_str.encode()).hexdigest()[:12]
        except:
            return 'hash_error'


# Singleton instance
AUDIT = AuditLogger()


if __name__ == "__main__":
    print("=" * 60)
    print("Audit Logger V1.0 - Test")
    print("=" * 60)
    
    # Test logging
    AUDIT.log_parameter_change('target_vol', 0.20, 0.18, 'risk_manager')
    AUDIT.log_drift('PERFORMANCE', 'WARNING', {'mdd': 0.12})
    AUDIT.log_promotion('challenger_20260106', {'target_vol': 0.18}, 'Utility +5%', {'sharpe': 1.2})
    
    print("\nRecent events:")
    for event in AUDIT.get_recent_events(5):
        print(f"  {event['event_type']}: {event['event_id']}")
    
    print("\n[OK] Audit Logger Ready")
