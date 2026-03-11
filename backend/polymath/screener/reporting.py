# -*- coding: utf-8 -*-
import os
import glob
from datetime import datetime
import pandas as pd
import numpy as np

def generate_investment_point(row):
    points = []
    net = row.get('Net_Score', 0)
    news = row.get('News_Score', 0)
    fund = str(row.get('Fund_Txt', ''))
    s = row.get('Short_10d', 0)
    m = row.get('Mid_20d', 0)
    
    if net >= 15: points.append("메이저 세력 집중 매집")
    elif net >= 5: points.append("외국인/기관 수급 유입")
    
    if news >= 15: points.append("강력한 호재 발생")
    elif news >= 5: points.append("긍정적 뉴스 모멘텀")
    
    if s >= 80: points.append("단기 상승 탄력 폭발")
    elif m >= 80: points.append("견고한 중기 추세")
    elif s < 50 and m > 60: points.append("건전한 조정 후 반등 기대")
    
    if "고ROE" in fund: points.append("최상위 수익성(고ROE)")
    if "적자" in fund: points.append("턴어라운드(흑자전환) 기대")

    if not points: return "전반적인 지표 양호, 추세 관찰 필요"
    
    penalties = []
    if row.get('Stock_Regime_Penalty', 0) > 0:
        penalties.append(f"추세이탈(-{row['Stock_Regime_Penalty']:.0f})")
    
    if row.get('Uncertainty_Penalty', 0) > 5:
        penalties.append(f"불확실성(-{row['Uncertainty_Penalty']:.0f})")

    if row.get('CVaR_Penalty', 0) > 0:
        penalties.append(f"데이터불안정(-{row['CVaR_Penalty']:.0f})")
        
    base_msg = f" [감점: {', '.join(penalties)}]" if penalties else ""
    return " + ".join(points[:2]) + " 구간" + base_msg

def load_previous_picks(output_dir):
    files = glob.glob(os.path.join(output_dir, "SuperScreener_v34_ProAI_*.xlsx"))
    if not files: return {}
    files.sort(reverse=True)
    
    today_str = datetime.now().strftime("%Y%m%d")
    target_file = None
    for f in files:
        filename = os.path.basename(f)
        try:
            file_date = filename.split("_")[3]
            if file_date != today_str:
                target_file = f
                break
        except: continue
        
    if not target_file: target_file = files[0]
    
    prev_picks = {}
    try:
        xls = pd.ExcelFile(target_file)
        sheets = xls.sheet_names
        sheet_target = 'Top7_Picks'
        if sheet_target not in sheets and 'Watchlist_Top10' in sheets:
            sheet_target = 'Watchlist_Top10'
            
        if sheet_target in sheets:
            df_top = pd.read_excel(xls, sheet_name=sheet_target)
            for t in df_top['ticker'].tolist(): prev_picks[t] = "Top Pick"
            
        if 'All_Results' in sheets:
            df_all = pd.read_excel(xls, sheet_name='All_Results')
            for t in df_all['ticker'].tolist():
                if t not in prev_picks: prev_picks[t] = "In All_Results"
    except: pass
    return prev_picks

def generate_action_guide(df_hist):
    try:
        last_close = df_hist['Close'].iloc[-1]
        ma20 = df_hist['Close'].rolling(20).mean().iloc[-1]
        ma60 = df_hist['Close'].rolling(60).mean().iloc[-1]
        
        if last_close < ma20 and last_close < ma60: return "매도 (추세 이탈): 20/60일선 하회"
        elif last_close < ma20: return "비중 축소/관망 (단기 추세 훼손)"
        else: return "보유 (눌림목 가능성): 20일선 지지 중"
    except: return "판단 불가"

def check_system_health(output_dir):
    try:
        if not os.path.exists(output_dir): return {'status': 'PASS', 'est_dd': 0.0}
        files = glob.glob(os.path.join(output_dir, "SuperScreener_v34_ProAI_*.xlsx"))
        if not files: return {'status': 'PASS', 'est_dd': 0.0}
        
        files.sort(key=os.path.getmtime, reverse=True)
        latest = files[0]
        try:
            df_old = pd.read_excel(latest, sheet_name='Review_Old_Picks')
        except: return {'status': 'PASS', 'est_dd': 0.0}

        if df_old.empty or 'Current_Result' not in df_old.columns:
            return {'status': 'PASS', 'est_dd': 0.0}
            
        rets = []
        for val in df_old['Current_Result']:
            try:
                if isinstance(val, str):
                    val = val.replace('%', '').replace('+', '')
                rets.append(float(val) / 100.0)
            except: pass
            
        if not rets: return {'status': 'PASS', 'est_dd': 0.0}
        
        avg_ret = np.mean(rets)
        cum_ret = np.sum(rets)
        est_dd = min(0.0, cum_ret)
        
        status = 'PASS'
        if est_dd < -0.12: status = 'CRITICAL'
        elif est_dd < -0.08: status = 'WARN'
        elif avg_ret < -0.05: status = 'WARN'
        
        return {'status': status, 'est_dd': est_dd}
    except:
        return {'status': 'PASS', 'est_dd': 0.0}
