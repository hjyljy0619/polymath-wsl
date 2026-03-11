# -*- coding: utf-8 -*-
"""
Evolution Policy V1
===================
Controls what can evolve, how much, and what is forbidden.

Core Rules:
1. Delta Limits: Parameters can only change by limited amounts
2. Forbidden Directions: Some changes are never allowed
3. Guardrail Enforcement: Immutable rules are enforced
4. Cooldown: Prevent rapid oscillation

Reference: User Blueprint Section 6
"""

import json
import numpy as np
from pathlib import Path
from typing import Dict, List, Tuple, Any, Optional
from dataclasses import dataclass
from datetime import datetime, timedelta

GUARDRAILS_PATH = 'deployment_guardrails.json'

@dataclass
class EvolutionResult:
    """Result of an evolution attempt."""
    allowed: bool
    original_value: Any
    proposed_value: Any
    final_value: Any
    reason: str
    delta: float = 0.0


class EvolutionPolicy:
    """
    Enforces evolution constraints and guardrails.
    """
    
    def __init__(self, guardrails_path: str = GUARDRAILS_PATH):
        self.guardrails_path = Path(guardrails_path)
        self.guardrails = self._load_guardrails()
        self.last_evolution_time = None
        self.evolution_count_this_week = 0
        self._load_state()
        
    def _load_guardrails(self) -> Dict:
        """Load guardrails configuration."""
        if self.guardrails_path.exists():
            try:
                with open(self.guardrails_path, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except Exception as e:
                print(f"[EvolutionPolicy] Error loading guardrails: {e}")
        
        # Return minimal defaults
        return {
            'immutable': {},
            'evolvable': {},
            'evolution_constraints': {
                'max_challengers': 5,
                'max_weekly_changes': 3,
                'cooldown_after_promotion_days': 14,
                'parameter_delta_limits': {'weights': 0.20, 'thresholds': 0.10}
            }
        }
    
    def _load_state(self):
        """Load evolution state from file."""
        state_path = Path('evolution_policy_state.json')
        if state_path.exists():
            try:
                with open(state_path, 'r', encoding='utf-8') as f:
                    state = json.load(f)
                    self.last_evolution_time = state.get('last_evolution_time')
                    self.evolution_count_this_week = state.get('evolution_count_this_week', 0)
            except:
                pass
    
    def _save_state(self):
        """Save evolution state."""
        state = {
            'last_evolution_time': self.last_evolution_time,
            'evolution_count_this_week': self.evolution_count_this_week,
            'updated_at': datetime.now().isoformat()
        }
        with open('evolution_policy_state.json', 'w', encoding='utf-8') as f:
            json.dump(state, f, indent=2)
    
    # =========================================================================
    # Core Policy Checks
    # =========================================================================
    
    def is_immutable(self, param_name: str) -> bool:
        """Check if a parameter is immutable (cannot evolve)."""
        immutable = self.guardrails.get('immutable', {})
        
        # Check in all immutable sections
        for section in immutable.values():
            if isinstance(section, dict):
                if param_name in section:
                    return True
        
        return False
    
    def get_delta_limit(self, param_name: str, param_type: str = 'weights') -> float:
        """Get the maximum allowed change for a parameter."""
        evolvable = self.guardrails.get('evolvable', {})
        constraints = self.guardrails.get('evolution_constraints', {})
        
        # Check if parameter has specific delta limit
        for section in evolvable.values():
            if isinstance(section, dict) and param_name in section:
                param_info = section[param_name]
                if isinstance(param_info, dict) and 'delta_limit' in param_info:
                    return param_info['delta_limit']
        
        # Fall back to type-based limit
        delta_limits = constraints.get('parameter_delta_limits', {})
        return delta_limits.get(param_type, 0.10)
    
    def get_forbidden_direction(self, param_name: str) -> Optional[str]:
        """Get forbidden direction for a parameter (if any)."""
        constraints = self.guardrails.get('evolution_constraints', {})
        forbidden = constraints.get('forbidden_directions', {})
        return forbidden.get(param_name)
    
    def check_evolution(self,
                       param_name: str,
                       current_value: float,
                       proposed_value: float,
                       param_type: str = 'weights') -> EvolutionResult:
        """
        Check if a proposed parameter change is allowed.
        
        Args:
            param_name: Name of the parameter
            current_value: Current value
            proposed_value: Proposed new value
            param_type: Type of parameter (weights, thresholds, penalties)
            
        Returns:
            EvolutionResult with allowed status and final value
        """
        # 1. Check immutability
        if self.is_immutable(param_name):
            return EvolutionResult(
                allowed=False,
                original_value=current_value,
                proposed_value=proposed_value,
                final_value=current_value,
                reason=f"Parameter '{param_name}' is IMMUTABLE"
            )
        
        # 2. Check forbidden direction
        forbidden_dir = self.get_forbidden_direction(param_name)
        if forbidden_dir:
            if forbidden_dir == 'increase' and proposed_value > current_value:
                return EvolutionResult(
                    allowed=False,
                    original_value=current_value,
                    proposed_value=proposed_value,
                    final_value=current_value,
                    reason=f"Increase of '{param_name}' is FORBIDDEN"
                )
            if forbidden_dir == 'decrease' and proposed_value < current_value:
                return EvolutionResult(
                    allowed=False,
                    original_value=current_value,
                    proposed_value=proposed_value,
                    final_value=current_value,
                    reason=f"Decrease of '{param_name}' is FORBIDDEN"
                )
        
        # 3. Check delta limit
        delta = proposed_value - current_value
        delta_pct = abs(delta / current_value) if current_value != 0 else abs(delta)
        max_delta = self.get_delta_limit(param_name, param_type)
        
        if delta_pct > max_delta:
            # Clip to max allowed change
            if delta > 0:
                clipped_value = current_value * (1 + max_delta)
            else:
                clipped_value = current_value * (1 - max_delta)
            
            return EvolutionResult(
                allowed=True,
                original_value=current_value,
                proposed_value=proposed_value,
                final_value=clipped_value,
                delta=clipped_value - current_value,
                reason=f"Delta clipped from {delta_pct:.1%} to {max_delta:.1%}"
            )
        
        # 4. All checks passed
        return EvolutionResult(
            allowed=True,
            original_value=current_value,
            proposed_value=proposed_value,
            final_value=proposed_value,
            delta=delta,
            reason="Allowed"
        )
    
    def check_weekly_limit(self) -> Tuple[bool, str]:
        """Check if we've exceeded weekly evolution limit."""
        constraints = self.guardrails.get('evolution_constraints', {})
        max_weekly = constraints.get('max_weekly_changes', 3)
        
        if self.evolution_count_this_week >= max_weekly:
            return False, f"Weekly limit reached ({self.evolution_count_this_week}/{max_weekly})"
        
        return True, f"OK ({self.evolution_count_this_week}/{max_weekly})"
    
    def check_cooldown(self, last_promotion_time: str = None) -> Tuple[bool, int]:
        """
        Check if cooldown period has passed.
        
        Returns:
            (allowed, remaining_days)
        """
        if not last_promotion_time:
            return True, 0
        
        constraints = self.guardrails.get('evolution_constraints', {})
        cooldown_days = constraints.get('cooldown_after_promotion_days', 14)
        
        try:
            last_promo = datetime.fromisoformat(last_promotion_time)
            elapsed = (datetime.now() - last_promo).days
            
            if elapsed < cooldown_days:
                return False, cooldown_days - elapsed
            
            return True, 0
        except:
            return True, 0
    
    def record_evolution(self):
        """Record that an evolution occurred."""
        self.last_evolution_time = datetime.now().isoformat()
        self.evolution_count_this_week += 1
        self._save_state()
    
    def reset_weekly_count(self):
        """Reset weekly evolution count (call at start of week)."""
        self.evolution_count_this_week = 0
        self._save_state()
    
    # =========================================================================
    # Batch Operations
    # =========================================================================
    
    def validate_challenger_params(self, 
                                   champion_params: Dict,
                                   challenger_params: Dict) -> Dict[str, EvolutionResult]:
        """
        Validate all parameter changes in a challenger.
        
        Returns dict of {param_name: EvolutionResult}
        """
        results = {}
        
        def compare_dicts(champ: Dict, chall: Dict, prefix: str = ''):
            for key in chall:
                full_key = f"{prefix}.{key}" if prefix else key
                
                if key not in champ:
                    continue
                
                if isinstance(chall[key], dict) and isinstance(champ.get(key), dict):
                    # Check if it's a value dict or nested dict
                    if 'value' in chall[key]:
                        # It's a parameter with value
                        result = self.check_evolution(
                            full_key,
                            champ[key].get('value', champ[key]),
                            chall[key].get('value', chall[key])
                        )
                        results[full_key] = result
                    else:
                        # Recurse
                        compare_dicts(champ[key], chall[key], full_key)
                elif isinstance(chall[key], (int, float)):
                    champ_val = champ.get(key)
                    if isinstance(champ_val, (int, float)):
                        result = self.check_evolution(full_key, champ_val, chall[key])
                        results[full_key] = result
        
        compare_dicts(champion_params, challenger_params)
        return results
    
    def get_max_challengers(self) -> int:
        """Get maximum allowed number of active challengers."""
        constraints = self.guardrails.get('evolution_constraints', {})
        return constraints.get('max_challengers', 5)
    
    def get_immutable_dict(self) -> Dict:
        """Get all immutable parameters."""
        return self.guardrails.get('immutable', {})
    
    def get_evolvable_dict(self) -> Dict:
        """Get all evolvable parameters with their limits."""
        return self.guardrails.get('evolvable', {})


# Singleton
EVOLUTION_POLICY = EvolutionPolicy()


if __name__ == "__main__":
    policy = EvolutionPolicy()
    
    # Test immutable check
    print("Is 'max_single_stock_weight' immutable?", policy.is_immutable('max_single_stock_weight'))
    
    # Test evolution check
    result = policy.check_evolution('ai_score', 0.30, 0.50, 'weights')
    print("Evolution check result:", result)
    
    # Test weekly limit
    allowed, reason = policy.check_weekly_limit()
    print("Weekly limit:", allowed, reason)
    
    print("\n[OK] Evolution Policy Ready")
