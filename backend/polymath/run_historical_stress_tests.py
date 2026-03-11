# -*- coding: utf-8 -*-
"""
Historical Stress Tests (v34 Crisis Squad)
==========================================
세 가지 주요 하락장에서 v34 로직 검증:
1. 2002 Dot-com Bubble (Cash Protection 위주)
2. 2008 Financial Crisis (Crisis Squad: TLT/GLD 스위칭 테스트)
3. 2022 Inflation Bear (Crisis Squad: 동반 하락 시 방어력 테스트)

Logic:
- Normal Assets: 60d Trend > 0
- Crisis Squad (TLT, GLD, UUP): VIX > 25 & 20d Trend > 0 (Fast Track)
"""

import pandas as pd
import numpy as np
import yfinance as yf
from datetime import datetime
from stress_test_2008 import StressTest2008CrisisSquad

def run_period_test(start_date, end_date, name):
    print(f"\n{'='*60}")
    print(f"RUNNING TEST: {name}")
    print(f"Period: {start_date} ~ {end_date}")
    print(f"{'='*60}")
    
    # 2002년에는 ETF들이 없어서 티커 조정
    if '2002' in name:
        tickers = ['SPY', 'QQQ', 'DIA', 'MSFT', 'WMT', 'JNJ'] 
        tickers += ['TLT', 'IEF'] 
    else:
        tickers = ['SPY', 'QQQ', 'DIA', 'WMT', 'MCD', 'JNJ', 'TLT', 'GLD', 'UUP']

    tester = StressTest2008CrisisSquad(
        ticker_pool=tickers,
        start_date=datetime.strptime(start_date, '%Y-%m-%d'),
        end_date=datetime.strptime(end_date, '%Y-%m-%d')
    )
    
    # 설정: 6개월 학습, 1개월 리밸런싱
    tester.train_days = 120
    tester.test_days = 20
    
    results = tester.run()
    
    # 결과 요약 계산
    total_ret = 1.0
    for r in results:
        total_ret *= (1 + r['test_return'])
    final_ret = total_ret - 1
    
    # Benchmark Comparison
    try:
        spy = yf.download('SPY', start=start_date, end=end_date, progress=False, auto_adjust=True)
        if len(spy) > 0:
            spy_ret = float(spy['Close'].iloc[-1]) / float(spy['Close'].iloc[0]) - 1
            spy_max = spy['Close'].cummax()
            spy_dd = ((spy['Close'] / spy_max) - 1).min()
            spy_dd = float(spy_dd.min())
            
            print(f"\n[SUMMARY: {name}]")
            print(f"v34 Strategy Return: {final_ret*100:.1f}%")
            print(f"Benchmark (SPY) Return: {spy_ret*100:.1f}%")
            print(f"Benchmark (SPY) MaxDD: {spy_dd*100:.1f}%")
            
            return {
                'Scenario': name,
                'Start': start_date,
                'End': end_date,
                'Strategy Return': f"{final_ret*100:.1f}%",
                'SPY Return': f"{spy_ret*100:.1f}%",
                'SPY MaxDD': f"{spy_dd*100:.1f}%",
                'Outcome': "✅ Defended" if final_ret > spy_ret and final_ret > -0.1 else "⚠️ Caution"
            }
    except Exception as e:
        print(f"Benchmark error: {e}")
        return None

def main():
    print("=== Comprehensive Market Scenario Tests ===")
    
    scenarios = [
        # [Type 1] 급락장
        ('2008-01-01', '2009-01-01', '[급락장] 2008 Financial Crisis'),
        ('2020-02-01', '2020-05-01', '[급락장] 2020 COVID Crash'),
        
        # [Type 2] 급상승장
        ('2020-05-01', '2021-01-01', '[급상승장] 2020 Liquidity Rocket'),
        ('2023-01-01', '2023-08-01', '[급상승장] 2023 AI Rally'),
        
        # [Type 3] 천천히 하락장
        ('2022-01-01', '2023-01-01', '[천천히 하락] 2022 Inflation Bear'),
        ('2018-01-01', '2019-01-01', '[천천히 하락] 2018 Grind Down'),
        
        # [Type 4] 천천히 상승장
        ('2017-01-01', '2018-01-01', '[천천히 상승] 2017 Perfect Calm Bull'),
    ]
    
    results_list = []
    
    for start, end, name in scenarios:
        res = run_period_test(start, end, name)
        if res:
            results_list.append(res)
            
    # Print Markdown Table
    print("\n\n### Comprehensive Backtest Results (v34 Pro + Smart Sensitivity)")
    print("| Scenario | Period | Strategy Return | SPY Return | SPY MaxDD | Outcome |")
    print("|---|---|---|---|---|---|")
    for r in results_list:
        print(f"| {r['Scenario']} | {r['Start']}~{r['End']} | **{r['Strategy Return']}** | {r['SPY Return']} | {r['SPY MaxDD']} | {r['Outcome']} |")

if __name__ == "__main__":
    main()
