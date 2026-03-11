# -*- coding: utf-8 -*-
"""
Crisis Alpha Module v34
=======================
하락장에서도 버티는 "방어형 강세주"를 식별하기 위한 모듈.

Functions:
- check_crisis_alpha: 시장 하락일에 해당 종목이 버텼는지 확인
- calculate_progress_rate: ATR 대비 실제 진행률 계산

Usage:
    from crisis_alpha_v34 import check_crisis_alpha, calculate_progress_rate
"""

import numpy as np
import pandas as pd


def check_crisis_alpha(df_stock, df_bench, lookback=60, down_threshold=-0.01, 
                        alpha_threshold=0.001, win_rate_threshold=0.60):
    """
    시장 하락일(-1% 이상)에 해당 종목이 버텼는지 확인.
    
    [v37 UPGRADE] 
    - 승률 강화: 0.50 → 0.60
    - 알파 강화: 0.0 → 0.001
    - 하드 탈락 대신 감점(penalty) 체계 도입
    
    Args:
        df_stock: 종목의 OHLCV DataFrame (Close 필수)
        df_bench: 벤치마크의 OHLCV DataFrame (Close 필수)
        lookback: 분석 기간 (일, default: 60)
        down_threshold: 하락일 기준 (default: -0.01 = -1%)
        alpha_threshold: 알파 통과 기준 (default: 0.001 = +0.1%)
        win_rate_threshold: 승률 통과 기준 (default: 0.60 = 60%)
    
    Returns:
        tuple: (has_crisis_alpha: bool, crisis_alpha_score: float, crisis_win_rate: float, penalty: int)
            - has_crisis_alpha: True면 RISK_OFF 예외 통로 적용
            - crisis_alpha_score: 하락일 평균 초과수익률
            - crisis_win_rate: 하락일 승률 (시장 대비 버틴 비율)
            - penalty: [v37] 감점 (-10 ~ -25, 0 if passed)
    """
    try:
        # Validate input
        if df_stock is None or df_bench is None:
            return False, -1.0, 0.0, -25  # Max penalty for no data
        if len(df_stock) < lookback or len(df_bench) < lookback:
            return False, -1.0, 0.0, -25
        
        # 1. 벤치마크 일간 수익률
        bench_ret = df_bench['Close'].pct_change().tail(lookback)
        
        # 2. 하락일 찾기 (예: -1% 이상 하락한 날)
        down_days = bench_ret[bench_ret < down_threshold].index
        
        if len(down_days) < 3:
            # 하락일이 너무 적으면 판단 불가 → 보수적으로 중간 감점
            return False, 0.0, 0.0, -10
        
        # 3. 종목의 일간 수익률
        stock_ret = df_stock['Close'].pct_change().tail(lookback)
        
        # 4. 하락일에 해당 종목의 수익률 추출
        # Index alignment (날짜가 다를 수 있으므로 교집합 사용)
        common_down_days = stock_ret.index.intersection(down_days)
        
        if len(common_down_days) < 3:
            return False, 0.0, 0.0, -10
        
        stock_crisis_ret = stock_ret.loc[common_down_days]
        bench_crisis_ret = bench_ret.loc[common_down_days]
        
        # 5. Crisis Alpha = 종목 수익률 - 벤치마크 수익률
        crisis_alpha = stock_crisis_ret - bench_crisis_ret
        avg_crisis_alpha = crisis_alpha.mean()
        
        # 6. 하락일 승률 계산 (시장보다 버틴 비율)
        win_count = (crisis_alpha > 0).sum()
        crisis_win_rate = win_count / len(crisis_alpha) if len(crisis_alpha) > 0 else 0.0
        
        # 7. [v37] 판정 및 감점 계산
        # 완전 통과: 알파 > threshold AND 승률 > threshold
        # 부분 통과: 감점 적용
        
        penalty = 0
        
        # 승률 기반 감점
        if crisis_win_rate < 0.40:
            penalty -= 20  # 심각한 약세
        elif crisis_win_rate < 0.50:
            penalty -= 15  # 약세
        elif crisis_win_rate < win_rate_threshold:
            penalty -= 10  # 경미한 약세
        
        # 알파 기반 추가 감점
        if avg_crisis_alpha < -0.005:
            penalty -= 15  # 하락일에 크게 밀림
        elif avg_crisis_alpha < 0:
            penalty -= 10  # 하락일에 약간 밀림
        elif avg_crisis_alpha < alpha_threshold:
            penalty -= 5   # 미세하게 밀림
        
        # 최종 판정
        has_crisis_alpha = (avg_crisis_alpha > alpha_threshold and 
                           crisis_win_rate > win_rate_threshold)
        
        return has_crisis_alpha, float(avg_crisis_alpha), float(crisis_win_rate), penalty
        
    except Exception as e:
        # 에러 시 보수적으로 False + 최대 감점
        return False, -1.0, 0.0, -25


def calculate_progress_rate(df_stock, lookback=20):
    """
    ATR 대비 실제 진행률 계산.
    ProgressRate = (최근 N일 수익률) / (ATR% × √N)
    
    포지션 매니저의 "15일 1ATR 미도달 시 타임스탑" 철학을 스크리너에 적용.
    
    Args:
        df_stock: 종목의 OHLCV DataFrame (Close, ATR 필수)
        lookback: 분석 기간 (일, default: 20)
    
    Returns:
        float: progress_rate (0 미만이면 후퇴 중, 1 이상이면 ATR 이상 진행)
    """
    try:
        if df_stock is None or len(df_stock) < lookback:
            return 0.0
        
        # 1. 최근 N일 수익률
        close_now = df_stock['Close'].iloc[-1]
        close_then = df_stock['Close'].iloc[-lookback]
        
        if close_then <= 0:
            return 0.0
            
        ret_n = (close_now / close_then) - 1
        
        # 2. ATR% (ATR / Close)
        if 'ATR' in df_stock.columns:
            atr_val = df_stock['ATR'].iloc[-1]
        else:
            # Calculate ATR if not present (14-period)
            high = df_stock['High']
            low = df_stock['Low']
            close = df_stock['Close']
            
            tr1 = high - low
            tr2 = abs(high - close.shift())
            tr3 = abs(low - close.shift())
            tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
            atr_val = tr.rolling(14).mean().iloc[-1]
        
        if atr_val <= 0 or close_now <= 0:
            return 0.0
            
        atr_pct = atr_val / close_now
        
        # 3. Expected ATR-based Move = ATR% × √N
        import math
        expected_move = atr_pct * math.sqrt(lookback)
        
        # 4. Progress Rate
        if expected_move <= 0:
            return 0.0
            
        progress_rate = ret_n / expected_move
        
        return float(progress_rate)
        
    except Exception:
        return 0.0


def get_progress_rate_penalty(progress_rate, is_bear=False):
    """
    [v37] ATR 대비 진행률에 따른 감점 계산.
    
    하락장에서 "조금 오르긴 오르는데 자본이 오래 묶이는" 종목을 감점.
    
    Args:
        progress_rate: calculate_progress_rate() 결과
        is_bear: RISK_OFF/CAUTION 레짐 여부
        
    Returns:
        int: 감점 (0 ~ -30)
    """
    if not is_bear:
        # 상승장에서는 약한 감점만
        if progress_rate < 0:
            return -5  # 후퇴 중이면 약간 감점
        return 0
    
    # 하락장에서는 강한 감점
    if progress_rate < -0.5:
        return -30  # 심각한 후퇴
    elif progress_rate < 0:
        return -25  # 후퇴 중
    elif progress_rate < 0.5:
        return -15  # 1ATR의 절반도 못 감
    elif progress_rate < 1.0:
        return -10  # 1ATR 미도달
    elif progress_rate < 1.5:
        return -5   # 약간 느림
    
    return 0  # 정상 진행


def calculate_mdd_duration(df_stock, lookback=252):
    """
    MDD 깊이와 회복 기간을 계산.
    
    "자본 묶임" 상태의 종목을 감지하기 위해, MDD 깊이뿐 아니라
    회복까지 걸린 기간(Duration)도 함께 반환.
    
    Args:
        df_stock: 종목의 OHLCV DataFrame (Close 필수)
        lookback: 분석 기간 (일, default: 252 = 1년)
    
    Returns:
        tuple: (mdd_depth, mdd_duration_days, is_recovered)
            - mdd_depth: 최대 낙폭 (0.2 = 20% 하락)
            - mdd_duration_days: 회복까지 걸린 기간 (미회복 시 현재까지 기간)
            - is_recovered: 회복 완료 여부
    """
    try:
        if df_stock is None or len(df_stock) < 60:
            return 0.0, 0, True
        
        close = df_stock['Close'].tail(lookback)
        
        if len(close) < 60:
            return 0.0, 0, True
        
        # 1. Rolling Maximum (고점 추적)
        rolling_max = close.cummax()
        
        # 2. Drawdown 시리즈
        drawdown = (close - rolling_max) / rolling_max
        
        # 3. MDD 깊이 (최대 낙폭)
        mdd_depth = abs(drawdown.min())
        
        if mdd_depth < 0.01:
            # 1% 미만이면 사실상 MDD 없음
            return 0.0, 0, True
        
        # 4. MDD 발생 시점 찾기
        mdd_idx = drawdown.idxmin()
        
        # 5. 회복 여부 및 기간 계산
        # MDD 이후 데이터
        recovery_section = close.loc[mdd_idx:]
        peak_before_mdd = rolling_max.loc[mdd_idx]
        
        # 회복 지점 찾기 (고점 회복한 첫 날)
        recovered_mask = recovery_section >= peak_before_mdd
        
        if recovered_mask.any():
            # 회복됨
            recovery_idx = recovered_mask.idxmax()
            duration = (recovery_idx - mdd_idx).days
            is_recovered = True
        else:
            # 아직 미회복
            duration = (close.index[-1] - mdd_idx).days
            is_recovered = False
        
        return float(mdd_depth), int(duration), is_recovered
        
    except Exception:
        return 0.0, 0, True
if __name__ == "__main__":
    print("Crisis Alpha Module v34")
    print("=" * 40)
    
    # Create dummy data for testing
    import yfinance as yf
    
    print("Testing with AAPL vs SPY...")
    df_aapl = yf.download("AAPL", period="6mo", progress=False)
    df_spy = yf.download("SPY", period="6mo", progress=False)
    
    if hasattr(df_aapl.columns, 'droplevel'):
        df_aapl.columns = df_aapl.columns.droplevel(1)
    if hasattr(df_spy.columns, 'droplevel'):
        df_spy.columns = df_spy.columns.droplevel(1)
    
    has_ca, ca_score = check_crisis_alpha(df_aapl, df_spy)
    print(f"Crisis Alpha: {has_ca} (Score: {ca_score:.4f})")
    
    pr = calculate_progress_rate(df_aapl, lookback=20)
    print(f"Progress Rate (20d): {pr:.2f}")
    
    print("\\nDone.")
