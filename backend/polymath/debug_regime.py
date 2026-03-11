import yfinance as yf
import pandas as pd
import sys
if sys.platform.startswith('win'):
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except: pass

def check_regime(df, name):
    print(f"[{name}] Rows: {len(df)}")
    if len(df) > 0:
        print(f"[{name}] Last Date: {df.index[-1]}")
        print(f"[{name}] Columns: {df.columns}")
        
    if len(df) < 200: 
        print(f"[{name}] FAIL: Less than 200 days.")
        return 0
    ma200 = df['Close'].rolling(200).mean().iloc[-1]
    curr = df['Close'].iloc[-1]
    
    if isinstance(curr, pd.Series): curr = curr.item()
    if isinstance(ma200, pd.Series): ma200 = ma200.item()
    
    res = 2 if curr < ma200 else 0
    print(f"[{name}] Price: {curr:.2f} | MA200: {ma200:.2f} | Result: {'Bear (2)' if res==2 else 'Bull (0)'}")
    return res

print("Downloading SPY...")
spy = yf.download("SPY", period="2y", progress=False, auto_adjust=True)
if isinstance(spy.columns, pd.MultiIndex): spy.columns = spy.columns.get_level_values(0)
check_regime(spy, "SPY")

print("\nDownloading ^KS11...")
ks = yf.download("^KS11", period="2y", progress=False, auto_adjust=True)
if isinstance(ks.columns, pd.MultiIndex): ks.columns = ks.columns.get_level_values(0)
check_regime(ks, "^KS11")
