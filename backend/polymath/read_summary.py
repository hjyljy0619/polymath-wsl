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
    file_path = files[0]
    print(f"Auto-selected latest file: {os.path.basename(file_path)}")
else:
    file_path = "d:/temp/v34/screen_output/SuperScreener_v34_ProAI_20251217_1009.xlsx" # Fallback
    print("Warning: No recent file found, using fallback.")

try:
    with open("d:/temp/v34/summary_dump.txt", "w", encoding="utf-8") as f:
        f.write(f"Reading {file_path}...\n")
        # Read Portfolio_Summary sheet
        df = pd.read_excel(file_path, sheet_name='Portfolio_Summary')
        f.write("\n=== Portfolio_Summary Content ===\n")
        f.write(df.to_string())
        
        # Also read Top7_Picks to cross-reference
        f.write("\n\n=== Top Picks (for context) ===\n")
        try:
            # [FIX] Standardized Sheet Name
            df_top = pd.read_excel(file_path, sheet_name='Top_Picks') 
            
            # [FIX] Dynamic Column Selection (Safety for Missing Columns like 'Regime')
            desired_cols = ['ticker', 'Weight', 'Total_Score', 'Regime', 'Reason']
            existing_cols = [c for c in desired_cols if c in df_top.columns]
            
            f.write(df_top[existing_cols].to_string())
        except Exception as e:
            f.write(f"Could not read Top_Picks: {e}")

        try:
            df_near = pd.read_excel(file_path, sheet_name='Near_Misses')
            f.write(f"\n\n=== Near Misses (Top 5) ===\n")
            f.write(df_near.head(5).to_string(index=False))
        except Exception:
            f.write("\n\n(No 'Near_Misses' sheet found or empty)\n")

except Exception as e:
    with open("d:/temp/v34/summary_dump.txt", "w", encoding="utf-8") as f:
        f.write(f"Error reading file: {e}")

