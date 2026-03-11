import os
from typing import List, Dict, Any, Optional

class EmergenceOrchestrator:
    """
    V12: Multi-market Emergence Orchestrator.
    Manages the daily loop and KR+US ideation logic.
    Decoupled from Maestro to prevent monolithic bloat.
    """
    
    def __init__(self, emergence_pipeline):
        self.emergence = emergence_pipeline

    def run_daily_emergence(self, markets: List[str] = None) -> List[Dict[str, Any]]:
        """
        [V12] Refactored Daily Loop.
        Orchestrates parallel or sequential ideation across specified markets.
        """
        if not markets:
            m_env = os.getenv("DAILY_IDEA_MARKETS", "KR,US")
            markets = [m.strip() for m in m_env.split(",") if m.strip()]
        
        print(f"[Orchestrator] Starting Daily Emergence for {markets}")
        results = []
        for mkt in markets:
            prompt = f"[{mkt} 시장 특화] 오늘의 창발적이고 구체적인 자산/투자 아이디어를 제안해줘."
            try:
                # Calls the underlying v35 pipeline
                res = self.emergence.generate(prompt, custom_ctx={"target_market": mkt})
                results.append({"market": mkt, "output": res})
            except Exception as e:
                print(f"[Orchestrator] Failed for {mkt}: {e}")
                
        return results
