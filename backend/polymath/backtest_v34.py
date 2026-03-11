# -*- coding: utf-8 -*-
"""
Walk-Forward Backtest v34
=========================
Train 2년 / Test 6개월 롤링 백테스트.

과최적화 방지를 위한 OOS (Out-of-Sample) 검증.

Usage:
    python backtest_v34.py
"""

import pandas as pd
import numpy as np
import yfinance as yf
from datetime import datetime, timedelta
import os
import sys

# 경로 설정
BASE_DIR = os.path.dirname(os.path.abspath(__file__))


class WalkForwardBacktester:
    """
    Walk-Forward Validation Engine.
    
    - Train: 2년 (약 504 거래일)
    - Test: 6개월 (약 126 거래일)
    - Roll: 매 6개월 재훈련
    """
    
    def __init__(self, ticker_pool=None, start_date=None, end_date=None):
        """
        Args:
            ticker_pool: 백테스트할 종목 리스트 (None이면 기본 SPY/QQQ)
            start_date: 시작일 (None이면 5년 전)
            end_date: 종료일 (None이면 오늘)
        """
        self.ticker_pool = ticker_pool or ['SPY', 'QQQ', 'IWM', 'DIA']
        self.end_date = end_date or datetime.now()
        self.start_date = start_date or (self.end_date - timedelta(days=5*365))
        
        self.train_days = 504  # 2년
        self.test_days = 126   # 6개월
        
        self.results = []
        
    def run(self):
        """
        Walk-Forward 백테스트 실행.
        """
        print("=" * 60)
        print("Walk-Forward Backtest v34")
        print("=" * 60)
        print(f"Period: {self.start_date.strftime('%Y-%m-%d')} ~ {self.end_date.strftime('%Y-%m-%d')}")
        print(f"Train: {self.train_days} days, Test: {self.test_days} days")
        print(f"Tickers: {len(self.ticker_pool)}")
        print()
        
        # 롤링 윈도우
        current = self.start_date
        window_num = 0
        
        while current + timedelta(days=self.train_days + self.test_days) <= self.end_date:
            window_num += 1
            
            train_start = current
            train_end = train_start + timedelta(days=self.train_days)
            test_start = train_end
            test_end = test_start + timedelta(days=self.test_days)
            
            print(f"\n[Window {window_num}]")
            print(f"  Train: {train_start.strftime('%Y-%m-%d')} ~ {train_end.strftime('%Y-%m-%d')}")
            print(f"  Test:  {test_start.strftime('%Y-%m-%d')} ~ {test_end.strftime('%Y-%m-%d')}")
            
            # Train Phase: 데이터 수집 및 규칙 학습 (시뮬레이션)
            train_data = self._fetch_data(train_start, train_end)
            train_signals = self._generate_signals(train_data)
            
            # Test Phase: OOS 성과 측정
            test_data = self._fetch_data(test_start, test_end)
            test_returns = self._evaluate_signals(test_data, train_signals)
            
            self.results.append({
                'window': window_num,
                'train_start': train_start,
                'train_end': train_end,
                'test_start': test_start,
                'test_end': test_end,
                'test_return': test_returns['total_return'],
                'sharpe': test_returns['sharpe'],
                'max_dd': test_returns['max_dd']
            })
            
            print(f"  Test Return: {test_returns['total_return']*100:.1f}%")
            print(f"  Sharpe: {test_returns['sharpe']:.2f}")
            print(f"  Max DD: {test_returns['max_dd']*100:.1f}%")
            
            # Roll forward
            current = test_end
        
        # Aggregate Results
        self._print_summary()
        
        return self.results
    
    def _fetch_data(self, start, end):
        """데이터 다운로드"""
        data = {}
        for ticker in self.ticker_pool:
            try:
                df = yf.download(ticker, start=start, end=end, progress=False, auto_adjust=True)
                if isinstance(df.columns, pd.MultiIndex):
                    df.columns = df.columns.get_level_values(0)
                # Fix: Allow shorter test periods (was: > 20, now: >= 2)
                if len(df) >= 2:
                    data[ticker] = df
            except:
                pass
        return data
    
    def _generate_signals(self, train_data):
        """
        Train 데이터로 시그널 생성 (간단한 모멘텀 규칙).
        실제로는 super_screener 로직을 사용해야 함.
        """
        signals = {}
        for ticker, df in train_data.items():
            # 간단한 60일 모멘텀
            if len(df) >= 60:
                ret_60d = (df['Close'].iloc[-1] / df['Close'].iloc[-60]) - 1
                signals[ticker] = {
                    'score': ret_60d * 100 + 50,  # 간단한 점수화
                    'ret_60d': ret_60d
                }
        return signals
    
    def _evaluate_signals(self, test_data, train_signals):
        """
        Test 기간 동안 시그널 성과 평가.
        Top 시그널 종목들의 동일 가중 포트폴리오.
        """
        # Top 2 종목 선택
        sorted_signals = sorted(train_signals.items(), key=lambda x: x[1]['score'], reverse=True)
        top_picks = [t[0] for t in sorted_signals[:2]]
        
        # 포트폴리오 수익률
        returns = []
        for ticker in top_picks:
            if ticker in test_data:
                df = test_data[ticker]
                if len(df) >= 2:
                    ret = (df['Close'].iloc[-1] / df['Close'].iloc[0]) - 1
                    returns.append(ret)
        
        if not returns:
            return {'total_return': 0, 'sharpe': 0, 'max_dd': 0}
        
        avg_return = np.mean(returns)
        std_return = np.std(returns) if len(returns) > 1 else 0.01
        sharpe = avg_return / std_return if std_return > 0 else 0
        
        # 간단한 Max DD 추정
        max_dd = min(returns) if returns else 0
        
        return {
            'total_return': avg_return,
            'sharpe': sharpe,
            'max_dd': max_dd
        }
    
    def _print_summary(self):
        """결과 요약 출력"""
        print("\n" + "=" * 60)
        print("WALK-FORWARD SUMMARY (OOS Performance Only)")
        print("=" * 60)
        
        if not self.results:
            print("No results to summarize.")
            return
        
        avg_return = np.mean([r['test_return'] for r in self.results])
        avg_sharpe = np.mean([r['sharpe'] for r in self.results])
        avg_dd = np.mean([r['max_dd'] for r in self.results])
        win_rate = len([r for r in self.results if r['test_return'] > 0]) / len(self.results)
        
        print(f"Total Windows: {len(self.results)}")
        print(f"Avg OOS Return: {avg_return*100:.1f}%")
        print(f"Avg Sharpe: {avg_sharpe:.2f}")
        print(f"Avg Max DD: {avg_dd*100:.1f}%")
        print(f"Win Rate: {win_rate*100:.0f}%")
        
        # 누적 수익률
        cumulative = 1.0
        for r in self.results:
            cumulative *= (1 + r['test_return'])
        
        total_return = cumulative - 1
        print(f"\nCumulative Return: {total_return*100:.1f}%")
        print(f"CAGR (est): {((cumulative ** (1 / (len(self.results) * 0.5))) - 1) * 100:.1f}%")
        
        print("=" * 60)


def main():
    """메인 실행"""
    # 기본 설정
    tickers = ['AAPL', 'MSFT', 'GOOGL', 'AMZN', 'NVDA', 'META', 'TSLA', 'AMD', 'NFLX', 'CRM']
    
    backtester = WalkForwardBacktester(
        ticker_pool=tickers,
        start_date=datetime(2019, 1, 1),
        end_date=datetime.now()
    )
    
    results = backtester.run()
    
    # 결과 저장
    df_results = pd.DataFrame(results)
    output_path = os.path.join(BASE_DIR, 'screen_output', f'walkforward_results_{datetime.now().strftime("%Y%m%d_%H%M")}.xlsx')
    
    try:
        df_results.to_excel(output_path, index=False)
        print(f"\n[OK] Results saved to: {output_path}")
    except Exception as e:
        print(f"\n[WARN] Could not save results: {e}")
    
    return results


if __name__ == "__main__":
    main()
