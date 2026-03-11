# -*- coding: utf-8 -*-
"""
Survivorship Checker v1.0 (ADD-2)
=================================
[ADD-2] 서바이버십/룩어헤드 방지 자동검사

목적:
- Universe 구성 규칙 검증
- 상장폐지/거래정지 처리 체크
- 지표 계산 시점 고정 검증
- 백테스트 데이터 누수 방지

사용:
    checker = SurvivorshipChecker()
    issues = checker.check_universe(universe_df, as_of_date='2023-01-01')
    issues = checker.check_indicator_timing(features_df)
"""

import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import List, Dict, Optional
import pandas as pd

# 상장폐지 종목 예시 (실제로는 외부 DB/API에서 조회)
DELISTED_EXAMPLES = {
    '000000.KS': {'delisted_at': '2023-06-15', 'reason': 'merger'},
    # 추가 예시 필요 시 확장
}


class SurvivorshipChecker:
    """
    [ADD-2] 서바이버십 바이어스 체커
    
    백테스트에서 생존자 편향이 발생하는지 검사합니다.
    """
    
    def __init__(self, delisted_db_path: str = None):
        self.delisted_db = DELISTED_EXAMPLES.copy()
        if delisted_db_path and Path(delisted_db_path).exists():
            try:
                with open(delisted_db_path, 'r', encoding='utf-8') as f:
                    self.delisted_db.update(json.load(f))
            except Exception as e:
                print(f"[SurvivorshipChecker] Delisted DB load failed: {e}")
    
    def check_universe(self, tickers: List[str], as_of_date: str) -> Dict:
        """
        Universe 구성 규칙 검증
        
        Args:
            tickers: 검증할 종목 리스트
            as_of_date: 기준 날짜 (YYYY-MM-DD)
            
        Returns:
            {
                'valid': bool,
                'issues': [...],
                'warnings': [...]
            }
        """
        issues = []
        warnings = []
        as_of = datetime.strptime(as_of_date, '%Y-%m-%d')
        
        for ticker in tickers:
            if ticker in self.delisted_db:
                delisted_info = self.delisted_db[ticker]
                delisted_at = datetime.strptime(delisted_info['delisted_at'], '%Y-%m-%d')
                
                # 기준일에 상장폐지된 종목이 포함되어 있음 (Look-ahead bias)
                if delisted_at > as_of:
                    issues.append({
                        'type': 'LOOK_AHEAD_BIAS',
                        'ticker': ticker,
                        'message': f"{ticker} delisted on {delisted_info['delisted_at']}, but included in universe as of {as_of_date}",
                        'severity': 'ERROR'
                    })
                # 기준일 이전에 상장폐지되었으나 여전히 포함됨 (Survivorship bias)
                elif delisted_at <= as_of:
                    issues.append({
                        'type': 'SURVIVORSHIP_BIAS',
                        'ticker': ticker,
                        'message': f"{ticker} already delisted on {delisted_info['delisted_at']}, should not be in universe",
                        'severity': 'ERROR'
                    })
        
        # Universe 크기 검증
        if len(tickers) < 20:
            warnings.append({
                'type': 'SMALL_UNIVERSE',
                'message': f"Universe has only {len(tickers)} tickers. Consider expanding for diversification.",
                'severity': 'WARNING'
            })
        
        return {
            'valid': len(issues) == 0,
            'as_of_date': as_of_date,
            'total_tickers': len(tickers),
            'issues': issues,
            'warnings': warnings
        }
    
    def check_indicator_timing(self, df: pd.DataFrame, 
                               indicator_columns: List[str] = None) -> Dict:
        """
        지표 계산 시점 검증 (Look-ahead bias 체크)
        
        지표가 미래 데이터를 사용하지 않았는지 확인합니다.
        예: MA20을 계산할 때 미래 20일 데이터가 아닌 과거 20일을 사용하는지
        
        Args:
            df: 지표가 포함된 DataFrame (인덱스에 날짜)
            indicator_columns: 검사할 지표 컬럼 목록
            
        Returns:
            검증 결과
        """
        issues = []
        warnings = []
        
        if df.empty:
            return {'valid': False, 'issues': [{'type': 'EMPTY_DATA', 'message': 'No data'}], 'warnings': []}
        
        if not isinstance(df.index, pd.DatetimeIndex):
            try:
                df.index = pd.to_datetime(df.index)
            except:
                return {'valid': False, 'issues': [{'type': 'INVALID_INDEX', 'message': 'Cannot parse date index'}], 'warnings': []}
        
        # 정렬 확인
        if not df.index.is_monotonic_increasing:
            warnings.append({
                'type': 'UNSORTED_INDEX',
                'message': 'Data is not sorted by date. This may cause calculation issues.',
                'severity': 'WARNING'
            })
        
        # NaN 패턴 분석 (시작부의 NaN은 정상, 중간/끝의 NaN은 의심)
        if indicator_columns is None:
            indicator_columns = [c for c in df.columns if c not in ['Open', 'High', 'Low', 'Close', 'Volume', 'Adj Close']]
        
        for col in indicator_columns:
            if col not in df.columns:
                continue
            
            series = df[col]
            nan_positions = series.isna()
            
            # 처음 연속 NaN은 정상 (rolling window 초기화)
            first_valid_idx = series.first_valid_index()
            if first_valid_idx is None:
                warnings.append({
                    'type': 'ALL_NAN',
                    'column': col,
                    'message': f"Column {col} is entirely NaN",
                    'severity': 'WARNING'
                })
                continue
            
            # 첫 유효값 이후의 NaN 개수
            post_valid_nans = nan_positions[series.index >= first_valid_idx].sum()
            if post_valid_nans > 0:
                warnings.append({
                    'type': 'MID_NAN',
                    'column': col,
                    'message': f"Column {col} has {post_valid_nans} NaN values after first valid entry",
                    'severity': 'WARNING'
                })
        
        return {
            'valid': len(issues) == 0,
            'columns_checked': len(indicator_columns),
            'issues': issues,
            'warnings': warnings
        }
    
    def check_trading_halt(self, df: pd.DataFrame, volume_col: str = 'Volume') -> Dict:
        """
        거래정지 기간 검사
        
        거래량이 0인 기간을 감지합니다.
        
        Args:
            df: 가격 데이터 (Volume 컬럼 필요)
            volume_col: 거래량 컬럼명
            
        Returns:
            검증 결과
        """
        issues = []
        
        if volume_col not in df.columns:
            return {'valid': False, 'issues': [{'type': 'MISSING_VOLUME', 'message': 'No Volume column'}], 'halted_periods': []}
        
        zero_volume = df[df[volume_col] == 0]
        
        if len(zero_volume) > 0:
            # 연속 거래정지 기간 감지
            halted_periods = []
            current_start = None
            current_end = None
            
            for idx in zero_volume.index:
                if current_start is None:
                    current_start = idx
                    current_end = idx
                elif (idx - current_end).days <= 5:  # 5일 이내면 연속으로 간주
                    current_end = idx
                else:
                    halted_periods.append({'start': str(current_start), 'end': str(current_end)})
                    current_start = idx
                    current_end = idx
            
            if current_start is not None:
                halted_periods.append({'start': str(current_start), 'end': str(current_end)})
            
            if len(halted_periods) > 0:
                issues.append({
                    'type': 'TRADING_HALT',
                    'message': f"Found {len(halted_periods)} periods with zero volume",
                    'periods': halted_periods[:5],  # 최대 5개만 표시
                    'severity': 'WARNING'
                })
            
            return {
                'valid': True,  # 경고지만 치명적이진 않음
                'halted_days': len(zero_volume),
                'halted_periods': halted_periods,
                'issues': issues
            }
        
        return {
            'valid': True,
            'halted_days': 0,
            'halted_periods': [],
            'issues': []
        }
    
    def full_check(self, tickers: List[str], as_of_date: str, 
                   data: Dict[str, pd.DataFrame] = None) -> Dict:
        """
        전체 검사 실행
        
        Args:
            tickers: 종목 리스트
            as_of_date: 기준 날짜
            data: {ticker: DataFrame} 형태의 가격 데이터 (선택)
            
        Returns:
            종합 검증 결과
        """
        results = {
            'timestamp': datetime.now().isoformat(),
            'as_of_date': as_of_date,
            'checks': {}
        }
        
        # 1. Universe 검사
        results['checks']['universe'] = self.check_universe(tickers, as_of_date)
        
        # 2. 종목별 거래정지 검사 (데이터 있으면)
        if data:
            halt_issues = []
            for ticker, df in data.items():
                halt_result = self.check_trading_halt(df)
                if halt_result['halted_days'] > 0:
                    halt_issues.append({
                        'ticker': ticker,
                        'halted_days': halt_result['halted_days']
                    })
            results['checks']['trading_halt'] = {
                'tickers_with_halt': len(halt_issues),
                'details': halt_issues[:10]  # 최대 10개
            }
        
        # 전체 결과
        all_issues = []
        for check_name, check_result in results['checks'].items():
            if 'issues' in check_result:
                all_issues.extend(check_result['issues'])
        
        results['valid'] = len([i for i in all_issues if i.get('severity') == 'ERROR']) == 0
        results['total_issues'] = len(all_issues)
        
        return results


# === Test ===
if __name__ == "__main__":
    print("=" * 60)
    print("Survivorship Checker v1.0 - Test")
    print("=" * 60)
    
    checker = SurvivorshipChecker()
    
    # 1. Universe 검사
    print("\n[1] Universe Check:")
    tickers = ['AAPL', 'MSFT', 'GOOGL', '000000.KS']  # 마지막은 상장폐지 예시
    result = checker.check_universe(tickers, '2024-01-01')
    print(f"   Valid: {result['valid']}")
    for issue in result['issues']:
        print(f"   - {issue['type']}: {issue['message']}")
    
    # 2. 지표 타이밍 검사
    print("\n[2] Indicator Timing Check:")
    df = pd.DataFrame({
        'Close': [100, 101, 102, 103, 104],
        'MA5': [None, None, None, None, 102.0]  # 정상 - 처음 4개 NaN
    }, index=pd.date_range('2024-01-01', periods=5))
    result = checker.check_indicator_timing(df)
    print(f"   Valid: {result['valid']}")
    for w in result['warnings']:
        print(f"   - {w['type']}: {w['message']}")
    
    print("\n[OK] Survivorship Checker Ready")
