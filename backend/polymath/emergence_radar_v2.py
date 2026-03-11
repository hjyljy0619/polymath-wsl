# -*- coding: utf-8 -*-
"""
Market Emergence Radar V18 (Genius Trader - Tri-Alignment Filter)
===============================================================
"동기화(Sync) + 이상탐지(Anomaly) + 내러티브(Narrative)의 삼위일체"
3단계 지표가 정렬(Alignment)되는 순간을 포착하여 위기를 감지함.

Stages:
1. **Synchronization**: Avg Corr, Eigen Share (물리학적 응축)
2. **Anomaly Detection**: PCA Reconstruction Error (구조적 이질성)
3. **Narrative Convergence**: Text Keyword Density (심리적 쏠림 - Mock/Placeholder)

Output:
- `alignment_score`: 3단계 정렬 점수 (0~100)
- `level`: 0(Normal) ~ 3(Critical)
"""

import numpy as np
import pandas as pd
import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any, Tuple

# ============================================================================
# Math Helpers
# ============================================================================

def zscore(x, eps=1e-12):
    x = np.asarray(x, float)
    if len(x) < 2: return np.zeros_like(x)
    mu = np.nanmean(x)
    sd = np.nanstd(x) + eps
    return (x - mu) / sd

def min_max_scale(x):
    x = np.asarray(x, float)
    if len(x) < 2: return np.zeros_like(x)
    mn, mx = np.nanmin(x), np.nanmax(x)
    if mx - mn == 0: return np.zeros_like(x)
    return (x - mn) / (mx - mn)

def rolling_corr_matrix(returns_window):
    if returns_window.shape[1] < 2: 
        return np.eye(returns_window.shape[1])
    return np.corrcoef(np.nan_to_num(returns_window.T, nan=0.0))

# ============================================================================
# Stage Algorithms
# ============================================================================

def calc_sync_score(R_window):
    """Stage 1: Synchronization (Avg Corr + Eigen Share)"""
    T, N = R_window.shape
    if N < 2: return 0.0
    
    C = rolling_corr_matrix(R_window)
    
    # 1. Avg Corr
    avg_corr = np.nanmean(C[np.triu_indices(N, 1)])
    
    # 2. Eigen Share (Market Mode)
    eigvals = np.linalg.eigvalsh(np.nan_to_num(C, nan=0.0))
    eigvals = np.sort(eigvals)[::-1]
    eigen_share = eigvals[0] / (np.sum(eigvals) + 1e-12)
    
    # Combine (0~1 scale ideally, but raw is fine for z-scoring later)
    # Simple average of the two metrics
    return (avg_corr + eigen_share) / 2.0

def calc_anomaly_score(R_window):
    """Stage 2: Anomaly (PCA Reconstruction Error)"""
    # Simple PCA Anomaly: Project to k components, reconstruct, measure error
    T, N = R_window.shape
    if N < 2 or T < N: return 0.0 # Need enough data
    
    # Standardize
    mu = np.mean(R_window, axis=0)
    std = np.std(R_window, axis=0) + 1e-9
    X = (R_window - mu) / std
    
    # SVD
    try:
        U, S, Vt = np.linalg.svd(X, full_matrices=False)
    except: return 0.0
    
    # Keep top 50% variance equivalents or fixed k=1 for market mode
    # If anomaly is "deviation from market", we project to Market Mode (PC1)
    # and measure residual.
    # Deviation from standard structure.
    
    k = 1 
    X_recon = np.dot(U[:, :k] * S[:k], Vt[:k, :])
    
    error = np.mean((X - X_recon)**2)
    return float(error)

def calc_narrative_score(text_data: List[str]):
    """Stage 3: Narrative Convergence (Mock Logic)"""
    # In real world: TF-IDF overlap, Burstiness
    # Here: Placeholder or simple keyword match logic if list provided
    if not text_data: return 0.0
    # Mock: Length of text or specific keywords
    # Assume input is list of "keywords" found
    unique_words = set(text_data)
    total_words = len(text_data)
    if total_words == 0: return 0.0
    
    # Convergence = Low diversity (High reptition)
    # 1 - (Unique / Total)
    convergence = 1.0 - (len(unique_words) / total_words)
    return float(convergence)

# ============================================================================
# Radar V18
# ============================================================================

@dataclass
class TriAlignmentSignal:
    level: int = 0
    alignment_score: float = 0.0
    sync_score: float = 0.0
    anomaly_score: float = 0.0
    narrative_score: float = 0.0
    regime_label: str = "NORMAL"
    drivers: List[Dict] = field(default_factory=list)

class EmergenceRadarV18:
    def __init__(self, window=60, baseline=252):
        self.window = window
        self.baseline = baseline
        
    def detect(self, universe_returns: pd.DataFrame, text_data: List[str] = None) -> TriAlignmentSignal:
        """
        Detect Tri-Alignment.
        Args:
            universe_returns: (T, N) DF
            text_data: List of recent top keywords (e.g. from Screener)
        """
        if universe_returns.empty: return TriAlignmentSignal()
        
        R = universe_returns.values
        T, N = R.shape
        if T < self.baseline: return TriAlignmentSignal() # Need history
        
        # 1. Historical Metrics (for Z-Score)
        # Scan history
        sync_hist = []
        anom_hist = []
        
        # Step through history
        step = 5
        for i in range(0, T - self.window, step):
            sub_R = R[i : i+self.window]
            sync_hist.append(calc_sync_score(sub_R))
            anom_hist.append(calc_anomaly_score(sub_R))
            
        # Current Metrics
        curr_R = R[-self.window:]
        curr_sync = calc_sync_score(curr_R)
        curr_anom = calc_anomaly_score(curr_R)
        
        # Narrative (No History usually, absolute scaling)
        curr_narr = calc_narrative_score(text_data or [])
        
        # 2. Z-Scoring
        z_sync = float(zscore(np.array(sync_hist + [curr_sync]))[-1])
        z_anom = float(zscore(np.array(anom_hist + [curr_anom]))[-1])
        # Narrative: 0~1 absolute scale -> map to 0~100
        norm_narr = curr_narr * 100.0  # Already normalized 0-1
        
        # Normalize Z to 0-100 (Roughly Z=3 -> 100)
        norm_sync = np.clip(z_sync * 33, 0, 100)
        norm_anom = np.clip(z_anom * 33, 0, 100) # High Error = Anomaly
        
        # 3. Alignment Score (Weighted)
        # Formula: w1*Sync + w2*Anomaly + w3*Narrative
        # If text_data missing, re-weight
        if text_data:
            score = 0.4*norm_sync + 0.3*norm_anom + 0.3*norm_narr
        else:
            score = 0.6*norm_sync + 0.4*norm_anom
            
        # 4. Level
        level = 0
        label = "NORMAL"
        if score > 50: level=1; label="WATCH"
        if score > 70: level=2; label="WARNING"
        if score > 85: level=3; label="CRITICAL"
        
        # Drivers
        drivers = []
        if z_sync > 1.5: drivers.append({'name': 'High Synchronization', 'z': round(z_sync, 2)})
        if z_anom > 1.5: drivers.append({'name': 'Structural Anomaly', 'z': round(z_anom, 2)})
        if curr_narr > 0.6: drivers.append({'name': 'Narrative Convergence', 'val': round(curr_narr, 2)})
        
        return TriAlignmentSignal(
            level=level,
            alignment_score=round(score, 1),
            sync_score=round(norm_sync, 1),
            anomaly_score=round(norm_anom, 1),
            narrative_score=round(norm_narr, 1),
            regime_label=label,
            drivers=drivers
        )

if __name__ == "__main__":
    # Smoke Test
    radar = EmergenceRadarV18(window=20, baseline=50)
    
    # 1. Random Data
    univ = pd.DataFrame(np.random.normal(0,0.01, (100, 5)))
    sig = radar.detect(univ)
    print(f"Random: {sig.regime_label} (Score {sig.alignment_score})")
    
    # 2. Crash (Sync + Anomaly)
    univ_crash = np.random.normal(0,0.01, (100, 5))
    # Add sync drop
    univ_crash[-20:] += np.linspace(0, -0.05, 20)[:, None] 
    # Add anomaly (one stock goes opposite)
    univ_crash[-20:, 0] += 0.1 
    
    univ_c = pd.DataFrame(univ_crash)
    sig_c = radar.detect(univ_c)
    print(f"Crash: {sig_c.regime_label} (Score {sig_c.alignment_score})")
    print(f"Drivers: {sig_c.drivers}")
