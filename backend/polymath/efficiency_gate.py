# -*- coding: utf-8 -*-
"""
Efficiency Gate V1
==================
Multi-Horizon Efficiency Filter + Large-Cap Leadership Bonus.

Purpose:
1. Remove "찌질 종목" (slow gainers with poor efficiency)
2. Bonus for market leaders / large caps

Rules:
- Multi-horizon check: Pass 2 of 3 horizons (5/20/60 days)
- Efficiency ratio: Expected Return / Volatility >= threshold
- Cost efficiency: Expected Return / Expected Cost >= threshold
- Large-cap bonus: Reduced thresholds for leaders

Reference: User Blueprint Section 3
"""

import numpy as np
import pandas as pd
from typing import Dict, List, Tuple, Optional, Any
from dataclasses import dataclass

@dataclass
class EfficiencyConfig:
    """Efficiency gate configuration."""
    
    # Multi-horizon thresholds (minimum expected return)
    horizon_thresholds: Dict[int, float] = None  # {5: 0.01, 20: 0.03, 60: 0.08}
    min_horizons_pass: int = 2  # Must pass at least 2 of 3
    
    # Efficiency ratios
    min_ir: float = 0.5         # Minimum Information Ratio (Return / Volatility)
    min_cost_efficiency: float = 3.0  # Minimum Return / Cost ratio
    
    # Large-cap / Leader bonus
    leader_threshold_multiplier: float = 0.7  # Leaders get 70% of normal threshold
    leader_score_bonus: int = 10              # Bonus points for leaders
    
    # Market cap thresholds (in local currency)
    large_cap_threshold_krw: float = 10_000_000_000_000  # 10조 KRW
    large_cap_threshold_usd: float = 50_000_000_000      # 50B USD
    
    def __post_init__(self):
        if self.horizon_thresholds is None:
            self.horizon_thresholds = {
                5: 0.01,   # 1% in 5 days
                20: 0.03,  # 3% in 20 days
                60: 0.08   # 8% in 60 days
            }


class EfficiencyGate:
    """
    Production-grade efficiency filter.
    """
    
    def __init__(self, config: EfficiencyConfig = None):
        self.config = config or EfficiencyConfig()
        
    def check(self, 
              ticker: str,
              expected_returns: Dict[int, float],  # {5: 0.02, 20: 0.05, 60: 0.10}
              volatility: float,
              expected_cost: float = 0.001,
              market_cap: float = 0,
              is_sector_leader: bool = False,
              is_kr: bool = False) -> Dict[str, Any]:
        """
        Check if stock passes efficiency gate.
        
        Args:
            ticker: Stock ticker
            expected_returns: Expected returns per horizon {5: 0.02, 20: 0.05, ...}
            volatility: Annualized volatility
            expected_cost: Expected trading cost (one-way)
            market_cap: Market capitalization
            is_sector_leader: Is this stock a sector leader?
            is_kr: Is this a Korean stock?
            
        Returns:
            Dict with pass/fail, reasons, and bonus
        """
        result = {
            'ticker': ticker,
            'passed': False,
            'is_leader': False,
            'bonus': 0,
            'checks': {},
            'reasons': []
        }
        
        # 1. Determine if this is a "leader" (large-cap or sector leader)
        if is_kr:
            is_large_cap = market_cap >= self.config.large_cap_threshold_krw
        else:
            is_large_cap = market_cap >= self.config.large_cap_threshold_usd
        
        is_leader = is_large_cap or is_sector_leader
        result['is_leader'] = is_leader
        
        # Apply threshold multiplier for leaders
        threshold_mult = self.config.leader_threshold_multiplier if is_leader else 1.0
        
        # 2. Multi-horizon check
        horizons_passed = 0
        horizon_details = {}
        
        for horizon, threshold in self.config.horizon_thresholds.items():
            exp_ret = expected_returns.get(horizon, 0)
            adjusted_threshold = threshold * threshold_mult
            
            passed = exp_ret >= adjusted_threshold
            horizons_passed += 1 if passed else 0
            
            horizon_details[horizon] = {
                'expected_return': exp_ret,
                'threshold': adjusted_threshold,
                'passed': passed
            }
        
        result['checks']['horizons'] = horizon_details
        result['checks']['horizons_passed'] = horizons_passed
        
        multi_horizon_pass = horizons_passed >= self.config.min_horizons_pass
        
        if not multi_horizon_pass:
            result['reasons'].append(f"Multi-horizon: {horizons_passed}/{self.config.min_horizons_pass} passed")
        
        # 3. Information Ratio (Return / Volatility)
        # Use 20-day expected return as primary
        primary_return = expected_returns.get(20, 0)
        ir = primary_return / volatility if volatility > 0 else 0
        adjusted_min_ir = self.config.min_ir * threshold_mult
        
        ir_pass = ir >= adjusted_min_ir
        result['checks']['ir'] = {
            'value': ir,
            'threshold': adjusted_min_ir,
            'passed': ir_pass
        }
        
        if not ir_pass:
            result['reasons'].append(f"IR: {ir:.2f} < {adjusted_min_ir:.2f}")
        
        # 4. Cost Efficiency (Return / Cost)
        cost_ratio = primary_return / expected_cost if expected_cost > 0 else float('inf')
        adjusted_min_cost_eff = self.config.min_cost_efficiency * threshold_mult
        
        cost_pass = cost_ratio >= adjusted_min_cost_eff
        result['checks']['cost_efficiency'] = {
            'value': cost_ratio,
            'threshold': adjusted_min_cost_eff,
            'passed': cost_pass
        }
        
        if not cost_pass:
            result['reasons'].append(f"Cost Eff: {cost_ratio:.1f}x < {adjusted_min_cost_eff:.1f}x")
        
        # 5. Final Decision
        # Leaders: Must pass at least multi-horizon OR (IR AND cost)
        # Normal: Must pass multi-horizon AND (IR OR cost)
        if is_leader:
            # More lenient for leaders
            passed = multi_horizon_pass or (ir_pass and cost_pass)
            result['bonus'] = self.config.leader_score_bonus
        else:
            # Stricter for normal stocks
            passed = multi_horizon_pass and (ir_pass or cost_pass)
        
        result['passed'] = passed
        
        if passed and is_leader:
            result['reasons'].append(f"✅ Leader bonus: +{self.config.leader_score_bonus}pts")
        
        return result
    
    def filter_candidates(self, 
                         candidates: List[Dict],
                         price_data: Dict[str, pd.DataFrame] = None) -> Tuple[List[Dict], List[Dict]]:
        """
        Filter a list of candidates through the efficiency gate.
        
        Args:
            candidates: List of candidate dicts with ticker, expected returns, etc.
            price_data: Optional {ticker: DataFrame} for calculating volatility
            
        Returns:
            (passed_candidates, rejected_candidates)
        """
        passed = []
        rejected = []
        
        for cand in candidates:
            ticker = cand.get('ticker', '')
            
            # Extract expected returns
            exp_returns = {
                5: cand.get('exp_return_5d', cand.get('ret_5d', 0)),
                20: cand.get('exp_return_20d', cand.get('ret_20d', 0)),
                60: cand.get('exp_return_60d', cand.get('ret_60d', 0))
            }
            
            # Get volatility
            vol = cand.get('volatility', cand.get('vol_20d', 0.20))
            
            # Get market info
            market_cap = cand.get('market_cap', 0)
            is_leader = cand.get('is_sector_leader', False)
            is_kr = '.KS' in ticker or '.KQ' in ticker
            
            # Expected cost
            exp_cost = cand.get('expected_cost', 0.001)
            
            # Check
            result = self.check(
                ticker=ticker,
                expected_returns=exp_returns,
                volatility=vol,
                expected_cost=exp_cost,
                market_cap=market_cap,
                is_sector_leader=is_leader,
                is_kr=is_kr
            )
            
            # Add result to candidate
            cand['efficiency_check'] = result
            
            if result['passed']:
                cand['efficiency_bonus'] = result['bonus']
                passed.append(cand)
            else:
                cand['rejection_reasons'] = result['reasons']
                rejected.append(cand)
        
        return passed, rejected
    
    def identify_sector_leaders(self, 
                               candidates: List[Dict],
                               top_n: int = 3) -> List[str]:
        """
        Identify sector leaders from candidates.
        
        Simple logic: Top N by market cap per sector.
        
        Returns:
            List of ticker symbols that are sector leaders
        """
        from collections import defaultdict
        
        sector_stocks = defaultdict(list)
        
        for cand in candidates:
            sector = cand.get('sector', 'Unknown')
            ticker = cand.get('ticker', '')
            market_cap = cand.get('market_cap', 0)
            
            sector_stocks[sector].append((ticker, market_cap))
        
        leaders = []
        for sector, stocks in sector_stocks.items():
            # Sort by market cap descending
            sorted_stocks = sorted(stocks, key=lambda x: x[1], reverse=True)
            # Take top N
            for ticker, _ in sorted_stocks[:top_n]:
                leaders.append(ticker)
        
        return leaders


# Singleton for easy import
EFFICIENCY_GATE = EfficiencyGate()


if __name__ == "__main__":
    # Test
    gate = EfficiencyGate()
    
    # Normal stock - should fail
    result1 = gate.check(
        ticker="SMALL.KS",
        expected_returns={5: 0.005, 20: 0.015, 60: 0.03},  # Low returns
        volatility=0.30,
        expected_cost=0.002,
        market_cap=100_000_000_000,  # 1000억 (small)
        is_sector_leader=False,
        is_kr=True
    )
    print("Small stock (should fail):", result1)
    
    # Large cap leader - should pass with bonus
    result2 = gate.check(
        ticker="SAMSUNGEL.KS",
        expected_returns={5: 0.008, 20: 0.02, 60: 0.06},
        volatility=0.25,
        expected_cost=0.001,
        market_cap=500_000_000_000_000,  # 500조 (huge)
        is_sector_leader=True,
        is_kr=True
    )
    print("Large cap leader (should pass):", result2)
    
    print("\n[OK] Efficiency Gate Ready")
