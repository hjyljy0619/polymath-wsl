# -*- coding: utf-8 -*-
"""
StressTestAgent (The Verifier)
==============================
"Simulate Shocks"
Checks if candidates can survive a sudden market shock.
"""

from typing import List, Dict
import pandas as pd
import numpy as np

class StressTestAgent:
    def __init__(self):
        self.shock_scenario = -0.10 # -10% Market Drop
        self.max_loss_limit = -0.15 # Max acceptable individual loss
        
    def run_tests(self, candidates: List[Dict], market_vol: float) -> Dict[str, List[str]]:
        """
        Run stress tests on candidates.
        Args:
            candidates: List of candidate dicts (must have 'beta' or 'volatility' or 'close')
        """
        survivors = []
        failures = []
        
        for cand in candidates:
            # Mock Logic for MVP:
            # Estimate Drop = Beta * Shock (if beta avail)
            # Or use Volatility proxy (Drop = 2 * Vol)
            # Default to Volatility Check
            
            ticker = cand.get('ticker', 'Unknown')
            vol = cand.get('volatility', market_vol) # Annualized Vol
            
            # Scenario: 3-sigma event
            estimated_drop = -(vol / np.sqrt(252)) * 3 # 3-sigma daily move
            
            # Or use explicit shock input
            # If Beta available
            beta = cand.get('beta', 1.0)
            shock_impact = self.shock_scenario * beta
            
            # Check survival
            # Survival condition: Impact not exceeding Max Loss Limit
            if shock_impact < self.max_loss_limit:
                 failures.append(ticker) # Failed
            else:
                 survivors.append(ticker)
                 
        return {"survivors": survivors, "failures": failures}
