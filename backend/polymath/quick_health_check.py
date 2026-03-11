
import sys
if sys.platform.startswith('win'):
    sys.stdout.reconfigure(encoding='utf-8')

import os
import glob
import pandas as pd
import numpy as np
import yfinance as yf
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
OUTPUT_DIR = os.path.join(BASE_DIR, "screen_output")

def check_system_health():
    """
    Checks the performance of Top picks from files generated 3~15 days ago.
    Returns a dict with health stats and detailed winner/loser info.
    """
    print("\n[Self-Diagnosis] Checking recent AI performance...")
    
    files = glob.glob(os.path.join(OUTPUT_DIR, "SuperScreener_v34_ProAI_*.xlsx"))
    files.sort(reverse=True)
    
    if not files: 
        print("No output files found.")
        return None
    
    # Filter files from 3 to 15 days ago (Short-term Validation)
    target_files = []
    today = datetime.now()
    
    for f in files:
        try:
            fname = os.path.basename(f)
            # Filename format: SuperScreener_v34_ProAI_YYYYMMDD_HHMM.xlsx
            parts = fname.split("_")
            if len(parts) < 4: continue
            
            date_str = parts[3]
            f_date = datetime.strptime(date_str, "%Y%m%d")
            diff = (today - f_date).days
            
            # Debug print
            # print(f"Checking file: {fname} (Age: {diff} days)")
            
            if 3 <= diff <= 15: # Check results from 3 days ago to 2 weeks ago
                target_files.append(f)
                if len(target_files) >= 5: break 
        except Exception as e:
            # print(f"Error parse file {f}: {e}")
            continue
        
    if not target_files: 
        print("  - Not enough recent history (need files 3~15 days old). Skipping check.")
        print(f"  - Most recent file age: {(today - datetime.strptime(os.path.basename(files[0]).split('_')[3], '%Y%m%d')).days} days")
        return None

    total_acc = []
    total_ret = []
    performance_details = [] # List of (ticker, ret, date)
    
    print(f"  - Analyzing {len(target_files)} recent reports...")

    for f in target_files:
        try:
            fname = os.path.basename(f)
            date_str = fname.split("_")[3]
            f_date = datetime.strptime(date_str, "%Y%m%d")
            date_display = f_date.strftime("%m/%d")
            
            # [FIX] Sheet Name Compatibility (Top_Picks vs Top7_Picks)
            df = None
            try:
                df = pd.read_excel(f, sheet_name='Top_Picks')
            except:
                try:
                    df = pd.read_excel(f, sheet_name='Top7_Picks')
                except:
                    print(f"    [Warning] Skipping {fname}: 'Top_Picks' sheet not found.")
                    continue
            
            if df is None or df.empty: continue
            
            # Check only Top 5
            for t in df['ticker'].head(5).tolist():
                try:
                    # Get Price Change
                    # Fetching slightly more data to ensure we have the next day
                    df_p = yf.download(t, start=f_date, progress=False, auto_adjust=True)
                    if isinstance(df_p.columns, pd.MultiIndex): df_p.columns = df_p.columns.get_level_values(0)
                    
                    if len(df_p) < 2: continue 
                    
                    curr_price = df_p['Close'].iloc[-1].item()
                    start_price = df_p['Open'].iloc[1].item() # T+1 Open
                    
                    ret = (curr_price - start_price) / start_price
                    total_ret.append(ret)
                    total_acc.append(1 if ret > 0 else 0)
                    total_acc.append(1 if ret > 0 else 0)
                    performance_details.append((t, ret, date_display))
                except Exception as e_inner:
                    # print(f"      Data fetch failed for {t}: {e_inner}") 
                    pass
        except Exception as e_outer:
            print(f"    [Error] Processing {fname} failed: {e_outer}")
        
    if not total_ret: 
        print("No valid return data found.")
        return None
    
    win_rate = (sum(total_acc) / len(total_acc)) * 100
    avg_ret = (sum(total_ret) / len(total_ret)) * 100
    
    print(f"  - Recent Accuracy: {win_rate:.1f}% | Avg Return: {avg_ret:.1f}%")
    
    # Sort details
    performance_details.sort(key=lambda x: x[1], reverse=True)
    
    return {
        "status": "Check",
        "win_rate": win_rate,
        "avg_ret": avg_ret,
        "top_wins": performance_details[:5], # Show Top 5
        "worst_losses": performance_details[-5:] # Show Worst 5
    }

if __name__ == "__main__":
    report = check_system_health()
    if report:
        print("\n" + "="*50)
        print("📢 [상세 성과 분석 리포트]")
        print("="*50)
        print(f"총 분석 종목 수: {len(report['top_wins']) + len(report['worst_losses'])}개 (샘플)") # Rough count
        print(f"평균 수익률: {report['avg_ret']:.2f}%")
        print(f"승률: {report['win_rate']:.1f}%")
        print("-" * 50)
        
        print("\n👍 [효자 종목 Top 5] (수익 견인)")
        for t, r, d in report['top_wins']:
            print(f"   {d} 추천 | {t:<8} : +{r*100:.1f}%")
            
        print("\n👎 [손실 종목 Worst 5] (평균 하락 주범)")
        for t, r, d in report['worst_losses']:
            print(f"   {d} 추천 | {t:<8} : {r*100:.1f}%")
        print("="*50)
