import pandas as pd
import yfinance as yf
from datetime import datetime
from stress_test_2008 import StressTest2008CrisisSquad

def debug_consecutive_check():
    print("=== Debugging Crisis Squad Logic ===")
    
    # 1. Initialize Tester
    tester = StressTest2008CrisisSquad(
        ticker_pool=['TLT', 'GLD', 'SPY'],
        start_date=datetime(2008, 1, 1),
        end_date=datetime(2009, 1, 1)
    )
    
    # Check VIX Data
    print(f"VIX Data Loaded: {len(tester.vix_data) if tester.vix_data is not None else 'None'}")
    # if tester.vix_data is not None:
    #     print(f"VIX Sample: {tester.vix_data.head()}")
    #     print(f"VIX Index Type: {type(tester.vix_data.index)}")
    
    # 2. Force Check on specific Dates (2008 Crisis Peak)
    target_dates = [
        '2008-09-15', # Lehman
        '2008-10-10', # Panic
        '2008-11-20', # TLT Rally Start
        '2011-08-08'  # US Credit Downgrade (VIX spike)
    ]
    
    for date_str in target_dates:
        print(f"\n--- Checking Date: {date_str} ---")
        dt = pd.to_datetime(date_str)
        if tester.vix_data.index.tz is not None:
            if dt.tz is None:
                dt = dt.tz_localize(tester.vix_data.index.tz)
        
        vix = tester._get_vix_at_date(dt)
        print(f"VIX Level: {vix} (Threshold: 25.0)")
        
        # Mock Train Data
        try:
            tlt = yf.download('TLT', start='2002-07-30', end=date_str, progress=False, auto_adjust=True)
            if len(tlt) > 60:
                ret_20d = (tlt['Close'].iloc[-1] / tlt['Close'].iloc[-20]) - 1
                ret_60d = (tlt['Close'].iloc[-1] / tlt['Close'].iloc[-60]) - 1
                print(f"TLT 20d Return: {ret_20d.item()*100:.2f}%")
                print(f"TLT 60d Return: {ret_60d.item()*100:.2f}%")
                
                is_crisis = vix > 25
                should_buy = (is_crisis and ret_20d > 0)
                print(f"Decision: {'BUY (Fast Track)' if should_buy else 'WAIT'} (Crisis={is_crisis}, Momentum={ret_20d > 0})")
            else:
                print("TLT Data insufficient")
        except Exception as e:
            print(f"Error checking TLT: {e}")

if __name__ == "__main__":
    debug_consecutive_check()
