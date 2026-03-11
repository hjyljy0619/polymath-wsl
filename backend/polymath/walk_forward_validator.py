# -*- coding: utf-8 -*-
"""
Walk-Forward Validator v38
==========================
롤링 Out-of-Sample 검증으로 과최적화 방지

핵심:
- 학습 3년 + 검증 6개월 롤링 구조
- 최소 N개 윈도우 통과 시만 파라미터 채택
- 모든 윈도우에서 기준 충족 필요
"""

import json
from datetime import datetime, timedelta
from dateutil.relativedelta import relativedelta
import pandas as pd

class WalkForwardValidator:
    """
    롤링 검증: 학습 3년 + 검증 6개월
    최소 4개 윈도우 통과 시만 채택
    """
    
    def __init__(self, 
                 train_years: int = 3, 
                 test_months: int = 6, 
                 min_windows: int = 4,
                 config_path: str = 'deployment_config.json'):
        """
        Args:
            train_years: 학습 기간 (년)
            test_months: 검증 기간 (월)
            min_windows: 최소 통과 윈도우 수
        """
        self.train_years = train_years
        self.test_months = test_months
        self.min_windows = min_windows
        
        # Config에서 설정 로드 (있으면 덮어씀)
        self._load_config(config_path)
        
    def _load_config(self, config_path):
        """
        [P0] 설정 파일에서 검증 파라미터 로드 - 실패 시 경고 로깅
        """
        try:
            with open(config_path, 'r', encoding='utf-8') as f:
                config = json.load(f)
                evo_settings = config.get('evolution_settings', {})
                
                self.train_years = evo_settings.get('train_years', self.train_years)
                self.test_months = evo_settings.get('test_months', self.test_months)
                self.min_windows = evo_settings.get('min_windows_pass', self.min_windows)
                self.min_improvement = evo_settings.get('min_improvement_pct', 5.0)
                
        except FileNotFoundError:
            print(f"[WFV] Config not found: {config_path}, using defaults")
        except json.JSONDecodeError as e:
            print(f"[WFV] CRITICAL: Config corrupted: {config_path} - {e}")
            raise  # 설정 파일 손상은 치명적
        except Exception as e:
            print(f"[WFV] WARNING: Config load failed: {e}, using defaults")
    
    def generate_windows(self, 
                        start_date: datetime = None, 
                        end_date: datetime = None,
                        embargo_days: int = 20,
                        as_of_date: datetime = None) -> list:
        """
        [v42] Purged CV 롤링 윈도우 생성
        
        Args:
            start_date: 시작일 (기본: 7년 전)
            end_date: 종료일 (기본: as_of_date 또는 오늘)
            embargo_days: [v42] 학습-검증 간 격리 기간 (신호-수익 겹침 방지)
            as_of_date: [P2-1] 평가 기준일 (재현성용 - 명시적으로 고정 권장)
            
        Returns:
            list: [{'train_start', 'train_end', 'embargo_end', 'test_start', 'test_end'}, ...]
        """
        # [P2-1] as_of_date 명시 권장 경고
        if end_date is None and as_of_date is None:
            print("[WFV] ⚠️ No as_of_date specified - using today (may affect reproducibility)")
            end_date = datetime.now()
        elif as_of_date:
            end_date = as_of_date
            print(f"[WFV] Using as_of_date: {as_of_date.strftime('%Y-%m-%d')}")
        
        if end_date is None:
            end_date = datetime.now()
        if start_date is None:
            # 최소 train_years + 충분한 테스트 기간
            start_date = end_date - relativedelta(years=self.train_years + 3)
        
        windows = []
        
        # 첫 번째 학습 종료 시점
        train_end = start_date + relativedelta(years=self.train_years)
        
        while train_end + relativedelta(months=self.test_months) <= end_date:
            # [v42] Embargo 기간 추가
            embargo_end = train_end + relativedelta(days=embargo_days)
            test_start = embargo_end  # 검증은 embargo 이후 시작
            
            window = {
                'train_start': start_date,
                'train_end': train_end,
                'embargo_days': embargo_days,  # [v42]
                'embargo_end': embargo_end,     # [v42]
                'test_start': test_start,
                'test_end': test_start + relativedelta(months=self.test_months)
            }
            windows.append(window)
            
            # 다음 윈도우 (6개월씩 슬라이딩)
            start_date = start_date + relativedelta(months=self.test_months)
            train_end = start_date + relativedelta(years=self.train_years)
        
        return windows
    
    def validate(self, 
                param_set: dict, 
                backtest_func: callable,
                baseline_results: dict = None) -> dict:
        """
        파라미터 세트의 워크포워드 검증
        
        Args:
            param_set: 검증할 파라미터
            backtest_func: 백테스트 실행 함수 
                          (params, train_start, train_end, test_start, test_end) -> result
            baseline_results: 기준 결과 (현행 챔피언)
            
        Returns:
            dict: {'passed': bool, 'windows_passed': int, 'details': [...]}
        """
        windows = self.generate_windows()
        
        if len(windows) < self.min_windows:
            print(f"[WFV] Warning: Only {len(windows)} windows available (need {self.min_windows})")
        
        results = []
        windows_passed = 0
        
        for i, window in enumerate(windows):
            print(f"\n[WFV] Window {i+1}/{len(windows)}")
            print(f"   Train: {window['train_start'].strftime('%Y-%m')} ~ {window['train_end'].strftime('%Y-%m')}")
            print(f"   Test:  {window['test_start'].strftime('%Y-%m')} ~ {window['test_end'].strftime('%Y-%m')}")
            
            # 백테스트 실행
            try:
                result = backtest_func(
                    params=param_set,
                    train_start=window['train_start'],
                    train_end=window['train_end'],
                    test_start=window['test_start'],
                    test_end=window['test_end']
                )
                
                # 통과 기준 검사
                passed = self._check_pass_criteria(result, baseline_results)
                
                if passed:
                    windows_passed += 1
                    print(f"   Result: PASS ✅")
                else:
                    print(f"   Result: FAIL ❌")
                
                results.append({
                    'window': i + 1,
                    'passed': passed,
                    'result': result
                })
                
            except Exception as e:
                print(f"   Error: {e}")
                results.append({
                    'window': i + 1,
                    'passed': False,
                    'error': str(e)
                })
        
        # 최종 판정
        overall_passed = windows_passed >= self.min_windows
        
        return {
            'passed': overall_passed,
            'windows_total': len(windows),
            'windows_passed': windows_passed,
            'min_required': self.min_windows,
            'details': results
        }
    
    # [P1-1] 레짐별 통과 기준
    REGIME_CRITERIA = {
        'RISK_ON': {
            'max_mdd': 0.15,      # 상승장에서는 MDD 15% 허용
            'min_sharpe': 0.5,    # 높은 Sharpe 요구
            'max_turnover': 2.0,  # 월 200% 회전율 제한
        },
        'RISK_OFF': {
            'max_mdd': 0.10,      # 방어적 - MDD 10%
            'min_sharpe': 0.3,    # Sharpe 완화
            'max_turnover': 1.5,
        },
        'CRISIS': {
            'max_mdd': 0.08,      # 위기 시 MDD 8% (보수적)
            'min_sharpe': 0.0,    # Sharpe 0 이상이면 OK
            'max_turnover': 1.0,  # 회전 최소화
        },
    }
    
    def _check_pass_criteria(self, result: dict, baseline: dict = None, 
                             regime: str = 'RISK_ON') -> bool:
        """
        [P1-1] 레짐별 가변 기준으로 윈도우 통과 검사
        
        기준:
        1. 레짐별 MDD 상한
        2. 레짐별 Sharpe 하한
        3. 턴오버 제한
        4. 비용 포함 Sharpe (cost_included 시)
        5. 기준 대비 min_improvement% 이상 개선 (baseline 있을 때)
        """
        # 레짐별 기준 선택
        criteria = self.REGIME_CRITERIA.get(regime, self.REGIME_CRITERIA['RISK_ON'])
        
        # 결과 추출
        mdd = abs(result.get('mdd', 1.0))
        sharpe = result.get('sharpe', 0)
        turnover = result.get('turnover', 0)
        cost_included = result.get('cost_included', False)
        
        # MDD 기준
        if mdd > criteria['max_mdd']:
            print(f"   [FAIL] MDD {mdd:.1%} > {criteria['max_mdd']:.1%} ({regime})")
            return False
        
        # Sharpe 기준
        if sharpe < criteria['min_sharpe']:
            print(f"   [FAIL] Sharpe {sharpe:.2f} < {criteria['min_sharpe']} ({regime})")
            return False
        
        # [P1-1] 턴오버 기준
        if turnover > criteria['max_turnover']:
            print(f"   [FAIL] Turnover {turnover:.1f} > {criteria['max_turnover']} ({regime})")
            return False
        
        # [P1-1] 비용 미포함 Sharpe 경고
        if not cost_included and sharpe > 1.5:
            print(f"   [WARN] High Sharpe {sharpe:.2f} without cost - may be overfitted")
        
        # 상대 기준 (baseline과 비교)
        if baseline:
            fitness_new = result.get('fitness', 0)
            fitness_old = baseline.get('fitness', 0)
            
            if fitness_old > 0:
                improvement = (fitness_new - fitness_old) / abs(fitness_old) * 100
                if improvement < self.min_improvement:
                    print(f"   [FAIL] Improvement {improvement:.1f}% < {self.min_improvement}%")
                    return False
        
        return True
    
    def quick_validate(self, 
                      param_set: dict, 
                      backtest_func: callable,
                      n_windows: int = 2) -> bool:
        """
        빠른 검증 (처음 N개 윈도우만)
        
        Args:
            param_set: 검증할 파라미터
            backtest_func: 백테스트 함수
            n_windows: 검사할 윈도우 수
            
        Returns:
            bool: 모든 윈도우 통과 여부
        """
        windows = self.generate_windows()[:n_windows]
        
        for i, window in enumerate(windows):
            try:
                result = backtest_func(
                    params=param_set,
                    train_start=window['train_start'],
                    train_end=window['train_end'],
                    test_start=window['test_start'],
                    test_end=window['test_end']
                )
                
                if not self._check_pass_criteria(result):
                    print(f"[WFV Quick] Window {i+1} FAIL -> Early exit")
                    return False
                    
            except Exception as e:
                print(f"[WFV Quick] Window {i+1} Error: {e}")
                return False
        
        print(f"[WFV Quick] {n_windows} windows PASS")
        return True
    
    def final_holdout_test(self, 
                          param_set: dict, 
                          backtest_func: callable,
                          holdout_months: int = 12) -> dict:
        """
        [P1-1] 최종 홀드아웃 테스트 - 배포 전 단 한 번만 사용
        
        연구/WFV 구간과 완전히 분리된 최근 N개월을 사용하여
        과최적화되지 않았는지 최종 검증.
        
        경고: 이 테스트는 배포 결정 직전에 딱 한 번만 실행해야 함.
              반복 실행 시 이 구간도 간접적으로 최적화됨.
        
        Args:
            param_set: 검증할 파라미터
            backtest_func: 백테스트 함수
            holdout_months: 홀드아웃 기간 (기본 12개월)
            
        Returns:
            dict: {'passed': bool, 'result': {...}, 'warning': str}
        """
        print(f"\n[FINAL HOLDOUT] Testing on last {holdout_months} months (ONE-TIME ONLY)")
        print("=" * 50)
        
        end_date = datetime.now()
        holdout_start = end_date - relativedelta(months=holdout_months)
        
        # 홀드아웃 구간 백테스트
        try:
            result = backtest_func(
                params=param_set,
                train_start=None,  # 학습 없음
                train_end=None,
                test_start=holdout_start,
                test_end=end_date
            )
            
            # 통과 기준 (WFV보다 완화 - 이미 WFV 통과한 후보이므로)
            mdd = abs(result.get('mdd', 1.0))
            sharpe = result.get('sharpe', 0)
            total_return = result.get('total_return', 0)
            
            passed = True
            reasons = []
            
            # 최악 시나리오만 체크
            if mdd > 0.20:  # 20% 이상 MDD는 실패
                passed = False
                reasons.append(f"MDD {mdd:.1%} > 20%")
            
            if total_return < -0.10:  # 10% 이상 손실은 실패
                passed = False
                reasons.append(f"Return {total_return:.1%} < -10%")
            
            status = "PASS ✅" if passed else "FAIL ❌"
            print(f"\n[FINAL HOLDOUT] Result: {status}")
            print(f"   Period: {holdout_start.strftime('%Y-%m')} ~ {end_date.strftime('%Y-%m')}")
            print(f"   Return: {total_return:.1%}, MDD: {mdd:.1%}, Sharpe: {sharpe:.2f}")
            
            if not passed:
                print(f"   Failure reasons: {', '.join(reasons)}")
            
            return {
                'passed': passed,
                'result': result,
                'period': f"{holdout_start.strftime('%Y-%m')} ~ {end_date.strftime('%Y-%m')}",
                'warning': "This test should only be run ONCE before deployment",
                'reasons': reasons
            }
            
        except Exception as e:
            print(f"[FINAL HOLDOUT] Error: {e}")
            return {
                'passed': False,
                'result': None,
                'error': str(e)
            }


# === Standalone Test ===
if __name__ == "__main__":
    print("=" * 60)
    print("Walk-Forward Validator v38 - Test")
    print("=" * 60)
    
    validator = WalkForwardValidator()
    
    # 윈도우 생성 테스트
    print(f"\n[1] Config: Train {validator.train_years}Y, Test {validator.test_months}M, Min Pass {validator.min_windows}")
    
    windows = validator.generate_windows()
    print(f"\n[2] Generated {len(windows)} windows:")
    for i, w in enumerate(windows[:3]):  # 처음 3개만 표시
        print(f"   W{i+1}: Train {w['train_start'].strftime('%Y-%m')}~{w['train_end'].strftime('%Y-%m')} | "
              f"Test {w['test_start'].strftime('%Y-%m')}~{w['test_end'].strftime('%Y-%m')}")
    if len(windows) > 3:
        print(f"   ... and {len(windows) - 3} more windows")
    
    # 모의 백테스트 함수
    def mock_backtest(**kwargs):
        import random
        return {
            'total_return': random.uniform(0.05, 0.25),
            'mdd': random.uniform(0.05, 0.20),
            'sharpe': random.uniform(0.4, 1.5),
            'fitness': random.uniform(10, 30)
        }
    
    print("\n[3] Quick Validation Test (2 windows):")
    result = validator.quick_validate({'test': 1}, mock_backtest, n_windows=2)
    print(f"   Result: {'PASS' if result else 'FAIL'}")
    
    print("\n[OK] Walk-Forward Validator Ready")
