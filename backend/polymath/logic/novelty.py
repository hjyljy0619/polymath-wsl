import json
import logging
from typing import List, Dict, Any, Optional
from pathlib import Path
from datetime import datetime, timedelta
import difflib

# Default Path
INSIGHTS_DB_PATH = Path("c:/Polymath/backend/data/past_insights.json")

class NoveltyGate:
    def __init__(self, db_path: Path = INSIGHTS_DB_PATH):
        self.db_path = db_path
        self.insights: List[Dict[str, Any]] = []
        self._load_insights()
        
    def _load_insights(self):
        if not self.db_path.exists():
            self.insights = []
            return
            
        try:
            with open(self.db_path, "r", encoding="utf-8") as f:
                self.insights = json.load(f)
                
            # Filter out very old insights (e.g., > 30 days) to keep check fast?
            # For now, keep all, but valid limit might be needed later.
            cutoff = datetime.now() - timedelta(days=30)
            # Simple date parsing assumed, or just skip filtering for mvp
            
        except Exception as e:
            logging.error(f"[NoveltyGate] Failed to load insights: {e}")
            self.insights = []

    def save_insight(self, insight_data: Dict[str, Any]):
        """
        Saves a new validated insight to the DB.
        Structure:
        {
            "id": "uuid",
            "timestamp": "iso",
            "hypothesis": "str",
            "disciplines": ["str"]
        }
        """
        if not self.db_path.parent.exists():
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
            
        entry = {
            "timestamp": datetime.now().isoformat(),
            "hypothesis": insight_data.get("hypothesis", ""),
            "disciplines": insight_data.get("disciplines", []),
            "falsify": insight_data.get("falsify", "")
        }
        self.insights.append(entry)
        
        try:
            with open(self.db_path, "w", encoding="utf-8") as f:
                json.dump(self.insights, f, ensure_ascii=False, indent=2)
        except Exception as e:
            logging.error(f"[NoveltyGate] Failed to save insight: {e}")

    def is_novel(self, new_hypothesis: str, threshold: float = 0.6) -> bool:
        """
        Checks if the new hypothesis is sufficiently different from past ones.
        Returns True if new (novel), False if similar exists.
        Using SequenceMatcher ratio.
        """
        if not new_hypothesis:
            return False
            
        # Check against last N entries for speed
        recent_insights = self.insights[-50:] 
        
        for past in recent_insights:
            past_hyp = past.get("hypothesis", "")
            if not past_hyp:
                continue
                
            similarity = difflib.SequenceMatcher(None, new_hypothesis, past_hyp).ratio()
            if similarity > threshold:
                logging.info(f"[NoveltyGate] Too similar ({similarity:.2f}) to: {past_hyp[:50]}...")
                return False
                
        return True

# Global Instance
_novelty_gate = NoveltyGate()

def check_novelty(hypothesis: str) -> bool:
    return _novelty_gate.is_novel(hypothesis)

def register_insight(hypothesis: str, disciplines: List[str] = None, falsify: str = None):
    _novelty_gate.save_insight({
        "hypothesis": hypothesis, 
        "disciplines": disciplines or [],
        "falsify": falsify
    })
