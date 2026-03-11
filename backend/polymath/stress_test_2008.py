# -*- coding: utf-8 -*-
"""
2008 Crisis Stress Test (with Crisis Squad Fast Track)
======================================================
금융위기(2007-2009) 구간에서 v34의 "위기 대응팀(Crisis Squad)" 로직이
어떻게 위기에서도 수익을 내는지 시뮬레이션합니다.

핵심 로직:
- 일반 주식: 60일 추세가 꺾이면 현금 보유
- Crisis Squad(TLT, GLD): VIX 높을 때 20일 추세만 살아있으면 진입 허용!

Target Period:
- 2007-06-01 ~ 2009-06-01 (서브프라임 ~ 리먼사태 ~ 바닥 반등)
"""

import pandas as pd
import numpy as np
import yfinance as yf
from datetime import datetime
from backtest_v34 import WalkForwardBacktester

# Crisis Squad 방어 자산 목록
CRISIS_SQUAD_ASSETS = ['TLT', 'GLD', 'UUP', 'SHY', 'IEF', 'BND']

class StressTest2008CrisisSquad(WalkForwardBacktester):
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.vix_data = None
        self._load_vix_data()
    
    def _load_vix_data(self):
        """VIX 데이터 사전 로딩"""
        try:
            # 1990년부터 로드
            self.vix_data = yf.download('^VIX', start='1990-01-01', end='2025-12-31', 
                                        progress=False, auto_adjust=True)
            # MultiIndex 처리
            if isinstance(self.vix_data.columns, pd.MultiIndex):
                self.vix_data.columns = self.vix_data.columns.get_level_values(0)
            
            # [DEBUG] Check data validity
            if len(self.vix_data) > 0:
                print(f"[VIX] Loaded {len(self.vix_data)} days. Last Date: {self.vix_data.index[-1]}")
            else:
                print("[VIX] Loaded 0 days (Empty)")
                
        except Exception as e:
            self.vix_data = None
            print(f"[VIX] Failed to load VIX data: {e}")
    
    def _get_vix_at_date(self, date):
        """특정 날짜의 VIX 수준 조회"""
        if self.vix_data is None or len(self.vix_data) == 0:
            return 20.0
        
        try:
            # 해당 날짜 이전 가장 가까운 VIX 값
            mask = self.vix_data.index <= date
            if mask.any():
                vix = float(self.vix_data.loc[mask, 'Close'].iloc[-1])
                # print(f"[DEBUG] Date: {date.date()} VIX: {vix:.1f}")
                return vix
            return 20.0
        except:
            return 20.0
    
    def _is_crisis_squad(self, ticker):
        """방어 자산 여부 확인"""
        return ticker.split('.')[0].upper() in CRISIS_SQUAD_ASSETS
    
    def _generate_signals(self, train_data):
        """
        Crisis Squad Fast Track 적용
        """
        signals = {}
        
        # 현재 시점 VIX 확인
        vix_level = 20.0
        if train_data and len(train_data) > 0:
            try:
                # 가장 긴 데이터프레임 사용 (SPY 권장)
                sample_df = max(train_data.values(), key=len)
                if not sample_df.empty:
                    current_date = sample_df.index[-1]
                    vix_level = self._get_vix_at_date(current_date)
            except:
                pass
        
        is_crisis_mode = vix_level > 25
        
        for ticker, df in train_data.items():
            if len(df) < 60:
                continue
            
            try:
                ret_60d = float(df['Close'].iloc[-1]) / float(df['Close'].iloc[-60]) - 1
                if len(df) >= 20:
                    ret_20d = float(df['Close'].iloc[-1]) / float(df['Close'].iloc[-20]) - 1
                else:
                    ret_20d = 0.0
                
                is_squad = self._is_crisis_squad(ticker)
                
                # === Crisis Squad Fast Track ===
                if is_squad and is_crisis_mode:
                    # 방어 자산 + 위기 모드 = 20일 모멘텀으로 판단
                    if ret_20d > 0:
                        # Fast Track 진입! (60일 추세 무시)
                        score = ret_20d * 100 + 50  # 보너스 50점
                        signals[ticker] = {
                            'score': score,
                            'ret_60d': ret_60d,
                            'ret_20d': ret_20d,
                            'fast_track': True,
                            'vix': vix_level
                        }
                    else:
                        # 방어 자산도 하락 중 = 진입 안 함
                        signals[ticker] = {
                            'score': -100,
                            'ret_60d': ret_60d,
                            'ret_20d': ret_20d,
                            'fast_track': False,
                            'vix': vix_level
                        }
                else:
                    # === 일반 자산: 기존 로직 (60일 추세) ===
                    # [Smart Sensitivity] VIX < 12 일 때는 진입 장벽 완화
                    threshold = 0.0
                    if vix_level < 12.0:
                        threshold = -0.02  # -2%까지 허용 (완만한 상승장 초입/눌림목)
                    
                    if ret_60d <= threshold:
                        score = -100  # Hard Gate
                    else:
                        # VIX가 낮을 때는 점수 스케일링을 키워서 작은 수익률도 우선순위 확보
                        multiplier = 100
                        if vix_level < 12.0:
                            multiplier = 200 # 작은 이익도 크게 평가
                            
                        score = ret_60d * multiplier
                        
                    signals[ticker] = {
                        'score': score,
                        'ret_60d': ret_60d,
                        'ret_20d': ret_20d,
                        'fast_track': False,
                        'vix': vix_level
                    }
            except Exception:
                continue
        
        return signals

    def _evaluate_signals(self, test_data, train_signals):
        """
        Crisis Squad 우선 선택
        """
        sorted_signals = sorted(train_signals.items(), key=lambda x: x[1]['score'], reverse=True)
        
        # DEBUG: 상위 3개 시그널 출력
        if sorted_signals:
            top3 = sorted_signals[:3]
            print(f"  [DEBUG] Top 3 Signals: {[(t, round(s['score'],1), round(s['ret_60d']*100,1)) for t,s in top3]}")
        
        # Fast Track 종목 우선 확인
        fast_track_picks = [t for t, s in sorted_signals if s.get('fast_track') and s['score'] > 0]
        normal_picks = [t for t, s in sorted_signals if not s.get('fast_track') and s['score'] > 0]
        
        # Fast Track 있으면 우선, 없으면 일반
        if fast_track_picks:
            top_picks = fast_track_picks[:2]
            pick_type = "CRISIS_SQUAD"
        elif normal_picks:
            top_picks = normal_picks[:2]
            if not top_picks:
                return {'total_return': 0.0, 'sharpe': 0.0, 'max_dd': 0.0, 'holdings': 'CASH'}
            pick_type = "NORMAL"
        else:
            print(f"  [DEBUG] No picks with score > 0. All CASH.")
            return {'total_return': 0.0, 'sharpe': 0.0, 'max_dd': 0.0, 'holdings': 'CASH'}
        
        returns = []
        for ticker in top_picks:
            if ticker in test_data:
                df = test_data[ticker]
                if len(df) >= 2:
                    # Fix: Explicit float conversion
                    ret = float(df['Close'].iloc[-1]) / float(df['Close'].iloc[0]) - 1
                    returns.append(ret)
                    print(f"  [DEBUG] {ticker}: Test Return = {ret*100:.2f}%")
        
        if not returns:
            return {'total_return': 0.0, 'sharpe': 0.0, 'max_dd': 0.0, 'holdings': 'CASH'}
            
        avg_return = np.mean(returns)
        std_return = np.std(returns) if len(returns) > 1 else 0.01
        sharpe = avg_return / std_return if std_return > 0 else 0
        max_dd = min(returns) if returns else 0
        
        return {
            'total_return': avg_return,
            'sharpe': sharpe, 
            'max_dd': max_dd,
            'holdings': f"{pick_type}:{','.join(top_picks)}"
        }

def run_stress_test():
    # 2008년 생존했던 대형주 + Crisis Squad 자산
    tickers = ['SPY', 'QQQ', 'DIA', 'WMT', 'MCD', 'JNJ', 'CVX', 'XOM', 'PG', 'KO', 'TLT', 'GLD']
    
    print("=" * 60)
    print("2008 Crisis Stress Test (with Crisis Squad Fast Track)")
    print("=" * 60)
    
    tester = StressTest2008CrisisSquad(
        ticker_pool=tickers,
        start_date=datetime(2007, 1, 1),
        end_date=datetime(2009, 12, 31)
    )
    
    # Monthly rebalancing (Standard)
    tester.train_days = 120  
    tester.test_days = 20    # 1개월마다 리밸런싱
    
    results = tester.run()
    
    # Benchmark Comparison
    try:
        spy = yf.download('SPY', start='2007-06-01', end='2009-12-31', progress=False)
        spy_ret = (spy['Close'].iloc[-1] / spy['Close'].iloc[0]) - 1
        spy_mdd = ((spy['Close'] / spy['Close'].cummax()) - 1).min()
        
        print("\n" + "=" * 60)
        print("BENCHMARK (SPY Buy & Hold 2007-2009)")
        print(f"Return: {spy_ret*100:.1f}%")
        print(f"Max DD: {spy_mdd*100:.1f}%")
        print("=" * 60)
    except:
        pass

if __name__ == "__main__":
    run_stress_test()
