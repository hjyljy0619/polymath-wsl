# -*- coding: utf-8 -*-
"""
Market Emergence Radar V17 (Genius Trader - The Emergence Filter)
===============================================================
"복잡계 과학 기반의 시장 창발성 감지 시스템"
Fixed: math import issue
"""

import numpy as np
import pandas as pd
import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any

# ============================================================================
# Math Helpers (NumPy Only)
# ============================================================================

def zscore(x, eps=1e-12):
    x = np.asarray(x, float)
    if len(x) < 2: return np.zeros_like(x)
    mu = np.nanmean(x)
    sd = np.nanstd(x) + eps
    return (x - mu) / sd

def rolling_corr_matrix(returns_window):
    # returns_window: (W, N)
    if returns_window.shape[1] < 2: 
        return np.eye(returns_window.shape[1])
    # Handle NaNs
    return np.corrcoef(np.nan_to_num(returns_window.T, nan=0.0))

def mst_length_from_corr(C):
    """
    MST length using distance d = sqrt(2*(1-corr)).
    Prim's algorithm (O(N^2)) to avoid extra libs.
    """
    N = C.shape[0]
    if N < 2: return 0.0
    
    # Clip corr to [-1, 1] to avoid sqrt error
    C = np.clip(C, -1.0, 1.0)
    D = np.sqrt(np.maximum(0.0, 2.0*(1.0 - C)))
    
    used = np.zeros(N, dtype=bool)
    min_edge = np.full(N, np.inf)
    min_edge[0] = 0.0
    total = 0.0
    
    # Simple Prim
    for _ in range(N):
        # Find min edge node
        valid_nodes = np.where(~used)[0]
        if len(valid_nodes) == 0: break
        
        candidates = min_edge[valid_nodes]
        idx_in_valid = np.argmin(candidates)
        u = valid_nodes[idx_in_valid]
        
        used[u] = True
        if min_edge[u] != np.inf:
            total += min_edge[u]
            
        # Update neighbors
        mask = ~used
        mask[u] = False 
        valid_mask_indices = np.where(mask)[0]
        if len(valid_mask_indices) > 0:
            dists = D[u, valid_mask_indices]
            better = dists < min_edge[valid_mask_indices]
            min_edge[valid_mask_indices[better]] = dists[better]
            
    return float(total)

def perm_entropy(x, order=5, delay=1):
    x = np.asarray(x, float)
    n = len(x) - delay*(order-1)
    if n <= 10: return 0.0
    
    patterns = {}
    for i in range(n):
        window = x[i:(i+delay*order):delay]
        key = tuple(np.argsort(window))
        patterns[key] = patterns.get(key, 0) + 1
        
    p = np.array(list(patterns.values()), float)
    p /= p.sum()
    
    H = -np.sum(p * np.log(p + 1e-12))
    Hmax = np.log(math.factorial(order)) # Fixed
    return float(H / (Hmax + 1e-12)) 

def lz_complexity_binary(x):
    x = np.asarray(x, float)
    if len(x) < 5: return 0.0
    s = (x > 0).astype(int)
    
    i, k, l = 0, 1, 1
    c = 1
    n = len(s)
    
    while True:
        if i + k >= n or l + k >= n:
            c += 1
            break
        
        if s[i + k] == s[l + k]:
            k += 1
        else:
            if k > 1:
                i += 1
                k = 1
            else:
                c += 1
                l += 1
                i = 0
                
        if l >= n: break
        
    return float(c / (n + 1e-12))

# ============================================================================
# EmergenceRadar Class (V17)
# ============================================================================

@dataclass
class RadarSignal:
    level: int = 0
    p_regime_change: float = 0.0
    tail_risk_index: float = 0.0
    liquidity_stress: float = 0.0
    network_stress: float = 0.0
    entropy_shift: float = 0.0
    drivers: List[Dict] = field(default_factory=list)
    regime_label: str = "NORMAL"

class EmergenceRadar:
    def __init__(self, w_corr=60, w_entropy=60, w_baseline=252):
        self.w_corr = w_corr
        self.w_entropy = w_entropy
        self.w_baseline = w_baseline

    def detect(self, main_series: pd.Series, universe_returns: pd.DataFrame = None) -> RadarSignal:
        if universe_returns is not None and not universe_returns.empty:
            R = universe_returns.values # (T, N)
        else:
            if len(main_series) < 5: return RadarSignal(regime_label="NO_DATA")
            ret = main_series.pct_change().fillna(0).values
            R = np.column_stack([ret + np.random.normal(0, 0.001, len(ret)) for _ in range(5)])
            
        T, N = R.shape
        if T < max(self.w_corr, self.w_entropy) + 10:
            return RadarSignal(regime_label="INSUFFICIENT_DATA")

        # Network
        C = rolling_corr_matrix(R[-self.w_corr:])
        if N > 1:
            avg_corr = float(np.nanmean(C[np.triu_indices(N, 1)]))
        else:
            avg_corr = 0.0
        mst_len = mst_length_from_corr(C)
        if mst_len == 0 and N > 1: mst_len = N - 1
        
        eigvals = np.linalg.eigvalsh(np.nan_to_num(C, nan=0.0))
        eigvals = np.sort(eigvals)[::-1]
        eigen_share = float(eigvals[0] / (np.sum(eigvals) + 1e-12))

        # Entropy
        mkt = np.nanmean(R, axis=1)
        pe = perm_entropy(mkt[-self.w_entropy:], order=5, delay=1)
        lzc = lz_complexity_binary(mkt[-self.w_entropy:])

        # Baseline (Z-Score)
        w_curr = self.w_corr
        lookback = min(T, self.w_baseline)
        start_idx = T - lookback
        
        K = 12
        step = max(1, (lookback - w_curr) // K)
        idxs = list(range(start_idx, T - w_curr + 1, step))
        if not idxs: idxs = [start_idx]
        
        avg_corr_hist, mst_hist, eigen_hist = [], [], []
        pe_hist, lzc_hist = [], []
        ref = R
        
        for s in idxs:
            end = s + w_curr
            if end > T: break
            sub_R = ref[s:end]
            
            Ck = rolling_corr_matrix(sub_R)
            if N > 1:
                ac = np.nanmean(Ck[np.triu_indices(N, 1)])
            else: ac = 0
            avg_corr_hist.append(ac)
            mst_hist.append(mst_length_from_corr(Ck))
            
            ek = np.linalg.eigvalsh(np.nan_to_num(Ck, nan=0.0))
            ek_sum = np.sum(ek) + 1e-12
            eigen_hist.append(np.max(ek)/ek_sum)
            
            mk = np.nanmean(sub_R, axis=1)
            pe_hist.append(perm_entropy(mk, order=5, delay=1))
            lzc_hist.append(lz_complexity_binary(mk))

        z_avg_corr = float(zscore(np.array(avg_corr_hist + [avg_corr]))[-1])
        z_mst_len = float(zscore(np.array(mst_hist + [mst_len]))[-1])
        z_eigen = float(zscore(np.array(eigen_hist + [eigen_share]))[-1])
        z_pe = float(zscore(np.array(pe_hist + [pe]))[-1])
        z_lzc = float(zscore(np.array(lzc_hist + [lzc]))[-1])

        # Scoring
        network_raw = max(0, z_avg_corr) + max(0, z_eigen) + max(0, -z_mst_len)
        network_stress = np.clip(100.0 * (network_raw / 9.0), 0, 100)

        entropy_raw = max(0, -z_pe) + max(0, -z_lzc)
        entropy_shift = np.clip(100.0 * (entropy_raw / 6.0), 0, 100)

        liquidity_stress = 0.0 
        tail_risk_index = float(np.clip(0.6*network_stress + 0.4*entropy_shift, 0, 100))

        raw_score = 0.04*network_stress + 0.03*entropy_shift 
        p_regime_change = float(1 / (1 + np.exp(-(raw_score - 2.5))))

        level = 0
        label = "NORMAL"
        if p_regime_change > 0.55 or tail_risk_index > 55:
            level = 1; label = "WATCH"
        if p_regime_change > 0.70 or tail_risk_index > 70:
            level = 2; label = "WARNING"
        if p_regime_change > 0.85 or tail_risk_index > 85:
            level = 3; label = "RISK_OFF"

        drivers = [
            {"name": "avg_corr_jump", "z": round(z_avg_corr, 2)},
            {"name": "mst_length_drop", "z": round(-z_mst_len, 2)},
            {"name": "eigen_share_jump", "z": round(z_eigen, 2)},
            {"name": "perm_entropy_drop", "z": round(-z_pe, 2)},
        ]
        drivers = [d for d in drivers if d['z'] > 1.0]

        return RadarSignal(
            level=level,
            p_regime_change=round(p_regime_change, 3),
            tail_risk_index=round(tail_risk_index, 1),
            liquidity_stress=round(liquidity_stress, 1),
            network_stress=round(network_stress, 1),
            entropy_shift=round(entropy_shift, 1),
            drivers=drivers,
            regime_label=label
        )

if __name__ == "__main__":
    radar = EmergenceRadar(w_corr=20, w_entropy=20, w_baseline=50)
    
    data_normal = pd.Series(np.random.normal(0, 0.01, 100))
    sig = radar.detect(data_normal)
    print(f"Normal: {sig.regime_label} Level={sig.level} P={sig.p_regime_change}")
    
    crash_u = np.zeros((100, 5))
    crash_u[:] = np.linspace(0, 0.01, 100)[:, None]
    crash_u[-10:] = -0.05 
    crash_u[:50] += np.random.normal(0, 0.01, (50, 5))
    universe = pd.DataFrame(crash_u, columns=[f'A{i}' for i in range(5)])
    main = pd.Series(crash_u.mean(axis=1))
    
    sig_crash = radar.detect(main, universe)
    print(f"Crash: {sig_crash.regime_label} Level={sig_crash.level} P={sig_crash.p_regime_change}")
    print(f"Drivers: {sig_crash.drivers}")
