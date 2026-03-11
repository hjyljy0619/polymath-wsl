import os
import glob
import pandas as pd
import datetime
import uuid
import json
from pathlib import Path
from typing import List, Optional, Dict, Any

# Internal imports
try:
    from ..contracts import IdeaCard, EvidenceItem, EvidenceBundle
    from ..gates_v35 import IdeaCardV1 # Ensure compatibility with V35 Schema
except ImportError:
    # Fallback for standalone testing or circular import avoidance
    pass

class ScreenerAdapter:
    """
    Adapter to convert v34 Screener (Excel) results into v35 IdeaCard objects.
    Enables 'Systematic Ideas' to be treated identically to 'Emergent Ideas' in the pipeline.
    """
    
    def __init__(self, backend_root: str = None):
        # 1. Check Env Var first (User Recommendation)
        env_path = os.getenv("V34_OUTPUT_DIR") or os.getenv("POLYMATH_V34_OUTPUT_DIR")
        if env_path and os.path.exists(env_path):
            self.output_dir = env_path
            print(f"[Adapter] Using configured V34 Output Dir: {self.output_dir}")
        else:
            # 2. Infer backend root from this file location
            if not backend_root:
                backend_root = str(Path(__file__).parent.parent.parent.absolute())
            self.output_dir = os.path.join(backend_root, "polymath", "screen_output")
            print(f"[Adapter] Using default V34 Output Dir: {self.output_dir}")
        
    def get_latest_screener_file(self) -> Optional[str]:
        """Find the most recent SuperScreener output."""
        pattern = os.path.join(self.output_dir, "SuperScreener_v34_ProAI_*.xlsx")
        files = glob.glob(pattern)
        if not files:
            return None
        return max(files, key=os.path.getmtime)
        
    def fetch_top_picks_as_cards(self, limit: int = 3) -> List[Dict[str, Any]]:
        """
        Loads top picks from the latest report and converts them to IdeaCard DICTIONARIES.
        Returning dicts is safer for JSON serialization/transport.
        """
        target_file = self.get_latest_screener_file()
        if not target_file:
            print("[Adapter] No screener output found.")
            return []
            
        print(f"[Adapter] Loading from: {os.path.basename(target_file)}")
        cards = []
        
        try:
            # Prefer AI_Report for rich text, fallback to Top_Picks
            xls = pd.ExcelFile(target_file)
            sheet_name = 'Top_Picks'
            if 'AI_Report' in xls.sheet_names:
                sheet_name = 'AI_Report'
            
            df = pd.read_excel(target_file, sheet_name=sheet_name)
            if df.empty:
                return []
                
            # Sort by Score if available
            if 'Score' in df.columns:
                df = df.sort_values(by='Score', ascending=False)
                
            candidates = df.head(limit).to_dict('records')
            
            for row in candidates:
                card = self._map_row_to_card(row, sheet_name)
                if card:
                    cards.append(card)
                    
        except Exception as e:
            print(f"[Adapter] Conversion failed: {e}")
            import traceback
            traceback.print_exc()
            
        return cards

    def _map_row_to_card(self, row: dict, source_sheet: str) -> Dict[str, Any]:
        """Map a single Dataframe row to IdeaCard schema."""
        try:
            ticker = row.get('Ticker') or row.get('ticker')
            if not ticker: return None
            
            # 1. Base Metadata [V7]
            try:
                from ..v34_market_mapper import map_ticker_to_market
            except Exception:
                import re as _re
                def map_ticker_to_market(t: str) -> str:
                    t = (t or "").strip()
                    if t.endswith((".KS", ".KQ")):
                        return "KR"
                    # common Korea numeric tickers with suffix removed by some pipelines
                    if _re.match(r"^\d{6}$", t):
                        return "KR"
                    return "US"

            market = map_ticker_to_market(ticker)
            card_id = f"v34_{ticker}_{datetime.datetime.now().strftime('%Y%m%d')}"
            title = f"Systematic Alpha: {ticker} ({market})"
            
            # 2. Thesis extraction
            if source_sheet == 'AI_Report':
                thesis = row.get('Thesis', '')
                full_report = row.get('Full_Report', '')
                confidence = row.get('Confidence', 0.8)
                score = row.get('Score', 80)
            else:
                # Fallback to simple fields
                thesis = row.get('Investment_Point', 'High Momentum & Value')
                full_report = f"Detected by v34 Algorithm. Score: {row.get('Total_Score', 'N/A')}"
                confidence = 0.7
                score = row.get('Total_Score', 70)
            
            # 3. Construct Mechanism (Simulated)
            mechanism = {
                "drivers": ["Quantitative Signal", "Market Regime Match"],
                "transmission": ["Multi-Factor Scoring", "Smart Beta Exposure"],
                "signals": [f"Score: {score}", f"Confidence: {confidence}", f"Market: {market}"]
            }
            
            # 4. Construct Action Plan
            action_plan = {
                "steps": [
                    {"step": "Entry Analysis", "how": f"Review technical support for {ticker}", "time_estimate": "Intraday"},
                    {"step": "Execution", "how": "Buy Limit at VWAP", "time_estimate": "1 Hour"},
                    {"step": "Monitoring", "how": "Track relative strength vs SPY", "time_estimate": "Ongoing"}
                ]
            }
            
            # 5. Risk Plan
            risk_plan = {
                "max_loss": "5% Trailing Stop",
                "invalidation_conditions": ["Regime Score drops below 50", "Earnings Miss"],
                "risks": [str(row.get('Risks', 'General Market Risk'))]
            }
            
            
            # 4.5) Downgrade low-quality / watchlist candidates
            reason = str(row.get('Reason', '') or row.get('reason',''))
            investment_point = str(row.get('Investment_Point', '') or row.get('investment_point','') or thesis)
            low_quality = (float(score) <= 0) or ("watchlist" in investment_point.lower()) or ("low volume" in reason.lower())
            status = "APPROVED"
            if low_quality:
                status = "ABSTAIN"
                title = f"Watchlist (No-Trade): {ticker} ({market})"
            return {
                "id": card_id,
                "type": "systematic_opportunity",
                "title": title,
                "author": "Polymath v34 Screener",
                "status": status,
                "created_at": datetime.datetime.now().isoformat(),
                "investment_thesis": thesis,
                "mechanism": mechanism,
                "action_plan": action_plan,
                "risk_plan": risk_plan,
                "full_text": full_report,
                "evidence": [ # Add quantitative evidence
                    {"id": "score", "content": f"Algo Score: {score}", "type": "metric"},
                    {"id": "reason", "content": f"Reason: {reason}", "type": "note"},
                    {"id": "sheet", "content": f"Sheet: {source_sheet}", "type": "note"},
                    {"id": "file", "content": "Source: SuperScreener Excel", "type": "reference"}
                ]
            }
            
        except Exception as e:
            print(f"[Adapter] Mapping error for {row}: {e}")
            return None

    def get_snapshot(self) -> Dict[str, Any]:
        """
        [MVP 1-1] V34 Snapshot Data Contract
        Returns:
            {
                "file": "...",
                "generated_ts": "...",
                "top_picks": [ ... ]
            }
        """
        target_file = self.get_latest_screener_file()
        if not target_file: return {}
        
        try:
            ts_str = os.path.basename(target_file).replace("SuperScreener_v34_ProAI_", "").replace(".xlsx", "")
            
            # Read Raw Top Picks
            df = pd.read_excel(target_file, sheet_name='Top_Picks')
            records = df.head(10).to_dict('records') # Capture top 10 raw
            
            # Clean NaNs for JSON safety
            clean_records = []
            for r in records:
                clean_r = {k: v for k, v in r.items() if pd.notna(v)}
                clean_records.append(clean_r)

            return {
                "file": str(target_file),
                "generated_ts": ts_str,
                "top_picks": clean_records
            }
        except Exception as e:
            print(f"[Adapter] Snapshot error: {e}")
            return {}

# Test (Preserved)
if __name__ == "__main__":
    adapter = ScreenerAdapter()
    print("Cards:", len(adapter.fetch_top_picks_as_cards()))
    print("Snapshot:", adapter.get_snapshot().keys())
