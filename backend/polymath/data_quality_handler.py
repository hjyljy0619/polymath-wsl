# -*- coding: utf-8 -*-
"""
Data Quality Handler V20
========================
Handles missing/invalid data with conservative defaults and logging.
"""

import pandas as pd
import numpy as np
from typing import Dict, Any, List, Tuple
from datetime import datetime
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class DataQualityHandler:
    
    # Conservative Defaults for Missing Data
    DEFAULTS = {
        'roe': 0.0,           # No return = assume zero
        'per': 999.0,         # High PER = expensive
        'pbr': 10.0,          # High PBR = expensive
        'debt_to_equity': 200.0,  # Assume moderate debt
        'interest_coverage': 1.0, # Borderline coverage
        'eps': 0.0,
        'bps': 1.0,
        'dividend_yield': 0.0,
        'revenue_growth': 0.0,
        'operating_margin': 0.0,
    }
    
    # Quality Thresholds
    THRESHOLDS = {
        'min_price': 100,           # Minimum price (KRW)
        'max_gap_pct': 0.20,        # Max daily gap
        'min_volume_days': 20,      # Min trading days
        'max_zero_volume_ratio': 0.1,  # Max ratio of zero volume days
    }
    
    def __init__(self):
        self.quality_log = []
        
    def validate_ohlcv(self, df: pd.DataFrame, ticker: str) -> Tuple[pd.DataFrame, List[str]]:
        """
        Validate OHLCV data and return cleaned dataframe + warnings.
        """
        warnings = []
        
        if df.empty:
            warnings.append(f"[{ticker}] Empty DataFrame")
            return df, warnings
            
        # 1. Check for NaN prices
        nan_count = df['close'].isna().sum()
        if nan_count > 0:
            warnings.append(f"[{ticker}] {nan_count} NaN prices - forward filled only")
            # [V22 P0-1] CRITICAL: NO bfill() - causes look-ahead bias
            # Only use ffill() which uses past data, not future
            df['close'] = df['close'].ffill()
            # For remaining NaN at the start, mark as invalid
            initial_nans = df['close'].isna().sum()
            if initial_nans > 0:
                warnings.append(f"[{ticker}] {initial_nans} initial NaN rows dropped (no bfill)")
                df = df.dropna(subset=['close'])
            df['high'] = df['high'].ffill().fillna(df['close'])
            df['low'] = df['low'].ffill().fillna(df['close'])
            
        # 2. Check for zero volume days
        zero_vol_ratio = (df['volume'] == 0).sum() / len(df)
        if zero_vol_ratio > self.THRESHOLDS['max_zero_volume_ratio']:
            warnings.append(f"[{ticker}] High zero volume ratio: {zero_vol_ratio:.1%}")
            
        # 3. Check for excessive gaps
        gaps = df['close'].pct_change().abs()
        max_gap = gaps.max()
        if max_gap > self.THRESHOLDS['max_gap_pct']:
            warnings.append(f"[{ticker}] Large gap detected: {max_gap:.1%}")
            
        # 4. Check for sufficient data
        if len(df) < self.THRESHOLDS['min_volume_days']:
            warnings.append(f"[{ticker}] Insufficient data: {len(df)} days")
            
        return df, warnings
        
    def fill_fundamentals(self, fundamentals: Dict[str, Any], ticker: str) -> Tuple[Dict[str, Any], List[str]]:
        """
        Fill missing fundamental data with conservative defaults.
        """
        warnings = []
        filled = fundamentals.copy()
        
        for key, default in self.DEFAULTS.items():
            if key not in filled or filled[key] is None or pd.isna(filled[key]):
                filled[key] = default
                warnings.append(f"[{ticker}] Missing {key} -> Default {default}")
                
        # Special handling for negative values
        if filled.get('per', 0) < 0:
            filled['per'] = 999.0
            warnings.append(f"[{ticker}] Negative PER -> Default 999")
            
        return filled, warnings
        
    def log_quality_issue(self, ticker: str, issue_type: str, details: str):
        """Log quality issues for later analysis."""
        self.quality_log.append({
            'timestamp': datetime.now().isoformat(),
            'ticker': ticker,
            'issue_type': issue_type,
            'details': details
        })
        logger.warning(f"[DataQuality] {ticker}: {issue_type} - {details}")
        
    def get_quality_report(self) -> pd.DataFrame:
        """Return quality issues as DataFrame."""
        return pd.DataFrame(self.quality_log)
        
    def is_tradeable(self, df: pd.DataFrame, fundamentals: Dict) -> Tuple[bool, str]:
        """
        Final tradability check.
        Returns (is_tradeable, reason)
        """
        if df.empty or len(df) < 50:
            return False, "Insufficient price history"
            
        if df['close'].iloc[-1] < self.THRESHOLDS['min_price']:
            return False, "Price too low"
            
        zero_vol = (df['volume'].tail(20) == 0).sum()
        if zero_vol > 10:
            return False, "Too many zero volume days"
            
        # Fundamental checks
        icr = fundamentals.get('interest_coverage', 1.0)
        debt = fundamentals.get('debt_to_equity', 200)
        if debt > 400 and icr < 1:
            return False, "Insolvency risk (high debt + low ICR)"
            
        return True, "OK"
