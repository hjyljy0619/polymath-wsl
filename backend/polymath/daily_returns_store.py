# -*- coding: utf-8 -*-
"""
Daily Returns Store v42
=======================
일일 수익률 저장/로드 유틸리티

Champion-Challenger 운영 루프에서 자동으로 수익률을 읽어와
성과 업데이트가 현실과 동기화되도록 함.
"""

import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import List, Optional, Dict

# 저장 파일 경로
DAILY_RETURNS_PATH = Path('daily_returns.json')


def save_daily_return(date: str, portfolio_return: float, 
                      strategy_id: str = 'default',
                      holdings: Dict[str, float] = None):
    """
    일일 수익률 저장
    
    Args:
        date: 날짜 (YYYY-MM-DD)
        portfolio_return: 포트폴리오 일간 수익률
        strategy_id: 전략 ID (Champion-Challenger 구분용)
        holdings: 보유 종목별 수익률 {ticker: return}
    """
    data = _load_all()
    
    entry = {
        'date': date,
        'return': portfolio_return,
        'strategy_id': strategy_id,
        'holdings': holdings or {},
        'recorded_at': datetime.now().isoformat()
    }
    
    # 같은 날짜+전략 덮어쓰기
    data['records'] = [r for r in data.get('records', []) 
                       if not (r.get('date') == date and r.get('strategy_id') == strategy_id)]
    data['records'].append(entry)
    
    # 90일치만 보관
    cutoff = (datetime.now() - timedelta(days=180)).strftime('%Y-%m-%d')  # [P2-2] 90→180일
    data['records'] = [r for r in data['records'] if r.get('date', '') > cutoff]
    
    _save_all(data)
    print(f"[DailyReturns] Saved: {date} {portfolio_return*100:+.2f}% ({strategy_id})")


def load_recent_returns(days: int = 7, strategy_id: str = None) -> List[float]:
    """
    최근 N일 수익률 로드
    
    Args:
        days: 가져올 일수
        strategy_id: 특정 전략만 (None이면 전부)
        
    Returns:
        list: 수익률 리스트 (오래된 순)
    """
    data = _load_all()
    records = data.get('records', [])
    
    cutoff = (datetime.now() - timedelta(days=days)).strftime('%Y-%m-%d')
    
    filtered = [
        r for r in records 
        if r.get('date', '') > cutoff
        and (strategy_id is None or r.get('strategy_id') == strategy_id)
    ]
    
    # 날짜순 정렬
    filtered.sort(key=lambda x: x.get('date', ''))
    
    return [r.get('return', 0.0) for r in filtered]


def get_summary(days: int = 30) -> Dict:
    """
    수익률 요약 통계
    
    Args:
        days: 분석 기간
        
    Returns:
        dict: {total_return, avg_daily, max_dd, win_rate, ...}
    """
    returns = load_recent_returns(days)
    
    if not returns:
        return {'error': 'No data', 'days': 0}
    
    import numpy as np
    
    total = (np.prod([1 + r for r in returns]) - 1)
    avg_daily = np.mean(returns)
    
    # Max Drawdown (간단 버전)
    equity = np.cumprod([1 + r for r in returns])
    peak = np.maximum.accumulate(equity)
    dd = (equity - peak) / peak
    max_dd = abs(dd.min())
    
    # Win rate
    win_rate = sum(1 for r in returns if r > 0) / len(returns)
    
    return {
        'days': len(returns),
        'total_return': total,
        'avg_daily': avg_daily,
        'max_dd': max_dd,
        'win_rate': win_rate
    }


def _load_all() -> dict:
    """[D1] 예외 명시"""
    if DAILY_RETURNS_PATH.exists():
        try:
            with open(DAILY_RETURNS_PATH, 'r', encoding='utf-8') as f:
                return json.load(f)
        except json.JSONDecodeError as e:
            print(f"[DailyReturns] ⚠️ CORRUPTED data file: {e}")
        except (IOError, OSError) as e:
            print(f"[DailyReturns] ⚠️ Failed to read data file: {e}")
    return {'records': []}


def _save_all(data: dict):
    with open(DAILY_RETURNS_PATH, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


# === Test ===
if __name__ == "__main__":
    print("=" * 60)
    print("Daily Returns Store v42 - Test")
    print("=" * 60)
    
    # 테스트 데이터 저장
    today = datetime.now().strftime('%Y-%m-%d')
    save_daily_return(today, 0.0123, 'test_strategy')
    
    # 로드 테스트
    returns = load_recent_returns(7)
    print(f"\n[Test] Recent 7 days: {len(returns)} records")
    
    # 요약 테스트
    summary = get_summary(30)
    print(f"[Test] Summary: {summary}")
    
    print("\n[OK] Daily Returns Store Ready")
