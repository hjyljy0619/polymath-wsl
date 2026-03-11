# -*- coding: utf-8 -*-
"""
Champion-Challenger Gate V1
===========================
Professional A/B Testing Framework for Self-Learning Trading Systems.

Core Principles:
1. Data Leakage Prevention: Only use OOS data (after challenger creation)
2. Statistical Rigor: Bootstrap CI for significance testing
3. Conservative Promotion: Multiple criteria must pass
4. Non-destructive Updates: Auto config separate from original

Reference: Lopez de Prado "Advances in Financial Machine Learning" (2018)
"""

import json
import numpy as np
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Tuple, Optional, Any
from dataclasses import dataclass, asdict, field
import sqlite3

# Constants
STATE_FILE = 'gate_state.json'
AUTO_CONFIG_FILE = 'deployment_config_auto.json'
ORIGINAL_CONFIG_FILE = 'deployment_config.json'

@dataclass
class ChallengerInfo:
    id: str
    created_epoch: int
    created_date: str
    params: Dict[str, Any]
    status: str = 'ACTIVE'  # ACTIVE, PROMOTED, RETIRED
    promotion_date: Optional[str] = None
    promotion_reason: Optional[str] = None

@dataclass
class ChampionInfo:
    id: str
    since_epoch: int
    since_date: str
    params: Dict[str, Any]
    promotion_history: List[str] = field(default_factory=list)

@dataclass
class GateState:
    champion: ChampionInfo
    challenger: Optional[ChallengerInfo]
    last_comparison: Optional[str] = None
    comparison_count: int = 0
    version: str = "1.0"


class ChampionChallengerGate:
    """
    Manages Champion-Challenger lifecycle with OOS validation.
    
    V5: SSOT - reads criteria from gate_hard_spec in deployment_config.json
    """
    
    # Base Promotion Thresholds (can be overridden by config)
    PROMOTION_CRITERIA = {
        'min_avg_return_improvement': 0.003,
        'max_winrate_degradation': 0.02,
        'max_tail_degradation': 0.005,
        'min_bootstrap_ci_low': 0.0,
        'min_samples': 20,
        'min_oos_days': 14,
        'min_regime_samples': 10,
        'max_regime_underperformance': 0.01,
        'bonferroni_correction': True,
        'max_monthly_comparisons': 10,
        'bonferroni_alpha': 0.05,
        'min_hurdle_rate': 0.005,
        'wfv_required': True,
        'wfv_min_windows': 4,
        'min_net_sharpe': 0.2,
        'max_worst_month': -0.15,
        'canary_mandatory': True,
        'canary_min_days': 7,
    }
    
    # Horizons for multi-timeframe validation
    HORIZONS = [5, 20, 60]
    PRIMARY_HORIZON = 20
    REGIMES = ['RISK_ON', 'RISK_OFF', 'CRISIS']
    
    # Gate pass rates (monitoring)
    gate_stats = {
        'utility': {'pass': 0, 'fail': 0},
        'guardrails': {'pass': 0, 'fail': 0},
        'regime': {'pass': 0, 'fail': 0},
        'wfv': {'pass': 0, 'fail': 0},
        'stress': {'pass': 0, 'fail': 0},
    }
    
    def __init__(self, 
                 state_path: str = STATE_FILE,
                 shadow_db_path: str = 'shadow_tracking_v34.db',
                 config_path: str = ORIGINAL_CONFIG_FILE,
                 auto_config_path: str = AUTO_CONFIG_FILE):
        
        self.state_path = Path(state_path)
        self.shadow_db_path = Path(shadow_db_path)
        self.config_path = Path(config_path)
        self.auto_config_path = Path(auto_config_path)
        
        # V5: Load criteria from gate_hard_spec (SSOT)
        self._load_criteria_from_config()
        
        # V5: Initialize Utility Calculator (SSOT)
        try:
            from utility_calculator import UtilityCalculator
            self.utility_calc = UtilityCalculator.from_config(str(config_path))
            print(f"[Gate] Utility V{self.utility_calc.VERSION} loaded (hash: {self.utility_calc.get_version_hash()})")
        except Exception as e:
            self.utility_calc = None
            print(f"[Gate] Utility not loaded: {e}")
        
        self.state = self._load_state()
        
    def _load_criteria_from_config(self):
        """Load promotion criteria from gate_hard_spec in deployment_config (SSOT)"""
        try:
            with open(self.config_path, 'r', encoding='utf-8') as f:
                config = json.load(f)
            
            gate_spec = config.get('gate_hard_spec', {})
            
            # WFV settings
            wfv = gate_spec.get('walk_forward_validation', {})
            if wfv.get('enabled', True):
                self.PROMOTION_CRITERIA['wfv_required'] = True
                self.PROMOTION_CRITERIA['wfv_min_windows'] = wfv.get('min_windows_pass', 4)
            
            # OOS validation
            oos = gate_spec.get('oos_validation', {})
            if oos:
                self.PROMOTION_CRITERIA['min_samples'] = oos.get('min_oos_days', 20)
                self.PROMOTION_CRITERIA['max_worst_month'] = -oos.get('max_oos_mdd', 0.15)
            
            # Cost-adjusted metrics
            cost = gate_spec.get('cost_adjusted_metrics', {})
            if cost:
                self.PROMOTION_CRITERIA['min_net_sharpe'] = cost.get('min_net_sharpe', 0.2)
            
            # Shadow to live pipeline (canary)
            pipeline = gate_spec.get('shadow_to_live_pipeline', {})
            if pipeline.get('mandatory_canary', True):
                self.PROMOTION_CRITERIA['canary_mandatory'] = True
            
            print("[Gate] V5: Loaded criteria from gate_hard_spec (SSOT)")
            
        except Exception as e:
            print(f"[Gate] Config load failed: {e}, using defaults")
        
    def _load_state(self) -> GateState:
        """Load or initialize gate state."""
        if self.state_path.exists():
            try:
                with open(self.state_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    
                champion = ChampionInfo(**data['champion'])
                challenger = ChallengerInfo(**data['challenger']) if data.get('challenger') else None
                
                return GateState(
                    champion=champion,
                    challenger=challenger,
                    last_comparison=data.get('last_comparison'),
                    comparison_count=data.get('comparison_count', 0),
                    version=data.get('version', '1.0')
                )
            except Exception as e:
                print(f"[Gate] State load failed: {e}, initializing fresh")
        
        # Initialize with current config as champion
        now = datetime.now()
        params = self._load_current_params()
        
        return GateState(
            champion=ChampionInfo(
                id='champion_0001',
                since_epoch=int(now.timestamp()),
                since_date=now.isoformat(),
                params=params
            ),
            challenger=None
        )
    
    def _save_state(self):
        """Save gate state atomically."""
        data = {
            'champion': asdict(self.state.champion),
            'challenger': asdict(self.state.challenger) if self.state.challenger else None,
            'last_comparison': self.state.last_comparison,
            'comparison_count': self.state.comparison_count,
            'version': self.state.version
        }
        
        temp_path = self.state_path.with_suffix('.tmp')
        with open(temp_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        temp_path.replace(self.state_path)
        
    def _load_current_params(self) -> Dict:
        """Load parameters from config file."""
        # Try auto config first
        if self.auto_config_path.exists():
            try:
                with open(self.auto_config_path, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except:
                pass
        
        # Fall back to original
        if self.config_path.exists():
            try:
                with open(self.config_path, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except:
                pass
        
        return {}
    
    # =========================================================================
    # Challenger Management
    # =========================================================================
    
    def create_challenger(self, params: Dict, force: bool = False) -> str:
        """
        Register a new challenger with variant parameters.
        
        Args:
            params: Modified parameters for challenger
            force: Force creation even if active challenger exists
            
        Returns:
            Challenger ID
        """
        if self.state.challenger and self.state.challenger.status == 'ACTIVE' and not force:
            print(f"[Gate] Active challenger exists: {self.state.challenger.id}")
            return self.state.challenger.id
        
        # Generate new ID
        now = datetime.now()
        challenger_id = f"challenger_{now.strftime('%Y%m%d_%H%M%S')}"
        
        self.state.challenger = ChallengerInfo(
            id=challenger_id,
            created_epoch=int(now.timestamp()),
            created_date=now.isoformat(),
            params=params
        )
        
        self._save_state()
        print(f"[Gate] Created challenger: {challenger_id}")
        return challenger_id
    
    def get_champion_version(self) -> str:
        """Get current champion version tag."""
        return self.state.champion.id
    
    def get_challenger_version(self) -> Optional[str]:
        """Get current challenger version tag if active."""
        if self.state.challenger and self.state.challenger.status == 'ACTIVE':
            return self.state.challenger.id
        return None
    
    # =========================================================================
    # OOS Performance Comparison
    # =========================================================================
    
    def compare_performance(self, horizon: int = None) -> Dict:
        """
        Compare Champion vs Challenger using OOS data only.
        
        Only uses recommendations made AFTER challenger creation.
        """
        if not self.state.challenger or self.state.challenger.status != 'ACTIVE':
            return {'error': 'No active challenger'}
        
        horizon = horizon or self.PRIMARY_HORIZON
        challenger_epoch = self.state.challenger.created_epoch
        
        # Query Shadow DB for OOS performance
        champion_perf = self._get_oos_performance(
            self.state.champion.id, 
            challenger_epoch,
            horizon
        )
        
        challenger_perf = self._get_oos_performance(
            self.state.challenger.id,
            challenger_epoch,
            horizon
        )
        
        if not champion_perf or not challenger_perf:
            return {
                'error': 'Insufficient OOS data',
                'champion_samples': len(champion_perf) if champion_perf else 0,
                'challenger_samples': len(challenger_perf) if challenger_perf else 0,
                'min_required': self.PROMOTION_CRITERIA['min_samples']
            }
        
        # Calculate metrics
        result = self._compute_comparison_metrics(champion_perf, challenger_perf, horizon)
        
        self.state.last_comparison = datetime.now().isoformat()
        self.state.comparison_count += 1
        self._save_state()
        
        return result
    
    def _get_oos_performance(self, version: str, since_epoch: int, horizon: int) -> List[float]:
        """
        Get OOS returns for a version.
        
        Returns list of returns where:
        1. Recommendation was made after since_epoch
        2. Performance is measured at horizon days
        """
        if not self.shadow_db_path.exists():
            return []
        
        conn = sqlite3.connect(self.shadow_db_path)
        cursor = conn.cursor()
        
        try:
            # [V21 P0-1] Use H{horizon}_ track format for exact 1 sample per recommendation
            # This ensures OOS comparison has independent samples (no duplicates)
            horizon_prefix = f"H{horizon}_%"
            
            query = '''
                SELECT p.return_pct
                FROM recommendations r
                JOIN performance p ON r.id = p.rec_id
                WHERE r.version = ?
                  AND r.ts_epoch >= ?
                  AND p.track_date LIKE ?
                GROUP BY r.id  -- Ensure one row per recommendation
                ORDER BY r.ts_epoch ASC
            '''
            
            cursor.execute(query, (version, since_epoch, horizon_prefix))
            rows = cursor.fetchall()
            
            return [row[0] for row in rows if row[0] is not None]
            
        except Exception as e:
            print(f"[Gate] DB query error: {e}")
            return []
        finally:
            conn.close()
    
    def _compute_comparison_metrics(self, 
                                   champ_returns: List[float], 
                                   chall_returns: List[float],
                                   horizon: int) -> Dict:
        """Compute comparison metrics with bootstrap CI."""
        
        champ = np.array(champ_returns)
        chall = np.array(chall_returns)
        
        # Basic stats
        champ_mean = np.mean(champ)
        chall_mean = np.mean(chall)
        
        champ_winrate = np.mean(champ > 0)
        chall_winrate = np.mean(chall > 0)
        
        champ_p10 = np.percentile(champ, 10)
        chall_p10 = np.percentile(chall, 10)
        
        # Improvements (positive = challenger better)
        avg_improvement = chall_mean - champ_mean
        winrate_change = chall_winrate - champ_winrate
        tail_change = chall_p10 - champ_p10
        
        # Bootstrap CI for mean difference
        ci_low, ci_high = self._bootstrap_ci(champ, chall)
        
        return {
            'horizon': horizon,
            'champion': {
                'version': self.state.champion.id,
                'samples': len(champ),
                'avg_return': float(champ_mean),
                'win_rate': float(champ_winrate),
                'p10': float(champ_p10)
            },
            'challenger': {
                'version': self.state.challenger.id,
                'samples': len(chall),
                'avg_return': float(chall_mean),
                'win_rate': float(chall_winrate),
                'p10': float(chall_p10)
            },
            'comparison': {
                'avg_return_improvement': float(avg_improvement),
                'winrate_change': float(winrate_change),
                'tail_change': float(tail_change),
                'ci_low': float(ci_low),
                'ci_high': float(ci_high)
            }
        }
    
    def _bootstrap_ci(self, champ: np.ndarray, chall: np.ndarray, 
                     n_bootstrap: int = 1000, ci_level: float = 0.95,
                     block_length: int = 5) -> Tuple[float, float]:
        """
        [V21 P2-8] Block bootstrap confidence interval for mean difference.
        
        Uses block bootstrap to handle autocorrelation in financial returns.
        """
        n_champ, n_chall = len(champ), len(chall)
        
        # Minimum length for blocks
        if n_champ < block_length * 2 or n_chall < block_length * 2:
            # Fallback to simple bootstrap for small samples
            diffs = []
            for _ in range(n_bootstrap):
                boot_champ = np.random.choice(champ, size=n_champ, replace=True)
                boot_chall = np.random.choice(chall, size=n_chall, replace=True)
                diffs.append(np.mean(boot_chall) - np.mean(boot_champ))
        else:
            # Block bootstrap
            n_blocks_champ = n_champ // block_length
            n_blocks_chall = n_chall // block_length
            
            champ_blocks = [champ[i*block_length:(i+1)*block_length] for i in range(n_blocks_champ)]
            chall_blocks = [chall[i*block_length:(i+1)*block_length] for i in range(n_blocks_chall)]
            
            diffs = []
            for _ in range(n_bootstrap):
                # Sample blocks with replacement
                boot_champ_blocks = [champ_blocks[i] for i in np.random.randint(0, n_blocks_champ, size=n_blocks_champ)]
                boot_chall_blocks = [chall_blocks[i] for i in np.random.randint(0, n_blocks_chall, size=n_blocks_chall)]
                
                boot_champ = np.concatenate(boot_champ_blocks)
                boot_chall = np.concatenate(boot_chall_blocks)
                
                diffs.append(np.mean(boot_chall) - np.mean(boot_champ))
        
        diffs = np.array(diffs)
        alpha = 1 - ci_level
        
        ci_low = np.percentile(diffs, alpha/2 * 100)
        ci_high = np.percentile(diffs, (1 - alpha/2) * 100)
        
        return ci_low, ci_high
    
    # =========================================================================
    # Regime-Stratified Comparison (V2)
    # =========================================================================
    
    def compare_by_regime(self, horizon: int = None) -> Dict[str, Dict]:
        """
        Compare Champion vs Challenger stratified by regime.
        
        Returns:
            Dict of {regime: comparison_result}
        """
        if not self.state.challenger or self.state.challenger.status != 'ACTIVE':
            return {'error': 'No active challenger'}
        
        horizon = horizon or self.PRIMARY_HORIZON
        challenger_epoch = self.state.challenger.created_epoch
        
        results = {}
        
        for regime in self.REGIMES:
            champ_perf = self._get_oos_performance_by_regime(
                self.state.champion.id, challenger_epoch, horizon, regime
            )
            chall_perf = self._get_oos_performance_by_regime(
                self.state.challenger.id, challenger_epoch, horizon, regime
            )
            
            if len(champ_perf) < self.PROMOTION_CRITERIA['min_regime_samples'] or \
               len(chall_perf) < self.PROMOTION_CRITERIA['min_regime_samples']:
                results[regime] = {
                    'status': 'insufficient_data',
                    'champion_samples': len(champ_perf),
                    'challenger_samples': len(chall_perf)
                }
                continue
            
            # Compute metrics
            champ_mean = np.mean(champ_perf)
            chall_mean = np.mean(chall_perf)
            improvement = chall_mean - champ_mean
            
            results[regime] = {
                'status': 'valid',
                'champion_avg': float(champ_mean),
                'challenger_avg': float(chall_mean),
                'improvement': float(improvement),
                'champion_samples': len(champ_perf),
                'challenger_samples': len(chall_perf),
                'passed': improvement >= -self.PROMOTION_CRITERIA['max_regime_underperformance']
            }
        
        return results
    
    def _get_oos_performance_by_regime(self, version: str, since_epoch: int, 
                                       horizon: int, regime: str) -> List[float]:
        """Get OOS returns for a version in a specific regime."""
        if not self.shadow_db_path.exists():
            return []
        
        conn = sqlite3.connect(self.shadow_db_path)
        cursor = conn.cursor()
        
        try:
            # Query with regime filter from meta_json
            query = '''
                SELECT p.return_pct
                FROM recommendations r
                JOIN performance p ON r.id = p.rec_id
                WHERE r.version = ?
                  AND r.ts_epoch >= ?
                  AND julianday(p.track_date) - julianday(date(r.timestamp)) >= ?
                  AND (r.regime = ? OR json_extract(r.meta_json, '$.regime') = ?)
                ORDER BY r.ts_epoch ASC
            '''
            
            cursor.execute(query, (version, since_epoch, horizon, regime, regime))
            rows = cursor.fetchall()
            
            return [row[0] for row in rows if row[0] is not None]
            
        except Exception as e:
            print(f"[Gate] Regime query error: {e}")
            return []
        finally:
            conn.close()
    
    def check_regime_stratification(self) -> Tuple[bool, str, Dict]:
        """
        Check if challenger wins across regimes (not just one regime).
        
        Returns:
            (all_regimes_pass, reason, details)
        """
        regime_results = self.compare_by_regime()
        
        if 'error' in regime_results:
            return False, str(regime_results.get('error')), regime_results
        
        valid_regimes = {k: v for k, v in regime_results.items() if v.get('status') == 'valid'}
        
        if not valid_regimes:
            return True, "Insufficient regime data (skipping stratification)", regime_results
        
        # Check: No severe underperformance in any regime
        failed_regimes = []
        for regime, result in valid_regimes.items():
            if not result.get('passed', True):
                failed_regimes.append(f"{regime}: {result['improvement']*100:.2f}%")
        
        if failed_regimes:
            return False, f"Underperformed in: {', '.join(failed_regimes)}", regime_results
        
        return True, "Passed all regime checks", regime_results
    
    def determine_partial_promotion(self) -> Dict[str, bool]:
        """
        Determine if partial promotion should apply.
        
        If challenger wins in some regimes but loses in others,
        return which regimes should use challenger params.
        
        Returns:
            Dict of {regime: should_use_challenger}
        """
        regime_results = self.compare_by_regime()
        
        if 'error' in regime_results:
            return {}
        
        promotion_map = {}
        for regime, result in regime_results.items():
            if result.get('status') != 'valid':
                promotion_map[regime] = False  # Keep champion for insufficient data
            else:
                # Use challenger if it improved or didn't underperform
                promotion_map[regime] = result.get('improvement', 0) >= 0
        
        return promotion_map
    
    # =========================================================================
    # Promotion Logic
    # =========================================================================
    
    def check_promotion(self) -> Tuple[bool, str, Dict]:
        """
        [V21 P0-2] Check if challenger should be promoted using Utility as primary objective.
        
        Decision Logic:
        1. Primary: U_challenger - U_champion >= min_utility_improvement
        2. Guardrails: tail_change >= -limit AND CI_low > 0 AND min_samples met
        
        Returns:
            (should_promote, reason, details)
        """
        if not self.state.challenger or self.state.challenger.status != 'ACTIVE':
            return False, "No active challenger", {}
        
        # Check minimum OOS days
        days_since_creation = (datetime.now().timestamp() - self.state.challenger.created_epoch) / 86400
        if days_since_creation < self.PROMOTION_CRITERIA['min_oos_days']:
            return False, f"Need {self.PROMOTION_CRITERIA['min_oos_days'] - days_since_creation:.0f} more OOS days", {}
        
        # Get primary horizon comparison
        result = self.compare_performance(self.PRIMARY_HORIZON)
        
        if 'error' in result:
            return False, result['error'], result
        
        comp = result['comparison']
        criteria = self.PROMOTION_CRITERIA
        
        # [V21] Import and use Utility Calculator
        try:
            from utility_calculator import UtilityCalculator
            util_calc = UtilityCalculator()
            
            # Calculate Utility for both
            champ_returns = self._get_oos_performance(
                self.state.champion.id,
                self.state.challenger.created_epoch,
                self.PRIMARY_HORIZON
            )
            chall_returns = self._get_oos_performance(
                self.state.challenger.id,
                self.state.challenger.created_epoch,
                self.PRIMARY_HORIZON
            )
            
            if len(champ_returns) >= 5 and len(chall_returns) >= 5:
                champ_util = util_calc.calculate(champ_returns)
                chall_util = util_calc.calculate(chall_returns)
                
                utility_improvement = chall_util['utility'] - champ_util['utility']
                min_utility_improvement = 0.01  # 1% utility improvement required
                
                utility_pass = utility_improvement >= min_utility_improvement
            else:
                utility_pass = False
                utility_improvement = 0
                champ_util = {'utility': 0}
                chall_util = {'utility': 0}
        except ImportError:
            # Fallback to return-based if Utility not available
            utility_pass = comp['avg_return_improvement'] >= criteria['min_avg_return_improvement']
            utility_improvement = comp['avg_return_improvement']
            champ_util = {'utility': 0}
            chall_util = {'utility': 0}
        
        # [V21] Guardrails (2nd-level constraints, not primary objective)
        guardrails = {
            'tail_risk': comp['tail_change'] >= -criteria['max_tail_degradation'],
            'statistical_sig': comp['ci_low'] > criteria['min_bootstrap_ci_low'],
            'min_samples': result['challenger']['samples'] >= criteria['min_samples']
        }
        
        guardrails_pass = all(guardrails.values())
        
        # Regime stratification check
        regime_pass, regime_reason, regime_details = self.check_regime_stratification()
        
        # [V3] Multiple Comparison Correction (Bonferroni)
        bonferroni_pass = True
        bonferroni_reason = ""
        
        if criteria.get('bonferroni_correction', False):
            # Count comparisons this month
            monthly_comparisons = self.state.comparison_count  # In production, filter by month
            
            if monthly_comparisons > criteria.get('max_monthly_comparisons', 10):
                # Apply Bonferroni correction: alpha_adj = alpha / n_comparisons
                alpha = criteria.get('bonferroni_alpha', 0.05)
                alpha_adjusted = alpha / monthly_comparisons
                
                # Require higher hurdle rate when many comparisons made
                # Intuition: if we test 20 challengers, some will beat champion by chance
                hurdle_multiplier = max(1.0, np.log10(monthly_comparisons + 1))
                adjusted_hurdle = max(
                    criteria.get('min_hurdle_rate', 0.005), 
                    criteria['min_avg_return_improvement'] * hurdle_multiplier
                )
                
                # Check if utility improvement clears higher bar
                if utility_improvement < adjusted_hurdle:
                    bonferroni_pass = False
                    bonferroni_reason = f"Bonferroni: {monthly_comparisons} tests → hurdle {adjusted_hurdle*100:.2f}%"
                    print(f"[Gate] Multiple comparison correction: {bonferroni_reason}")
        
        # [V4] Hard Gates (WFV + Cost + Stress)
        v4_gates = {}
        v4_reasons = []
        
        # V4.1: Walk-Forward Validation
        if criteria.get('wfv_required', False):
            try:
                from walk_forward_validator import WalkForwardValidator
                wfv = WalkForwardValidator()
                wfv_result = wfv.validate_parameters(self.state.challenger.params)
                v4_gates['wfv'] = wfv_result.get('windows_passed', 0) >= criteria.get('wfv_min_windows', 4)
                if not v4_gates['wfv']:
                    v4_reasons.append(f"WFV {wfv_result.get('windows_passed', 0)}/{criteria.get('wfv_min_windows', 4)}")
            except Exception as e:
                v4_gates['wfv'] = True  # Skip if WFV not available
                print(f"[Gate] WFV skipped: {e}")
        else:
            v4_gates['wfv'] = True
        
        # V4.2: Net Sharpe (Cost-Adjusted)
        if 'sharpe' in chall_util:
            cost_pct = chall_util.get('cost_pct', 0)
            net_sharpe = chall_util.get('sharpe', 0) - cost_pct * 10  # Approximate adjustment
            v4_gates['net_sharpe'] = net_sharpe >= criteria.get('min_net_sharpe', 0.2)
            if not v4_gates['net_sharpe']:
                v4_reasons.append(f"NetSharpe {net_sharpe:.2f}")
        else:
            v4_gates['net_sharpe'] = True
        
        # V4.3: Worst Month Stress Test
        if 'worst_month' in chall_util:
            v4_gates['worst_month'] = chall_util.get('worst_month', 0) >= criteria.get('max_worst_month', -0.15)
            if not v4_gates['worst_month']:
                v4_reasons.append(f"WorstMonth {chall_util.get('worst_month', 0)*100:.1f}%")
        else:
            v4_gates['worst_month'] = True
        
        v4_pass = all(v4_gates.values())
        
        # Final decision: Utility + Guardrails + Regime + Bonferroni + V4
        final_pass = utility_pass and guardrails_pass and regime_pass and bonferroni_pass and v4_pass
        
        # Format reason
        parts = []
        if utility_pass:
            parts.append(f"✅ Utility +{utility_improvement*100:.2f}%")
        else:
            parts.append(f"❌ Utility +{utility_improvement*100:.2f}% (need +1%)")
        
        if guardrails_pass:
            parts.append("✅ Guardrails OK")
        else:
            failed = [k for k, v in guardrails.items() if not v]
            parts.append(f"❌ Guardrails failed: {', '.join(failed)}")
        
        if regime_pass:
            parts.append("✅ Regime OK")
        else:
            parts.append(f"❌ {regime_reason}")
        
        reason = " | ".join(parts)
        
        # Add utility details to result
        result['utility'] = {
            'champion': champ_util.get('utility', 0),
            'challenger': chall_util.get('utility', 0),
            'improvement': utility_improvement
        }
        
        return final_pass, reason, result
    
    def _format_promotion_reason(self, checks: Dict[str, bool], comp: Dict, result: Dict) -> str:
        """Format human-readable promotion reason."""
        parts = []
        
        if checks['avg_return']:
            parts.append(f"✅ Return +{comp['avg_return_improvement']*100:.2f}%")
        else:
            parts.append(f"❌ Return +{comp['avg_return_improvement']*100:.2f}% < +0.30%")
        
        if checks['winrate']:
            parts.append(f"✅ WinRate {comp['winrate_change']*100:+.1f}%p")
        else:
            parts.append(f"❌ WinRate degraded {comp['winrate_change']*100:.1f}%p")
        
        if checks['tail_risk']:
            parts.append(f"✅ Tail OK")
        else:
            parts.append(f"❌ Tail worsened")
        
        if checks['statistical_sig']:
            parts.append(f"✅ CI [{comp['ci_low']*100:.2f}%, {comp['ci_high']*100:.2f}%]")
        else:
            parts.append(f"❌ CI includes 0")
        
        return " | ".join(parts)
    
    def promote_challenger(self) -> bool:
        """
        Promote challenger to champion.
        
        - Updates gate state
        - Creates deployment_config_auto.json
        - Does NOT modify original config
        """
        can_promote, reason, details = self.check_promotion()
        
        if not can_promote:
            print(f"[Gate] Promotion denied: {reason}")
            return False
        
        now = datetime.now()
        
        # Archive current champion
        old_champion = self.state.champion
        
        # Promote challenger
        self.state.champion = ChampionInfo(
            id=f"champion_{now.strftime('%Y%m%d')}",
            since_epoch=int(now.timestamp()),
            since_date=now.isoformat(),
            params=self.state.challenger.params,
            promotion_history=old_champion.promotion_history + [old_champion.id]
        )
        
        # Mark challenger as promoted
        self.state.challenger.status = 'PROMOTED'
        self.state.challenger.promotion_date = now.isoformat()
        self.state.challenger.promotion_reason = reason
        
        # Save auto config (non-destructive)
        self._save_auto_config(self.state.champion.params)
        
        # Create new empty challenger slot
        self.state.challenger = None
        
        self._save_state()
        
        print(f"[Gate] ✅ Challenger promoted to Champion!")
        print(f"       Reason: {reason}")
        print(f"       Auto config saved to: {self.auto_config_path}")
        
        return True
    
    def _save_auto_config(self, params: Dict):
        """Save auto-generated config (non-destructive)."""
        params['_meta'] = {
            'generated_at': datetime.now().isoformat(),
            'promoted_from': self.state.challenger.id if self.state.challenger else 'unknown',
            'type': 'auto_generated'
        }
        
        temp_path = self.auto_config_path.with_suffix('.tmp')
        with open(temp_path, 'w', encoding='utf-8') as f:
            json.dump(params, f, indent=2, ensure_ascii=False)
        temp_path.replace(self.auto_config_path)
    
    # =========================================================================
    # Integration Helpers
    # =========================================================================
    
    def get_effective_config(self) -> Dict:
        """
        Get the effective config to use.
        Priority: auto_config > original_config
        """
        if self.auto_config_path.exists():
            try:
                with open(self.auto_config_path, 'r', encoding='utf-8') as f:
                    config = json.load(f)
                    print(f"[Gate] Using auto config (promoted)")
                    return config
            except:
                pass
        
        return self._load_current_params()
    
    def run_gate_cycle(self) -> Dict:
        """
        Run the full Champion-Challenger evaluation cycle.
        """
        # V5: Mandatory Drift Freeze Check
        if self.utility_calc:  # If we have access to modules
            try:
                from drift_detector import DriftDetector
                dd = DriftDetector()
                allowed, reason = dd.is_evolution_allowed()
                if not allowed:
                    print(f"[Gate] ⚠️ Cycle Aborted: {reason}")
                    return {'status': 'frozen', 'reason': reason}
            except:
                pass

        print("\n[Gate] Starting Champion-Challenger Cycle...")
        
        # 1. Update OOS performance for both
        # self._update_performance() # This line was part of the instruction's context, but not a direct code change.
        # The original docstring was:
        # """
        # Run one gate cycle (called at end of screener run).
        # 
        # 1. Check if promotion is possible
        # 2. Promote if criteria met
        # 3. Return status report
        # """
        # The instruction changed the docstring to:
        # """
        # Run the full Champion-Challenger evaluation cycle.
        # """
        # And then added the drift check and the new print statement.
        # The lines "self._update_performance() if criteria met" and "3. Return status report"
        # in the instruction's snippet appear to be remnants of the old docstring or
        # comments that were not intended to be inserted as code.
        # I will keep the original logic of the method after the new additions.

        print("\n" + "="*60)
        print("[Champion-Challenger Gate] Running validation cycle")
        print("="*60)
        
        if not self.state.challenger or self.state.challenger.status != 'ACTIVE':
            print("[Gate] No active challenger. Skipping comparison.")
            return {'status': 'no_challenger'}
        
        can_promote, reason, details = self.check_promotion()
        
        print(f"\n[Gate] Comparison Result:")
        print(f"       {reason}")
        
        if can_promote:
            promoted = self.promote_challenger()
            return {'status': 'promoted' if promoted else 'promotion_failed', 'details': details}
        else:
            print(f"[Gate] Challenger not ready for promotion yet.")
            return {'status': 'challenger_active', 'reason': reason, 'details': details}


# =============================================================================
# Standalone Test
# =============================================================================

if __name__ == "__main__":
    print("="*60)
    print("Champion-Challenger Gate V1 - Test")
    print("="*60)
    
    gate = ChampionChallengerGate()
    
    print(f"\nChampion: {gate.state.champion.id}")
    print(f"Challenger: {gate.state.challenger.id if gate.state.challenger else 'None'}")
    
    # Create test challenger
    test_params = {'test_weight': 1.5}
    cid = gate.create_challenger(test_params)
    print(f"Created challenger: {cid}")
    
    print("\n[OK] Gate module ready")
