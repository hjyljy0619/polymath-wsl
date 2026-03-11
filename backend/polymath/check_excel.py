import pandas as pd
import sys
if sys.platform.startswith('win'):
    sys.stdout.reconfigure(encoding='utf-8')

import os

import glob

# [FIX] Auto-detect latest file
output_dir = "d:/temp/v34/screen_output"
files = glob.glob(os.path.join(output_dir, "SuperScreener_v34_ProAI_*.xlsx"))
if files:
    files.sort(reverse=True)
    path = files[0]
    print(f"Auto-selected latest file: {os.path.basename(path)}")
else:
    print("No output file found.")
    sys.exit()

print(f"Checking {path}...")
try:
    df = pd.read_excel(path, sheet_name='Top_Picks')
    print("Columns:", df.columns.tolist())
    
    # Check Criteria
    print("\n[Verification] Checking Stage 2 Criteria (Vol 15~50%, Ret > 3.5%)...")
    
    if 'ann_vol' in df.columns and 'pred_ret' in df.columns:
        for idx, row in df.iterrows():
            t = row['ticker']
            vol = row['ann_vol']
            ret = row['pred_ret']
            
            vol_pass = 0.15 <= vol <= 0.50
            ret_pass = ret >= 0.035
            
            status = "PASS" if (vol_pass and ret_pass) else "FAIL"
            print(f"[{status}] {t}: Vol={vol*100:.1f}% (15~50), Ret={ret*100:.1f}% (>3.5)")
    else:
        print("Required columns (ann_vol, pred_ret) missing in Top_Picks.")
        print(df.head())

except Exception as e:
    print(f"Error: {e}")
