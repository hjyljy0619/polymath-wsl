# -*- coding: utf-8 -*-
"""
Weekly Evolution Check v41
==========================
반자동 진화 사이클 관리

매일 스크리너 실행 시:
1. 마지막 진화 Cycle 로부터 7일 경과 여부 확인
2. 경과 시: Champion-Challenger 관리 + DSL 블록 진화
3. 결과를 콘솔에 출력 (승격 필요 시 [REVIEW NEEDED])
"""

import json
import os
from datetime import datetime, timedelta
from pathlib import Path

# 상태 파일 경로
EVOLUTION_STATE_PATH = Path('evolution_cycle_state.json')

def load_evolution_state() -> dict:
    """진화 사이클 상태 로드"""
    if EVOLUTION_STATE_PATH.exists():
        try:
            with open(EVOLUTION_STATE_PATH, 'r', encoding='utf-8') as f:
                return json.load(f)
        except:
            pass
    return {'last_run': None, 'cycle_count': 0}

def save_evolution_state(state: dict):
    """진화 사이클 상태 저장"""
    try:
        from atomic_file_ops import atomic_save_json
        atomic_save_json(str(EVOLUTION_STATE_PATH), state)
    except Exception as e:
        print(f"[Evolution] Failed to save cycle state: {e}")

def should_run_evolution(days_interval: int = 7) -> bool:
    """진화 사이클 실행 필요 여부 확인"""
    state = load_evolution_state()
    
    if state['last_run'] is None:
        return True
    
    last_run = datetime.fromisoformat(state['last_run'])
    days_since = (datetime.now() - last_run).days
    
    return days_since >= days_interval


def _load_daily_returns(days: int = 7) -> list:
    """
    [v42] daily_returns_store에서 일일 수익률 자동 로드
    
    Returns:
        list: 최근 N일 수익률 또는 빈 리스트
    """
    try:
        from daily_returns_store import load_recent_returns
        returns = load_recent_returns(days)
        return returns if returns else []
    except ImportError:
        print("[Evolution] daily_returns_store not available, skipping auto-load")
        return []
    except Exception as e:
        print(f"[Evolution] Failed to load daily returns: {e}")
        return []

def run_weekly_evolution_cycle(daily_returns: list = None) -> dict:
    """
    주간 진화 사이클 실행
    
    [v42] daily_returns가 없으면 daily_returns_store에서 자동 로드
    
    Args:
        daily_returns: 일일 수익률 리스트 (최근 7일)
        
    Returns:
        dict: 결과 정보
    """
    result = {
        'executed': False,
        'challenger_status': {},
        'block_evolution': {},
        'review_needed': [],
        'messages': []
    }
    
    if not should_run_evolution():
        state = load_evolution_state()
        last_run = datetime.fromisoformat(state['last_run']) if state['last_run'] else None
        days_remaining = 7 - (datetime.now() - last_run).days if last_run else 0
        result['messages'].append(f"[Evolution] 다음 진화 사이클까지 {days_remaining}일 남음")
        return result
    
    print("\n" + "="*60)
    print("[v42 EVOLUTION CYCLE] 7일 주기 자동 진화 시작")
    print("="*60)
    
    result['executed'] = True
    
    # [v42] daily_returns 자동 로드
    if daily_returns is None:
        daily_returns = _load_daily_returns()
        if daily_returns:
            print(f"[v42] Auto-loaded {len(daily_returns)} days of returns from store")
    
    # =========================================================================
    # 1. Champion-Challenger 관리
    # =========================================================================
    try:
        from config_version_manager import ChampionChallengerManager
        
        ccm = ChampionChallengerManager()
        
        # 현재 전략을 챌린저로 등록 (없으면)
        current_config_id = f"v42_{datetime.now().strftime('%Y%m%d')}"
        if not ccm.challengers:
            ccm.register_challenger(current_config_id, {'source': 'auto'})
        
        # 일일 수익률 업데이트 (있으면)
        if daily_returns:
            for cid in ccm.challengers:
                for ret in daily_returns:
                    ccm.update_performance(cid, ret)
        
        # 승격 체크
        for cid in list(ccm.challengers.keys()):
            can_promote, next_stage, reason = ccm.check_promotion(cid)
            
            if can_promote:
                if next_stage == 'CHAMPION':
                    # CHAMPION 승격은 수동 승인 필요
                    result['review_needed'].append({
                        'type': 'PROMOTION_TO_CHAMPION',
                        'challenger_id': cid,
                        'message': f"챌린저 '{cid}'가 CHAMPION 승격 조건을 충족했습니다. 승인하시겠습니까?"
                    })
                    result['messages'].append(f"[REVIEW NEEDED] {cid}: CHAMPION 승격 대기 중")
                else:
                    # CANARY 승격은 자동
                    ccm.promote(cid)
                    result['messages'].append(f"[AUTO] {cid}: {next_stage}로 자동 승격됨")
        
        result['challenger_status'] = ccm.get_status()
        
    except ImportError:
        result['messages'].append("[SKIP] ChampionChallengerManager not available")
    except Exception as e:
        result['messages'].append(f"[ERROR] Champion-Challenger: {e}")
    
    # =========================================================================
    # 2. DSL 블록 진화
    # =========================================================================
    
    # [C5 Fix] 진화 동결 상태 확인 - 동결 시 진화/승격 스킵
    evolution_allowed = True
    freeze_reason = None
    
    try:
        from drift_detector import DriftDetector
        drift_detector = DriftDetector()
        evolution_allowed, freeze_reason = drift_detector.is_evolution_allowed()
        
        if not evolution_allowed:
            result['messages'].append(f"[FROZEN] 진화 동결 상태: {freeze_reason}")
            result['messages'].append("[SKIP] DSL 블록 진화가 스킵되었습니다")
    except ImportError:
        pass  # DriftDetector 없으면 진화 허용
    except Exception as e:
        result['messages'].append(f"[WARN] Freeze check failed: {e}")
    
    if not evolution_allowed:
        # 진화 동결 시 블록 진화 스킵
        result['block_evolution'] = {
            'skipped': True,
            'reason': freeze_reason
        }
    else:
        try:
            from evolution_engine import EvolutionEngine
            from strategy_blocks import COMPOSITION_TEMPLATES
            
            engine = EvolutionEngine()
        
            # [P1-3] 실측 비용 피드백 (Dynamic Cost Feedback)
            try:
                from trade_logger import get_dynamic_cost_bps
                cost_data = get_dynamic_cost_bps(lookback_days=30)
                if cost_data:
                    engine.update_cost_model(cost_data)
            except ImportError:
                pass
            except Exception as e_cost:
                print(f"[Evolution] Cost feedback warning: {e_cost}")
            
            # 현재 조합 (기본: balanced)
            current_comp = COMPOSITION_TEMPLATES.get('balanced', [])
            
            # 진화 후보 생성
            candidates = engine.evolve_blocks(current_comp, n_candidates=3)
            
            result['block_evolution'] = {
                'candidates_generated': len(candidates),
                'current_template': 'balanced'
            }
            result['messages'].append(f"[Evolution] {len(candidates)}개 블록 조합 후보 생성됨")
            
        except ImportError:
            result['messages'].append("[SKIP] Evolution engine/strategy blocks not available")
        except Exception as e:
            result['messages'].append(f"[ERROR] Block Evolution: {e}")
    
    # =========================================================================
    # 3. 상태 저장
    # =========================================================================
    state = load_evolution_state()
    state['last_run'] = datetime.now().isoformat()
    state['cycle_count'] = state.get('cycle_count', 0) + 1
    save_evolution_state(state)
    
    # =========================================================================
    # 4. 결과 출력
    # =========================================================================
    print("\n[Evolution Result]")
    for msg in result['messages']:
        print(f"  {msg}")
    
    if result['review_needed']:
        print("\n" + "!"*60)
        print("[REVIEW NEEDED] 수동 승인이 필요한 항목이 있습니다:")
        for item in result['review_needed']:
            print(f"  - {item['message']}")
        print("!"*60)
    
    print("="*60 + "\n")
    
    return result


def approve_champion_promotion(challenger_id: str) -> bool:
    """CHAMPION 승격 수동 승인"""
    try:
        from config_version_manager import ChampionChallengerManager
        
        ccm = ChampionChallengerManager()
        success = ccm.promote(challenger_id)
        
        if success:
            print(f"[APPROVED] {challenger_id}가 CHAMPION으로 승격되었습니다!")
        else:
            print(f"[FAILED] {challenger_id} 승격 실패")
        
        return success
        
    except Exception as e:
        print(f"[ERROR] {e}")
        return False


def reject_champion_promotion(challenger_id: str) -> bool:
    """CHAMPION 승격 거부 (CANARY 유지 또는 제거)"""
    try:
        from config_version_manager import ChampionChallengerManager
        
        ccm = ChampionChallengerManager()
        ccm.demote_or_remove(challenger_id, "Manual rejection")
        print(f"[REJECTED] {challenger_id} 승격 거부됨")
        return True
        
    except Exception as e:
        print(f"[ERROR] {e}")
        return False


# === Standalone Test ===
if __name__ == "__main__":
    print("="*60)
    print("Weekly Evolution Check v41 - Test")
    print("="*60)
    
    # 강제 실행 테스트
    state = load_evolution_state()
    state['last_run'] = None  # Reset for test
    save_evolution_state(state)
    
    result = run_weekly_evolution_cycle()
    
    print("\n[Final Result]")
    print(f"  Executed: {result['executed']}")
    print(f"  Challenger Status: {result['challenger_status']}")
    print(f"  Review Needed: {len(result['review_needed'])} items")
    
    print("\n[OK] Weekly Evolution Check Ready")
