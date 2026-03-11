import sys
import unittest
from unittest.mock import MagicMock
import pandas as pd

# Mocking the dependency to avoid needing actual yfinance network calls
sys.modules["yfinance"] = MagicMock()

# Import the class to test
# We need to hack sys.path or just import if in same dir. 
# Assuming we run this from backend folder
import os
sys.path.append(os.getcwd())

from polymath.ai_deep_dive import StockDataBundle

def test_fix():
    print("Verifying Fix for Calendar Type Safety...")
    
    import yfinance as yf
    
    # Test Case 1: Dictionary (The reported issue)
    print("\n[Case 1] Testing with Dictionary...")
    mock_ticker_dict = MagicMock()
    mock_ticker_dict.calendar = {"Earnings Date": ["2026-02-01"]}
    yf.Ticker.return_value = mock_ticker_dict
    
    bundle = StockDataBundle()
    try:
        events = bundle._collect_events("TEST_DICT")
        print("Result:", events)
        if events.get('earnings_date') == "2026-02-01":
            print("SUCCESS: Dictionary handled correctly.")
        else:
            print("FAILED: Incorrect earnings date for dictionary.")
    except Exception as e:
        print(f"FAILED: Crash with dictionary: {e}")

    # Test Case 2: DataFrame (Standard yfinance)
    print("\n[Case 2] Testing with DataFrame...")
    mock_ticker_df = MagicMock()
    df = pd.DataFrame([datetime(2026, 3, 15)], index=["Earnings Date"], columns=[0])
    mock_ticker_df.calendar = df
    yf.Ticker.return_value = mock_ticker_df
    
    try:
        events = bundle._collect_events("TEST_DF")
        print("Result:", events)
        if "2026-03-15" in str(events.get('earnings_date')):
             print("SUCCESS: DataFrame handled correctly.")
        else:
             print("FAILED: Incorrect earnings date for DataFrame.")
    except Exception as e:
        print(f"FAILED: Crash with DataFrame: {e}")

if __name__ == "__main__":
    from datetime import datetime
    test_fix()
