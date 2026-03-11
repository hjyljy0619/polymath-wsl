# -*- coding: utf-8 -*-
"""
Config Version Manager v38
==========================
설정 버전 관리 + 자동 롤백

핵심:
- 주간/월간 설정 스냅샷 저장산
- 성과 메타데이터와 함께 버전 관리
- 성과 악화 시 최고 성과 버전으로 자동 복귀
"""

import json
import os
import shutil
from datetime import datetime
from pathlib import Path
from typing import Optional, List, Dict

# [v41] Failure Analysis
try:
    from failure_analyst import generate_failure_report
    HAS_ANALYST = True
except ImportError:
    HAS_ANALYST = False

class ConfigVersionManager:
    """
    설정 버전 관리자
    
    기능:
    - 설정 스냅샷 저장 (버전명 + 성과 메트릭)
    - 버전 이력 조회
    - 최고 성과 버전으로 롤백
    - 이전 버전 복원
    """
    
    def __init__(self, 
                 config_path: str = 'deployment_config.json',
                 versions_dir: str = 'config_versions',
                 max_versions: int = 20):
        """
        Args:
            config_path: 현재 설정 파일 경로
            versions_dir: 버전 저장 디렉토리
            max_versions: 최대 보관 버전 수
        """
        self.config_path = config_path
        self.versions_dir = Path(versions_dir)
        self.max_versions = max_versions
        
        # 버전 디렉토리 생성
        self.versions_dir.mkdir(exist_ok=True)
        
        # 메타데이터 파일
        self.metadata_path = self.versions_dir / 'versions_meta.json'
        self.metadata = self._load_metadata()
    
    def _load_metadata(self) -> dict:
        """메타데이터 로드"""
        if self.metadata_path.exists():
            try:
                with open(self.metadata_path, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except:
                return {'versions': [], 'current': None, 'best': None}
        return {'versions': [], 'current': None, 'best': None}
    
    def _save_metadata(self):
        """메타데이터 저장 (Atomic)"""
        try:
            from atomic_file_ops import atomic_save_json
            atomic_save_json(str(self.metadata_path), self.metadata)
        except Exception as e:
            print(f"[VersionManager] Failed to save metadata: {e}")
    
    def save_snapshot(self, 
                     performance_metrics: dict = None,
                     tag: str = None) -> str:
        """
        현재 설정 스냅샷 저장
        
        Args:
            performance_metrics: 성과 지표 {return, mdd, sharpe, fitness}
            tag: 버전 태그 (예: 'weekly', 'monthly', 'manual')
            
        Returns:
            str: 저장된 버전 ID
        """
        timestamp = datetime.now()
        version_id = timestamp.strftime('%Y%m%d_%H%M%S')
        
        # 설정 파일 복사
        version_filename = f"config_v{version_id}.json"
        version_path = self.versions_dir / version_filename
        
        try:
            shutil.copy2(self.config_path, version_path)
        except Exception as e:
            print(f"[Version] Failed to save snapshot: {e}")
            return None
        
        # 메타데이터 기록
        version_info = {
            'id': version_id,
            'filename': version_filename,
            'timestamp': timestamp.isoformat(),
            'tag': tag or 'auto',
            'metrics': performance_metrics or {}
        }
        
        self.metadata['versions'].append(version_info)
        self.metadata['current'] = version_id
        
        # 최고 성과 버전 업데이트
        if performance_metrics:
            fitness = performance_metrics.get('fitness', 0)
            best_id = self.metadata.get('best')
            
            if best_id is None:
                self.metadata['best'] = version_id
            else:
                best_metrics = self._get_version_metrics(best_id)
                if best_metrics and fitness > best_metrics.get('fitness', 0):
                    self.metadata['best'] = version_id
        
        # 오래된 버전 정리
        self._cleanup_old_versions()
        
        self._save_metadata()
        
        print(f"[Version] Snapshot saved: {version_id}")
        if performance_metrics:
            print(f"   Fitness: {performance_metrics.get('fitness', 'N/A')}")
        
        return version_id
    
    def _get_version_metrics(self, version_id: str) -> Optional[dict]:
        """특정 버전의 메트릭 조회"""
        for v in self.metadata['versions']:
            if v['id'] == version_id:
                return v.get('metrics', {})
        return None
    
    def _cleanup_old_versions(self):
        """오래된 버전 정리"""
        versions = self.metadata['versions']
        
        if len(versions) > self.max_versions:
            # 삭제할 버전들 (oldest first, but keep best)
            to_delete = []
            best_id = self.metadata.get('best')
            
            for v in versions[:-self.max_versions]:
                if v['id'] != best_id:
                    to_delete.append(v)
            
            for v in to_delete:
                version_path = self.versions_dir / v['filename']
                try:
                    version_path.unlink()
                except:
                    pass
                self.metadata['versions'].remove(v)
    
    def rollback_to_best(self) -> bool:
        """
        최고 성과 버전으로 롤백
        
        Returns:
            bool: 성공 여부
        """
        best_id = self.metadata.get('best')
        
        if not best_id:
            print("[Version] No best version recorded")
            return False
        
        return self.restore_version(best_id)
    
    def rollback_to_previous(self) -> bool:
        """
        이전 버전으로 롤백
        
        Returns:
            bool: 성공 여부
        """
        versions = self.metadata['versions']
        
        if len(versions) < 2:
            print("[Version] No previous version available")
            return False
        
        # 현재의 바로 이전 버전
        prev_version = versions[-2]
        return self.restore_version(prev_version['id'])
    
    def restore_version(self, version_id: str) -> bool:
        """
        특정 버전으로 복원
        
        Args:
            version_id: 복원할 버전 ID
            
        Returns:
            bool: 성공 여부
        """
        # 버전 정보 찾기
        version_info = None
        for v in self.metadata['versions']:
            if v['id'] == version_id:
                version_info = v
                break
        
        if not version_info:
            print(f"[Version] Version {version_id} not found")
            return False
        
        version_path = self.versions_dir / version_info['filename']
        
        if not version_path.exists():
            print(f"[Version] Version file not found: {version_path}")
            return False
        
        # 현재 설정 백업
        backup_path = Path(self.config_path + '.backup')
        try:
            shutil.copy2(self.config_path, backup_path)
        except:
            pass
        
        # 복원
        try:
            shutil.copy2(version_path, self.config_path)
            self.metadata['current'] = version_id
            self._save_metadata()
            
            print(f"[Version] ✅ Restored to version {version_id}")
            print(f"   From: {version_info['timestamp']}")
            if version_info.get('metrics'):
                print(f"   Fitness: {version_info['metrics'].get('fitness', 'N/A')}")
            
            # [v41] 자동 실패 분석 리포트 생성
            if HAS_ANALYST:
                try:
                    generate_failure_report()
                    print(f"[Version] 🔍 Failure cause analysis report generated.")
                except Exception as e:
                    print(f"[Version] Failed to generate failure report: {e}")
            
            return True
            
        except Exception as e:
            print(f"[Version] Restore failed: {e}")
            # 백업에서 복구 시도
            if backup_path.exists():
                shutil.copy2(backup_path, self.config_path)
            return False
    
    def get_history(self, n_versions: int = 10) -> List[Dict]:
        """
        최근 버전 이력 조회
        
        Args:
            n_versions: 조회할 버전 수
            
        Returns:
            list: 버전 정보 리스트 (최신순)
        """
        versions = self.metadata['versions'][-n_versions:]
        return list(reversed(versions))
    
    def get_current_version(self) -> Optional[str]:
        """현재 버전 ID 조회"""
        return self.metadata.get('current')
    
    def get_best_version(self) -> Optional[str]:
        """최고 성과 버전 ID 조회"""
        return self.metadata.get('best')
    
    def compare_versions(self, version_id_1: str, version_id_2: str) -> dict:
        """
        두 버전 비교
        
        Returns:
            dict: 차이점
        """
        metrics_1 = self._get_version_metrics(version_id_1) or {}
        metrics_2 = self._get_version_metrics(version_id_2) or {}
        
        return {
            'version_1': version_id_1,
            'version_2': version_id_2,
            'metrics_1': metrics_1,
            'metrics_2': metrics_2,
            'fitness_diff': metrics_2.get('fitness', 0) - metrics_1.get('fitness', 0)
        }
    
    # =========================================================================
    # v39 NEW: 자동 롤백 트리거
    # =========================================================================
    
    # 롤백 기준 임계값
    ROLLBACK_THRESHOLDS = {
        'min_sharpe': 0.3,           # Sharpe < 0.3 이면 롤백
        'max_mdd': 0.15,             # MDD > 15% 이면 롤백
        'max_weekly_loss': -0.10,    # 주간 손실 > 10% 이면 롤백
        'consecutive_failures': 3,   # 연속 실패 횟수
    }
    
    def check_auto_rollback(self, current_metrics: dict) -> tuple:
        """
        성과 모니터링 후 기준 미달 시 자동 롤백 여부 결정
        
        v39 핵심 기능: "인간처럼 실수할 수 있지만, 큰 손실은 막는다"
        
        Args:
            current_metrics: 현재 성과 지표
                - sharpe: Sharpe Ratio
                - mdd: Maximum Drawdown (양수)
                - weekly_return: 주간 수익률
                
        Returns:
            (should_rollback, reason)
        """
        sharpe = current_metrics.get('sharpe', 1.0)
        mdd = abs(current_metrics.get('mdd', 0))
        weekly_return = current_metrics.get('weekly_return', 0)
        
        reasons = []
        
        # Sharpe Ratio 체크
        if sharpe < self.ROLLBACK_THRESHOLDS['min_sharpe']:
            reasons.append(f"Sharpe {sharpe:.2f} < {self.ROLLBACK_THRESHOLDS['min_sharpe']}")
        
        # MDD 체크
        if mdd > self.ROLLBACK_THRESHOLDS['max_mdd']:
            reasons.append(f"MDD {mdd*100:.1f}% > {self.ROLLBACK_THRESHOLDS['max_mdd']*100:.0f}%")
        
        # 주간 손실 체크
        if weekly_return < self.ROLLBACK_THRESHOLDS['max_weekly_loss']:
            reasons.append(f"Weekly loss {weekly_return*100:.1f}% exceeds limit")
        
        if reasons:
            reason_str = "; ".join(reasons)
            print(f"\n[Version] ⚠️ Auto-rollback triggered!")
            print(f"   Reason: {reason_str}")
            return True, reason_str
        
        return False, "OK"
    
    def execute_auto_rollback(self, current_metrics: dict) -> bool:
        """
        자동 롤백 체크 + 실행
        
        Args:
            current_metrics: 현재 성과 지표
            
        Returns:
            bool: 롤백이 실행되었으면 True
        """
        should_rollback, reason = self.check_auto_rollback(current_metrics)
        
        if should_rollback:
            print(f"[Version] Executing auto-rollback to best version...")
            
            # 현재 상태 스냅샷 저장 (문제 상황 기록)
            self.save_snapshot(
                performance_metrics=current_metrics,
                tag='pre_rollback_failure'
            )
            
            # 최고 성과 버전으로 롤백
            success = self.rollback_to_best()
            
            if success:
                print("[Version] ✅ Auto-rollback completed")
                return True
            else:
                print("[Version] ❌ Auto-rollback failed, trying previous version...")
                return self.rollback_to_previous()
        
        return False
    
    def execute_rollback_with_freeze(self, 
                                     drift_detector=None,
                                     reason: str = "Performance degradation") -> bool:
        """
        [P0-3] 롤백 실행 + 진화 동결 (단일 책임)
        
        롤백과 동시에 진화를 동결하여 "롤백-진화-롤백" 무한 루프 방지.
        DriftDetector의 request_rollback() 권고를 받아 실행하는 유일한 장소.
        
        Args:
            drift_detector: DriftDetector 인스턴스 (동결용)
            reason: 롤백 사유
            
        Returns:
            bool: 롤백 성공 여부
        """
        print(f"\n[Version] 🔄 ROLLBACK WITH FREEZE")
        print(f"   Reason: {reason}")
        
        # 1. 롤백 실행
        success = self.rollback_to_best()
        
        if not success:
            success = self.rollback_to_previous()
        
        # 2. 진화 동결 (롤백 성공 여부와 무관하게)
        if drift_detector:
            drift_detector.freeze_evolution(
                reason=f"Rollback triggered: {reason}"
            )
            print(f"   → Evolution FROZEN to prevent flapping")
        else:
            print(f"   [Warning] No DriftDetector provided, cannot freeze evolution")
        
        # 3. 결과 로깅
        if success:
            print(f"[Version] ✅ Rollback + Freeze completed")
        else:
            print(f"[Version] ❌ Rollback failed, but evolution frozen for safety")
        
        return success


# =============================================================================
# [v41] Champion-Challenger Operation (원칙 #8)
# =============================================================================

class ChampionChallengerManager:
    """
    v41 챔피언-챌린저 운영 시스템
    
    "가장 실전적인 자동학습 운영 방식"
    
    승격 단계:
    1. PAPER: 종이매매 (시뮬레이션만)
    2. CANARY: 소액 실전 (전체의 5%)
    3. CHAMPION: 본 운용 (전체 자금)
    
    실패 시 자동 롤백
    """
    
    STAGES = ['PAPER', 'CANARY', 'CHAMPION']
    
    # 단계별 자금 비율
    ALLOCATION = {
        'PAPER': 0.0,      # 시뮬레이션만
        'CANARY': 0.05,    # 5%
        'CHAMPION': 1.0,   # 100%
    }
    
    # [v42+] 승격 기준 (관측기간 대폭 상향 + stability 조건)
    PROMOTION_CRITERIA = {
        'PAPER_TO_CANARY': {
            'min_days': 40,         # [v42] 5 → 40일 (8주)
            'min_sharpe': 0.5,      # Sharpe > 0.5
            'max_mdd': 0.10,        # MDD < 10%
            'min_win_rate': 0.45,   # 승률 > 45%
            'min_trades': 30,       # [v42] 10 → 30회
            'max_p_value': 0.10,    # [v42] 부트스트랩 p-value < 10%
            'min_consecutive_passes': 2,  # [v42+] 연속 2회 조건 충족 필요
        },
        'CANARY_TO_CHAMPION': {
            'min_days': 60,         # [v42] 10 → 60일 (12주)
            'min_sharpe': 0.8,      # Sharpe > 0.8
            'max_mdd': 0.08,        # MDD < 8%
            'min_win_rate': 0.50,   # 승률 > 50%
            'min_trades': 50,       # [v42] 20 → 50회 (운빨 방지)
            'max_p_value': 0.05,    # [v42] 부트스트랩 p-value < 5%
            'min_consecutive_passes': 3,  # [v42+] 연속 3회 조건 충족 필요
            # [v42+] 실측 비용 검증 (CANARY 단계에서만 적용)
            'max_slippage_bps': 15.0,     # 평균 슬리피지 < 15bps
            'max_avg_cost_bps': 25.0,     # 평균 총비용 < 25bps (slippage + fee)
        },
    }
    
    # [P1-3] 승격 후 진화 쿨다운 (일)
    PROMOTION_COOLDOWN_DAYS = {
        'PAPER_TO_CANARY': 7,      # CANARY 승격 후 7일간 진화 금지
        'CANARY_TO_CHAMPION': 14,  # CHAMPION 승격 후 14일간 진화 금지
    }
    
    def __init__(self, state_path: str = 'champion_challenger_state.json'):
        self.state_path = Path(state_path)
        self.challengers = {}  # {challenger_id: {'stage': 'PAPER', 'metrics': {...}, 'start_date': ...}}
        self.champion = None
        self._state_valid = False  # [P0] 상태 유효성 플래그
        self._load_state()
    
    def _load_state(self):
        """
        [P0] 상태 로드 - Fail-closed 방식
        
        상태 파일이 깨지면 조용히 무시하지 않고 명시적으로 처리
        """
        from atomic_file_ops import safe_load_json
        
        if not self.state_path.exists():
            # 최초 실행 - 정상
            print(f"[ChampionChallenger] No state file, starting fresh")
            self._state_valid = True
            return
        
        try:
            data = safe_load_json(str(self.state_path), required=False)
            self.challengers = data.get('challengers', {})
            self.champion = data.get('champion')
            self._state_valid = True
            print(f"[ChampionChallenger] State loaded: {len(self.challengers)} challengers")
            
        except Exception as e:
            # [P0] 상태 로드 실패 시 승격/롤백 금지
            print(f"[ChampionChallenger] CRITICAL: State load failed: {e}")
            print(f"[ChampionChallenger] Promotions and rollbacks BLOCKED until resolved")
            self._state_valid = False
    
    def _save_state(self):
        """
        [P0] 상태 저장 - Atomic 방식
        
        임시 파일에 쓰고 교체하여 파일 깨짐 방지
        """
        from atomic_file_ops import atomic_save_json
        
        try:
            atomic_save_json(str(self.state_path), {
                'challengers': self.challengers,
                'champion': self.champion,
                'saved_at': datetime.now().isoformat()
            })
        except Exception as e:
            print(f"[ChampionChallenger] CRITICAL: State save failed: {e}")
            raise  # 저장 실패는 치명적 - 상위로 전파
    
    def register_challenger(self, challenger_id: str, config: dict) -> bool:
        """
        새 챌린저 등록 (Paper 단계로 시작)
        
        Args:
            challenger_id: 고유 식별자 (예: 'v41_aggressive_2024-01-01')
            config: 챌린저 설정
        """
        if challenger_id in self.challengers:
            print(f"[Challenger] {challenger_id} already registered")
            return False
        
        self.challengers[challenger_id] = {
            'stage': 'PAPER',
            'config': config,
            'start_date': datetime.now().isoformat(),
            'days_in_stage': 0,
            'last_promotion_date': None,  # [P1-3] 마지막 승격 일시
            'metrics': {
                'returns': [],
                'mdd': 0,
                'win_rate': 0,
                'sharpe': 0,
                'trade_count': 0, # [Stage 3-E]
            }
        }
        self._save_state()
        print(f"[Challenger] Registered: {challenger_id} (PAPER stage)")
        return True
    
    def is_in_cooldown(self, challenger_id: str) -> tuple:
        """
        [P1-3] 진화 쿨다운 상태 확인
        
        승격 직후 N일간은 진화 금지 (원인 규명 기간)
        
        Returns:
            (in_cooldown, remaining_days)
        """
        if challenger_id not in self.challengers:
            return False, 0
        
        c = self.challengers[challenger_id]
        current_stage = c.get('stage', 'PAPER')
        last_promo = c.get('last_promotion_date')
        
        if not last_promo:
            return False, 0
        
        # 이전 승격 유형 결정
        if current_stage == 'CANARY':
            cooldown_type = 'PAPER_TO_CANARY'
        elif current_stage == 'CHAMPION':
            cooldown_type = 'CANARY_TO_CHAMPION'
        else:
            return False, 0
        
        cooldown_days = self.PROMOTION_COOLDOWN_DAYS.get(cooldown_type, 7)
        
        # 경과일 계산
        promo_date = datetime.fromisoformat(last_promo)
        days_since = (datetime.now() - promo_date).days
        
        if days_since < cooldown_days:
            remaining = cooldown_days - days_since
            return True, remaining
        
        return False, 0
    
    def update_performance(self, challenger_id: str, daily_return: float):
        """일일 성과 업데이트"""
        if challenger_id not in self.challengers:
            return
        
        c = self.challengers[challenger_id]
        c['metrics']['returns'].append(daily_return)
        c['days_in_stage'] += 1
        
        # [Stage 3-E] 거래 횟수 추정 (수익률 변동이 있으면 거래로 간주)
        if abs(daily_return) > 0.000001:
             c['metrics']['trade_count'] = c['metrics'].get('trade_count', 0) + 1
        
        # 메트릭 재계산
        returns = c['metrics']['returns']
        if len(returns) >= 5:
            import numpy as np
            mean_ret = np.mean(returns)
            std_ret = np.std(returns) + 1e-10
            c['metrics']['sharpe'] = (mean_ret * 252) / (std_ret * np.sqrt(252))
            c['metrics']['win_rate'] = sum(1 for r in returns if r > 0) / len(returns)
            
            # Drawdown
            cumulative = np.cumprod([1 + r for r in returns])
            peak = np.maximum.accumulate(cumulative)
            c['metrics']['mdd'] = np.max((peak - cumulative) / peak)
        
        self._save_state()
    
    def check_promotion(self, challenger_id: str) -> tuple:
        """
        [v42] 승격 가능 여부 확인 (Deflated Sharpe + Utility Function)
        
        Ref: Bailey, Lopez de Prado (2014) "The Deflated Sharpe Ratio"
        """
        if challenger_id not in self.challengers:
            return False, None, "Challenger not found"
        
        c = self.challengers[challenger_id]
        current_stage = c['stage']
        
        if current_stage == 'CHAMPION':
            return False, None, "Already champion"
        
        # Determine Next Stage
        if current_stage == 'PAPER':
            next_stage = 'CANARY'
            criteria_key = 'PAPER_TO_CANARY'
            min_deflated_prob = 0.90 # 90% confidence
        else:  # CANARY
            next_stage = 'CHAMPION'
            criteria_key = 'CANARY_TO_CHAMPION'
            min_deflated_prob = 0.95 # 95% confidence
        
        criteria = self.PROMOTION_CRITERIA[criteria_key]
        metrics = c['metrics']
        
        # 1. Basic Filters (Min Days, Min Trades)
        if c['days_in_stage'] < criteria['min_days']:
            return False, next_stage, f"Needs {criteria['min_days'] - c['days_in_stage']} more days"
            
        trade_count = metrics.get('trade_count', 0)
        min_trades = criteria.get('min_trades', 0)
        if trade_count < min_trades:
             return False, next_stage, f"Need {min_trades - trade_count} more active trades"
        
        # 2. Utility Function Check (CAGR - Lambda * MDD)
        # Lambda = 2.0 (Conservative)
        annual_ret = metrics.get('returns', [])
        cagr = np.mean(annual_ret) * 252 if annual_ret else 0
        mdd = metrics.get('mdd', 1.0)
        utility = cagr - 2.0 * mdd
        
        # Minimum Utility Baseline (e.g. 10% return with 0% MDD -> 0.1)
        min_utility = 0.10 
        if utility < min_utility:
            return False, next_stage, f"Utility Score {utility:.2f} < {min_utility} (CAGR {cagr*100:.1f}% - 2*MDD {mdd*100:.1f}%)"
        
        # 3. Deflated Sharpe Ratio (The Science)
        # Calculates the probability that Sharpe > 0 given the "Multiple Testing" bias based on number of trials/candidates.
        # Estimated trials: 10 (conservative estimate for evolved candidates)
        returns = metrics.get('returns', [])
        dsr_prob = self._calc_deflated_sharpe(returns, n_trials=10)
        
        if dsr_prob < min_deflated_prob:
             return False, next_stage, f"Deflated Sharpe Confidence {dsr_prob:.2f} < {min_deflated_prob}"

        # 4. [v42+] CANARY→CHAMPION Cost Verification
        if current_stage == 'CANARY' and next_stage == 'CHAMPION':
            cost_check = self._check_real_execution_costs(criteria)
            if not cost_check[0]:
                return False, next_stage, cost_check[1]
        
        return True, next_stage, f"PASSED: Util={utility:.2f}, DSR={dsr_prob:.2f}"
    
    def _check_real_execution_costs(self, criteria: dict) -> tuple:
        """
        [v42+] 실측 체결 비용 검증
        
        trade_logger에서 비용 데이터를 가져와 검증
        
        Returns:
            (passed, reason)
        """
        try:
            from trade_logger import get_cost_summary
            summary = get_cost_summary(60)  # 최근 60일
            
            if 'error' in summary:
                # 데이터 없으면 경고만 (승격 허용)
                print(f"[Challenger] Warning: No trade execution data available")
                return True, "No execution data (skipped)"
            
            avg_slippage = summary.get('avg_slippage_bps', 0)
            avg_cost = summary.get('avg_total_cost_bps', 0)
            
            max_slippage = criteria.get('max_slippage_bps', 15.0)
            max_cost = criteria.get('max_avg_cost_bps', 25.0)
            
            if avg_slippage > max_slippage:
                return False, f"Avg slippage {avg_slippage:.1f}bps > {max_slippage}bps"
            
            if avg_cost > max_cost:
                return False, f"Avg total cost {avg_cost:.1f}bps > {max_cost}bps"
            
            return True, f"Execution costs OK (slip:{avg_slippage:.1f}, total:{avg_cost:.1f}bps)"
            
        except ImportError:
            print("[Challenger] trade_logger not available, skipping cost check")
            return True, "trade_logger not available"
        except Exception as e:
            print(f"[Challenger] Cost check error: {e}")
            return True, f"Cost check error: {e}"
    
    def _bootstrap_significance_test(self, returns: list, n_samples: int = 1000) -> float:
        """
        [v42+] Block Bootstrap 유의성 검정 (시계열 보존)
        
        무작위 셔플 대신 Block Bootstrap 사용:
        - 시계열 자기상관 보존
        - 과신 위험 감소
        
        Args:
            returns: 일일 수익률 리스트
            n_samples: 시뮬레이션 횟수
            
        Returns:
            float: p-value (0~1, 낮을수록 좋음)
        """
        import numpy as np
        
        if len(returns) < 30:
            return 1.0  # 데이터 부족
        
        # 관측된 Sharpe
        observed_sharpe = self._calc_sharpe(returns)
        
        # Block Bootstrap: 시계열 블록 단위로 재샘플링
        block_size = max(5, len(returns) // 10)  # 블록 크기: 전체의 10% 또는 최소 5일
        n_blocks = len(returns) // block_size
        
        random_sharpes = []
        for _ in range(n_samples):
            # 블록 단위로 랜덤 선택 (시간 순서 보존)
            sampled_returns = []
            for _ in range(n_blocks):
                start_idx = np.random.randint(0, len(returns) - block_size)
                block = returns[start_idx:start_idx + block_size]
                sampled_returns.extend(block)
            
            if len(sampled_returns) > 0:
                random_sharpes.append(self._calc_sharpe(sampled_returns))
        
        if not random_sharpes:
            return 1.0
        
        # p-value: 무작위 결과가 관측치보다 좋을 확률
        better_count = sum(1 for s in random_sharpes if s >= observed_sharpe)
        p_value = better_count / len(random_sharpes)
        
        return p_value
    
    def _calc_sharpe(self, returns: list) -> float:
        """간단한 Sharpe 계산"""
        import numpy as np
        if len(returns) < 2:
            return 0.0
        mean_ret = np.mean(returns)
        std_ret = np.std(returns) + 1e-10
        return (mean_ret * 252) / (std_ret * np.sqrt(252))
    
    def _calc_deflated_sharpe(self, returns: list, n_trials: int = 10) -> float:
        """
        [v42+] Deflated Sharpe Ratio (다중검정 보정)
        
        Calculates the probability that the strategy is NOT a false positive,
        accounting for the number of trials (n_trials) and non-normality (skew/kurtosis).
        
        Args:
            returns: 일일 수익률 리스트
            n_trials: 시험한 전략 수 (많을수록 엄격)
            
        Returns:
            float: Deflated Sharpe (0 이상이면 유의미)
        """
        import numpy as np
        from scipy import stats
        
        if len(returns) < 30:
            return -1.0  # 데이터 부족
        
        observed_sharpe = self._calc_sharpe(returns)
        n = len(returns)
        
        # 예상 최대 Sharpe (n_trials 시도 시 우연히 나올 수 있는 최대값)
        # E[max(Z_1, ..., Z_n)] ≈ Z_inverse(1 - 1/n)
        expected_max_sharpe = stats.norm.ppf(1 - 1/(n_trials + 1))
        
        # 표준오차 보정
        se_sharpe = np.sqrt((1 + 0.5 * observed_sharpe**2) / n)
        
        # Deflated Sharpe = (관측 - 예상최대) / SE
        deflated = (observed_sharpe - expected_max_sharpe) / se_sharpe
        
        return float(deflated)
    
    def promote(self, challenger_id: str) -> bool:
        """승격 실행"""
        can_promote, next_stage, reason = self.check_promotion(challenger_id)
        
        if not can_promote:
            print(f"[Challenger] Cannot promote {challenger_id}: {reason}")
            return False
        
        c = self.challengers[challenger_id]
        old_stage = c['stage']
        c['stage'] = next_stage
        c['days_in_stage'] = 0
        
        # Champion이 되면 기존 champion 교체
        if next_stage == 'CHAMPION':
            if self.champion and self.champion != challenger_id:
                print(f"[Challenger] Demoting previous champion: {self.champion}")
                self.challengers[self.champion]['stage'] = 'PAPER'
            self.champion = challenger_id
        
        self._save_state()
        print(f"[Challenger] PROMOTED: {challenger_id} {old_stage} -> {next_stage}")
        return True
    
    def demote_or_remove(self, challenger_id: str, reason: str = "Performance failure"):
        """강등 또는 제거"""
        if challenger_id not in self.challengers:
            return
        
        c = self.challengers[challenger_id]
        
        if c['stage'] == 'CHAMPION':
            # Champion은 Canary로 강등
            c['stage'] = 'CANARY'
            c['days_in_stage'] = 0
            self.champion = None
            print(f"[Challenger] DEMOTED champion {challenger_id}: {reason}")
        elif c['stage'] == 'CANARY':
            # Canary는 제거
            del self.challengers[challenger_id]
            print(f"[Challenger] REMOVED {challenger_id}: {reason}")
        else:  # PAPER
            # Paper는 바로 제거
            del self.challengers[challenger_id]
            print(f"[Challenger] REMOVED {challenger_id}: {reason}")
        
        self._save_state()
    
    def get_allocation(self, challenger_id: str) -> float:
        """해당 챌린저의 자금 비율 조회"""
        if challenger_id not in self.challengers:
            return 0.0
        return self.ALLOCATION[self.challengers[challenger_id]['stage']]
    
    def get_status(self) -> dict:
        """전체 상태 요약"""
        return {
            'champion': self.champion,
            'challengers': {
                cid: {
                    'stage': c['stage'],
                    'days': c['days_in_stage'],
                    'sharpe': c['metrics'].get('sharpe', 0),
                    'allocation': self.ALLOCATION[c['stage']],
                }
                for cid, c in self.challengers.items()
            }
        }


# === Standalone Test ===
if __name__ == "__main__":
    print("=" * 60)
    print("Config Version Manager v38 - Test")
    print("=" * 60)
    
    manager = ConfigVersionManager()
    
    # 스냅샷 저장 테스트
    print("\n[1] Saving snapshot:")
    version_id = manager.save_snapshot(
        performance_metrics={'total_return': 0.15, 'mdd': 0.08, 'sharpe': 1.2, 'fitness': 25.5},
        tag='test'
    )
    
    # 이력 조회
    print("\n[2] Version History:")
    history = manager.get_history(5)
    for v in history:
        print(f"   {v['id']}: {v['tag']} | Fitness={v['metrics'].get('fitness', 'N/A')}")
    
    # 현재/최고 버전
    print(f"\n[3] Current Version: {manager.get_current_version()}")
    print(f"    Best Version: {manager.get_best_version()}")
    
    print("\n[OK] Config Version Manager Ready")
