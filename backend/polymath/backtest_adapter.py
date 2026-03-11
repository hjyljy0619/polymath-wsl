# -*- coding: utf-8 -*-
"""
Backtest Adapter v1.0
=====================
[P0-1] 백테스트 함수 호출 인터페이스 통일

EvolutionEngine, WFV, StressTest가 동일한 시그니처로 백테스트를 호출하도록 
어댑터 패턴을 적용합니다.

문제 해결:
- EvolutionEngine: backtest_func(**params) 호출
- WFV: backtest_func(params=..., train_start=..., test_start=...) 호출
→ 시그니처 불일치로 fitness=-999 발생 가능

해결책:
- 단일 evaluate() 메서드로 모든 호출을 래핑
"""

from datetime import datetime
from typing import Callable, Dict, Any, Optional
import traceback


class BacktestAdapter:
    """
    [P0-1] 백테스트 함수 통일 어댑터
    
    모든 진화/검증 모듈이 이 어댑터를 통해 백테스트를 호출해야 합니다.
    """
    
    def __init__(self, backtest_func: Callable, default_cost_bps: float = 10.0):
        """
        Args:
            backtest_func: 실제 백테스트 함수 (다양한 시그니처 가능)
            default_cost_bps: 기본 거래 비용 (bps)
        """
        self.backtest_func = backtest_func
        self.default_cost_bps = default_cost_bps
        self._call_count = 0
        self._error_count = 0
    
    def evaluate(self,
                 params: Dict[str, Any],
                 mode: str = 'single',
                 train_start: Optional[datetime] = None,
                 train_end: Optional[datetime] = None,
                 test_start: Optional[datetime] = None,
                 test_end: Optional[datetime] = None,
                 start_date: Optional[str] = None,
                 end_date: Optional[str] = None,
                 as_of_date: Optional[datetime] = None) -> Dict[str, Any]:
        """
        통일된 백테스트 평가 인터페이스
        
        Args:
            params: 전략 파라미터
            mode: 'single' | 'walkforward' | 'stress'
            train_start/end: 학습 구간 (WFV용)
            test_start/end: 테스트 구간 (WFV용)
            start_date/end_date: 단순 구간 (단일 백테스트용)
            as_of_date: 평가 기준일 (재현성용)
            
        Returns:
            dict: {total_return, mdd, sharpe, cvar_5, worst_month, fitness, ...}
        """
        self._call_count += 1
        
        try:
            if mode == 'walkforward':
                # WFV 모드: 명시적 기간 파라미터
                result = self._call_walkforward(params, train_start, train_end, 
                                                 test_start, test_end)
            elif mode == 'stress':
                # 스트레스 테스트: 특정 위기 기간
                result = self._call_stress(params, start_date, end_date)
            else:
                # 단일 평가
                result = self._call_single(params, start_date, end_date)
            
            # 결과 정규화
            return self._normalize_result(result)
            
        except Exception as e:
            self._error_count += 1
            print(f"[BacktestAdapter] Error: {e}")
            traceback.print_exc()
            
            # 실패 시 페널티 결과 반환
            return {
                'total_return': -0.99,
                'mdd': 1.0,
                'sharpe': -999,
                'cvar_5': 0.50,
                'worst_month': 0.50,
                'fitness': -999,
                'error': str(e)
            }
    
    def _call_single(self, params: Dict, start_date, end_date) -> Dict:
        """단일 백테스트 호출"""
        # 여러 시그니처 시도
        try:
            # 시그니처 1: params 키워드
            return self.backtest_func(params=params, start_date=start_date, 
                                       end_date=end_date)
        except TypeError:
            pass
        
        try:
            # 시그니처 2: **params 언팩
            return self.backtest_func(**params)
        except TypeError:
            pass
        
        try:
            # 시그니처 3: 단일 dict
            return self.backtest_func(params)
        except TypeError:
            pass
        
        # 최후: 기본 호출
        return self.backtest_func()
    
    def _call_walkforward(self, params, train_start, train_end, 
                          test_start, test_end) -> Dict:
        """WFV용 호출"""
        return self.backtest_func(
            params=params,
            train_start=train_start,
            train_end=train_end,
            test_start=test_start,
            test_end=test_end
        )
    
    def _call_stress(self, params, start_date, end_date) -> Dict:
        """스트레스 테스트용 호출"""
        try:
            return self.backtest_func(
                params=params,
                start_date=start_date,
                end_date=end_date
            )
        except TypeError:
            # 대안: name 파라미터 포함
            return self.backtest_func(
                name=f"Stress_{start_date}",
                start_date=start_date,
                end_date=end_date
            )
    
    def _normalize_result(self, result: Dict) -> Dict:
        """결과를 표준 형식으로 정규화"""
        if result is None:
            result = {}
        
        # 필수 필드 보장
        normalized = {
            'total_return': result.get('total_return', result.get('Strategy', 0.0)),
            'mdd': abs(result.get('mdd', 0.0)),
            'sharpe': result.get('sharpe', 0.0),
            'cvar_5': result.get('cvar_5', 0.03),
            'worst_month': abs(result.get('worst_month', 0.0)),
            'turnover': result.get('turnover', 0.0),
            'fitness': result.get('fitness', 0.0)
        }
        
        # 원본 데이터도 유지
        normalized['_raw'] = result
        
        return normalized
    
    def get_stats(self) -> Dict:
        """어댑터 사용 통계"""
        return {
            'total_calls': self._call_count,
            'error_count': self._error_count,
            'success_rate': (self._call_count - self._error_count) / max(self._call_count, 1)
        }


# === 팩토리 함수 ===
def create_backtest_adapter(backtest_func: Callable) -> BacktestAdapter:
    """백테스트 어댑터 생성"""
    return BacktestAdapter(backtest_func)


# === 테스트 ===
if __name__ == "__main__":
    print("=" * 60)
    print("Backtest Adapter v1.0 - Test")
    print("=" * 60)
    
    # Mock 백테스트 함수
    def mock_backtest(**kwargs):
        return {
            'total_return': 0.15,
            'mdd': 0.08,
            'sharpe': 1.2,
            'cvar_5': 0.02,
            'worst_month': -0.03
        }
    
    adapter = BacktestAdapter(mock_backtest)
    
    # 단일 평가
    result = adapter.evaluate({'param1': 0.5}, mode='single')
    print(f"\n[1] Single evaluation: Sharpe={result['sharpe']:.2f}")
    
    # 통계
    stats = adapter.get_stats()
    print(f"[2] Stats: {stats}")
    
    print("\n[OK] Backtest Adapter Ready")
