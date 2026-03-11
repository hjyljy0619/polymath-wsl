# -*- coding: utf-8 -*-
"""
Dynamic Cost Model V20
======================
Liquidity-adjusted slippage and transaction cost model.
"""

import numpy as np
from typing import Dict, Any
from dataclasses import dataclass

@dataclass
class CostEstimate:
    slippage_bps: float
    fee_bps: float
    total_cost_pct: float
    impact_on_sharpe: float

class DynamicCostModel:
    
    def __init__(self, config: Dict = None):
        config = config or {}
        self.base_slippage_bps = config.get('slippage_bps', 10.0)
        self.fee_bps = config.get('fee_bps', 1.5)
        self.impact_alpha = config.get('impact_alpha', 0.1)  # Impact coefficient
        
    def estimate_slippage(self, trade_value: float, avg_daily_volume: float) -> float:
        """
        Dynamic slippage based on trade size vs liquidity.
        
        Formula: slippage = base + alpha * sqrt(trade_value / adv)
        """
        if avg_daily_volume <= 0:
            return self.base_slippage_bps * 3  # Penalty for illiquid
            
        participation_rate = trade_value / avg_daily_volume
        
        # Square root market impact model
        impact = self.impact_alpha * np.sqrt(participation_rate) * 10000  # to bps
        
        return self.base_slippage_bps + impact
        
    def estimate_total_cost(self, 
                           trade_value: float, 
                           avg_daily_volume: float,
                           is_roundtrip: bool = True) -> CostEstimate:
        """
        Estimate total transaction cost.
        """
        slippage = self.estimate_slippage(trade_value, avg_daily_volume)
        
        # Round trip = buy + sell
        multiplier = 2 if is_roundtrip else 1
        
        total_bps = (slippage + self.fee_bps) * multiplier
        total_pct = total_bps / 10000
        
        # Impact on Sharpe (assume 20% vol, 10% return)
        vol = 0.20
        sharpe_drag = total_pct / vol
        
        return CostEstimate(
            slippage_bps=slippage,
            fee_bps=self.fee_bps,
            total_cost_pct=total_pct * 100,
            impact_on_sharpe=sharpe_drag
        )
        
    def apply_to_metrics(self, 
                         metrics: Dict, 
                         turnover_ratio: float = 1.0,
                         portfolio_value: float = None,
                         stock_data: list = None) -> Dict:
        """
        [V21 P0-3] Apply cost model to backtest metrics with dynamic per-stock costs.
        
        Args:
            metrics: Dictionary containing backtest results (sharpe, mdd, etc.)
            turnover_ratio: Annual turnover ratio (e.g. 1.0 = 100% portfolio turnover per year).
            portfolio_value: Total portfolio value for position sizing
            stock_data: List of dicts with {ticker, weight, adv} for per-stock cost
        """
        metrics = metrics.copy()
        
        # Determine effective turnover
        effective_turnover = metrics.get('turnover', turnover_ratio)
        
        # [V21] Per-stock cost calculation if data provided
        if stock_data and portfolio_value and portfolio_value > 0:
            total_weighted_cost = 0.0
            
            for stock in stock_data:
                weight = stock.get('weight', 0)
                adv = stock.get('adv', 1_000_000_000)  # Default 10억 if missing
                
                # Trade value = portfolio * weight * rebalance fraction
                trade_value = portfolio_value * weight * (effective_turnover / 12)  # Monthly rebal
                
                # Per-stock cost
                stock_cost = self.estimate_total_cost(trade_value, adv)
                total_weighted_cost += stock_cost.total_cost_pct * weight
            
            annual_cost_pct = total_weighted_cost * effective_turnover
            cost_assumptions = f"Per-stock ADV, Portfolio={portfolio_value/1e6:.0f}M, Turnover={effective_turnover:.1f}x"
        else:
            # [V21] Conservative fallback with variable assumptions
            # Small-cap proxy: lower ADV = higher cost
            avg_trade_value = metrics.get('avg_trade_value', 10_000_000)
            avg_volume = metrics.get('avg_adv', 500_000_000)  # More conservative default
            
            cost_per_trade = self.estimate_total_cost(avg_trade_value, avg_volume)
            annual_cost_pct = cost_per_trade.total_cost_pct * effective_turnover
            cost_assumptions = f"Estimated ADV={avg_volume/1e6:.0f}M, Turnover={effective_turnover:.1f}x"
        
        # Adjust Sharpe
        gross_sharpe = metrics.get('sharpe', 0)
        vol = metrics.get('volatility', 0.20)
        
        metrics['net_sharpe'] = max(0, gross_sharpe - (annual_cost_pct / 100.0 / vol))
        metrics['total_cost_pct'] = annual_cost_pct
        metrics['cost_assumptions'] = cost_assumptions
        
        return metrics
    
    def estimate_stock_cost(self, 
                           portfolio_value: float,
                           weight: float,
                           adv: float,
                           is_roundtrip: bool = True) -> float:
        """
        [V21] Estimate cost for a single stock position.
        
        Returns cost as percentage of position value.
        """
        trade_value = portfolio_value * weight
        return self.estimate_total_cost(trade_value, adv, is_roundtrip).total_cost_pct

    def calculate_rebalance_cost(self,
                                 portfolio_value: float,
                                 old_weights: Dict[str, float],
                                 new_weights: Dict[str, float],
                                 stock_adv: Dict[str, float]) -> Dict:
        """
        [V22 P0-4] Calculate rebalance cost based on actual delta_weights.
        
        This is the CORRECT way to calculate costs:
        - Cost is based on actual position changes, not turnover × average
        - No double-counting of turnover
        
        Args:
            portfolio_value: Total portfolio value
            old_weights: {ticker: old_weight}
            new_weights: {ticker: new_weight}
            stock_adv: {ticker: average_daily_volume}
            
        Returns:
            Dict with total_cost, per_stock_costs, realized_turnover
        """
        all_tickers = set(old_weights.keys()) | set(new_weights.keys())
        
        total_cost = 0.0
        per_stock_costs = {}
        total_turnover = 0.0
        
        for ticker in all_tickers:
            old_w = old_weights.get(ticker, 0)
            new_w = new_weights.get(ticker, 0)
            delta_w = abs(new_w - old_w)
            
            if delta_w > 0.001:  # Minimum threshold
                # Trade value = portfolio × delta_weight
                trade_value = portfolio_value * delta_w
                adv = stock_adv.get(ticker, 500_000_000)  # Conservative default
                
                # Calculate cost for this trade
                cost = self.estimate_total_cost(trade_value, adv, is_roundtrip=False)
                stock_cost_pct = cost.total_cost_pct * delta_w
                
                per_stock_costs[ticker] = {
                    'delta_weight': delta_w,
                    'trade_value': trade_value,
                    'cost_pct': stock_cost_pct
                }
                
                total_cost += stock_cost_pct
                total_turnover += delta_w
        
        return {
            'total_cost_pct': total_cost,
            'realized_turnover': total_turnover / 2,  # One-way turnover
            'per_stock': per_stock_costs,
            'stocks_traded': len(per_stock_costs)
        }
    
    def estimate_annual_cost(self,
                            avg_rebalance_cost: float,
                            rebalances_per_year: int = 12) -> float:
        """
        [V22 P0-4] Estimate annual cost from per-rebalance costs.
        
        Simple and correct: no double-counting.
        """
        return avg_rebalance_cost * rebalances_per_year
