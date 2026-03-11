# -*- coding: utf-8 -*-
"""
Intelligence Module V21
=======================
Advanced intelligence features for self-learning trading system.

Features:
- Feature Drift Detection (I-10)
- Confidence Calibration (I-11)
- Automatic Rollback Trigger (I-12)
- Ensemble Disagreement Signal (I-13)
- Loss Attribution Analysis (I-14)
- Stale Recommendation Decay (I-15)
- Block Bootstrap (P2-8)
- Turnover Tracking (P2-9)

Reference: V21 Intelligence Enhancement Phase
"""

import json
import numpy as np
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Tuple, Optional, Any
from dataclasses import dataclass

# =============================================================================
# I-10: Feature Drift Detection
# =============================================================================

class FeatureDriftDetector:
    """
    Detects when features lose predictive power over time.
    """
    
    def __init__(self, db_path: str = 'shadow_tracking_v34.db'):
        self.db_path = Path(db_path)
        self.drift_threshold = 0.5  # Correlation threshold
        
    def check_drift(self, feature_name: str, lookback_days: int = 60) -> Dict:
        """
        Check if a feature's correlation with returns has drifted.
        
        Returns drift status and recommended action.
        """
        if not self.db_path.exists():
            return {'status': 'no_data'}
        
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        try:
            # Get recent features and returns
            query = '''
                SELECT 
                    json_extract(r.features_json, ?) as feature_val,
                    p.return_pct
                FROM recommendations r
                JOIN performance p ON r.id = p.rec_id
                WHERE r.ts_epoch > ?
                  AND p.track_date LIKE 'H20_%'
                  AND json_extract(r.features_json, ?) IS NOT NULL
            '''
            
            since_epoch = int((datetime.now() - timedelta(days=lookback_days)).timestamp())
            feature_path = f'$.{feature_name}'
            
            cursor.execute(query, (feature_path, since_epoch, feature_path))
            rows = cursor.fetchall()
            
            if len(rows) < 20:
                return {'status': 'insufficient_data', 'samples': len(rows)}
            
            features = np.array([r[0] for r in rows if r[0] is not None], dtype=float)
            returns = np.array([r[1] for r in rows if r[0] is not None], dtype=float)
            
            if len(features) < 20:
                return {'status': 'insufficient_data', 'samples': len(features)}
            
            # Calculate correlation
            correlation = np.corrcoef(features, returns)[0, 1]
            
            # Check for drift
            drifted = abs(correlation) < self.drift_threshold
            
            return {
                'status': 'drifted' if drifted else 'stable',
                'feature': feature_name,
                'correlation': float(correlation),
                'threshold': self.drift_threshold,
                'samples': len(features),
                'recommendation': 'reduce_weight' if drifted else 'maintain'
            }
            
        except Exception as e:
            return {'status': 'error', 'error': str(e)}
        finally:
            conn.close()
    
    def check_all_features(self, feature_list: List[str]) -> Dict[str, Dict]:
        """Check drift for all features."""
        results = {}
        for feature in feature_list:
            results[feature] = self.check_drift(feature)
        return results


# =============================================================================
# I-11: Confidence Calibration
# =============================================================================

class ConfidenceCalibrator:
    """
    Calibrates AI confidence scores to actual win rates.
    """
    
    def __init__(self, db_path: str = 'shadow_tracking_v34.db'):
        self.db_path = Path(db_path)
        self.calibration_table = {}
        
    def compute_calibration(self, score_column: str = 'score') -> Dict[str, float]:
        """
        Compute actual win rates per score bucket.
        
        Returns mapping: score_bucket -> actual_win_rate
        """
        if not self.db_path.exists():
            return {}
        
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        try:
            query = f'''
                SELECT r.{score_column}, p.return_pct
                FROM recommendations r
                JOIN performance p ON r.id = p.rec_id
                WHERE p.track_date LIKE 'H20_%'
            '''
            
            cursor.execute(query)
            rows = cursor.fetchall()
            
            if len(rows) < 50:
                return {}
            
            # Bucket by score
            buckets = {
                '50-60': [], '60-70': [], '70-80': [], '80-90': [], '90-100': []
            }
            
            for score, ret in rows:
                if score is None:
                    continue
                if 50 <= score < 60:
                    buckets['50-60'].append(ret > 0)
                elif 60 <= score < 70:
                    buckets['60-70'].append(ret > 0)
                elif 70 <= score < 80:
                    buckets['70-80'].append(ret > 0)
                elif 80 <= score < 90:
                    buckets['80-90'].append(ret > 0)
                elif score >= 90:
                    buckets['90-100'].append(ret > 0)
            
            # Compute actual win rates
            self.calibration_table = {}
            for bucket, wins in buckets.items():
                if len(wins) >= 10:
                    self.calibration_table[bucket] = float(np.mean(wins))
            
            return self.calibration_table
            
        except Exception as e:
            return {'error': str(e)}
        finally:
            conn.close()
    
    def get_calibrated_confidence(self, raw_score: float) -> float:
        """Get calibrated confidence based on historical data."""
        if not self.calibration_table:
            self.compute_calibration()
        
        if raw_score < 60:
            bucket = '50-60'
        elif raw_score < 70:
            bucket = '60-70'
        elif raw_score < 80:
            bucket = '70-80'
        elif raw_score < 90:
            bucket = '80-90'
        else:
            bucket = '90-100'
        
        return self.calibration_table.get(bucket, raw_score / 100)


# =============================================================================
# I-12: Automatic Rollback Trigger
# =============================================================================

class AutoRollbackTrigger:
    """
    Monitors post-promotion performance and triggers rollback if needed.
    """
    
    def __init__(self, 
                 max_consecutive_losses: int = 3,
                 max_mdd_post_promo: float = 0.05,
                 monitoring_days: int = 5):
        self.max_consecutive_losses = max_consecutive_losses
        self.max_mdd = max_mdd_post_promo
        self.monitoring_days = monitoring_days
        self.state_path = Path('rollback_state.json')
        self.state = self._load_state()
        
    def _load_state(self) -> Dict:
        if self.state_path.exists():
            try:
                with open(self.state_path, 'r') as f:
                    return json.load(f)
            except:
                pass
        return {
            'last_promotion_date': None,
            'daily_returns': [],
            'rollback_triggered': False
        }
    
    def _save_state(self):
        with open(self.state_path, 'w') as f:
            json.dump(self.state, f, indent=2)
    
    def record_promotion(self, promotion_date: str = None):
        """Record a new promotion for monitoring."""
        self.state = {
            'last_promotion_date': promotion_date or datetime.now().isoformat(),
            'daily_returns': [],
            'rollback_triggered': False
        }
        self._save_state()
    
    def record_daily_return(self, daily_return: float):
        """Record daily portfolio return for monitoring."""
        self.state['daily_returns'].append({
            'date': datetime.now().isoformat(),
            'return': daily_return
        })
        self._save_state()
    
    def check_rollback(self) -> Tuple[bool, str]:
        """
        Check if rollback should be triggered.
        
        Returns:
            (should_rollback, reason)
        """
        if not self.state.get('last_promotion_date'):
            return False, "No recent promotion"
        
        returns_list = self.state.get('daily_returns', [])
        
        if len(returns_list) < 2:
            return False, "Insufficient monitoring data"
        
        # Only check within monitoring window
        promo_date = datetime.fromisoformat(self.state['last_promotion_date'])
        days_since = (datetime.now() - promo_date).days
        
        if days_since > self.monitoring_days:
            return False, "Monitoring window passed"
        
        # Check consecutive losses
        recent_returns = [r['return'] for r in returns_list[-self.max_consecutive_losses:]]
        if len(recent_returns) >= self.max_consecutive_losses:
            if all(r < 0 for r in recent_returns):
                self.state['rollback_triggered'] = True
                self._save_state()
                return True, f"Consecutive {self.max_consecutive_losses} losses"
        
        # Check MDD
        cumulative = np.cumprod([1 + r['return'] for r in returns_list])
        peak = np.maximum.accumulate(cumulative)
        drawdown = (peak - cumulative) / peak
        max_dd = np.max(drawdown) if len(drawdown) > 0 else 0
        
        if max_dd > self.max_mdd:
            self.state['rollback_triggered'] = True
            self._save_state()
            return True, f"MDD {max_dd*100:.1f}% > {self.max_mdd*100:.1f}%"
        
        return False, "Performance acceptable"


# =============================================================================
# I-13: Ensemble Disagreement Signal
# =============================================================================

class EnsembleDisagreementSignal:
    """
    Detects when multiple scoring components disagree.
    """
    
    def __init__(self, high_disagreement_threshold: float = 0.3):
        self.threshold = high_disagreement_threshold
        
    def compute_disagreement(self, scores: Dict[str, float]) -> Dict:
        """
        Compute disagreement between score components.
        
        Args:
            scores: {ai_score: 80, quant_score: 50, momentum_score: 70, ...}
            
        Returns:
            Disagreement metrics and action
        """
        # Normalize scores to 0-1
        values = list(scores.values())
        if not values:
            return {'disagreement': 0, 'action': 'proceed'}
        
        normalized = [v / 100 for v in values]
        
        # Coefficient of variation (std / mean)
        mean_val = np.mean(normalized)
        std_val = np.std(normalized)
        cv = std_val / mean_val if mean_val > 0 else 0
        
        # Min-max range
        range_val = max(normalized) - min(normalized)
        
        # Disagreement index
        disagreement = (cv + range_val) / 2
        
        # Determine action
        if disagreement > self.threshold:
            action = 'reduce_weight'
            reason = f"High disagreement ({disagreement:.2f}): reduce position size"
        else:
            action = 'proceed'
            reason = "Components aligned"
        
        return {
            'disagreement': float(disagreement),
            'cv': float(cv),
            'range': float(range_val),
            'threshold': self.threshold,
            'action': action,
            'reason': reason,
            'components': scores
        }
    
    def get_weight_multiplier(self, disagreement: float) -> float:
        """Get position weight multiplier based on disagreement."""
        if disagreement < 0.1:
            return 1.0
        elif disagreement < 0.2:
            return 0.8
        elif disagreement < 0.3:
            return 0.6
        else:
            return 0.4


# =============================================================================
# I-14: Loss Attribution Analysis
# =============================================================================

class LossAttributionAnalyzer:
    """
    Analyzes why losses occurred (regime error, feature error, cost, etc.)
    """
    
    def __init__(self, db_path: str = 'shadow_tracking_v34.db'):
        self.db_path = Path(db_path)
        
    def analyze_losses(self, min_loss_pct: float = -5.0) -> Dict:
        """
        Analyze all significant losses and categorize causes.
        """
        if not self.db_path.exists():
            return {'status': 'no_data'}
        
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        try:
            query = '''
                SELECT 
                    r.ticker,
                    r.regime,
                    r.features_json,
                    r.meta_json,
                    p.return_pct
                FROM recommendations r
                JOIN performance p ON r.id = p.rec_id
                WHERE p.return_pct < ?
                  AND p.track_date LIKE 'H20_%'
            '''
            
            cursor.execute(query, (min_loss_pct,))
            rows = cursor.fetchall()
            
            if not rows:
                return {'status': 'no_significant_losses'}
            
            # Categorize losses
            categories = {
                'regime_mismatch': 0,
                'momentum_reversal': 0,
                'liquidity_issue': 0,
                'sector_rotation': 0,
                'unknown': 0
            }
            
            details = []
            
            for ticker, regime, features_json, meta_json, return_pct in rows:
                try:
                    features = json.loads(features_json) if features_json else {}
                    meta = json.loads(meta_json) if meta_json else {}
                except:
                    features = {}
                    meta = {}
                
                cause = 'unknown'
                
                # Check for regime mismatch
                if regime in ['RISK_OFF', 'CRISIS']:
                    cause = 'regime_mismatch'
                # Check for momentum reversal
                elif features.get('ret_5d', 0) > 0.05 and return_pct < -5:
                    cause = 'momentum_reversal'
                # Check for liquidity
                elif features.get('avg_volume', float('inf')) < 1000000:
                    cause = 'liquidity_issue'
                
                categories[cause] += 1
                details.append({
                    'ticker': ticker,
                    'regime': regime,
                    'return': return_pct,
                    'cause': cause
                })
            
            # Calculate percentages
            total = sum(categories.values())
            attribution = {k: v/total*100 for k, v in categories.items() if v > 0}
            
            return {
                'status': 'analyzed',
                'total_losses': total,
                'attribution': attribution,
                'top_cause': max(categories, key=categories.get),
                'details': details[:10]  # Top 10
            }
            
        except Exception as e:
            return {'status': 'error', 'error': str(e)}
        finally:
            conn.close()


# =============================================================================
# I-15: Stale Recommendation Decay
# =============================================================================

class StaleRecommendationDecay:
    """
    Tracks and penalizes stocks that have been recommended for too long
    without re-confirmation.
    """
    
    def __init__(self, 
                 max_consecutive_days: int = 60,
                 decay_multiplier: float = 1.1):
        self.max_days = max_consecutive_days
        self.decay_multiplier = decay_multiplier
        self.history_path = Path('recommendation_history.json')
        self.history = self._load_history()
        
    def _load_history(self) -> Dict[str, int]:
        """Load consecutive recommendation counts."""
        if self.history_path.exists():
            try:
                with open(self.history_path, 'r') as f:
                    return json.load(f)
            except:
                pass
        return {}
    
    def _save_history(self):
        with open(self.history_path, 'w') as f:
            json.dump(self.history, f, indent=2)
    
    def update_recommendations(self, current_tickers: List[str]):
        """
        Update recommendation history with today's picks.
        
        Increments count for continuing picks, resets for dropped.
        """
        today = datetime.now().strftime('%Y%m%d')
        
        new_history = {}
        for ticker in current_tickers:
            # Increment if continuing, start at 1 if new
            new_history[ticker] = self.history.get(ticker, 0) + 1
        
        self.history = new_history
        self._save_history()
    
    def get_threshold_multiplier(self, ticker: str) -> float:
        """
        Get efficiency filter threshold multiplier for a ticker.
        
        Returns > 1.0 for stale recommendations (higher bar to pass).
        """
        days = self.history.get(ticker, 0)
        
        if days <= 30:
            return 1.0
        elif days <= 45:
            return 1.05
        elif days <= 60:
            return 1.10
        else:
            return 1.20  # 20% higher threshold for very stale
    
    def get_stale_tickers(self) -> List[str]:
        """Get list of tickers that are stale."""
        return [t for t, d in self.history.items() if d > self.max_days]


# =============================================================================
# P2-8: Block Bootstrap
# =============================================================================

def block_bootstrap_ci(returns: np.ndarray, 
                       block_length: int = 5,
                       n_bootstrap: int = 1000,
                       ci_level: float = 0.95) -> Tuple[float, float]:
    """
    [P2-8] Block bootstrap for correlated financial returns.
    
    Args:
        returns: Array of returns
        block_length: Length of blocks (default 5 for weekly)
        n_bootstrap: Number of bootstrap samples
        ci_level: Confidence level
        
    Returns:
        (ci_low, ci_high) for mean return
    """
    n = len(returns)
    if n < block_length * 2:
        # Fallback to simple bootstrap
        means = []
        for _ in range(n_bootstrap):
            sample = np.random.choice(returns, size=n, replace=True)
            means.append(np.mean(sample))
        means = np.array(means)
        alpha = 1 - ci_level
        return np.percentile(means, alpha/2*100), np.percentile(means, (1-alpha/2)*100)
    
    # Create blocks
    n_blocks = n // block_length
    blocks = [returns[i*block_length:(i+1)*block_length] for i in range(n_blocks)]
    
    means = []
    for _ in range(n_bootstrap):
        # Sample blocks with replacement
        sampled_blocks = [blocks[i] for i in np.random.randint(0, n_blocks, size=n_blocks)]
        sample = np.concatenate(sampled_blocks)
        means.append(np.mean(sample))
    
    means = np.array(means)
    alpha = 1 - ci_level
    
    return float(np.percentile(means, alpha/2*100)), float(np.percentile(means, (1-alpha/2)*100))


# =============================================================================
# P2-9: Turnover Tracking
# =============================================================================

class TurnoverTracker:
    """
    Tracks portfolio turnover for learning signal.
    """
    
    def __init__(self):
        self.history_path = Path('turnover_history.json')
        self.history = self._load_history()
        
    def _load_history(self) -> List[Dict]:
        if self.history_path.exists():
            try:
                with open(self.history_path, 'r') as f:
                    return json.load(f)
            except:
                pass
        return []
    
    def _save_history(self):
        # Keep last 365 days
        self.history = self.history[-365:]
        with open(self.history_path, 'w') as f:
            json.dump(self.history, f)
    
    def record_rebalance(self, 
                        old_weights: Dict[str, float],
                        new_weights: Dict[str, float]) -> float:
        """
        Record a rebalance and return turnover.
        """
        all_tickers = set(old_weights.keys()) | set(new_weights.keys())
        
        total_change = 0.0
        for ticker in all_tickers:
            old_w = old_weights.get(ticker, 0)
            new_w = new_weights.get(ticker, 0)
            total_change += abs(new_w - old_w)
        
        turnover = total_change / 2  # One-way turnover
        
        self.history.append({
            'date': datetime.now().isoformat(),
            'turnover': turnover,
            'tickers_changed': len([t for t in all_tickers 
                                   if old_weights.get(t, 0) != new_weights.get(t, 0)])
        })
        self._save_history()
        
        return turnover
    
    def get_recent_turnover(self, days: int = 30) -> float:
        """Get average daily turnover over recent period."""
        if not self.history:
            return 0
        
        recent = [h['turnover'] for h in self.history[-days:]]
        return np.mean(recent) if recent else 0
    
    def get_annual_turnover(self) -> float:
        """Estimate annual turnover rate."""
        if len(self.history) < 7:
            return 0
        
        total = sum(h['turnover'] for h in self.history)
        days = len(self.history)
        
        return total * (252 / days)


# =============================================================================
# P1-5: Regime Single Source
# =============================================================================

class RegimeSingleSource:
    """
    Ensures all modules consume regime from one place.
    """
    
    def __init__(self):
        self.current_regime = None
        self.regime_history = []
        
    def set_regime(self, 
                   regime: str,
                   confidence: float = 1.0,
                   drivers: Dict = None):
        """
        Set current regime (called by MultiRegimeSignal only).
        """
        self.current_regime = {
            'regime': regime,
            'confidence': confidence,
            'drivers': drivers or {},
            'timestamp': datetime.now().isoformat()
        }
        self.regime_history.append(self.current_regime)
    
    def get_regime(self) -> Dict:
        """Get current regime (consumed by all other modules)."""
        return self.current_regime or {'regime': 'NORMAL', 'confidence': 0.5}


# =============================================================================
# Singleton Instances
# =============================================================================

FEATURE_DRIFT = FeatureDriftDetector()
CONFIDENCE_CALIBRATOR = ConfidenceCalibrator()
AUTO_ROLLBACK = AutoRollbackTrigger()
ENSEMBLE_DISAGREEMENT = EnsembleDisagreementSignal()
LOSS_ATTRIBUTION = LossAttributionAnalyzer()
STALE_DECAY = StaleRecommendationDecay()
TURNOVER_TRACKER = TurnoverTracker()
REGIME_SOURCE = RegimeSingleSource()


if __name__ == "__main__":
    print("="*60)
    print("Intelligence Module V21 - Test")
    print("="*60)
    
    # Test ensemble disagreement
    scores = {'ai_score': 80, 'quant_score': 50, 'momentum_score': 70}
    result = ENSEMBLE_DISAGREEMENT.compute_disagreement(scores)
    print(f"Ensemble Disagreement: {result}")
    
    # Test block bootstrap
    test_returns = np.random.randn(100) * 0.02
    ci = block_bootstrap_ci(test_returns)
    print(f"Block Bootstrap CI: {ci}")
    
    print("\n[OK] Intelligence Module Ready")
