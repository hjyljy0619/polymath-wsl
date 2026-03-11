import pandas as pd
import os

# Find the latest screener file
output_dir = r"C:\Polymath\backend\polymath\screen_output"
files = [f for f in os.listdir(output_dir) if f.startswith("SuperScreener_v34_ProAI_2026") and f.endswith(".xlsx")]
files.sort(reverse=True)

if not files:
    print("No screener file found.")
    exit(1)

latest_file = os.path.join(output_dir, files[0])
print(f"Checking file: {latest_file}")

try:
    df = pd.read_excel(latest_file, sheet_name='All_Results')
    
    # Check for [TICKER_REMOVED]
    if 'ticker' in df.columns:
        invalid_mask = df['ticker'].astype(str).str.contains("REMOVED", case=False)
        invalid_tickers = df[invalid_mask]['ticker'].tolist()
        
        if invalid_tickers:
            print(f"[FAIL] Found {len(invalid_tickers)} invalid tickers: {invalid_tickers[:5]}...")
        else:
            print(f"[PASS] No invalid tickers found. Total rows: {len(df)}")
            print(f"Sample tickers: {df['ticker'].head().tolist()}")
    else:
        print("[FAIL] 'ticker' column not found in All_Results sheet.")

except Exception as e:
    print(f"[ERROR] Verification failed: {e}")
