import yfinance as yf
import pandas as pd
from datetime import datetime

print(f"Current System Time: {datetime.now()}")

tickers = ['SPY', 'AAPL', '005930.KS']
for t in tickers:
    print(f"\nScanning {t}...")
    try:
        # Same call as super_screener
        df = yf.download(t, period="1mo", progress=False, auto_adjust=True) 
        if df is None or df.empty:
            print("  -> No data")
            continue
        
        # Handle MultiIndex if present
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)
            
        last_date = df.index[-1]
        print(f"  -> Last Date: {last_date}")
        print(f"  -> Last Close: {df['Close'].iloc[-1]}")
    except Exception as e:
        print(f"  -> Error: {e}")
