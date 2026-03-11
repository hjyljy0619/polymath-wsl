import pandas as pd
import glob

# Find latest file in screen_output
files = glob.glob("screen_output/SuperScreener_v34_ProAI_*.xlsx")
if files:
    latest = max(files)
    print(f"Analyzing: {latest}\n")
    
    # Read sheets
    df_s = pd.read_excel(latest, sheet_name='Portfolio_Summary')
    df_t = pd.read_excel(latest, sheet_name='Top_Picks')
    
    print("=== Portfolio Summary (First 5 rows) ===")
    print(df_s.head(5).to_string())
    
    print("\n=== Top Picks Weight Analysis ===")
    cash_mask = df_t['ticker'].astype(str).str.contains('CASH|현금', case=False, na=False)
    stock_w = df_t.loc[~cash_mask, 'Weight'].sum()
    total_w = df_t['Weight'].sum()
    
    print(f"Stock Weight Sum: {stock_w:.2f}%")
    print(f"Total Weight Sum (incl CASH): {total_w:.2f}%")
    
    print("\n=== CASH Row in Top Picks ===")
    cash_rows = df_t[cash_mask][['ticker', 'Weight']]
    if not cash_rows.empty:
        print(cash_rows.to_string())
    else:
        print("No CASH row found!")
else:
    print("No Excel files found!")
