# -*- coding: utf-8 -*-
"""
Guardrails Enforcer V1.0
========================
Enforces immutable safety limits and evolvable delta limits.

This module ensures that:
1. Immutable parameters CANNOT be modified by evolution
2. Evolvable parameters respect delta_limit and forbidden_directions
3. Any violation results in immediate rejection

Usage:
    from guardrails_enforcer import GUARDRAILS
    
    # Check if a proposed change is allowed
    allowed, reason = GUARDRAILS.check_proposal(param_name, old_value, new_value)
    
    # Filter proposals to only valid ones
    valid_proposals = GUARDRAILS.filter_proposals(proposals)
"""

import json
from pathlib import Path
from typing import Dict, Any, Tuple, List, Optional

class GuardrailsEnforcer:
    """
    Enforces deployment_guardrails.json rules in code.
    
    Rules:
    - immutable: CANNOT be changed by evolution
    - evolvable: CAN be changed within delta_limit
    - forbidden_directions: Some params can only move one way
    """
    
    def __init__(self, guardrails_path: str = 'deployment_guardrails.json'):
        self.guardrails_path = Path(guardrails_path)
        self.guardrails = self._load_guardrails()
        
        # Extract key sections
        self.immutable = self.guardrails.get('immutable', {})
        self.evolvable = self.guardrails.get('evolvable', {})
        self.constraints = self.guardrails.get('evolution_constraints', {})
        self.forbidden_directions = self.constraints.get('forbidden_directions', {})
        self.delta_limits = self.constraints.get('parameter_delta_limits', {})
    
    def _load_guardrails(self) -> dict:
        """Load guardrails from JSON"""
        if self.guardrails_path.exists():
            try:
                with open(self.guardrails_path, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except Exception as e:
                print(f"[Guardrails] Load failed: {e}")
        return {}
    
    def is_immutable(self, param_name: str) -> bool:
        """Check if parameter is immutable (cannot be changed)"""
        # Check nested immutable sections
        for section_name, section in self.immutable.items():
            if section_name.startswith('_'):
                continue
            if isinstance(section, dict):
                if param_name in section:
                    return True
        return False
    
    def get_delta_limit(self, param_name: str) -> Optional[float]:
        """Get delta limit for evolvable parameter"""
        # Check evolvable sections
        for section_name, section in self.evolvable.items():
            if section_name.startswith('_'):
                continue
            if isinstance(section, dict) and param_name in section:
                param_info = section[param_name]
                if isinstance(param_info, dict):
                    return param_info.get('delta_limit')
        
        # Default delta limits by category
        if 'weight' in param_name.lower():
            return self.delta_limits.get('weights', 0.20)
        if 'threshold' in param_name.lower():
            return self.delta_limits.get('thresholds', 0.10)
        if 'penalty' in param_name.lower():
            return self.delta_limits.get('penalties', 0.10)
        
        return None
    
    def get_forbidden_direction(self, param_name: str) -> Optional[str]:
        """Get forbidden direction for parameter (if any)"""
        return self.forbidden_directions.get(param_name)
    
    def check_proposal(self, 
                       param_name: str, 
                       old_value: Any, 
                       new_value: Any) -> Tuple[bool, str]:
        """
        Check if a parameter change proposal is allowed.
        
        Args:
            param_name: Name of parameter to change
            old_value: Current value
            new_value: Proposed new value
            
        Returns:
            (allowed, reason)
        """
        # 1. Check immutable
        if self.is_immutable(param_name):
            return False, f"IMMUTABLE: {param_name} cannot be modified by evolution"
        
        # 2. Check forbidden direction
        forbidden = self.get_forbidden_direction(param_name)
        if forbidden:
            try:
                old_num = float(old_value)
                new_num = float(new_value)
                
                if forbidden == 'increase' and new_num > old_num:
                    return False, f"FORBIDDEN_DIRECTION: {param_name} cannot increase"
                if forbidden == 'decrease' and new_num < old_num:
                    return False, f"FORBIDDEN_DIRECTION: {param_name} cannot decrease"
            except (ValueError, TypeError):
                pass
        
        # 3. Check delta limit
        delta_limit = self.get_delta_limit(param_name)
        if delta_limit is not None:
            try:
                old_num = float(old_value)
                new_num = float(new_value)
                delta = abs(new_num - old_num)
                
                if delta > delta_limit:
                    return False, f"DELTA_EXCEEDED: {param_name} change {delta:.4f} > limit {delta_limit}"
            except (ValueError, TypeError):
                pass
        
        return True, "OK"
    
    def filter_proposals(self, proposals: List[Dict]) -> Tuple[List[Dict], List[Dict]]:
        """
        Filter proposals to only valid ones.
        
        Args:
            proposals: List of {'param': name, 'old': value, 'new': value} dicts
            
        Returns:
            (valid_proposals, rejected_proposals)
        """
        valid = []
        rejected = []
        
        for proposal in proposals:
            param = proposal.get('param') or proposal.get('param_name')
            old = proposal.get('old') or proposal.get('old_value')
            new = proposal.get('new') or proposal.get('new_value')
            
            allowed, reason = self.check_proposal(param, old, new)
            
            if allowed:
                valid.append(proposal)
            else:
                proposal['reject_reason'] = reason
                rejected.append(proposal)
                print(f"[Guardrails] Rejected: {param} ({reason})")
        
        return valid, rejected
    
    def get_immutable_params(self) -> List[str]:
        """Get list of all immutable parameter names"""
        params = []
        for section_name, section in self.immutable.items():
            if section_name.startswith('_'):
                continue
            if isinstance(section, dict):
                params.extend(section.keys())
        return params
    
    def get_status(self) -> Dict:
        """Get current guardrails status"""
        return {
            'immutable_count': len(self.get_immutable_params()),
            'evolvable_sections': len([k for k in self.evolvable.keys() if not k.startswith('_')]),
            'forbidden_directions': len(self.forbidden_directions),
            'loaded': bool(self.guardrails)
        }


# Singleton instance
GUARDRAILS = GuardrailsEnforcer()


if __name__ == "__main__":
    print("=" * 60)
    print("Guardrails Enforcer V1.0 - Test")
    print("=" * 60)
    
    print(f"\nStatus: {GUARDRAILS.get_status()}")
    print(f"Immutable params: {GUARDRAILS.get_immutable_params()[:5]}...")
    
    # Test proposals
    print("\n[Test] Immutable param:")
    allowed, reason = GUARDRAILS.check_proposal('max_single_stock_weight', 0.15, 0.20)
    print(f"  Result: {allowed} - {reason}")
    
    print("\n[Test] Forbidden direction:")
    allowed, reason = GUARDRAILS.check_proposal('kill_switch_portfolio_mdd', 0.15, 0.20)
    print(f"  Result: {allowed} - {reason}")
    
    print("\n[Test] Valid change:")
    allowed, reason = GUARDRAILS.check_proposal('min_grand_score', 60, 65)
    print(f"  Result: {allowed} - {reason}")
    
    print("\n[OK] Guardrails Enforcer Ready")
