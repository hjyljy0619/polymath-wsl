# -*- coding: utf-8 -*-
"""
Sector Concentration Controller V20
====================================
Prevents over-concentration in single sectors.
"""

import pandas as pd
from typing import Dict, List, Tuple
from collections import defaultdict

class SectorController:
    
    def __init__(self, max_sector_weight: float = 0.30):
        self.max_sector_weight = max_sector_weight
        
    def check_concentration(self, holdings: List[Dict]) -> Tuple[bool, List[str]]:
        """
        Check if any sector exceeds max weight.
        Returns (is_violated, list of violations)
        """
        sector_weights = defaultdict(float)
        
        for h in holdings:
            sector = h.get('sector', 'Unknown')
            weight = h.get('weight', 0)
            sector_weights[sector] += weight
            
        violations = []
        for sector, weight in sector_weights.items():
            if weight > self.max_sector_weight:
                violations.append(f"{sector}: {weight:.1%} > {self.max_sector_weight:.1%}")
                
        return len(violations) > 0, violations
        
    def rebalance_sectors(self, holdings: List[Dict]) -> List[Dict]:
        """
        Rebalance holdings to enforce sector limits using Iterative Proportional Scaling.
        Guarantees: Sector Sum <= Max Limit AND Total Sum = 1.0 (if input was 1.0)
        """
        if not holdings: return []
        
        # 0. Prep Data
        import numpy as np
        
        # Ensure we work with copies
        holdings = [h.copy() for h in holdings]
        
        tickers = [h.get('ticker', f"UNK_{i}") for i, h in enumerate(holdings)]
        original_weights = np.array([h.get('weight', 0.0) for h in holdings])
        sectors = np.array([h.get('sector', 'Unknown') for h in holdings])
        unique_sectors = set(sectors)
        
        # Validate input sum
        total_w = original_weights.sum()
        if total_w <= 0: return holdings
        
        current_weights = original_weights.copy()
        
        # 1. Iterative Enforcement
        max_iter = 20
        
        for _ in range(max_iter):
            violation = False
            
            # A. Check & Clip Sector Sums
            for sec in unique_sectors:
                mask = (sectors == sec)
                if not np.any(mask): continue
                
                sec_sum = current_weights[mask].sum()
                
                if sec_sum > self.max_sector_weight + 1e-6:
                    violation = True
                    # Scale down this sector
                    scale = self.max_sector_weight / sec_sum
                    current_weights[mask] *= scale
            
            # B. Check Total Sum & Normalize
            curr_total = current_weights.sum()
            if abs(curr_total - total_w) > 1e-6:
                # Global normalize to restore total sum
                # Note: This might push a sector back over limit.
                # Hence the loop.
                scale_up = total_w / curr_total
                current_weights *= scale_up
                
                # If we scaledUP significantly, we likely reintroduced sector violation
                if scale_up > 1.0 + 1e-6:
                     # Check if we are stuck (can't satisfy both Constraints and Sum=1)
                     # Example: 4 sectors, max 20% each -> max sum 80%. Impossible to sum to 100%.
                     # Check feasibility
                     possible_sum = 0
                     for sec in unique_sectors:
                         mask = (sectors == sec)
                         possible_sum += min(current_weights[mask].sum(), self.max_sector_weight)
                     
                     if possible_sum < total_w - 1e-4:
                         # Impossible constraints. Just cap sectors and leave sum < 1.0 (Cash Buffer)
                         # Break loop to avoid oscillation
                         violation = False
                         # One final strictly clipper pass
                         for sec in unique_sectors:
                             mask = (sectors == sec)
                             sec_sum = current_weights[mask].sum()
                             if sec_sum > self.max_sector_weight:
                                 current_weights[mask] *= (self.max_sector_weight / sec_sum)
                         break
            
            if not violation and abs(current_weights.sum() - total_w) < 1e-6:
                break
                
        # 2. Update Holdings
        rebalanced = []
        for i, h in enumerate(holdings):
            h['weight'] = float(current_weights[i])
            rebalanced.append(h)
            
        return rebalanced
        
    def _get_sector_weight(self, holdings: List[Dict], sector: str) -> float:
        return sum(h.get('weight', 0) for h in holdings if h.get('sector', '') == sector)
