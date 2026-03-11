from unified_backtest import UnifiedBacktester

def run_2008_only():
    bt = UnifiedBacktester()
    scenarios = [
        ("2008 Financial Crisis", "2008-01-01", "2009-03-01"), 
    ]
    
    print("=== 2008 CHECK ===")
    for name, start, end in scenarios:
        res = bt.run_scenario(name, start, end)
        print(f"{res['Scenario']:<25} | {res['Strategy']*100:>9.1f}% | {res['Benchmark']*100:>9.1f}%")

if __name__ == "__main__":
    run_2008_only()
