# -*- coding: utf-8 -*-
"""
AI Analyst Runner
=================
스크리닝 결과를 기반으로 심층 분석(AI Deep Dive)을 수행하고 리포트를 생성합니다.
"""
import os
import glob
import pandas as pd
from datetime import datetime

try:
    # Package import path (used by backend service flow)
    from polymath.ai_deep_dive import AIDeepDiveAnalyzer, StockDataBundle, DeepDiveReporter
except Exception:
    # Script-local import path (used when running this file directly)
    from ai_deep_dive import AIDeepDiveAnalyzer, StockDataBundle, DeepDiveReporter

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SCREEN_OUTPUT_DIR = os.path.join(BASE_DIR, "screen_output")

def get_latest_output_file():
    files = glob.glob(os.path.join(SCREEN_OUTPUT_DIR, "SuperScreener_v34_ProAI_*.xlsx"))
    if not files:
        return None
    # Sort by modification time
    return max(files, key=os.path.getmtime)

def run_ai_analysis():
    print("=" * 60)
    print(" [AI Analyst] Starting Deep Dive Analysis...")
    print("=" * 60)

    # 1. Load Latest Result
    target_file = get_latest_output_file()
    if not target_file:
        print("[Error] No screener output found.")
        return

    print(f" [Target] {os.path.basename(target_file)}")
    
    try:
        df = pd.read_excel(target_file, sheet_name='Top_Picks')
        if df.empty or 'ticker' not in df.columns:
            print("[Info] No Top Picks to analyze.")
            return
            
        # Filter CASH
        candidates = df[df['ticker'] != 'CASH']['ticker'].tolist()
        candidates = candidates[:5] # Limit to Top 5
        print(f" [Candidates] {candidates}")
        
    except Exception as e:
        print(f"[Error] Failed to read Excel: {e}")
        return

    # 2. Initialize Engines
    analyzer = AIDeepDiveAnalyzer() # Will use Mock if no key
    data_bundle = StockDataBundle()
    reporter = DeepDiveReporter(output_dir=SCREEN_OUTPUT_DIR)
    
    results = []
    
    # 3. Analyze Each Stock
    for ticker in candidates:
        print(f"   >> Analyzing {ticker}...")
        try:
            # Collect Data
            # Note: We pass minimal screener context. Ideal would be passing full row data.
            screener_ctx = df[df['ticker'] == ticker].iloc[0].to_dict()
            bundle = data_bundle.collect(ticker, screener_data=screener_ctx)
            
            # Analyze
            result = analyzer.analyze(bundle)
            results.append(result)
            print(f"      [Done] Score: {result.score}, Confidence: {result.confidence:.2f}")
            
        except Exception as e:
            print(f"      [Fail] {e}")

    if not results:
        print("[Info] No analysis results generated.")
        return

    # 4. Generate Reports
    print("\n [Reporting] Generating Output...")
    
    # Synthesize Top Pick
    top_pick_reason = analyzer.synthesize_top_pick(results)
    
    # Save standard reports
    paths = reporter.generate_report(results)
    
    # 5. Append to Original Excel (New Sheet)
    try:
        with pd.ExcelWriter(target_file, engine='openpyxl', mode='a', if_sheet_exists='replace') as writer:
            # Convert results to DataFrame
            report_data = []
            for r in results:
                report_data.append({
                    'Ticker': r.ticker,
                    'Thesis': r.thesis,
                    'Catalysts': ", ".join([c.event for c in r.catalysts]),
                    'Risks': ", ".join([risk.description for risk in r.risks]),
                    'Valuation': r.valuation.verdict,
                    'Timing': r.timing + f" ({r.timing_reason})",
                    'Score': r.score,
                    'Confidence': r.confidence,
                    'Full_Report': r.full_report  # [NEW] Detailed Gemini Analysis
                })
            
            df_report = pd.DataFrame(report_data)
            df_report.to_excel(writer, sheet_name='AI_Report', index=False)
            
            # Save Synthesis Note
            df_synth = pd.DataFrame([{'One_Pick_Analysis': top_pick_reason}])
            df_synth.to_excel(writer, sheet_name='AI_One_Pick', index=False)
            
            # [P1-2] AI_Checklist 시트 - 체크리스트 신호 저장
            checklist_data = []
            for r in results:
                signals = getattr(r, 'checklist_signals', {})
                row = {'Ticker': r.ticker}
                for key, val in signals.items():
                    if isinstance(val, dict):
                        row[f'{key}_score'] = val.get('score', 0)
                        row[f'{key}_basis'] = val.get('basis', '')[:100]  # 최대 100자
                        row[f'{key}_conf'] = val.get('confidence', 0)
                    else:
                        row[key] = val
                checklist_data.append(row)
            
            if checklist_data:
                df_checklist = pd.DataFrame(checklist_data)
                df_checklist.to_excel(writer, sheet_name='AI_Checklist', index=False)
            
            # [P1-2] AI_Audit 시트 - 감사 정보 저장
            audit_data = []
            for r in results:
                audit_data.append({
                    'Ticker': r.ticker,
                    'Analysis_Date': r.analysis_date,
                    'Score': r.score,
                    'Confidence': r.confidence,
                    'Abstain': r.abstain,
                    'Abstain_Reason': r.abstain_reason,
                    'Is_Fallback': getattr(r, 'is_fallback', False),
                    'Data_Hash': getattr(r, 'data_hash', ''),
                    'Sources': ', '.join(r.sources) if r.sources else '',
                    'Screener_Rank': r.screener_rank,
                    'Screener_Score': r.screener_score
                })
            
            if audit_data:
                df_audit = pd.DataFrame(audit_data)
                df_audit.to_excel(writer, sheet_name='AI_Audit', index=False)
            
        print(f" [Success] AI Report appended to {os.path.basename(target_file)}")
        print(f"   - AI_Report: {len(report_data)} rows")
        print(f"   - AI_Checklist: {len(checklist_data)} rows")
        print(f"   - AI_Audit: {len(audit_data)} rows")
        print("\n" + "="*60)
        print(" [AI One Pick Recommendation]")
        print("="*60)
        print(top_pick_reason)
        print("="*60)
        
    except Exception as e:
        print(f"[Error] Failed to append report: {e}")

if __name__ == "__main__":
    run_ai_analysis()
