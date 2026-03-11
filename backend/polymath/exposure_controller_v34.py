# ============================================
# Exposure Controller v34 (Unified Risk Management)
# ============================================
# Single Responsibility: Determine final portfolio exposure
# based on priority-ordered rules.
# ============================================

import numpy as np
import yfinance as yf  # [NEW] For VIX check
import pandas as pd  # [NEW] For MultiIndex check

# Regime Constants
REGIME_BULL = 0
REGIME_CAUTION = 1
REGIME_BEAR = 2

class ExposureController:
    """
    Unified Exposure Control with Clear Priority Rules.
    
    Receives: portfolio_vol, target_vol, regime, health_status
    Returns: final_exposure (0.0 ~ 1.0)
    
    Priority Order (Higher = Applied First):
        P1: HARD_STOP      → 0% stock (buy blocked)
        P2: WARNING        → Max 50% stock
        P3: Bear Market    → Max 50% stock
        P4: High Volatility → Vol-Targeting reduction
        P5: Bull Floor     → Min 40% (only if P1-P3 not triggered)
    """
    
    def __init__(self, min_exposure=0.0, max_exposure=1.0):
        self.min_exposure = min_exposure
        self.max_exposure = max_exposure
        self.last_decision_log = []
        self.vix_threshold = 25  # [NEW] VIX fear threshold
    
    def get_vix_level(self):
        """[NEW] Fetch current VIX level for fear gauge."""
        try:
            vix = yf.download("^VIX", period="5d", progress=False, auto_adjust=True)
            if isinstance(vix.columns, pd.MultiIndex):
                vix.columns = vix.columns.get_level_values(0)
            if len(vix) > 0:
                return float(vix['Close'].iloc[-1])
            return 20.0  # Default if fetch fails
        except:
            return 20.0  # Default safe value
        
    def determine_exposure(self, port_vol, target_vol, regime, health_status, quality_ok=True):
        """
        Apply rules in priority order.
        
        Args:
            port_vol: Portfolio annualized volatility (e.g., 0.25 = 25%)
            target_vol: Target volatility from config (e.g., 0.20 = 20%)
            regime: 0=Bull, 1=Caution, 2=Bear
            health_status: 'PASS', 'WARNING', or 'HARD_STOP'
            quality_ok: True if candidate quality is sufficient (avg_score >= 65, pass_rate >= 5%)
            
        Returns:
            float: Final exposure ratio (0.0 ~ 1.0)
        """
        self.last_decision_log = []
        
        # Start with 100% exposure
        exposure = 1.0
        
        # Track if safety cap was applied (prevents Bull Floor override)
        safety_cap_applied = False
        
        # =============================================
        # Priority 1: HARD_STOP (Circuit Breaker Kill)
        # =============================================
        if health_status == 'HARD_STOP':
            self.last_decision_log.append("P1: HARD_STOP → 0% (Buy Blocked)")
            return 0.0
        
        # =============================================
        # Priority 2: WARNING (Circuit Breaker Caution)
        # =============================================
        if health_status == 'WARNING':
            exposure = min(exposure, 0.5)
            safety_cap_applied = True
            self.last_decision_log.append(f"P2: WARNING → Max 50% (Applied: {exposure*100:.0f}%)")
        
        # =============================================
        # Priority 2.5: VIX Ladder (Advanced Fear Gauge)
        # VIX > 25 = 공포 시작 → 30% cap
        # VIX > 35 = 공포 심화 → 15% cap
        # VIX > 45 = 패닉 → 5% cap (near cash)
        # =============================================
        vix_level = self.get_vix_level()
        
        if vix_level > 45:
            exposure = min(exposure, 0.05)
            safety_cap_applied = True
            self.last_decision_log.append(f"P2.5: VIX PANIC ({vix_level:.1f} > 45) → Max 5% (Near Cash)")
        elif vix_level > 35:
            exposure = min(exposure, 0.15)
            safety_cap_applied = True
            self.last_decision_log.append(f"P2.5: VIX FEAR ({vix_level:.1f} > 35) → Max 15%")
        elif vix_level > self.vix_threshold:
            exposure = min(exposure, 0.3)
            safety_cap_applied = True
            self.last_decision_log.append(f"P2.5: VIX HIGH ({vix_level:.1f} > {self.vix_threshold}) → Max 30%")
        
        # =============================================
        # Priority 3: Bear Market Cap
        # =============================================
        if regime == REGIME_BEAR:
            exposure = min(exposure, 0.5)
            safety_cap_applied = True
            self.last_decision_log.append(f"P3: BEAR → Max 50% (Applied: {exposure*100:.0f}%)")
        
        # =============================================
        # Priority 4: Volatility Targeting (Reduction Only)
        # =============================================
        if port_vol > 0.001 and target_vol > 0.001:
            if port_vol > target_vol:
                vol_scalar = target_vol / port_vol
                vol_scalar = max(0.1, min(1.0, vol_scalar))  # Clamp to [0.1, 1.0]
                
                new_exposure = exposure * vol_scalar
                self.last_decision_log.append(
                    f"P4: VOL_TARGET → Scalar x{vol_scalar:.2f} "
                    f"(PortVol {port_vol*100:.1f}% > Target {target_vol*100:.1f}%) "
                    f"→ {new_exposure*100:.0f}%"
                )
                exposure = new_exposure
        else:
            # Zero volatility = data error → Conservative fallback
            if port_vol < 0.001:
                self.last_decision_log.append("P4: ZERO_VOL → 0% (Data Error)")
                return 0.0
        
        # =============================================
        # Priority 5: Bull Market Floor (Conditional)
        # Only apply if:
        #   1. NO safety caps were triggered
        #   2. Candidate quality is OK (quality_ok=True)
        # [UPGRADE] Reduced floor from 60% to 40% (more conservative)
        # =============================================
        BULL_FLOOR = 0.40
        if regime == REGIME_BULL and not safety_cap_applied and quality_ok:
            if exposure < BULL_FLOOR:
                self.last_decision_log.append(
                    f"P5: BULL_FLOOR → Min {BULL_FLOOR*100:.0f}% (Was {exposure*100:.0f}%)"
                )
                exposure = max(exposure, BULL_FLOOR)
        elif regime == REGIME_BULL and not safety_cap_applied and not quality_ok:
            self.last_decision_log.append(
                f"P5: BULL_FLOOR SKIPPED (Low Quality Candidates)"
            )
        
        # Final clamp
        exposure = max(self.min_exposure, min(self.max_exposure, exposure))
        
        self.last_decision_log.append(f"FINAL: {exposure*100:.0f}% Stock / {(1-exposure)*100:.0f}% Cash")
        
        return exposure
    
    def get_decision_log(self):
        """Returns list of rule applications for debugging."""
        return self.last_decision_log
    
    def print_decision_log(self):
        """Print formatted decision log."""
        print("\n[Exposure Controller] Decision Log:")
        for line in self.last_decision_log:
            print(f"  → {line}")


# ============================================
# Standalone Test
# ============================================
if __name__ == "__main__":
    ctrl = ExposureController()
    
    print("=" * 50)
    print("Exposure Controller v34 - Test Scenarios")
    print("=" * 50)
    
    # Test Cases
    scenarios = [
        {"name": "Normal Bull", "port_vol": 0.15, "target_vol": 0.20, "regime": 0, "health": "PASS"},
        {"name": "High Vol Bull", "port_vol": 0.30, "target_vol": 0.20, "regime": 0, "health": "PASS"},
        {"name": "Bear Market", "port_vol": 0.25, "target_vol": 0.20, "regime": 2, "health": "PASS"},
        {"name": "WARNING + Bull", "port_vol": 0.15, "target_vol": 0.20, "regime": 0, "health": "WARNING"},
        {"name": "HARD_STOP", "port_vol": 0.15, "target_vol": 0.20, "regime": 0, "health": "HARD_STOP"},
        {"name": "Zero Vol Error", "port_vol": 0.0, "target_vol": 0.20, "regime": 0, "health": "PASS"},
        {"name": "Bear + WARNING", "port_vol": 0.30, "target_vol": 0.20, "regime": 2, "health": "WARNING"},
    ]
    
    for s in scenarios:
        print(f"\n--- {s['name']} ---")
        exp = ctrl.determine_exposure(s['port_vol'], s['target_vol'], s['regime'], s['health'])
        ctrl.print_decision_log()
        print(f"  ★ Result: {exp*100:.0f}% Stock")
