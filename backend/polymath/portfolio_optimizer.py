# -*- coding: utf-8 -*-
"""
Portfolio Optimizer V20 (HRP-Lite)
==================================
Hierarchical Risk Parity for portfolio optimization.
"""

import pandas as pd
import numpy as np
from typing import List, Dict
from scipy.cluster.hierarchy import linkage, leaves_list
from scipy.spatial.distance import squareform

class HRPOptimizer:
    """
    Hierarchical Risk Parity Optimizer
    Based on Marcos Lopez de Prado's work.
    
    V20 Pro: Added turnover constraints.
    """
    
    def __init__(self, 
                 min_weight: float = 0.02, 
                 max_weight: float = 0.25,
                 max_turnover: float = 0.50):  # Max 50% turnover per rebalance
        self.min_weight = min_weight
        self.max_weight = max_weight
        self.max_turnover = max_turnover
        self.previous_weights = {}  # Track previous weights for turnover calc
        
    def optimize(self, returns: pd.DataFrame) -> Dict[str, float]:
        """
        Optimize portfolio weights using HRP.
        
        Args:
            returns: DataFrame of asset returns (columns = tickers)
            
        Returns:
            Dict of ticker -> weight
        """
        if returns.empty or len(returns.columns) < 2:
            # Equal weight fallback
            n = len(returns.columns)
            return {col: 1/n for col in returns.columns}
            
        # 1. Compute correlation and covariance
        corr = returns.corr()
        cov = returns.cov()
        
        # Handle NaN
        corr = corr.fillna(0)
        cov = cov.fillna(0)
        
        # 2. Quasi-diagonalization via hierarchical clustering
        # Distance matrix from correlation
        dist = np.sqrt((1 - corr) / 2)
        np.fill_diagonal(dist.values, 0)
        
        try:
            # Hierarchical clustering
            link = linkage(squareform(dist), method='single')
            sorted_idx = leaves_list(link)
            sorted_tickers = [returns.columns[i] for i in sorted_idx]
        except:
            sorted_tickers = list(returns.columns)
            
        # 3. Recursive bisection for weights
        weights = self._recursive_bisection(cov, sorted_tickers)
        
        # 4. Apply min/max constraints
        weights = self._apply_constraints(weights)
        
        return weights
        
    def _recursive_bisection(self, cov: pd.DataFrame, tickers: List[str]) -> Dict[str, float]:
        """Recursive bisection to allocate weights."""
        weights = {t: 1.0 for t in tickers}
        
        clusters = [tickers]
        
        while len(clusters) > 0:
            new_clusters = []
            
            for cluster in clusters:
                if len(cluster) <= 1:
                    continue
                    
                # Split in half
                mid = len(cluster) // 2
                left = cluster[:mid]
                right = cluster[mid:]
                
                # Variance of each sub-cluster
                var_left = self._cluster_variance(cov, left)
                var_right = self._cluster_variance(cov, right)
                
                # Allocate inversely proportional to variance
                alpha = var_right / (var_left + var_right + 1e-10)
                
                for t in left:
                    weights[t] *= alpha
                for t in right:
                    weights[t] *= (1 - alpha)
                    
                new_clusters.extend([left, right])
                
            clusters = [c for c in new_clusters if len(c) > 1]
            
        return weights
        
    def _cluster_variance(self, cov: pd.DataFrame, tickers: List[str]) -> float:
        """Calculate variance of equal-weighted cluster."""
        if len(tickers) == 0:
            return 0
        if len(tickers) == 1:
            return cov.loc[tickers[0], tickers[0]]
            
        sub_cov = cov.loc[tickers, tickers]
        n = len(tickers)
        weights = np.ones(n) / n
        
        return float(np.dot(weights, np.dot(sub_cov.values, weights)))
        
    def _apply_constraints(self, weights: Dict[str, float]) -> Dict[str, float]:
        """
        Apply min/max weight constraints using Iterative Water-filling.
        Ensures sum(weights) = 1.0 and min <= w <= max.
        """
        tickers = list(weights.keys())
        w_arr = np.array([weights[t] for t in tickers])
        
        # 1. Normalize initially
        if w_arr.sum() == 0: w_arr[:] = 1.0
        w_arr = w_arr / w_arr.sum()
        
        # Iterative Projection
        max_iter = 50
        n = len(w_arr)
        
        # Effective constraints
        # Hand margin for float precision
        min_w = self.min_weight
        max_w = self.max_weight
        
        # If total min > 1 or total max < 1, constraints are impossible
        # Fallback to equal weight
        if n * min_w > 1.0 + 1e-5:
            return {t: 1.0/n for t in tickers}
        
        for _ in range(max_iter):
            # Clip
            w_clipped = np.clip(w_arr, min_w, max_w)
            
            # Check convergence
            excess = 1.0 - w_clipped.sum()
            if abs(excess) < 1e-6:
                w_arr = w_clipped
                break
                
            # Distribute excess to unconstrained elements
            # Identify elements that are NOT at the boundaries (free variables)
            # However, in water-filling, we usually just add excess/N and re-clip.
            # A simple uniform redistribution works with the loop.
            w_arr = w_clipped + (excess / n)
            
        else:
             # If loop finishes without convergence (rare), 
             # force final clip and normalize (might violate bounds slightly, but strictly sum=1)
             w_arr = np.clip(w_arr, min_w, max_w)
             w_arr /= w_arr.sum()
             
        return {t: float(w) for t, w in zip(tickers, w_arr)}
    
    def apply_turnover_limit(self, new_weights: Dict[str, float]) -> Dict[str, float]:
        """
        Apply turnover constraint to limit large position changes.
        
        If total turnover exceeds max_turnover, scale down changes.
        """
        if not self.previous_weights:
            # First time - just save and return
            self.previous_weights = new_weights.copy()
            return new_weights
        
        # Calculate turnover
        all_tickers = set(new_weights.keys()) | set(self.previous_weights.keys())
        total_turnover = 0.0
        
        for ticker in all_tickers:
            old_w = self.previous_weights.get(ticker, 0)
            new_w = new_weights.get(ticker, 0)
            total_turnover += abs(new_w - old_w)
        
        # Turnover is sum of absolute weight changes (0 to 2.0 range)
        # Scale to 0-1 for comparison with max_turnover
        turnover_ratio = total_turnover / 2.0
        
        if turnover_ratio <= self.max_turnover:
            # Within limit
            self.previous_weights = new_weights.copy()
            return new_weights
        
        # Need to scale down changes
        scale = self.max_turnover / turnover_ratio
        
        adjusted_weights = {}
        for ticker in all_tickers:
            old_w = self.previous_weights.get(ticker, 0)
            new_w = new_weights.get(ticker, 0)
            delta = new_w - old_w
            adjusted_weights[ticker] = old_w + delta * scale
        
        # Re-normalize (scaling might break sum=1)
        total = sum(adjusted_weights.values())
        if total > 0:
            adjusted_weights = {k: v/total for k, v in adjusted_weights.items()}
        
        # Remove zero weights
        adjusted_weights = {k: v for k, v in adjusted_weights.items() if v > 0.001}
        
        self.previous_weights = adjusted_weights.copy()
        print(f"[HRP] Turnover limited: {turnover_ratio*100:.1f}% -> {self.max_turnover*100:.1f}%")
        
        return adjusted_weights
    
    def get_turnover(self, new_weights: Dict[str, float]) -> float:
        """Calculate turnover from previous weights."""
        if not self.previous_weights:
            return 0.0
        
        all_tickers = set(new_weights.keys()) | set(self.previous_weights.keys())
        total_turnover = 0.0
        
        for ticker in all_tickers:
            old_w = self.previous_weights.get(ticker, 0)
            new_w = new_weights.get(ticker, 0)
            total_turnover += abs(new_w - old_w)
        
        return total_turnover / 2.0

