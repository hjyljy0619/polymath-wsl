# -*- coding: utf-8 -*-
"""
Trade Logger v42
================
체결 데이터 기록 - 슬리피지/수수료 분석용

백테스트 vs 실거래 괴리 분석을 위해:
- signal_price: 신호 발생 시점 가격
- fill_price: 실제 체결 가격
- slippage_bps: 슬리피지 (bps)
- fee_bps: 수수료 (bps)
"""

import json
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional


# 저장 파일 경로
TRADE_LOG_PATH = Path('trade_execution_log.json')


def log_trade(ticker: str, 
              side: str,
              signal_price: float, 
              fill_price: float,
              shares: int = 0,
              fee_amount: float = 0.0,
              strategy_id: str = 'default',
              signal_time: str = None,
              fill_time: str = None) -> dict:
    """
    체결 기록 저장
    
    Args:
        ticker: 종목 코드
        side: 'BUY' 또는 'SELL'
        signal_price: 신호 시점 가격
        fill_price: 실제 체결 가격
        shares: 체결 수량
        fee_amount: 수수료 금액
        strategy_id: 전략 ID
        signal_time: 신호 시간
        fill_time: 체결 시간
        
    Returns:
        dict: 저장된 기록
    """
    now = datetime.now().isoformat()
    
    # 슬리피지 계산 (bps)
    if signal_price > 0:
        if side == 'BUY':
            slippage_bps = ((fill_price - signal_price) / signal_price) * 10000
        else:
            slippage_bps = ((signal_price - fill_price) / signal_price) * 10000
    else:
        slippage_bps = 0.0
    
    # 수수료 bps 계산
    trade_value = fill_price * shares if shares > 0 else 1
    fee_bps = (fee_amount / trade_value) * 10000 if trade_value > 0 else 0.0
    
    entry = {
        'timestamp': now,
        'ticker': ticker,
        'side': side,
        'signal_price': signal_price,
        'fill_price': fill_price,
        'shares': shares,
        'trade_value': fill_price * shares,
        'slippage_bps': round(slippage_bps, 2),
        'fee_amount': fee_amount,
        'fee_bps': round(fee_bps, 2),
        'total_cost_bps': round(slippage_bps + fee_bps, 2),
        'strategy_id': strategy_id,
        'signal_time': signal_time or now,
        'fill_time': fill_time or now
    }
    
    # 저장
    data = _load_log()
    data['trades'].append(entry)
    
    # 90일치만 보관
    from datetime import timedelta
    cutoff = (datetime.now() - timedelta(days=180)).isoformat()  # [P2-2] 90→180일
    data['trades'] = [t for t in data['trades'] if t['timestamp'] > cutoff]
    
    _save_log(data)
    
    print(f"[TradeLog] {side} {ticker}: slippage {slippage_bps:.1f}bps, fee {fee_bps:.1f}bps")
    
    return entry


def get_cost_summary(days: int = 30) -> dict:
    """
    거래 비용 요약 통계
    
    Args:
        days: 분석 기간
        
    Returns:
        dict: 비용 통계
    """
    from datetime import timedelta
    
    data = _load_log()
    trades = data.get('trades', [])
    
    cutoff = (datetime.now() - timedelta(days=days)).isoformat()
    recent = [t for t in trades if t.get('timestamp', '') > cutoff]
    
    if not recent:
        return {'error': 'No trades', 'count': 0}
    
    avg_slippage = sum(t.get('slippage_bps', 0) for t in recent) / len(recent)
    avg_fee = sum(t.get('fee_bps', 0) for t in recent) / len(recent)
    avg_total = sum(t.get('total_cost_bps', 0) for t in recent) / len(recent)
    
    total_value = sum(t.get('trade_value', 0) for t in recent)
    total_fees = sum(t.get('fee_amount', 0) for t in recent)
    
    # 최악 슬리피지
    worst = max(recent, key=lambda x: x.get('slippage_bps', 0))
    
    return {
        'period_days': days,
        'trade_count': len(recent),
        'avg_slippage_bps': round(avg_slippage, 2),
        'avg_fee_bps': round(avg_fee, 2),
        'avg_total_cost_bps': round(avg_total, 2),
        'total_trade_value': round(total_value, 2),
        'total_fees': round(total_fees, 2),
        'worst_slippage': {
            'ticker': worst.get('ticker'),
            'slippage_bps': worst.get('slippage_bps'),
            'date': worst.get('timestamp', '')[:10]
        }
    }


def get_slippage_by_ticker() -> Dict[str, float]:
    """종목별 평균 슬리피지"""
    data = _load_log()
    trades = data.get('trades', [])
    
    ticker_slippage = {}
    ticker_counts = {}
    
    for t in trades:
        ticker = t.get('ticker')
        slip = t.get('slippage_bps', 0)
        
        if ticker not in ticker_slippage:
            ticker_slippage[ticker] = 0
            ticker_counts[ticker] = 0
        
        ticker_slippage[ticker] += slip
        ticker_counts[ticker] += 1
    
    return {
        ticker: round(ticker_slippage[ticker] / ticker_counts[ticker], 2)
        for ticker in ticker_slippage
        if ticker_counts[ticker] > 0
    }


def _load_log() -> dict:
    """
    [P0] 거래 로그 로드 - 손상 시 백업 생성
    """
    if TRADE_LOG_PATH.exists():
        try:
            with open(TRADE_LOG_PATH, 'r', encoding='utf-8') as f:
                return json.load(f)
        except json.JSONDecodeError as e:
            # 파일 손상 - 백업 후 새로 시작
            backup_path = TRADE_LOG_PATH.with_suffix(f'.corrupted_{datetime.now().strftime("%Y%m%d_%H%M%S")}')
            try:
                TRADE_LOG_PATH.rename(backup_path)
                print(f"[TradeLog] WARNING: Log corrupted, backed up to {backup_path}")
            except Exception:
                pass
            return {'trades': []}
        except Exception as e:
            print(f"[TradeLog] WARNING: Log load failed: {e}")
            return {'trades': []}
    return {'trades': []}


def _save_log(data: dict):
    """
    [P0] 거래 로그 저장 - Atomic 방식
    """
    from atomic_file_ops import atomic_save_json
    
    try:
        atomic_save_json(str(TRADE_LOG_PATH), data)
    except Exception as e:
        print(f"[TradeLog] CRITICAL: Log save failed: {e}")
        raise  # 저장 실패는 치명적


def get_dynamic_cost_bps(lookback_days: int = 60,
                          min_trades: int = 10,
                          default_bps: float = 10.0) -> Dict[str, float]:
    """
    [P1-2] 실거래 데이터 기반 동적 비용 추정
    
    최근 거래 데이터에서 슬리피지/수수료를 계산하고,
    안전 한도 내에서 동적으로 업데이트된 비용을 반환합니다.
    
    Args:
        lookback_days: 분석 기간 (기본 60일)
        min_trades: 최소 거래 수 (미만이면 기본값 사용)
        default_bps: 데이터 부족 시 기본값
        
    Returns:
        {
            'slippage_bps': float,
            'fee_bps': float,
            'total_bps': float,
            'source': 'live' | 'default',
            'confidence': float,
            'trade_count': int
        }
    """
    # 안전 한도 (ImmutableSafetyLayer에서 정의)
    MIN_SLIPPAGE_BPS = 3.0   # 최소 3bps (하한)
    MAX_SLIPPAGE_BPS = 30.0  # 최대 30bps (상한)
    MIN_FEE_BPS = 1.0        # 최소 1bps
    MAX_FEE_BPS = 20.0       # 최대 20bps
    
    summary = get_cost_summary(lookback_days)
    
    # 데이터 부족 시 기본값
    if summary.get('error') or summary.get('trade_count', 0) < min_trades:
        return {
            'slippage_bps': default_bps / 2,
            'fee_bps': default_bps / 2,
            'total_bps': default_bps,
            'source': 'default',
            'confidence': 0.0,
            'trade_count': summary.get('trade_count', 0)
        }
    
    # 실측 데이터 기반 추정
    raw_slippage = summary.get('avg_slippage_bps', default_bps / 2)
    raw_fee = summary.get('avg_fee_bps', default_bps / 2)
    
    # 안전 한도 적용 (clamp)
    slippage_bps = max(MIN_SLIPPAGE_BPS, min(MAX_SLIPPAGE_BPS, raw_slippage))
    fee_bps = max(MIN_FEE_BPS, min(MAX_FEE_BPS, raw_fee))
    
    # 신뢰도 계산 (거래 수 기반)
    trade_count = summary.get('trade_count', 0)
    confidence = min(1.0, trade_count / 100)  # 100건 이상이면 100% 신뢰
    
    return {
        'slippage_bps': round(slippage_bps, 2),
        'fee_bps': round(fee_bps, 2),
        'total_bps': round(slippage_bps + fee_bps, 2),
        'source': 'live',
        'confidence': round(confidence, 2),
        'trade_count': trade_count
    }


# === Test ===
if __name__ == "__main__":
    print("=" * 60)
    print("Trade Logger v42 - Test")
    print("=" * 60)
    
    # 테스트 체결 기록
    print("\n[1] Logging test trades:")
    log_trade('AAPL', 'BUY', 180.00, 180.15, shares=100, fee_amount=1.0)
    log_trade('MSFT', 'SELL', 400.00, 399.50, shares=50, fee_amount=0.5)
    
    # 비용 요약
    print("\n[2] Cost summary:")
    summary = get_cost_summary(30)
    print(f"   Avg slippage: {summary.get('avg_slippage_bps')} bps")
    print(f"   Avg total cost: {summary.get('avg_total_cost_bps')} bps")
    
    # 종목별 슬리피지
    print("\n[3] Slippage by ticker:")
    print(f"   {get_slippage_by_ticker()}")
    
    print("\n[OK] Trade Logger Ready")
