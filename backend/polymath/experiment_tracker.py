# -*- coding: utf-8 -*-
"""
Experiment Tracker v1.0
=======================
[P2-A Fix] 재현성/감사성 강화를 위한 실험 추적기

기능:
- run_id별 폴더 구조로 실험 자산 저장
- VIX, seed, config hash, 데이터 기간 기록
- Gate별 점수 구조화 스키마
- 후보 leaderboard JSONL

사용법:
    from experiment_tracker import ExperimentTracker
    
    tracker = ExperimentTracker()
    run_id = tracker.start_run(seed=42, vix_value=15.3)
    tracker.log_candidates(candidates, fitness_scores)
    tracker.log_gate_results(gate_results)
    tracker.end_run(champion_id='cand_001', success=True)
"""

import json
import os
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Any
import hashlib


class ExperimentTracker:
    """
    실험 추적기 - 재현성 및 감사성 강화
    """
    
    RUNS_DIR = Path('runs')
    
    def __init__(self, base_dir: str = None):
        """
        Args:
            base_dir: 실험 저장 기본 디렉토리 (기본: ./runs)
        """
        self.runs_dir = Path(base_dir) if base_dir else self.RUNS_DIR
        self.runs_dir.mkdir(parents=True, exist_ok=True)
        
        self.current_run_id: Optional[str] = None
        self.current_run_dir: Optional[Path] = None
        self.run_metadata: Dict = {}
    
    def start_run(self, 
                  seed: int = None, 
                  vix_value: float = None,
                  config_path: str = 'deployment_config.json',
                  data_start: str = None,
                  data_end: str = None) -> str:
        """
        새 실험 시작
        
        Args:
            seed: 재현성용 시드
            vix_value: 현재 VIX 값
            config_path: 설정 파일 경로
            data_start: 데이터 시작일
            data_end: 데이터 종료일
            
        Returns:
            str: 생성된 run_id
        """
        # run_id 생성
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        self.current_run_id = f"run_{timestamp}"
        self.current_run_dir = self.runs_dir / self.current_run_id
        self.current_run_dir.mkdir(parents=True, exist_ok=True)
        
        # config 해시 계산
        config_hash = self._compute_config_hash(config_path)
        
        # config 스냅샷 저장
        self._save_config_snapshot(config_path)
        
        # 메타데이터 초기화
        self.run_metadata = {
            'run_id': self.current_run_id,
            'started_at': datetime.now().isoformat(),
            'seed': seed,
            'vix_value': vix_value,
            'config_hash': config_hash,
            'data_period': {
                'start': data_start,
                'end': data_end
            },
            'candidates': [],
            'gate_results': [],
            'champion_id': None,
            'success': None,
            'ended_at': None
        }
        
        print(f"\n[ExperimentTracker] Started run: {self.current_run_id}")
        print(f"   VIX: {vix_value}, Seed: {seed}, Config hash: {config_hash[:8]}...")
        
        return self.current_run_id
    
    def log_candidates(self, 
                       candidates: List[Dict], 
                       fitness_scores: List[float]):
        """
        후보 및 적합도 점수 기록
        
        Args:
            candidates: 후보 파라미터 리스트
            fitness_scores: 각 후보의 적합도 점수
        """
        if not self.current_run_id:
            print("[ExperimentTracker] Warning: No active run")
            return
        
        leaderboard = []
        
        for i, (cand, score) in enumerate(zip(candidates, fitness_scores)):
            entry = {
                'rank': i + 1,
                'candidate_id': cand.get('id', f'cand_{i}'),
                'fitness': score,
                'params_summary': self._summarize_params(cand.get('params', {})),
                'timestamp': datetime.now().isoformat()
            }
            leaderboard.append(entry)
        
        # JSONL 형식으로 저장
        leaderboard_file = self.current_run_dir / 'leaderboard.jsonl'
        with open(leaderboard_file, 'w', encoding='utf-8') as f:
            for entry in sorted(leaderboard, key=lambda x: x['fitness'], reverse=True):
                f.write(json.dumps(entry, ensure_ascii=False) + '\n')
        
        self.run_metadata['candidates'] = [
            {'id': e['candidate_id'], 'fitness': e['fitness']} 
            for e in leaderboard[:10]  # 상위 10개만 메타데이터에
        ]
        
        print(f"   Logged {len(leaderboard)} candidates to leaderboard.jsonl")
    
    def log_gate_results(self, gate_results: Dict[str, Any]):
        """
        Gate별 검증 결과 기록 (구조화 스키마)
        
        Args:
            gate_results: Gate별 결과
                {
                    'gate0_meta_policy': {'passed': True, 'reason': '...', 'score': 0.95},
                    'gate1_safety': {'passed': True, 'reason': '...'},
                    'gate2_walkforward': {'passed': True, 'windows_passed': 4, 'min_sharpe': 0.62},
                    'gate3_stress': {'passed': True, 'crisis_passes': 2, 'max_mdd': 0.18},
                    'gate4_frozen': {'passed': True, 'sharpe': 0.45, 'mdd': 0.12}
                }
        """
        if not self.current_run_id:
            print("[ExperimentTracker] Warning: No active run")
            return
        
        # 구조화된 스키마로 저장
        gate_report = {
            'timestamp': datetime.now().isoformat(),
            'gates': gate_results,
            'all_passed': all(
                g.get('passed', False) 
                for g in gate_results.values() 
                if isinstance(g, dict)
            )
        }
        
        gate_file = self.current_run_dir / 'gate_results.json'
        with open(gate_file, 'w', encoding='utf-8') as f:
            json.dump(gate_report, f, indent=2, ensure_ascii=False)
        
        self.run_metadata['gate_results'] = gate_report
        
        print(f"   Logged gate results: {len(gate_results)} gates")
    
    def log_vix_snapshot(self, vix_data: Dict):
        """
        VIX 스냅샷 저장
        
        Args:
            vix_data: VIX 관련 데이터
                {'current': 15.3, 'level': 'LOW', 'budget_multiplier': 1.5}
        """
        if not self.current_run_id:
            return
        
        vix_file = self.current_run_dir / 'vix_snapshot.json'
        with open(vix_file, 'w', encoding='utf-8') as f:
            json.dump({
                'timestamp': datetime.now().isoformat(),
                **vix_data
            }, f, indent=2, ensure_ascii=False)
    
    def end_run(self, champion_id: str = None, success: bool = False, notes: str = ""):
        """
        실험 종료 및 메타데이터 저장
        
        Args:
            champion_id: 승격된 챔피언 ID
            success: 성공 여부
            notes: 추가 노트
        """
        if not self.current_run_id:
            print("[ExperimentTracker] Warning: No active run")
            return
        
        self.run_metadata['champion_id'] = champion_id
        self.run_metadata['success'] = success
        self.run_metadata['ended_at'] = datetime.now().isoformat()
        self.run_metadata['notes'] = notes
        
        # 메타데이터 저장
        meta_file = self.current_run_dir / 'run_metadata.json'
        with open(meta_file, 'w', encoding='utf-8') as f:
            json.dump(self.run_metadata, f, indent=2, ensure_ascii=False)
        
        # 인덱스 업데이트
        self._update_runs_index()
        
        print(f"[ExperimentTracker] Ended run: {self.current_run_id}")
        print(f"   Champion: {champion_id}, Success: {success}")
        
        self.current_run_id = None
        self.current_run_dir = None
    
    def _compute_config_hash(self, config_path: str) -> str:
        """설정 파일 해시 계산"""
        try:
            with open(config_path, 'rb') as f:
                content = f.read()
            return hashlib.sha256(content).hexdigest()
        except Exception:
            return "unknown"
    
    def _save_config_snapshot(self, config_path: str):
        """설정 파일 스냅샷 저장"""
        try:
            with open(config_path, 'r', encoding='utf-8') as f:
                config = json.load(f)
            
            snapshot_file = self.current_run_dir / 'config_snapshot.json'
            with open(snapshot_file, 'w', encoding='utf-8') as f:
                json.dump(config, f, indent=2, ensure_ascii=False)
        except Exception as e:
            print(f"[ExperimentTracker] Config snapshot failed: {e}")
    
    def _summarize_params(self, params: Dict) -> Dict:
        """파라미터 요약 (처음 5개만)"""
        return {k: v for k, v in list(params.items())[:5]}
    
    def _update_runs_index(self):
        """전체 실험 인덱스 업데이트"""
        index_file = self.runs_dir / 'runs_index.json'
        
        try:
            if index_file.exists():
                with open(index_file, 'r', encoding='utf-8') as f:
                    index = json.load(f)
            else:
                index = {'runs': [], 'last_updated': None}
            
            # 현재 run 추가
            index['runs'].append({
                'run_id': self.run_metadata.get('run_id'),
                'started_at': self.run_metadata.get('started_at'),
                'success': self.run_metadata.get('success'),
                'champion_id': self.run_metadata.get('champion_id')
            })
            
            # 최근 100개만 유지
            index['runs'] = index['runs'][-100:]
            index['last_updated'] = datetime.now().isoformat()
            
            with open(index_file, 'w', encoding='utf-8') as f:
                json.dump(index, f, indent=2, ensure_ascii=False)
                
        except Exception as e:
            print(f"[ExperimentTracker] Index update failed: {e}")
    
    def get_run_summary(self, run_id: str) -> Optional[Dict]:
        """특정 실험 요약 조회"""
        run_dir = self.runs_dir / run_id
        meta_file = run_dir / 'run_metadata.json'
        
        if meta_file.exists():
            with open(meta_file, 'r', encoding='utf-8') as f:
                return json.load(f)
        return None
    
    def list_runs(self, limit: int = 20) -> List[Dict]:
        """최근 실험 목록 조회"""
        index_file = self.runs_dir / 'runs_index.json'
        
        if index_file.exists():
            with open(index_file, 'r', encoding='utf-8') as f:
                index = json.load(f)
            return index.get('runs', [])[-limit:]
        return []


# =========================================================================
# 싱글톤 및 편의 함수
# =========================================================================

_tracker: Optional[ExperimentTracker] = None


def get_tracker() -> ExperimentTracker:
    """싱글톤 트래커 반환"""
    global _tracker
    if _tracker is None:
        _tracker = ExperimentTracker()
    return _tracker


# =========================================================================
# 테스트
# =========================================================================

if __name__ == "__main__":
    print("=" * 60)
    print("Experiment Tracker v1.0 - Test")
    print("=" * 60)
    
    tracker = ExperimentTracker(base_dir='test_runs')
    
    # 실험 시작
    run_id = tracker.start_run(
        seed=42,
        vix_value=15.3,
        data_start='2023-01-01',
        data_end='2024-01-01'
    )
    
    # 후보 로깅
    mock_candidates = [
        {'id': 'cand_001', 'params': {'min_score': 60, 'max_vol': 0.3}},
        {'id': 'cand_002', 'params': {'min_score': 65, 'max_vol': 0.25}},
    ]
    tracker.log_candidates(mock_candidates, [0.85, 0.72])
    
    # Gate 결과 로깅
    tracker.log_gate_results({
        'gate1_safety': {'passed': True, 'reason': 'All params within bounds'},
        'gate2_walkforward': {'passed': True, 'windows_passed': 4},
        'gate3_stress': {'passed': True, 'crisis_passes': 2},
        'gate4_frozen': {'passed': True, 'sharpe': 0.45}
    })
    
    # 실험 종료
    tracker.end_run(champion_id='cand_001', success=True)
    
    print("\n[OK] Experiment Tracker Ready")
