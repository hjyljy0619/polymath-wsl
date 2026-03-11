# -*- coding: utf-8 -*-
"""
P1 Features Verification Script
===============================
1. DataHasher: 스냅샷 해시 생성 확인
2. DriftDetector: 멀티 윈도우 감지 및 히스테리시스 동작 확인
3. EvolutionEngine: 비용 모델 업데이트 (P1-3) 확인
"""

import sys
import os
import shutil
from datetime import datetime
import json
import numpy as np

# 경로 설정
sys.path.append(os.getcwd())

def test_data_hasher():
    print("\n[Test 1] Data Hasher")
    try:
        from data_hasher import DataHasher
        
        # 임시 데이터 파일 생성
        with open('test_data.csv', 'w', encoding='utf-8') as f:
            f.write("test,data,123\n")
            
        hasher = DataHasher('.')
        snapshot = hasher.get_data_snapshot_hash('test_data.csv')
        
        print(f"   Snapshot ID: {snapshot['snapshot_id']}")
        print(f"   Files: {snapshot['file_count']}")
        
        assert snapshot['file_count'] == 1
        assert 'test_data.csv' in snapshot['details']
        print("   ✅ DataHasher OK")
        
        # Cleanup
        os.remove('test_data.csv')
        
    except Exception as e:
        print(f"   ❌ DataHasher Failed: {e}")

def test_drift_detector():
    print("\n[Test 2] Drift Detector (Multi-window + Hysteresis)")
    try:
        from drift_detector import DriftDetector
        # 안전하게 상태 파일 백업
        if os.path.exists('drift_detector_state.json'):
            shutil.copy('drift_detector_state.json', 'drift_detector_state.json.bak')
            os.remove('drift_detector_state.json')
            
        detector = DriftDetector(lookback_days=20)
        
        # 시나리오 1: 정상 (20일)
        normal_returns = [0.001] * 60
        res = detector.detect(normal_returns, expected_return=0.001, expected_std=0.01)
        print(f"   Normal: Detected={res['drift_detected']}, Action={res['action']}")
        assert not res['drift_detected']
        
        # 시나리오 2: 단기 하락 (20일) -> Warning
        bad_returns_short = [0.001] * 40 + [-0.005] * 20
        res = detector.detect(bad_returns_short, expected_return=0.001, expected_std=0.002)
        print(f"   Short Drift: Severity={res['severity']}, Action={res['action']}")
        assert res['drift_detected']
        
        # 시나리오 3: 안정화 (히스테리시스)
        # 5일만 안정 -> 아직 안정 중이어야 함
        print("   Simulating stabilizing phase...")
        detector.stable_counter = 0 # 강제 리셋 (테스트용)
        detector.defense_mode_active = True
        
        for i in range(5):
             res = detector.detect(normal_returns, expected_return=0.001, expected_std=0.01)
        
        print(f"   After 5 days stable: Action={res['action']}, Counter={res['stats']['stable_days']}")
        assert res['action'] == 'stabilizing' or res['stats']['stable_days'] < 10
        
        # 5일 더 안정 -> 해제되어야 함
        for i in range(6):
             res = detector.detect(normal_returns, expected_return=0.001, expected_std=0.01)
             
        print(f"   After 10+ days stable: Action={res['action']}, Counter={res['stats']['stable_days']}")
        assert res['stats']['stable_days'] >= 10
        assert not detector.defense_mode_active
        
        print("   ✅ DriftDetector OK")
        
        # Restore state
        if os.path.exists('drift_detector_state.json.bak'):
            shutil.copy('drift_detector_state.json.bak', 'drift_detector_state.json')
            
    except Exception as e:
        print(f"   ❌ DriftDetector Failed: {e}")
        import traceback
        traceback.print_exc()

def test_evolution_cost():
    print("\n[Test 3] Evolution Cost Feedback (P1-3)")
    try:
        from evolution_engine import EvolutionEngine
        
        # Config 백업
        if os.path.exists('deployment_config.json'):
            shutil.copy('deployment_config.json', 'deployment_config.json.bak')
        else:
            with open('deployment_config.json', 'w', encoding='utf-8') as f:
                json.dump({}, f)
                
        engine = EvolutionEngine()
        
        # 비용 업데이트 실행
        cost_data = {'slippage_bps': 12.5, 'fee_bps': 1.5, 'confidence': 0.9}
        engine.update_cost_model(cost_data)
        
        # 확인
        with open('deployment_config.json', 'r', encoding='utf-8') as f:
            cfg = json.load(f)
            
        model = cfg.get('cost_model', {})
        print(f"   Updated Cost Model: {model}")
        
        assert model['slippage_bps'] == 12.5
        assert model['fee_bps'] == 1.5
        assert 'live_feedback' in model['source']
        
        print("   ✅ Evolution Cost Feedback OK")
        
        # Restore
        if os.path.exists('deployment_config.json.bak'):
            shutil.copy('deployment_config.json.bak', 'deployment_config.json')
            
    except Exception as e:
        print(f"   ❌ Evolution Cost Failed: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    test_data_hasher()
    test_drift_detector()
    test_evolution_cost()
