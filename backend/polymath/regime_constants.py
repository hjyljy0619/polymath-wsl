# -*- coding: utf-8 -*-
"""
Regime Constants V22
====================
Single source of truth for regime definitions.

All modules MUST use these constants for regime labels.
This prevents RISK_ON vs NORMAL mismatches across the system.

Usage:
    from regime_constants import Regime, normalize_regime
"""

from enum import Enum
from typing import Optional

class Regime(str, Enum):
    """
    Standard regime labels used across the entire system.
    """
    RISK_ON = "RISK_ON"       # Normal/Bull market
    CAUTION = "CAUTION"       # Elevated uncertainty
    RISK_OFF = "RISK_OFF"     # Defensive mode
    CRISIS = "CRISIS"         # Maximum defense
    
    @classmethod
    def from_string(cls, s: str) -> 'Regime':
        """Convert string to Regime enum."""
        if not s:
            return cls.RISK_ON
        
        s_upper = s.upper().strip()
        
        # Direct match
        for regime in cls:
            if s_upper == regime.value:
                return regime
        
        # Alias mapping
        if s_upper in ['NORMAL', 'BULL', 'OK']:
            return cls.RISK_ON
        if s_upper in ['WARN', 'WARNING', 'ELEVATED']:
            return cls.CAUTION
        if s_upper in ['BEAR', 'DEFENSIVE', 'OFF']:
            return cls.RISK_OFF
        if s_upper in ['PANIC', 'CRASH', 'EXTREME']:
            return cls.CRISIS
        
        # Default
        return cls.RISK_ON


def normalize_regime(regime_label: Optional[str]) -> str:
    """
    [V22 P0-3] Normalize any regime label to standard format.
    
    This is the ONLY function that should be used to convert
    regime strings to the standard format.
    
    Examples:
        normalize_regime("NORMAL") -> "RISK_ON"
        normalize_regime("RISK_OFF") -> "RISK_OFF"
        normalize_regime("BEAR") -> "RISK_OFF"
        normalize_regime(None) -> "RISK_ON"
    """
    return Regime.from_string(regime_label).value


# Exposure caps per regime (immutable reference)
REGIME_EXPOSURE_CAPS = {
    Regime.RISK_ON: 1.0,
    Regime.CAUTION: 0.80,
    Regime.RISK_OFF: 0.50,
    Regime.CRISIS: 0.30,
}

# Utility multipliers per regime
REGIME_UTILITY_MULTIPLIERS = {
    Regime.RISK_ON: 1.0,
    Regime.CAUTION: 1.2,
    Regime.RISK_OFF: 1.5,
    Regime.CRISIS: 2.0,
}

# Default regime for unknown/missing
DEFAULT_REGIME = Regime.RISK_ON


def get_exposure_cap(regime: str) -> float:
    """Get maximum equity exposure for a regime."""
    r = Regime.from_string(regime)
    return REGIME_EXPOSURE_CAPS.get(r, 1.0)


def get_utility_multiplier(regime: str) -> float:
    """Get utility penalty multiplier for a regime."""
    r = Regime.from_string(regime)
    return REGIME_UTILITY_MULTIPLIERS.get(r, 1.0)


if __name__ == "__main__":
    # Test
    print("Regime normalization tests:")
    print(f"  NORMAL -> {normalize_regime('NORMAL')}")
    print(f"  RISK_OFF -> {normalize_regime('RISK_OFF')}")
    print(f"  BEAR -> {normalize_regime('BEAR')}")
    print(f"  CRISIS -> {normalize_regime('CRISIS')}")
    print(f"  None -> {normalize_regime(None)}")
    
    print(f"\nExposure caps: {REGIME_EXPOSURE_CAPS}")
    print(f"Utility multipliers: {REGIME_UTILITY_MULTIPLIERS}")
    
    print("\n[OK] Regime Constants Ready")
