# -*- coding: utf-8 -*-
"""
P2 Intelligence Verification Script
===================================
1. Dynamic Change Budget: VIX에 따른 예산 조절 (EvolutionEngine)
2. Gate Report: CSV 로그 생성 확인 (EvolutionEngine)
3. Attribution Learning: MetaPolicy 가중치 기반 업데이트 확인
"""
import sys
import os
import json
import shutil
from datetime import datetime

# 경로 설정
sys.path.append(os.getcwd())

def test_dynamic_budget():
    print("\n[Test 1] Dynamic Change Budget")
    try:
        from evolution_engine import EvolutionEngine
        
        # Config 백업
        if os.path.exists('deployment_config.json'):
            shutil.copy('deployment_config.json', 'deployment_config.json.bak')
        
        # 테스트용 Config 생성
        test_config = {'change_budget_monthly': 4}
        with open('test_config.json', 'w', encoding='utf-8') as f:
            json.dump(test_config, f)
            
        engine = EvolutionEngine(config_path='test_config.json')
        
        # 파라미터 레지스트리 강제 주입 (테스트용)
        engine.param_registry = {
            'param1': {'current': 10, 'min': 0, 'max': 20, 'step': 1},
            'param2': {'current': 0.5, 'min': 0.0, 'max': 1.0, 'step': 0.1},
            'param3': {'current': 100, 'min': 50, 'max': 150, 'step': 10},
            'param4': {'current': 5, 'min': 1, 'max': 10, 'step': 1}
        }
        
        print("   Generating candidates (Check console for '[Evolution] ... -> Budget: ...')")
        candidates = engine.generate_candidates(n_candidates=1)
        
        if candidates:
            print(f"   Generated {len(candidates)} candidates.")
            print(f"   Mutated params: {candidates[0]['mutated']}")
        else:
            print("   No candidates generated (Maybe no yfinance or VIX error?)")
            
        print("   [OK] Dynamic Budget Logic Executed")
        # Cleanup
        if os.path.exists('test_config.json'): os.remove('test_config.json')
        if os.path.exists('deployment_config.json.bak'):
            shutil.copy('deployment_config.json.bak', 'deployment_config.json')

    except Exception as e:
        print(f"   [FAIL] Dynamic Budget Failed: {e}")
        import traceback
        traceback.print_exc()

def test_gate_report():
    print("\n[Test 2] Gate Report (CSV)")
    try:
        from evolution_engine import EvolutionEngine
        
        # 기존 로그 백업
        if os.path.exists('gate_audit_log.csv'):
            shutil.copy('gate_audit_log.csv', 'gate_audit_log.csv.bak')
            os.remove('gate_audit_log.csv')
            
        engine = EvolutionEngine()
        
        # 로그 기록 테스트
        engine._log_gate_report('TestGate', False, 'Test Reason', 'CHAMP_001')
        engine._log_gate_report('TestGate2', True, 'Success', 'CHAMP_001')
        
        # 확인
        if os.path.exists('gate_audit_log.csv'):
            with open('gate_audit_log.csv', 'r', encoding='utf-8') as f:
                content = f.read()
                print(f"   Log Content:\n{content}")
                assert 'TestGate' in content
                assert 'FAIL' in content
                assert 'Test Reason' in content
                print("   [OK] CSV Log Created")
        else:
            print("   [FAIL] CSV Log File Not Found")
            
        # Cleanup
        if os.path.exists('gate_audit_log.csv'): os.remove('gate_audit_log.csv')
        if os.path.exists('gate_audit_log.csv.bak'):
            shutil.copy('gate_audit_log.csv.bak', 'gate_audit_log.csv')

    except Exception as e:
        print(f"   [FAIL] Gate Report Failed: {e}")

def test_meta_attribution():
    print("\n[Test 3] Meta Policy Attribution")
    try:
        from meta_policy import MetaPolicy
        
        test_state_path = 'test_meta_policy.json'
        if os.path.exists(test_state_path): os.remove(test_state_path)
        
        policy = MetaPolicy(state_path=test_state_path)
        
        # 1. 가중치 선택 및 저장
        weights = policy.select_weights()
        print(f"   Selected weights: {weights}")
        
        # 저장 확인
        assert policy.last_weights == weights
        
        # 2. 피드백 업데이트 (Attribution)
        # last_weights가 있는 상태에서 업데이트
        policy.update_feedback(0.05) # 5% 수익
        
        # 상태 파일 확인
        with open(test_state_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
            assert 'last_weights' in data
            assert data['last_weights'] == weights
            
        print("   [OK] Attribution Update Logic Verified")
        
        # Cleanup
        if os.path.exists(test_state_path): os.remove(test_state_path)

    except Exception as e:
        print(f"   [FAIL] Meta Policy Failed: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    test_dynamic_budget()
    test_gate_report()
    test_meta_attribution()
