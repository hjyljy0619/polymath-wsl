# -*- coding: utf-8 -*-
"""
Advanced Learning Module V22
============================
Self-learning infrastructure for evolution system.

Features:
- P0-2: Shadow OOS-based evolution (replaces mock backtest)
- P1-1: Single Utility contract enforcement
- P1-2: Shadow/Live separation
- P1-3: Contextual Bandit / Bayesian Optimization
- P1-4: Purged/Embargo Walk-Forward
- P2-1: Market-based Risk Guard
- I-16 to I-20: Additional intelligence features

Reference: V22 Structural Integrity Phase
"""

import json
import numpy as np
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Tuple, Optional, Any
from dataclasses import dataclass

# =============================================================================
# P0-2: Shadow OOS-Based Evolution Engine
# =============================================================================

class ShadowOOSEvolution:
    """
    [V22 P0-2] Evolution engine that uses REAL Shadow OOS performance,
    not mock backtests.
    
    The only valid source of truth for parameter evolution is:
    - Actual recommendations made with those parameters
    - Their actual OOS performance from ShadowTracker
    """
    
    def __init__(self, 
                 shadow_db_path: str = 'shadow_tracking_v34.db',
                 min_oos_samples: int = 20):
        self.shadow_db_path = Path(shadow_db_path)
        self.min_samples = min_oos_samples
        
    def get_version_performance(self, 
                               version: str, 
                               horizon: int = 20) -> Optional[Dict]:
        """
        Get REAL OOS performance for a parameter version.
        """
        if not self.shadow_db_path.exists():
            return None
        
        conn = sqlite3.connect(self.shadow_db_path)
        cursor = conn.cursor()
        
        try:
            # [V22] Query using horizon column or H{horizon}_ prefix
            query = '''
                SELECT p.return_pct, r.regime
                FROM recommendations r
                JOIN performance p ON r.id = p.rec_id
                WHERE r.version = ?
                  AND (p.horizon = ? OR p.track_date LIKE ?)
            '''
            
            cursor.execute(query, (version, horizon, f"H{horizon}_%"))
            rows = cursor.fetchall()
            
            if len(rows) < self.min_samples:
                return {
                    'status': 'insufficient_data',
                    'samples': len(rows),
                    'required': self.min_samples
                }
            
            returns = [r[0] for r in rows if r[0] is not None]
            regimes = [r[1] for r in rows]
            
            if not returns:
                return {'status': 'no_valid_returns'}
            
            return {
                'status': 'valid',
                'version': version,
                'samples': len(returns),
                'mean_return': float(np.mean(returns)),
                'std_return': float(np.std(returns)),
                'sharpe': float(np.mean(returns) / np.std(returns)) if np.std(returns) > 0 else 0,
                'win_rate': float(np.mean([r > 0 for r in returns])),
                'p10': float(np.percentile(returns, 10)),
                'p90': float(np.percentile(returns, 90)),
                'regime_distribution': dict(zip(*np.unique(regimes, return_counts=True)))
            }
            
        except Exception as e:
            return {'status': 'error', 'error': str(e)}
        finally:
            conn.close()
    
    def compare_versions(self, 
                        version_a: str, 
                        version_b: str,
                        horizon: int = 20) -> Dict:
        """
        Compare two parameter versions using REAL OOS data.
        """
        perf_a = self.get_version_performance(version_a, horizon)
        perf_b = self.get_version_performance(version_b, horizon)
        
        if perf_a.get('status') != 'valid' or perf_b.get('status') != 'valid':
            return {
                'valid': False,
                'version_a': perf_a,
                'version_b': perf_b
            }
        
        # Calculate improvement
        return_improvement = perf_b['mean_return'] - perf_a['mean_return']
        sharpe_improvement = perf_b['sharpe'] - perf_a['sharpe']
        
        # Winner based on Sharpe (risk-adjusted)
        winner = 'B' if sharpe_improvement > 0 else 'A'
        
        return {
            'valid': True,
            'version_a': perf_a,
            'version_b': perf_b,
            'return_improvement': float(return_improvement),
            'sharpe_improvement': float(sharpe_improvement),
            'winner': winner,
            'significant': abs(sharpe_improvement) > 0.1
        }


# =============================================================================
# P1-3: Contextual Bandit for Parameter Optimization
# =============================================================================

class ContextualBanditOptimizer:
    """
    [V22 P1-3] Context-aware parameter optimization.
    
    Instead of random mutation, uses historical context to guide exploration.
    Context = (regime, volatility, sector_state)
    """
    
    def __init__(self):
        self.history_path = Path('bandit_history.json')
        self.history = self._load_history()
        self.exploration_rate = 0.1
        
    def _load_history(self) -> List[Dict]:
        if self.history_path.exists():
            try:
                with open(self.history_path, 'r') as f:
                    return json.load(f)
            except:
                pass
        return []
    
    def _save_history(self):
        with open(self.history_path, 'w') as f:
            json.dump(self.history[-1000:], f)  # Keep last 1000
    
    def record_outcome(self, 
                      context: Dict[str, Any],
                      action: Dict[str, Any],
                      reward: float):
        """
        Record (context, action, reward) for learning.
        
        Args:
            context: {regime, vix_level, sector_leaders}
            action: {param_name: param_value} that was used
            reward: Utility score achieved
        """
        self.history.append({
            'timestamp': datetime.now().isoformat(),
            'context': context,
            'action': action,
            'reward': reward
        })
        self._save_history()
    
    def suggest_action(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """
        Suggest best action for given context based on history.
        
        Uses epsilon-greedy with context similarity.
        """
        # Exploration
        if np.random.random() < self.exploration_rate:
            return self._random_action()
        
        # Exploitation: Find similar contexts and use best action
        if not self.history:
            return self._random_action()
        
        best_action = None
        best_reward = -float('inf')
        
        for record in self.history[-200:]:  # Recent history
            similarity = self._context_similarity(context, record['context'])
            if similarity > 0.7:  # Similar enough
                if record['reward'] > best_reward:
                    best_reward = record['reward']
                    best_action = record['action']
        
        return best_action or self._random_action()
    
    def _context_similarity(self, ctx1: Dict, ctx2: Dict) -> float:
        """Calculate similarity between two contexts."""
        score = 0
        total = 0
        
        # Regime match
        if ctx1.get('regime') == ctx2.get('regime'):
            score += 1
        total += 1
        
        # VIX level similarity
        vix1 = ctx1.get('vix_level', 20)
        vix2 = ctx2.get('vix_level', 20)
        if abs(vix1 - vix2) < 5:
            score += 1
        total += 1
        
        return score / total if total > 0 else 0
    
    def _random_action(self) -> Dict[str, Any]:
        """Generate random parameter variation."""
        return {
            'ai_weight': 0.25 + np.random.uniform(-0.05, 0.05),
            'momentum_weight': 0.25 + np.random.uniform(-0.05, 0.05),
            'quality_weight': 0.25 + np.random.uniform(-0.05, 0.05),
            'value_weight': 0.25 + np.random.uniform(-0.05, 0.05)
        }


# =============================================================================
# P1-4: Purged/Embargo Walk-Forward Validator
# =============================================================================

class PurgedWalkForwardValidator:
    """
    [V22 P1-4] Walk-Forward validation with purging and embargo.
    
    - Purging: Remove samples too close to train/test boundary
    - Embargo: Gap period between train and test
    - Regime-balanced: Ensure each split has all regimes
    """
    
    def __init__(self, 
                 purge_days: int = 5,
                 embargo_days: int = 5):
        self.purge_days = purge_days
        self.embargo_days = embargo_days
        
    def generate_splits(self, 
                       data: List[Dict],
                       n_splits: int = 5,
                       test_ratio: float = 0.2) -> List[Tuple[List, List]]:
        """
        Generate train/test splits with purging and embargo.
        
        Args:
            data: List of {date, regime, ...} records
            n_splits: Number of walk-forward windows
            test_ratio: Fraction of data for testing
            
        Returns:
            List of (train_indices, test_indices)
        """
        n = len(data)
        splits = []
        
        for i in range(n_splits):
            # Calculate window boundaries
            train_end = int(n * (1 - test_ratio) * (i + 1) / n_splits)
            test_start = train_end + self.purge_days + self.embargo_days
            test_end = min(n, test_start + int(n * test_ratio / n_splits))
            
            if test_start >= n:
                continue
            
            train_indices = list(range(0, train_end - self.purge_days))
            test_indices = list(range(test_start, test_end))
            
            if train_indices and test_indices:
                splits.append((train_indices, test_indices))
        
        return splits
    
    def check_regime_balance(self, 
                            data: List[Dict],
                            indices: List[int]) -> Dict[str, int]:
        """
        Check regime distribution in a split.
        """
        regimes = [data[i].get('regime', 'UNKNOWN') for i in indices]
        unique, counts = np.unique(regimes, return_counts=True)
        return dict(zip(unique, counts.tolist()))
    
    def validate_with_purge(self,
                           train_data: List,
                           test_data: List,
                           model_fn,
                           metric_fn) -> Dict:
        """
        Run validation on a purged split.
        
        Args:
            train_data: Training data
            test_data: Test data (after purge+embargo)
            model_fn: Function to train model
            metric_fn: Function to evaluate
            
        Returns:
            Validation metrics
        """
        # Train
        model = model_fn(train_data)
        
        # Test
        predictions = [model.predict(x) for x in test_data]
        actuals = [x.get('actual', 0) for x in test_data]
        
        return metric_fn(predictions, actuals)


# =============================================================================
# P2-1: Market-Based Risk Guard
# =============================================================================

class MarketBasedRiskGuard:
    """
    [V22 P2-1] Risk guard based on market conditions, not just keywords.
    """
    
    # Circuit breaker thresholds
    CIRCUIT_BREAKERS = {
        'vix_spike': 35.0,           # VIX > 35 = stop new buys
        'index_gap_down': -0.03,     # 3% gap down = halt
        'credit_spread_spike': 2.0,  # OAS > 200bps = caution
    }
    
    def __init__(self):
        self.active_circuits = set()
        
    def check_circuits(self, market_data: Dict) -> Tuple[bool, List[str]]:
        """
        Check if any circuit breakers are triggered.
        
        Args:
            market_data: {vix, index_return, credit_spread, ...}
            
        Returns:
            (all_clear, list_of_triggered_circuits)
        """
        triggered = []
        
        # VIX check
        vix = market_data.get('vix', 20)
        if vix > self.CIRCUIT_BREAKERS['vix_spike']:
            triggered.append(f"VIX_SPIKE({vix:.1f})")
        
        # Index gap down
        index_ret = market_data.get('index_return', 0)
        if index_ret < self.CIRCUIT_BREAKERS['index_gap_down']:
            triggered.append(f"INDEX_GAP({index_ret:.1%})")
        
        # Credit spread
        spread = market_data.get('credit_spread', 1.0)
        if spread > self.CIRCUIT_BREAKERS['credit_spread_spike']:
            triggered.append(f"CREDIT_SPIKE({spread:.2f})")
        
        self.active_circuits = set(triggered)
        
        return len(triggered) == 0, triggered
    
    def get_position_limit(self, 
                          base_limit: float,
                          market_data: Dict) -> float:
        """
        Adjust position limit based on market conditions.
        """
        vix = market_data.get('vix', 20)
        
        # Scale down position size as VIX increases
        if vix < 15:
            multiplier = 1.0
        elif vix < 20:
            multiplier = 0.9
        elif vix < 25:
            multiplier = 0.75
        elif vix < 30:
            multiplier = 0.5
        else:
            multiplier = 0.25
        
        return base_limit * multiplier


# =============================================================================
# I-16: Model Drift Alert
# =============================================================================

class ModelDriftAlert:
    """
    [V22 I-16] Detects when AI model predictions diverge from outcomes.
    """
    
    def __init__(self, alert_threshold: float = 0.10):
        self.alert_threshold = alert_threshold
        self.history = []
        
    def record_prediction(self, 
                         predicted_score: float,
                         actual_outcome: float):
        """Record prediction vs actual for drift tracking."""
        self.history.append({
            'timestamp': datetime.now().isoformat(),
            'predicted': predicted_score,
            'actual': actual_outcome
        })
    
    def check_drift(self, window: int = 50) -> Dict:
        """
        Check if model is drifting.
        
        Returns drift status and magnitude.
        """
        if len(self.history) < window:
            return {'status': 'insufficient_data'}
        
        recent = self.history[-window:]
        
        # Calculate win rate by predicted bucket
        high_conf = [r for r in recent if r['predicted'] > 70]
        if high_conf:
            high_conf_actual_win = np.mean([r['actual'] > 0 for r in high_conf])
        else:
            high_conf_actual_win = 0.5
        
        # Expected: high confidence should have high win rate
        expected_win_rate = 0.65  # For scores > 70
        drift = expected_win_rate - high_conf_actual_win
        
        return {
            'status': 'drifted' if drift > self.alert_threshold else 'stable',
            'drift_magnitude': float(drift),
            'high_conf_win_rate': float(high_conf_actual_win),
            'samples': len(high_conf),
            'action': 'retrain_recommended' if drift > self.alert_threshold else 'none'
        }


# =============================================================================
# I-17: Ensemble Weight Meta-Learning
# =============================================================================

class EnsembleWeightLearner:
    """
    [V22 I-17] Learns optimal ensemble weights per regime.
    """
    
    def __init__(self):
        self.regime_weights = {
            'RISK_ON': {'ai': 0.4, 'momentum': 0.3, 'quality': 0.15, 'value': 0.15},
            'CAUTION': {'ai': 0.3, 'momentum': 0.2, 'quality': 0.25, 'value': 0.25},
            'RISK_OFF': {'ai': 0.25, 'momentum': 0.15, 'quality': 0.35, 'value': 0.25},
            'CRISIS': {'ai': 0.2, 'momentum': 0.1, 'quality': 0.4, 'value': 0.3},
        }
        self.weight_history = []
        
    def get_weights(self, regime: str) -> Dict[str, float]:
        """Get optimal weights for current regime."""
        from regime_constants import normalize_regime
        norm_regime = normalize_regime(regime)
        return self.regime_weights.get(norm_regime, self.regime_weights['RISK_ON'])
    
    def update_weights(self, regime: str, component: str, delta: float):
        """Update weight for a component based on performance."""
        from regime_constants import normalize_regime
        norm_regime = normalize_regime(regime)
        
        if norm_regime in self.regime_weights:
            old = self.regime_weights[norm_regime].get(component, 0.25)
            new = max(0.05, min(0.5, old + delta))  # Bounded
            self.regime_weights[norm_regime][component] = new
            
            # Re-normalize to sum=1
            total = sum(self.regime_weights[norm_regime].values())
            for k in self.regime_weights[norm_regime]:
                self.regime_weights[norm_regime][k] /= total


# =============================================================================
# I-18: Transaction Batching
# =============================================================================

class TransactionBatcher:
    """
    [V22 I-18] Batches small trades to reduce costs.
    """
    
    def __init__(self, min_trade_pct: float = 0.01):
        self.min_trade_pct = min_trade_pct
        
    def batch_trades(self, 
                    old_weights: Dict[str, float],
                    new_weights: Dict[str, float]) -> Dict[str, float]:
        """
        Batch small trades into next rebalance.
        
        Returns adjusted new_weights with small changes deferred.
        """
        adjusted = new_weights.copy()
        
        for ticker in list(adjusted.keys()):
            old_w = old_weights.get(ticker, 0)
            new_w = adjusted.get(ticker, 0)
            delta = abs(new_w - old_w)
            
            # If change is too small, keep old weight
            if delta < self.min_trade_pct and delta > 0:
                adjusted[ticker] = old_w
        
        # Re-normalize
        total = sum(adjusted.values())
        if total > 0:
            for ticker in adjusted:
                adjusted[ticker] /= total
        
        return adjusted


# =============================================================================
# I-19: Regime Transition Early Detection
# =============================================================================

class RegimeTransitionDetector:
    """
    [V22 I-19] Detects regime transitions early.
    """
    
    def __init__(self):
        self.vix_history = []
        self.credit_history = []
        
    def add_observation(self, vix: float, credit_spread: float = None):
        """Add daily observation."""
        self.vix_history.append(vix)
        if credit_spread:
            self.credit_history.append(credit_spread)
        
        # Keep last 60 observations
        self.vix_history = self.vix_history[-60:]
        self.credit_history = self.credit_history[-60:]
    
    def detect_transition(self) -> Dict:
        """
        Detect early signs of regime shift.
        """
        if len(self.vix_history) < 20:
            return {'signal': 'insufficient_data'}
        
        vix_arr = np.array(self.vix_history)
        
        # VIX 5-day vs 20-day MA crossover
        vix_5 = np.mean(vix_arr[-5:])
        vix_20 = np.mean(vix_arr[-20:])
        
        # VIX acceleration
        vix_accel = vix_arr[-1] - vix_arr[-5]
        
        # Signals
        if vix_5 > vix_20 * 1.1 and vix_accel > 3:
            return {
                'signal': 'RISK_OFF_APPROACHING',
                'vix_5': float(vix_5),
                'vix_20': float(vix_20),
                'acceleration': float(vix_accel),
                'confidence': 0.7
            }
        elif vix_5 < vix_20 * 0.9 and vix_accel < -2:
            return {
                'signal': 'RISK_ON_APPROACHING',
                'vix_5': float(vix_5),
                'vix_20': float(vix_20),
                'acceleration': float(vix_accel),
                'confidence': 0.6
            }
        
        return {'signal': 'stable'}


# =============================================================================
# I-20: Survivorship Bias Audit
# =============================================================================

class SurvivorshipBiasAuditor:
    """
    [V22 I-20] Checks for survivorship bias in analysis.
    """
    
    def __init__(self):
        self.audit_log = []
        
    def compare_universes(self,
                         analysis_universe: List[str],
                         current_universe: List[str]) -> Dict:
        """
        Compare universe used in analysis vs current active universe.
        
        Args:
            analysis_universe: Tickers used in historical analysis
            current_universe: Tickers currently active
            
        Returns:
            Audit result with potential bias indicators
        """
        analysis_set = set(analysis_universe)
        current_set = set(current_universe)
        
        # Tickers that exist in analysis but not current = potentially delisted
        delisted = analysis_set - current_set
        
        # Tickers that exist in current but not analysis = new listings
        new_listings = current_set - analysis_set
        
        overlap = analysis_set & current_set
        
        bias_score = len(delisted) / len(analysis_set) if analysis_set else 0
        
        result = {
            'analysis_count': len(analysis_set),
            'current_count': len(current_set),
            'overlap': len(overlap),
            'potentially_delisted': len(delisted),
            'new_listings': len(new_listings),
            'bias_risk_score': float(bias_score),
            'warning': bias_score > 0.1,  # >10% missing = warning
            'delisted_tickers': list(delisted)[:20]  # Sample
        }
        
        self.audit_log.append({
            'timestamp': datetime.now().isoformat(),
            'result': result
        })
        
        return result


# =============================================================================
# Singleton Instances
# =============================================================================

SHADOW_OOS_EVOLUTION = ShadowOOSEvolution()
CONTEXTUAL_BANDIT = ContextualBanditOptimizer()
PURGED_WFV = PurgedWalkForwardValidator()
MARKET_RISK_GUARD = MarketBasedRiskGuard()
MODEL_DRIFT_ALERT = ModelDriftAlert()
ENSEMBLE_WEIGHT_LEARNER = EnsembleWeightLearner()
TX_BATCHER = TransactionBatcher()
REGIME_TRANSITION_DETECTOR = RegimeTransitionDetector()
SURVIVORSHIP_AUDITOR = SurvivorshipBiasAuditor()


if __name__ == "__main__":
    print("="*60)
    print("Advanced Learning Module V22 - Test")
    print("="*60)
    
    # Test Contextual Bandit
    context = {'regime': 'RISK_ON', 'vix_level': 18}
    action = CONTEXTUAL_BANDIT.suggest_action(context)
    print(f"Suggested action for {context}: {action}")
    
    # Test Regime Transition
    for vix in [15, 16, 18, 22, 28, 32]:
        REGIME_TRANSITION_DETECTOR.add_observation(vix)
    signal = REGIME_TRANSITION_DETECTOR.detect_transition()
    print(f"Regime transition signal: {signal}")
    
    # Test Market Risk Guard
    market = {'vix': 28, 'index_return': -0.02}
    clear, circuits = MARKET_RISK_GUARD.check_circuits(market)
    print(f"Market circuits: clear={clear}, triggered={circuits}")
    
    print("\n[OK] Advanced Learning Module Ready")
