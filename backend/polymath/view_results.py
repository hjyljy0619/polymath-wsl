# -*- coding: utf-8 -*-
"""Quick backtest results viewer"""
import sys
sys.path.insert(0, '.')
from pro_backtest_v35 import ProBacktesterV35

tester = ProBacktesterV35()
tester.fetch_data()

scenarios = [
    ("2008 Financial Crisis", "2008-01-01", "2009-03-01"),
    ("2018 Trade War", "2018-09-01", "2018-12-31"),
    ("2020 Covid Crash", "2020-02-01", "2020-04-01"),
    ("2022 Inflation Bear", "2022-01-01", "2022-12-31"),
    ("2023 AI Rally", "2023-01-01", "2024-01-01"),
    ("Full History", "2010-01-01", "2024-12-01"),
]

print("\n" + "="*60)
print("BACKTEST RESULTS SUMMARY")
print("="*60)

results = []
for name, start, end in scenarios:
    r = tester.run_scenario(name, start, end)
    if r:
        results.append(r)
        
print("\n" + "="*60)
print(f"{'Scenario':25} | {'Strategy':>10} | {'SPY':>10} | {'Diff':>10}")
print("-"*60)
for r in results:
    s = r['Strategy'] * 100
    b = r['Benchmark'] * 100
    d = r['Outperformance'] * 100
    print(f"{r['Scenario']:25} | {s:>9.1f}% | {b:>9.1f}% | {d:>+9.1f}%")
print("="*60)
