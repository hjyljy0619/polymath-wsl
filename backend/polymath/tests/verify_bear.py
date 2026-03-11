from unified_backtest import UnifiedBacktester

def run_bear_scenarios():
    bt = UnifiedBacktester()
    # Bear Markets Only
    scenarios = [
        ("2008 Financial Crisis", "2008-01-01", "2009-03-01"), 
        ("2022 Inflation Bear", "2022-01-01", "2022-12-31"),
    ]
    
    results = []
    print("=== BEAR MARKET TEST ===")
    for name, start, end in scenarios:
        res = bt.run_scenario(name, start, end)
        results.append(res)
        
    print("\n" + "="*80)
    print(f"{'Scenario':<25} | {'Strategy':>10} | {'Benchmark':>10} | {'Diff':>10}")
    print("-" * 80)
    for r in results:
        print(f"{r['Scenario']:<25} | {r['Strategy']*100:>9.1f}% | {r['Benchmark']*100:>9.1f}% | {r['Outperformance']*100:>9.1f}%")
        
if __name__ == "__main__":
    run_bear_scenarios()
