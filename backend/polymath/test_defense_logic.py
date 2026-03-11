
import sys
import os
sys.path.append(os.getcwd())

from defense_momentum_trader import DefenseMomentumTrader
import pandas as pd

# Mock the trader to return negative scores
class MockDefenseTrader(DefenseMomentumTrader):
    def rank_safe_assets(self, is_kr: bool = False):
        # Return all assets with negative scores to simulate 2018
        return [
            {'ticker': 'TLT', 'name': 'Bond', 'type': 'bond', 'score': -10.0, 'momentum_20d': -0.05},
            {'ticker': 'GLD', 'name': 'Gold', 'type': 'commodity', 'score': -5.0, 'momentum_20d': -0.02},
            {'ticker': 'SHY', 'name': 'Cash', 'type': 'cash', 'score': -1.0, 'momentum_20d': -0.001}
        ]

def test_forced_cash_logic():
    trader = MockDefenseTrader()
    print("Testing 2018 Scenario (All Assets Negative)...")
    
    signal = trader.get_defense_signal()
    
    print(f"Mode: {signal['mode']}")
    print(f"Allocations: {signal['allocations']}")
    
    # Validation
    if signal['mode'] != 'defensive':
        print("FAIL: Mode should be defensive")
        return
        
    # Check if 100% allocated to Cash (SHY)
    cash_allocation = 0
    for ticker, name, weight in signal['allocations']:
        if ticker == 'SHY':
            cash_allocation = weight
            
    if cash_allocation >= 99.0:
        print(f"SUCCESS: Cash Allocation is {cash_allocation}% (Target: 100%)")
    else:
        print(f"FAIL: Cash Allocation is {cash_allocation}% (Target: 100%)")

if __name__ == "__main__":
    test_forced_cash_logic()
