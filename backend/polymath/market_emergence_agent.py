# -*- coding: utf-8 -*-
"""
MarketEmergenceAgent (The Radar)
================================
"Tri-Alignment Market Filter" - V19 Standard
Detects Sync + Anomaly + Narrative alignment using V18 Logic.
"""

import numpy as np
import pandas as pd
import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any

def zscore(x, eps=1e-12):
    x = np.asarray(x, float)
    if len(x) < 2: return np.zeros_like(x)
    mu = np.nanmean(x)
    sd = np.nanstd(x) + eps
    return (x - mu) / sd

def rolling_corr_matrix(returns_window):
    if returns_window.shape[1] < 2: 
        return np.eye(returns_window.shape[1])
    return np.corrcoef(np.nan_to_num(returns_window.T, nan=0.0))

@dataclass
class EmergenceOutput:
    regime_level: int = 0
    alignment_score: float = 0.0
    details: Dict = field(default_factory=dict)
    regime_label: str = "NORMAL"

class MarketEmergenceAgent:
    def __init__(self, window=60, baseline=252):
        self.window = window
        self.baseline = baseline
        
    def detect(self, universe_returns: pd.DataFrame, text_data: List[str] = None) -> EmergenceOutput:
        if universe_returns.empty: return EmergenceOutput()
        
        R = universe_returns.values
        T, N = R.shape
        if T < self.baseline: return EmergenceOutput()
        
        # 1. Metric Calc (Simplified for Agent Wrapper - History Scan)
        # For brevity in this file, we assume we compute current z-score vs history window
        # To avoid duplicating full V18 code again, we implement the core essential logic
        
        # History Scan for Z-Score
        step = 5
        sync_hist, anom_hist = [], []
        for i in range(0, T - self.window, step):
            sub_R = R[i : i+self.window]
            sync_hist.append(self._calc_sync(sub_R))
            anom_hist.append(self._calc_anomaly(sub_R))
            
        curr_R = R[-self.window:]
        curr_sync = self._calc_sync(curr_R)
        curr_anom = self._calc_anomaly(curr_R)
        
        # Narrative
        curr_narr = self._calc_narrative(text_data or [])
        
        # Z-Scores
        z_sync = float(zscore(np.array(sync_hist + [curr_sync]))[-1])
        z_anom = float(zscore(np.array(anom_hist + [curr_anom]))[-1])
        
        norm_sync = np.clip(z_sync * 33, 0, 100)
        norm_anom = np.clip(z_anom * 33, 0, 100)
        norm_narr = curr_narr * 100.0
        
        # Alignment Score
        if text_data:
            score = 0.4*norm_sync + 0.3*norm_anom + 0.3*norm_narr
        else:
            score = 0.6*norm_sync + 0.4*norm_anom
            
        # Level
        level = 0
        label = "NORMAL"
        if score > 50: level=1; label="WATCH"
        if score > 70: level=2; label="WARNING"
        if score > 85: level=3; label="CRITICAL"
        
        details = {
            "sync_z": round(z_sync, 2),
            "anomaly_z": round(z_anom, 2),
            "narrative_conv": round(curr_narr, 2),
            "score_breakdown": {"sync": round(norm_sync,1), "anom": round(norm_anom,1)}
        }
        
        return EmergenceOutput(
            regime_level=level,
            alignment_score=round(score, 1),
            details=details,
            regime_label=label
        )

    def _calc_sync(self, R_window):
        # Avg Corr + Eigen Share
        T, N = R_window.shape
        if N < 2: return 0.0
        C = rolling_corr_matrix(R_window)
        avg_corr = np.nanmean(C[np.triu_indices(N, 1)])
        eigvals = np.linalg.eigvalsh(np.nan_to_num(C, nan=0.0))
        eigvals = np.sort(eigvals)[::-1]
        eigen_share = eigvals[0] / (np.sum(eigvals) + 1e-12)
        return (avg_corr + eigen_share) / 2.0

    def _calc_anomaly(self, R_window):
        # PCA Recon Error
        T, N = R_window.shape
        if N < 2 or T < N: return 0.0
        mu = np.mean(R_window, axis=0)
        std = np.std(R_window, axis=0) + 1e-9
        X = (R_window - mu) / std
        try:
            U, S, Vt = np.linalg.svd(X, full_matrices=False)
            k = 1 # Market Mode
            X_recon = np.dot(U[:, :k] * S[:k], Vt[:k, :])
            return float(np.mean((X - X_recon)**2))
        except: return 0.0

    def _calc_narrative(self, text_data):
        if not text_data: return 0.0
        unique = len(set(text_data))
        total = len(text_data)
        if total == 0: return 0.0
        return 1.0 - (unique / total)
