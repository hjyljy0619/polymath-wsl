# ============================================
# MODEL WEIGHT CONTROLLER v34
# ============================================
# Automatic weight adjustment between Main and Defense models.
# No manual intervention required - system self-adjusts based on:
# 1. Market Regime (RISK_ON / RISK_OFF / CRISIS)
# 2. Recent Performance (20-day relative performance tracking)
# ============================================

import os
import json
import pickle
from datetime import datetime, timedelta

# Regime Constants
REGIME_BULL = 0      # RISK_ON
REGIME_CAUTION = 1   # Neutral
REGIME_BEAR = 2      # RISK_OFF
REGIME_CRISIS = 3    # VIX > 30 or No Candidates

# [v37] Base Weights by Regime (Model Blending)
# Adjusted CAUTION to favor defense more (50/50 -> 40/60)
BASE_WEIGHTS = {
    REGIME_BULL: {'main': 0.80, 'defense': 0.20},
    REGIME_CAUTION: {'main': 0.40, 'defense': 0.60},  # [v37] Changed from 50/50
    REGIME_BEAR: {'main': 0.20, 'defense': 0.80},
    REGIME_CRISIS: {'main': 0.00, 'defense': 1.00},
}

# [v37] Defense Bucket Ratios (Portfolio Allocation)
# stocks = individual equities (Crisis Alpha required in BEAR/CRISIS)
# defense = SHV + GLD + UUP + TLT etc.
DEFENSE_BUCKET_RATIOS = {
    REGIME_BULL: {'stocks': 0.80, 'defense': 0.20},
    REGIME_CAUTION: {'stocks': 0.40, 'defense': 0.60},
    REGIME_BEAR: {'stocks': 0.20, 'defense': 0.80},
    REGIME_CRISIS: {'stocks': 0.00, 'defense': 1.00},
}

# [v37] Regime Transition Buffer
# Prevents sudden allocation changes
REGIME_TRANSITION_MAP = {
    # (from_regime, to_regime): intermediate_regime
    (REGIME_BEAR, REGIME_BULL): REGIME_CAUTION,  # Bear->Bull must pass through Caution
    (REGIME_CRISIS, REGIME_BULL): REGIME_BEAR,   # Crisis->Bull must pass through Bear
    (REGIME_CRISIS, REGIME_CAUTION): REGIME_BEAR,  # Crisis->Caution must pass through Bear
}

# Performance Tracking File
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PERF_TRACKER_PATH = os.path.join(BASE_DIR, "models", "weight_perf_tracker.json")
REGIME_HISTORY_PATH = os.path.join(BASE_DIR, "models", "regime_history.json")



class ModelWeightController:
    """
    Automatic weight adjustment for Main vs Defense model blending.
    
    Features:
    - Regime-based base weights (Bull -> Main heavy, Bear -> Defense heavy)
    - Performance-based dynamic adjustment
    - Self-healing (reduces weight of underperforming model)
    - No manual intervention required
    """
    
    def __init__(self):
        self.perf_history = self._load_perf_history()
        self.adjustment_factor = 1.0  # Multiplier for defense weight
        
    def _load_perf_history(self):
        """Load performance tracking history."""
        try:
            if os.path.exists(PERF_TRACKER_PATH):
                with open(PERF_TRACKER_PATH, 'r') as f:
                    return json.load(f)
        except:
            pass
        return {'main_rets': [], 'defense_rets': [], 'dates': []}
    
    def _save_perf_history(self):
        """Save performance tracking history."""
        try:
            from atomic_file_ops import atomic_save_json
            os.makedirs(os.path.dirname(PERF_TRACKER_PATH), exist_ok=True)
            atomic_save_json(PERF_TRACKER_PATH, self.perf_history)
        except:
            pass
    
    def record_performance(self, main_ret, defense_ret, date_str=None):
        """
        Record today's performance for tracking.
        Called at end of each day/run with realized returns.
        
        Args:
            main_ret: Return of stocks selected by main model
            defense_ret: Return of stocks selected by defense model
            date_str: Date string (optional, defaults to today)
        """
        if date_str is None:
            date_str = datetime.now().strftime('%Y-%m-%d')
        
        # Prevent duplicate entries
        if date_str in self.perf_history.get('dates', []):
            # Update existing entry
            idx = self.perf_history['dates'].index(date_str)
            self.perf_history['main_rets'][idx] = main_ret
            self.perf_history['defense_rets'][idx] = defense_ret
        else:
            self.perf_history['dates'].append(date_str)
            self.perf_history['main_rets'].append(main_ret)
            self.perf_history['defense_rets'].append(defense_ret)
        
        # Keep only last 60 days
        if len(self.perf_history['dates']) > 60:
            self.perf_history['dates'] = self.perf_history['dates'][-60:]
            self.perf_history['main_rets'] = self.perf_history['main_rets'][-60:]
            self.perf_history['defense_rets'] = self.perf_history['defense_rets'][-60:]
        
        self._save_perf_history()
        self._update_adjustment_factor()
    
    def _update_adjustment_factor(self):
        """
        Calculate adjustment factor based on recent 20-day performance.
        
        If defense model underperforms main by >5%: Reduce defense weight by 50%
        If defense model outperforms main by >5%: Increase defense weight by 25%
        """
        if len(self.perf_history['dates']) < 5:
            self.adjustment_factor = 1.0
            return
        
        # Last 20 days (or available)
        lookback = min(20, len(self.perf_history['dates']))
        
        main_rets = self.perf_history['main_rets'][-lookback:]
        defense_rets = self.perf_history['defense_rets'][-lookback:]
        
        # Calculate cumulative returns
        main_cum = 1.0
        defense_cum = 1.0
        for m, d in zip(main_rets, defense_rets):
            main_cum *= (1 + m)
            defense_cum *= (1 + d)
        
        main_total = main_cum - 1
        defense_total = defense_cum - 1
        
        # Performance difference
        diff = defense_total - main_total
        
        if diff < -0.05:
            # Defense underperforming by >5%
            self.adjustment_factor = 0.5
        elif diff > 0.05:
            # Defense outperforming by >5%
            self.adjustment_factor = 1.25
        else:
            # Within tolerance
            self.adjustment_factor = 1.0
    
    def get_weights(self, regime, current_vix=None):
        """
        Get current model weights based on regime and performance.
        
        Args:
            regime: 0=Bull, 1=Caution, 2=Bear
            current_vix: Optional VIX level for Crisis detection
            
        Returns:
            dict: {'main': float, 'defense': float} - weights sum to 1.0
        """
        # Check for Crisis Mode
        if current_vix is not None and current_vix > 30:
            regime = REGIME_CRISIS
        
        # Get base weights
        base = BASE_WEIGHTS.get(regime, BASE_WEIGHTS[REGIME_CAUTION])
        
        # Apply performance adjustment
        adjusted_defense = base['defense'] * self.adjustment_factor
        
        # Clamp to valid range
        adjusted_defense = max(0.0, min(1.0, adjusted_defense))
        adjusted_main = 1.0 - adjusted_defense
        
        return {
            'main': adjusted_main,
            'defense': adjusted_defense
        }
    
    def get_weights_summary(self, regime, current_vix=None):
        """Get weights with human-readable summary."""
        weights = self.get_weights(regime, current_vix)
        
        regime_names = {
            REGIME_BULL: "RISK_ON (Bull)",
            REGIME_CAUTION: "CAUTION (Neutral)",
            REGIME_BEAR: "RISK_OFF (Bear)",
            REGIME_CRISIS: "CRISIS (VIX>30)"
        }
        
        effective_regime = REGIME_CRISIS if (current_vix and current_vix > 30) else regime
        
        summary = {
            'regime': regime_names.get(effective_regime, "Unknown"),
            'main_weight': f"{weights['main']*100:.0f}%",
            'defense_weight': f"{weights['defense']*100:.0f}%",
            'adjustment_factor': f"{self.adjustment_factor:.2f}",
            'perf_days_tracked': len(self.perf_history.get('dates', []))
        }
        
        return weights, summary
    
    def blend_scores(self, main_score, defense_score, regime, current_vix=None):
        """
        Blend main and defense model scores.
        
        Args:
            main_score: Score from main model (0-100)
            defense_score: Score from defense model (0-100)
            regime: Market regime
            current_vix: Optional VIX level
            
        Returns:
            float: Blended score
        """
        weights = self.get_weights(regime, current_vix)
        
        blended = (main_score * weights['main']) + (defense_score * weights['defense'])
        
        return blended
    
    # ============================================
    # [v37] Defense Bucket Methods
    # ============================================
    
    def get_asset_allocation(self, regime, current_vix=None):
        """
        [v37] Get portfolio asset allocation between stocks and defense assets.
        
        Args:
            regime: Market regime (0-3)
            current_vix: Optional VIX level for Crisis detection
            
        Returns:
            dict: {'stocks': float, 'defense': float} - weights sum to 1.0
        """
        # Check for Crisis Mode
        if current_vix is not None and current_vix > 30:
            regime = REGIME_CRISIS
        
        # Get base allocation from DEFENSE_BUCKET_RATIOS
        base = DEFENSE_BUCKET_RATIOS.get(regime, DEFENSE_BUCKET_RATIOS[REGIME_CAUTION])
        
        return {
            'stocks': base['stocks'],
            'defense': base['defense']
        }
    
    def get_buffered_regime(self, current_regime, previous_regime=None):
        """
        [v37] Apply regime transition buffer.
        
        Prevents sudden jumps from CRISIS->BULL or BEAR->BULL.
        Forces intermediate steps for smoother transitions.
        
        Args:
            current_regime: The regime detected right now
            previous_regime: The regime from previous run (loaded from file)
            
        Returns:
            int: Effective regime after applying buffer
        """
        if previous_regime is None:
            # First run, no buffering
            self._save_regime(current_regime)
            return current_regime
        
        # Check if transition requires buffering
        transition = (previous_regime, current_regime)
        buffered = REGIME_TRANSITION_MAP.get(transition)
        
        if buffered is not None:
            # Force intermediate regime
            self._save_regime(buffered)
            return buffered
        
        # No buffering needed
        self._save_regime(current_regime)
        return current_regime
    
    def _load_previous_regime(self):
        """Load previous regime from file."""
        try:
            if os.path.exists(REGIME_HISTORY_PATH):
                with open(REGIME_HISTORY_PATH, 'r') as f:
                    data = json.load(f)
                    return data.get('last_regime')
        except:
            pass
        return None
    
    def _save_regime(self, regime):
        """Save current regime to file."""
        try:
            from atomic_file_ops import atomic_save_json
            os.makedirs(os.path.dirname(REGIME_HISTORY_PATH), exist_ok=True)
            data = {'last_regime': regime, 'date': datetime.now().strftime('%Y-%m-%d')}
            atomic_save_json(REGIME_HISTORY_PATH, data)
        except:
            pass
    
    def get_allocation_summary(self, regime, current_vix=None):
        """
        [v37] Get comprehensive allocation summary.
        
        Returns:
            tuple: (allocation_dict, summary_dict)
        """
        # Apply regime buffer
        prev_regime = self._load_previous_regime()
        effective_regime = self.get_buffered_regime(regime, prev_regime)
        
        allocation = self.get_asset_allocation(effective_regime, current_vix)
        weights = self.get_weights(effective_regime, current_vix)
        
        regime_names = {
            REGIME_BULL: "RISK_ON",
            REGIME_CAUTION: "CAUTION",
            REGIME_BEAR: "RISK_OFF",
            REGIME_CRISIS: "CRISIS"
        }
        
        summary = {
            'detected_regime': regime_names.get(regime, "Unknown"),
            'effective_regime': regime_names.get(effective_regime, "Unknown"),
            'buffered': regime != effective_regime,
            'stock_allocation': f"{allocation['stocks']*100:.0f}%",
            'defense_allocation': f"{allocation['defense']*100:.0f}%",
            'main_model_weight': f"{weights['main']*100:.0f}%",
            'defense_model_weight': f"{weights['defense']*100:.0f}%"
        }
        
        return allocation, summary


# Standalone Test
if __name__ == "__main__":
    print("=" * 50)
    print("MODEL WEIGHT CONTROLLER TEST")
    print("=" * 50)
    
    controller = ModelWeightController()
    
    # Test different regimes
    test_cases = [
        (REGIME_BULL, None, "Bull Market (VIX normal)"),
        (REGIME_CAUTION, 22, "Caution (VIX 22)"),
        (REGIME_BEAR, 28, "Bear Market (VIX 28)"),
        (REGIME_BEAR, 35, "Bear + High VIX (35)"),
        (REGIME_BULL, 45, "Bull but VIX Panic (45)"),
    ]
    
    for regime, vix, desc in test_cases:
        weights, summary = controller.get_weights_summary(regime, vix)
        print(f"\n{desc}:")
        print(f"  Regime: {summary['regime']}")
        print(f"  Main: {summary['main_weight']} | Defense: {summary['defense_weight']}")
        print(f"  Adjustment Factor: {summary['adjustment_factor']}")
    
    # Test blending
    print("\n" + "=" * 50)
    print("SCORE BLENDING TEST")
    print("=" * 50)
    
    main_score = 75
    defense_score = 85
    
    for regime, vix, desc in test_cases:
        blended = controller.blend_scores(main_score, defense_score, regime, vix)
        weights = controller.get_weights(regime, vix)
        print(f"\n{desc}:")
        print(f"  Main({main_score}) x {weights['main']:.2f} + Defense({defense_score}) x {weights['defense']:.2f}")
        print(f"  = Blended Score: {blended:.1f}")
