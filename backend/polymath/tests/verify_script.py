import pandas as pd
import glob
import os

def verify_output():
    # Find latest excel file
    files = glob.glob('screen_output/SuperScreener_v34_ProAI_*.xlsx') + glob.glob('SuperScreener_v34_ProAI_*.xlsx')
    if not files:
        print("[ERROR] No output file found.")
        return
    
    latest_file = max(files, key=os.path.getctime)
    print(f"Checking File: {latest_file}")
    
    try:
        # Check Top Picks
        df_top = pd.read_excel(latest_file, sheet_name='Top_Picks')
        print(f"\n[Top Picks] Count: {len(df_top)}")
        if not df_top.empty:
            if 'Reason' in df_top.columns:
                print(df_top[['Ticker', 'Reason', 'Grand_Score']].head())
            else:
                 print(df_top.head())
        
        # Check All Results (if exists) -> This is where dropped stocks go
        xls = pd.ExcelFile(latest_file)
        if 'All_Results' in xls.sheet_names:
            df_all = pd.read_excel(latest_file, sheet_name='All_Results')
            print(f"\n[All Results] Count: {len(df_all)}")
            
            if 'Reason' in df_all.columns:
                # Count specific drop reasons
                reasons = df_all['Reason'].astype(str)
                
                penny_cnt = reasons.str.contains('Penny Stock').sum()
                neg_3m_cnt = reasons.str.contains('Negative 3M').sum()
                neg_1y_cnt = reasons.str.contains('Negative 1Y').sum()
                calmar_cnt = reasons.str.contains('Calmar').sum()
                trend_cnt = reasons.str.contains('Trend').sum()
                
                print(f"\n[Drop Reason Stats]")
                print(f" - Penny Stock: {penny_cnt}")
                print(f" - Negative 3M Return: {neg_3m_cnt}")
                print(f" - Negative 1Y Return: {neg_1y_cnt}")
                print(f" - Low Calmar: {calmar_cnt}")
                print(f" - Weak Trend Persistence: {trend_cnt}")
                
                print("\n[Sample Drop Reasons]")
                print(df_all['Reason'].value_counts().head(10))
                
        else:
            print("\n[WARN] All_Results sheet not found.")

    except Exception as e:
        print(f"[ERROR] Verification Failed: {e}")

if __name__ == "__main__":
    verify_output()
