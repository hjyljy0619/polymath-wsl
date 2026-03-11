# -*- coding: utf-8 -*-
"""
Shadow Holdout v1.1
===================
[P1-1] 진화 과정에서 절대 오염되지 않는 검증 세트

문제:
- 진화가 OOS 결과를 기준으로 의사결정 → OOS도 결국 오염
- 시간이 갈수록 과최적화 누적

해결:
- Shadow Holdout = 승격 판단에 사용하지 않는 별도 구간/티커
- 월 1회 "모니터링 전용" 검증

[Audit Fix] 역할 명확화:
- 승격 조건에 포함하지 않음 (Only for monitoring/early warning)
- Gate4(Frozen Eval)까지만 승격 게이트로 사용
"""

import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import Callable, Dict, List, Tuple, Optional
import numpy as np


class ShadowHoldout:
    """
    [P1-1] Shadow Holdout 관리자
    
    [Audit Fix] 역할 명확화:
    - 승격 결정에 사용하지 않음 (절대 금지)
    - 모니터링 및 조기 경보 전용
    - 월 1회 성능 악화 여부 확인
    - 악화 감지 시 "manual review 필요" 경고 (자동 차단 아님)
    
    Usage:
        shadow = ShadowHoldout()
        
        # 월 1회 모니터링 검증 (승격 게이트에 포함 금지)
        result = shadow.validate_no_degradation(params, backtest_func)
        
        if not result['no_degradation']:
            # 암묵적 차단이 아닌, 경고 및 수동 검토 요청
            log_warning("Shadow degradation detected - manual review required")
    """
    
    # Shadow Holdout 설정
    CONFIG = {
        'holdout_months': 6,           # 최근 6개월은 Shadow로 예약
        'validation_interval_days': 30, # 월 1회 검증
        'degradation_threshold': -0.05, # 5% 이상 악화 시 경고
        'min_sharpe_threshold': 0.3,   # 최소 Sharpe
        'max_mdd_threshold': 0.20,     # 최대 MDD 20%
        'cooldown_days': 30,           # [Audit Fix] 악화 감지 시 진화 쿨다운 기간
    }
    
    # Shadow Holdout 전용 티커 ([Audit Fix] KR 대표 종목 추가)
    SHADOW_TICKERS = [
        # === US 대표 대형주 ===
        'AAPL', 'MSFT', 'GOOGL', 'AMZN', 'META',
        # 방어주
        'JNJ', 'PG', 'KO',
        # 금융
        'JPM', 'BAC',
        # 에너지
        'XOM', 'CVX',
        
        # === [Audit Fix] KR 대표 종목 추가 ===
        # KOSPI 대표 대형주
        '005930.KS',  # 삼성전자
        '000660.KS',  # SK하이닉스
        '035420.KS',  # NAVER
        # KOSDAQ 대표
        '247540.KQ',  # 에코프로비엠
        '091990.KQ',  # 셀트리온
    ]
    
    def __init__(self, state_path: str = 'shadow_holdout_state.json'):
        self.state_path = Path(state_path)
        self.state = self._load_state()
    
    def _load_state(self) -> dict:
        """상태 로드 - [D1] 예외 명시 및 경고 로깅"""
        if self.state_path.exists():
            try:
                with open(self.state_path, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except json.JSONDecodeError as e:
                print(f"[ShadowHoldout] ⚠️ CORRUPTED state file: {e}")
            except (IOError, OSError) as e:
                print(f"[ShadowHoldout] ⚠️ Failed to read state file: {e}")
        
        return {
            'baseline_metrics': None,     # 기준선 성능
            'last_validation': None,      # 마지막 검증 시간
            'validation_history': [],     # 검증 이력
            'created_at': datetime.now().isoformat()
        }
    
    def _save_state(self):
        """상태 저장"""
        try:
            with open(self.state_path, 'w', encoding='utf-8') as f:
                json.dump(self.state, f, indent=2, ensure_ascii=False)
        except Exception as e:
            print(f"[ShadowHoldout] Failed to save state: {e}")
    
    def get_shadow_period(self) -> Tuple[datetime, datetime]:
        """
        Shadow Holdout 기간 반환 (절대 진화에 사용 금지)
        
        Returns:
            (start_date, end_date): Shadow 기간
        """
        end_date = datetime.now()
        start_date = end_date - timedelta(days=30 * self.CONFIG['holdout_months'])
        return start_date, end_date
    
    def is_validation_due(self) -> bool:
        """검증 시점인지 확인 (월 1회)"""
        if not self.state['last_validation']:
            return True
        
        last = datetime.fromisoformat(self.state['last_validation'])
        days_since = (datetime.now() - last).days
        
        return days_since >= self.CONFIG['validation_interval_days']
    
    def validate_no_degradation(self, 
                                 params: dict,
                                 backtest_func: Callable,
                                 baseline_params: dict = None) -> Dict:
        """
        [P1-1] Shadow Holdout에서 성능 악화 없음 검증
        
        승격 결정에 사용하지 않고, 모니터링 전용으로만 사용합니다.
        
        Args:
            params: 검증할 파라미터 (새 챔피언 후보)
            backtest_func: 백테스트 함수
            baseline_params: 기준선 파라미터 (없으면 저장된 값 사용)
            
        Returns:
            {
                'no_degradation': bool,
                'current_metrics': {...},
                'baseline_metrics': {...},
                'delta': {...},
                'warnings': [...]
            }
        """
        print("\n" + "=" * 60)
        print("[Shadow Holdout] Validation (Monitoring Only)")
        print("=" * 60)
        
        start_date, end_date = self.get_shadow_period()
        print(f"   Period: {start_date.strftime('%Y-%m-%d')} ~ {end_date.strftime('%Y-%m-%d')}")
        print(f"   Tickers: {len(self.SHADOW_TICKERS)} stocks")
        
        warnings = []
        
        try:
            # 현재 파라미터로 Shadow 기간 백테스트
            current_result = backtest_func(
                params=params,
                start_date=start_date.strftime('%Y-%m-%d'),
                end_date=end_date.strftime('%Y-%m-%d')
            )
            
            current_metrics = self._extract_metrics(current_result)
            print(f"\n   Current: Sharpe={current_metrics['sharpe']:.2f}, "
                  f"MDD={current_metrics['mdd']:.1%}")
            
            # 기준선 조회 또는 설정
            if self.state['baseline_metrics']:
                baseline_metrics = self.state['baseline_metrics']
            else:
                # 최초 실행 시 현재를 기준선으로 설정
                baseline_metrics = current_metrics
                self.state['baseline_metrics'] = baseline_metrics
                print("   [INFO] Baseline established (first run)")
            
            # 성능 변화 계산
            delta = {
                'sharpe': current_metrics['sharpe'] - baseline_metrics['sharpe'],
                'mdd': current_metrics['mdd'] - baseline_metrics['mdd'],
                'total_return': current_metrics['total_return'] - baseline_metrics['total_return']
            }
            
            print(f"   Delta: Sharpe={delta['sharpe']:+.2f}, "
                  f"MDD={delta['mdd']:+.1%}")
            
            # 악화 체크
            no_degradation = True
            
            # 1. 수익률 악화
            if delta['total_return'] < self.CONFIG['degradation_threshold']:
                warnings.append(f"Return degraded by {delta['total_return']:.1%}")
                no_degradation = False
            
            # 2. Sharpe 급락
            if delta['sharpe'] < -0.3:
                warnings.append(f"Sharpe dropped by {delta['sharpe']:.2f}")
                no_degradation = False
            
            # 3. MDD 악화
            if delta['mdd'] > 0.05:  # MDD가 5%p 이상 증가
                warnings.append(f"MDD increased by {delta['mdd']:.1%}")
                no_degradation = False
            
            # 4. 절대 기준 실패
            if current_metrics['sharpe'] < self.CONFIG['min_sharpe_threshold']:
                warnings.append(f"Sharpe {current_metrics['sharpe']:.2f} < min {self.CONFIG['min_sharpe_threshold']}")
                no_degradation = False
            
            if current_metrics['mdd'] > self.CONFIG['max_mdd_threshold']:
                warnings.append(f"MDD {current_metrics['mdd']:.1%} > max {self.CONFIG['max_mdd_threshold']:.0%}")
                no_degradation = False
            
            # 상태 업데이트
            self.state['last_validation'] = datetime.now().isoformat()
            self.state['validation_history'].append({
                'timestamp': datetime.now().isoformat(),
                'no_degradation': no_degradation,
                'metrics': current_metrics,
                'delta': delta,
                'warnings': warnings
            })
            
            # 히스토리 제한 (최근 12개월)
            if len(self.state['validation_history']) > 12:
                self.state['validation_history'] = self.state['validation_history'][-12:]
            
            self._save_state()
            
            # [Audit Fix] 악화 감지 시 진화 쿨다운 트리거
            if not no_degradation:
                self._trigger_cooldown(warnings)
            
            print(f"\n   Result: {'✅ PASS' if no_degradation else '⚠️ DEGRADATION DETECTED'}")
            if warnings:
                for w in warnings:
                    print(f"   ⚠️ {w}")
            
            return {
                'no_degradation': no_degradation,
                'current_metrics': current_metrics,
                'baseline_metrics': baseline_metrics,
                'delta': delta,
                'warnings': warnings
            }
            
        except Exception as e:
            print(f"   [ERROR] Validation failed: {e}")
            return {
                'no_degradation': False,
                'current_metrics': None,
                'baseline_metrics': None,
                'delta': None,
                'warnings': [f"Validation error: {e}"]
            }
    
    def _extract_metrics(self, result: dict) -> dict:
        """백테스트 결과에서 메트릭 추출"""
        if result is None:
            result = {}
        
        return {
            'sharpe': result.get('sharpe', 0.0),
            'mdd': abs(result.get('mdd', 0.0)),
            'total_return': result.get('total_return', result.get('Strategy', 0.0)),
            'cvar_5': result.get('cvar_5', 0.03)
        }
    
    def update_baseline(self, params: dict, backtest_func: Callable, 
                         champion_id: str = None, config_hash: str = None):
        """
        [P1-2 Fix] 기준선 명시적 업데이트 (챔피언 승격 후 호출)
        
        Champion 승격 시점에 자동으로 호출되어 baseline을 갱신합니다.
        baseline에 champion_id와 config_hash를 함께 저장하여 추적성을 보장합니다.
        
        Args:
            params: 백테스트 파라미터
            backtest_func: 백테스트 함수
            champion_id: 승격된 챔피언 ID (추적용)
            config_hash: 설정 해시 (재현성용)
        
        WARNING: 신중하게 사용 - 기준선 변경은 악화 감지를 어렵게 함
        """
        start_date, end_date = self.get_shadow_period()
        
        try:
            result = backtest_func(
                params=params,
                start_date=start_date.strftime('%Y-%m-%d'),
                end_date=end_date.strftime('%Y-%m-%d')
            )
            
            # [P1-2 Fix] baseline에 champion_id, config_hash 포함
            self.state['baseline_metrics'] = self._extract_metrics(result)
            self.state['baseline_champion_id'] = champion_id
            self.state['baseline_config_hash'] = config_hash
            self.state['baseline_updated_at'] = datetime.now().isoformat()
            self._save_state()
            
            print(f"[ShadowHoldout] Baseline updated - champion: {champion_id}, hash: {config_hash}")
            print(f"                Metrics: {self.state['baseline_metrics']}")
            
        except Exception as e:
            print(f"[ShadowHoldout] Failed to update baseline: {e}")
    
    def get_validation_summary(self) -> dict:
        """검증 이력 요약"""
        history = self.state.get('validation_history', [])
        
        if not history:
            return {'total': 0, 'passed': 0, 'failed': 0, 'pass_rate': 0}
        
        passed = sum(1 for h in history if h.get('no_degradation'))
        
        return {
            'total': len(history),
            'passed': passed,
            'failed': len(history) - passed,
            'pass_rate': passed / len(history) if history else 0
        }
    
    def _trigger_cooldown(self, warnings: list):
        """
        [Audit Fix] 진화 쿨다운 트리거
        
        Shadow Holdout에서 악화가 감지되면 진화 엔진에 쿨다운 신호를 보냅니다.
        이는 승격을 차단하는 것이 아니라, 다음 진화 시도를 지연시킵니다.
        """
        cooldown_file = Path('shadow_degradation_cooldown.json')
        cooldown_days = self.CONFIG['cooldown_days']
        
        cooldown_data = {
            'triggered_at': datetime.now().isoformat(),
            'expires_at': (datetime.now() + timedelta(days=cooldown_days)).isoformat(),
            'cooldown_days': cooldown_days,
            'reason': 'Shadow Holdout degradation detected',
            'warnings': warnings[:3]  # 최대 3개 경고만 저장
        }
        
        try:
            with open(cooldown_file, 'w', encoding='utf-8') as f:
                json.dump(cooldown_data, f, indent=2, ensure_ascii=False)
            print(f"   [Cooldown] Evolution paused for {cooldown_days} days (shadow degradation)")
        except Exception as e:
            print(f"   [Cooldown] Failed to write cooldown file: {e}")
    
    # ==========================================================================
    # [5순위] Shadow → Live 점진 확대 파이프라인
    # ==========================================================================
    
    def get_current_stage(self, champion_id: str) -> dict:
        """
        Champion의 현재 배포 스테이지 조회
        
        Returns:
            {
                'stage_name': 'canary',
                'exposure_pct': 0.05,
                'days_in_stage': 3,
                'mdd_in_stage': 0.02,
                'eligible_for_promotion': True/False
            }
        """
        pipeline_state = self.state.get('pipeline_state', {})
        champion_state = pipeline_state.get(champion_id, {
            'stage_name': 'canary',
            'entered_at': datetime.now().isoformat(),
            'mdd_in_stage': 0.0
        })
        
        # 스테이지 설정 로드
        stage_config = self._get_stage_config(champion_state['stage_name'])
        
        # 일수 계산
        entered_at = datetime.fromisoformat(champion_state['entered_at'])
        days_in_stage = (datetime.now() - entered_at).days
        
        # 승격 자격 확인
        eligible = (
            days_in_stage >= stage_config.get('min_days', 7) and
            champion_state['mdd_in_stage'] <= stage_config.get('max_mdd_allowed', 0.10)
        )
        
        return {
            'stage_name': champion_state['stage_name'],
            'exposure_pct': stage_config.get('exposure_pct', 0.05),
            'days_in_stage': days_in_stage,
            'mdd_in_stage': champion_state['mdd_in_stage'],
            'min_days_required': stage_config.get('min_days', 7),
            'max_mdd_allowed': stage_config.get('max_mdd_allowed', 0.10),
            'eligible_for_promotion': eligible
        }
    
    def _get_stage_config(self, stage_name: str) -> dict:
        """스테이지 설정 로드"""
        try:
            with open('deployment_config.json', 'r', encoding='utf-8') as f:
                config = json.load(f)
            
            stages = config.get('shadow_to_live_pipeline', {}).get('stages', [])
            for stage in stages:
                if stage.get('name') == stage_name:
                    return stage
        except:
            pass
        
        # 디폴트
        return {'name': stage_name, 'exposure_pct': 0.05, 'min_days': 7, 'max_mdd_allowed': 0.10}
    
    def promote_to_next_stage(self, champion_id: str) -> dict:
        """
        다음 스테이지로 승격
        
        Returns:
            {
                'success': True/False,
                'previous_stage': 'canary',
                'new_stage': 'shadow_verify',
                'exposure_pct': 0.0
            }
        """
        current = self.get_current_stage(champion_id)
        
        if not current['eligible_for_promotion']:
            return {
                'success': False,
                'reason': f"Not eligible: days={current['days_in_stage']}/{current['min_days_required']}, mdd={current['mdd_in_stage']:.2%}",
                'current_stage': current['stage_name']
            }
        
        # 다음 스테이지 찾기
        try:
            with open('deployment_config.json', 'r', encoding='utf-8') as f:
                config = json.load(f)
            
            stages = config.get('shadow_to_live_pipeline', {}).get('stages', [])
            stage_names = [s['name'] for s in stages]
            
            current_idx = stage_names.index(current['stage_name'])
            
            if current_idx >= len(stages) - 1:
                return {
                    'success': False,
                    'reason': 'Already at final stage',
                    'current_stage': current['stage_name']
                }
            
            next_stage = stages[current_idx + 1]
            
            # Full 스테이지는 수동 승인 필요
            if next_stage['name'] == 'full' and config.get('shadow_to_live_pipeline', {}).get('require_manual_approval_for_full', True):
                return {
                    'success': False,
                    'reason': 'Manual approval required for full deployment',
                    'current_stage': current['stage_name'],
                    'next_stage': 'full'
                }
            
            # 스테이지 업데이트
            pipeline_state = self.state.get('pipeline_state', {})
            pipeline_state[champion_id] = {
                'stage_name': next_stage['name'],
                'entered_at': datetime.now().isoformat(),
                'mdd_in_stage': 0.0,
                'promoted_from': current['stage_name']
            }
            self.state['pipeline_state'] = pipeline_state
            self._save_state()
            
            print(f"[Pipeline] Champion {champion_id}: {current['stage_name']} → {next_stage['name']} ({next_stage.get('exposure_pct', 0)*100:.0f}% exposure)")
            
            return {
                'success': True,
                'previous_stage': current['stage_name'],
                'new_stage': next_stage['name'],
                'exposure_pct': next_stage.get('exposure_pct', 0)
            }
            
        except Exception as e:
            return {'success': False, 'reason': str(e)}
    
    def rollback_stage(self, champion_id: str, reason: str = "MDD exceeded") -> dict:
        """
        스테이지 롤백 (MDD 초과 등)
        """
        try:
            with open('deployment_config.json', 'r', encoding='utf-8') as f:
                config = json.load(f)
            
            pipeline_config = config.get('shadow_to_live_pipeline', {})
            rollback_to = pipeline_config.get('rollback_to_stage', 'shadow_verify')
            
            pipeline_state = self.state.get('pipeline_state', {})
            current_stage = pipeline_state.get(champion_id, {}).get('stage_name', 'canary')
            
            pipeline_state[champion_id] = {
                'stage_name': rollback_to,
                'entered_at': datetime.now().isoformat(),
                'mdd_in_stage': 0.0,
                'rolled_back_from': current_stage,
                'rollback_reason': reason
            }
            self.state['pipeline_state'] = pipeline_state
            self._save_state()
            
            print(f"[Pipeline] Champion {champion_id}: ROLLBACK {current_stage} → {rollback_to} (reason: {reason})")
            
            return {
                'success': True,
                'rolled_back_from': current_stage,
                'rolled_back_to': rollback_to,
                'reason': reason
            }
            
        except Exception as e:
            return {'success': False, 'reason': str(e)}
    
    def update_stage_mdd(self, champion_id: str, current_mdd: float):
        """스테이지 내 MDD 업데이트 (일일 모니터링)"""
        pipeline_state = self.state.get('pipeline_state', {})
        
        if champion_id in pipeline_state:
            champion_state = pipeline_state[champion_id]
            champion_state['mdd_in_stage'] = max(
                champion_state.get('mdd_in_stage', 0),
                abs(current_mdd)
            )
            self._save_state()
            
            # MDD 초과 체크
            stage_config = self._get_stage_config(champion_state['stage_name'])
            max_allowed = stage_config.get('max_mdd_allowed', 0.10)
            
            if champion_state['mdd_in_stage'] > max_allowed:
                print(f"[Pipeline] WARNING: MDD {champion_state['mdd_in_stage']:.2%} > allowed {max_allowed:.2%}")
                
                try:
                    with open('deployment_config.json', 'r', encoding='utf-8') as f:
                        config = json.load(f)
                    
                    if config.get('shadow_to_live_pipeline', {}).get('rollback_on_mdd_exceed', True):
                        self.rollback_stage(champion_id, f"MDD {champion_state['mdd_in_stage']:.2%} exceeded limit {max_allowed:.2%}")
                except:
                    pass


# === 테스트 ===
if __name__ == "__main__":
    print("=" * 60)
    print("Shadow Holdout v1.0 - Test")
    print("=" * 60)
    
    shadow = ShadowHoldout()
    
    # 1. Shadow 기간 확인
    start, end = shadow.get_shadow_period()
    print(f"\n[1] Shadow period: {start.strftime('%Y-%m-%d')} ~ {end.strftime('%Y-%m-%d')}")
    
    # 2. 검증 시점 확인
    print(f"\n[2] Validation due: {shadow.is_validation_due()}")
    
    # 3. Mock 백테스트로 검증
    print("\n[3] Mock validation:")
    
    def mock_backtest(**kwargs):
        return {
            'sharpe': 0.8,
            'mdd': 0.12,
            'total_return': 0.15,
            'cvar_5': 0.02
        }
    
    result = shadow.validate_no_degradation({'param1': 0.5}, mock_backtest)
    print(f"   No degradation: {result['no_degradation']}")
    
    # 4. 요약
    print(f"\n[4] Summary: {shadow.get_validation_summary()}")
    
    print("\n[OK] Shadow Holdout Ready")
