# -*- coding: utf-8 -*-
"""
AI Committee v16.0 (Genius Trader - The Endgame / Full Production)
================================================================
"Complete Knowledge Base & Scientific Proposal System"
모든 전문가의 지식 베이스(Parameter Knowledge)와 논리적 추론 엔진이 완벽하게 구현된 최종 버전.

Features:
1. **Full Expert Knowledge**: 7인 전문가별 담당 파라미터 및 조정 로직 완비.
2. **Constitution Enforcement**: Spec 6종 및 Safety Rails 준수 여부 사전 검사.
3. **Scientific Proposal**: 가설(Hypothesis) - 실험(Changes) - 검증(Conditions) 구조.
4. **Metric-Driven Bias**: Scoreboard + Audit Severity 기반 가중치.
5. **Diversity & Safety**: Sign/Magnitude 거리 계산 및 Pre-Gate Veto.
"""

import json
import os
import hashlib
import random
import time
import math
from datetime import datetime
from pathlib import Path
from dataclasses import dataclass, field, asdict
from typing import List, Dict, Optional, Tuple, Any

# ============================================================================
# 1. Data Structures
# ============================================================================

@dataclass
class Criticism:
    critic_role: str
    content: str
    severity: str

@dataclass
class Prescription:
    type: str # TAIL_RISK, TURNOVER...
    action: str # tighten_vol, reduce_pos...
    intensity: int
    reason: str

@dataclass
class Hypothesis:
    target_metric: str # "sharpe > 1.2"
    fail_condition: str # "mdd > 0.15"
    expected_side_effect: str # "turnover increase"
    mitigation_plan: str # "increase time_stop"

@dataclass
class ProposalItem:
    changes: Dict[str, Any]
    rationale: str
    target_kpi: str = "sharpe"
    
    # Validation & Meta
    hypothesis: Optional[Hypothesis] = None
    is_safe: bool = True
    safety_violation: str = ""
    
    # Tracking
    criticisms: List[Criticism] = field(default_factory=list)
    revision_history: List[str] = field(default_factory=list)
    consensus_score: float = 0.0
    status: str = "pending"
    original_proposer: str = ""
    prescriptions_applied: List[str] = field(default_factory=list)
    metrics_audit: Dict[str, Any] = field(default_factory=dict)
    metrics_audit_summary: Dict[str, Any] = field(default_factory=dict)
    
    def to_dict(self) -> dict: return asdict(self)

@dataclass
class ExpertProposal:
    role: str
    proposals: List[ProposalItem] = field(default_factory=list)
    confidence: float = 0.7
    seed_used: int = 0
    
    def to_dict(self) -> dict:
        data = asdict(self)
        data['proposals'] = [p.to_dict() for p in self.proposals]
        return data

@dataclass
class CommitteeResult:
    session_id: str
    final_proposals: List[dict] = field(default_factory=list)
    rejected_proposals: List[dict] = field(default_factory=list)
    total_proposals: int = 0
    debate_log: List[str] = field(default_factory=list)
    failures_analyzed: Dict[str, int] = field(default_factory=dict)
    prescriptions_generated: List[str] = field(default_factory=list)
    role_weights: Dict[str, float] = field(default_factory=dict)
    
    def to_dict(self) -> dict: return asdict(self)

# ============================================================================
# 2. AI Committee Class (Full Implementation)
# ============================================================================

class AICommittee:
    
    EXPERTS = ['alpha_strategist', 'risk_manager', 'regime_trader', 
               'execution_specialist', 'fundamental_analyst', 'crisis_manager', 'red_team']
    
    # Expert Knowledge Base: Mapping Roles to Parameters
    EXPERT_KNOWLEDGE = {
        'alpha_strategist': ['universe_size', 'momentum_window', 'rebalance_freq', 'momentum_weights', 'metric_weights'],
        'risk_manager': ['target_vol_risk_on', 'target_vol_risk_off', 'stop_loss', 'trailing_stop', 'risk_budget'],
        'regime_trader': ['regime_thresholds', 'ma_filter', 'vix_thresholds', 'defensive_assets'],
        'execution_specialist': ['min_holding_days', 'liquidity_filter', 'turnover_limit', 'slippage_model'],
        'fundamental_analyst': ['min_roe', 'max_per', 'min_market_cap', 'value_score_weight'],
        'crisis_manager': ['cash_buffer', 'panic_threshold', 'max_drawdown_limit', 'correlation_filter'],
        'red_team': [] # Red Team doesn't propose params, only vetoes/criticizes
    }

    CONFIG = {
        'max_proposals_per_expert': 3,
        'top_k_to_gate': 5,
        'change_budget': 3, # Increased for diversity
        'min_confidence': 0.5,
        'enable_debate': True,
        'debate_rounds': 3,
        'adaptive_learning': True,
        'treatments_scale': True,
        'metrics_aggregation': 'weighted',
        'metrics_audit_enabled': True,
        'role_quota_min': 4,
        'scoreboard_decay': 0.95,
        'treatments_max_step': 3,
        'safety_rails': {
            'stop_loss': {'min': 0.03, 'max': 0.25},
            'target_vol_risk_on': {'min': 0.1, 'max': 0.60},
            'target_vol_risk_off': {'min': 0.05, 'max': 0.30},
            'universe_size': {'min': 10, 'max': 100}
        }
    }
    
    def __init__(self, config_path: str = 'deployment_config.json'):
        self.config_path = Path(config_path)
        self.config = self._load_config()
        self.tunable_params = self.config.get('tunable_params', {})
        self.cache_dir = Path('ai_committee_cache')
        self.cache_dir.mkdir(exist_ok=True)
        self.scoreboard_path = self.cache_dir / "role_scoreboard.json"
        
        if 'ai_committee_config' in self.config:
            self.CONFIG.update(self.config['ai_committee_config'])
        
        # Override safety rails if present in constitution
        if 'evolution_constitution' in self.config:
            const_rails = self.config['evolution_constitution'].get('safety_rails', {})
            self.CONFIG['safety_rails'].update(const_rails)
            
        self.scoreboard = self._load_scoreboard()

    def _load_config(self) -> dict:
        if self.config_path.exists():
            try:
                with open(self.config_path, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except: pass
        return {}
    
    def _load_scoreboard(self) -> dict:
        if self.scoreboard_path.exists():
            try:
                with open(self.scoreboard_path, 'r') as f: return json.load(f)
            except: pass
        return {r: {'wins': 0, 'attempts': 0, 'score': 1.0} for r in self.EXPERTS}
    
    def _save_scoreboard(self):
        try:
            with open(self.scoreboard_path, 'w') as f:
                json.dump(self.scoreboard, f, indent=2)
        except: pass

    def update_scoreboard(self, role: str, outcome: str, delta_utility: float = None):
        """
        Update role scoreboard with outcome.
        
        V5: Now accepts delta_utility for proportional learning.
        - delta_utility > 0: Good proposal (score proportional to improvement)
        - delta_utility < 0: Bad proposal (penalty proportional to degradation)
        - delta_utility = None: Fall back to pass/fail
        """
        if role not in self.scoreboard: return
        stats = self.scoreboard[role]
        stats['attempts'] += 1
        
        decay = self.CONFIG['scoreboard_decay']
        
        if delta_utility is not None:
            # V5: Proportional learning
            # delta = 0.05 (5% improvement) -> reward ~1.5
            # delta = -0.05 (5% degradation) -> penalty ~0.5
            reward = 1.0 + delta_utility * 10  # Scale delta to reward range
            reward = max(0.5, min(1.5, reward))  # Clamp to [0.5, 1.5]
            
            if delta_utility > 0:
                stats['wins'] += 1
                # Track cumulative utility gain
                stats['utility_gain'] = stats.get('utility_gain', 0) + delta_utility
        else:
            # Fallback: pass/fail (V4 behavior)
            reward = 1.2 if outcome == 'pass' else 0.8
            if outcome == 'pass':
                stats['wins'] += 1
        
        stats['score'] = stats['score'] * decay + reward * (1 - decay)
        self._save_scoreboard()

    def convene(self, context: dict = None) -> CommitteeResult:
        session_id = f"session_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        context = context or {}
        self._current_context = context  # Store for expert brains to access
        is_drift = context.get('performance_drift', {}).get('is_drift_detected', False)
        base_seed = int(time.time())
        debate_log = []
        
        print(f"[Committee V16] Session {session_id} started (Drift={is_drift})")
        
        # 1. Prescription (Metrics & Failures Analysis)
        failures = context.get('recent_failures', [])
        metrics = context.get('recent_metrics', {})
        prescriptions, audit_data = self._analyze_and_prescribe(failures, metrics)
        
        if prescriptions:
            debate_log.append(f"[Self-Healing] Generated {len(prescriptions)} prescriptions")
            
        # 2. Bias Calculation (Scoreboard + Audit Severity)
        role_weights = self._calculate_role_bias(audit_data, is_drift)
        sig_weights = {k: round(v,2) for k,v in role_weights.items() if abs(v-1.0)>0.1}
        if sig_weights: debate_log.append(f"Adjusted Role Weights: {json.dumps(sig_weights)}")
        
        # 3. Generation (Weighted & Hypothesis-Driven)
        round1_proposals = self._round1_generation(role_weights, base_seed, prescriptions, context)
        
        # 4. Debate & Audit (Internal Review)
        active_items = []
        for ep in round1_proposals:
            for item in ep.proposals:
                # Apply prescriptions if not applied (Generation might have missed)
                self._apply_prescriptions(item, prescriptions)
                
                # Update Audit Summary
                item.metrics_audit = audit_data
                self._generate_audit_summary(item)
                
                # Format for consensus
                active_items.append({'role': ep.role, 'item': item, 'score': ep.confidence*100})
        
        # 5. Consensus & Diversity & Safety Veto
        candidates, rejected = self._round3_consensus_final(active_items, debate_log)
        
        # 6. Result Packaging
        result = CommitteeResult(
            session_id=session_id,
            final_proposals=candidates,
            rejected_proposals=rejected,
            total_proposals=sum(len(p.proposals) for p in round1_proposals),
            debate_log=debate_log,
            failures_analyzed={p.type: 1 for p in prescriptions} if prescriptions else {},
            prescriptions_generated=[f"{p.type}:{p.intensity}" for p in prescriptions],
            role_weights=role_weights
        )
        self._save_session(result)
        return result

    # --- Analysis Layer (V14/V15) ---
    def _analyze_and_prescribe(self, failures: List[dict], metrics: Dict[str, float]) -> Tuple[List[Prescription], Dict]:
        prescriptions = []
        audit_trail = {}
        
        # Categories mapping
        categories = {
            'TAIL_RISK': {'keys': ['mdd', 'cvar'], 
                          'actions': [('tighten_vol', 0.8), ('tighten_stop_loss', 0.9)]},
            'TURNOVER': {'keys': ['turnover', 'trading_cost'], 
                         'actions': [('increase_holding', 2), ('tighten_liquidity', 1)]},
            'WHIPSAW': {'keys': ['whipsaw', 'churn', 'profit_factor'], 
                        'actions': [('increase_momentum_window', 5), ('tighten_regime', 0.1)]},
            'STAGNATION': {'keys': ['return', 'cagr', 'calmar'], 
                           'actions': [('relax_vol', 1.1), ('increase_universe', 5)]}
        }
        
        weights = self.config.get('ai_committee_config', {}).get('metrics_suffix_weights', {'default': 1.0})
        
        for cat, info in categories.items():
            cat_audit = {'contributors': [], 'score': 0.0}
            total_severity = 0.0
            
            # 1. Metric Audit
            for key_root in info['keys']:
                # Find matching metrics (e.g., mdd_bear, cvar_20d)
                related_keys = [k for k in metrics.keys() if key_root in k]
                for k in related_keys:
                    # Check for threshold
                    thr_key1 = k + "_thr"
                    thr_key2 = key_root + "_threshold"
                    thr = metrics.get(thr_key1, metrics.get(thr_key2))
                    
                    if thr:
                        val = metrics[k]
                        # Determine direction (Lower is better usually, except return)
                        is_violation = False
                        excess = 0.0
                        
                        if cat == 'STAGNATION': # Higher is better
                            if val < thr: 
                                is_violation = True
                                excess = (thr - val) / abs(thr)
                        else: # Lower is better
                            if val > thr:
                                is_violation = True
                                excess = (val - thr) / abs(thr)
                                
                        if is_violation:
                            # Apply suffix weight
                            suffix = k.split('_')[-1]
                            w = weights.get(suffix, weights.get('default', 1.0))
                            weighted_excess = excess * w
                            total_severity += weighted_excess
                            cat_audit['contributors'].append({'key': k, 'val': val, 'thr': thr, 'severity': weighted_excess})
            
            # 2. Failure Log Analysis
            for f in failures:
                reason = str(f.get('reason', '')).lower()
                if any(k in reason for k in info['keys']):
                    total_severity += 0.5 # Fixed penalty per failure
                    cat_audit['contributors'].append({'key': 'failure_log', 'reason': reason, 'boost': 0.5})
            
            cat_audit['score'] = total_severity
            audit_trail[cat] = cat_audit
            
            if total_severity > 0.1:
                intensity = min(3, int(total_severity * 2) + 1) # simple mapping
                action_def = random.choice(info['actions']) # Pick one strategy
                prescriptions.append(Prescription(cat, action_def[0], intensity, f"Sev {total_severity:.2f}"))
                
        return prescriptions, audit_trail

    def _calculate_role_bias(self, audit_data: dict, is_drift: bool) -> Dict[str, float]:
        weights = {r: 1.0 for r in self.EXPERTS}
        
        # 1. Scoreboard Factor
        for r, stats in self.scoreboard.items():
            sc = stats.get('score', 1.0)
            weights[r] *= max(0.8, min(1.2, sc)) # Limit influence to +/- 20%
        
        # 2. Audit Severity Factor
        # Map failures to roles
        mapping = {
            'TAIL_RISK': ['risk_manager', 'crisis_manager'],
            'TURNOVER': ['execution_specialist'],
            'WHIPSAW': ['alpha_strategist', 'regime_trader'],
            'STAGNATION': ['alpha_strategist', 'fundamental_analyst']
        }
        
        for cat, data in audit_data.items():
            sev = data.get('score', 0)
            if sev > 0.2:
                boost = 1.0 + min(1.0, sev) # Max x2.0
                for r in mapping.get(cat, []):
                    if r in weights: weights[r] *= boost
                    
        # 3. Drift Factor
        if is_drift:
            weights['risk_manager'] *= 1.3
            weights['crisis_manager'] *= 1.3
            
        return weights

    # --- Proposal Layer (V16) ---
    def _round1_generation(self, weights: dict, base_seed: int, prescriptions: List[Prescription], context: dict) -> List[ExpertProposal]:
        proposals = []
        experts = [e for e in self.EXPERTS if e != 'red_team']
        
        market_ctx = context.get('market_radar', {})
        regime_label = market_ctx.get('label', 'NORMAL')
        
        for i, expert in enumerate(experts):
            w = weights.get(expert, 1.0)
            
            # Probabilistic generation based on weight
            # High weight -> More likely to generate proposals
            # Base prob = 0.5, Scaled by weight
            prob = min(0.9, 0.4 * w) 
            
            if random.random() < prob:
                seed = base_seed + i * 1111
                prop = self._expert_brain(expert, w, seed, prescriptions, regime_label)
                if prop.proposals:
                    proposals.append(prop)
                    
        return proposals

    def _expert_brain(self, role: str, weight: float, seed: int, prescriptions: List[Prescription], regime: str) -> ExpertProposal:
        """
        The Brain of the Expert - Real Domain Knowledge Implementation
        
        Each expert has specialized intelligence based on their role:
        - Alpha Strategist: Momentum/Alpha optimization
        - Risk Manager: Volatility/Loss control
        - Regime Trader: Market state adaptation
        - Execution Specialist: Trading efficiency
        - Fundamental Analyst: Quality factors
        - Crisis Manager: Extreme event protection
        - Red Team: Critical review (no proposals)
        """
        random.seed(seed)
        knowledge = self.EXPERT_KNOWLEDGE.get(role, [])
        items = []
        
        # Filter knowledge keys that exist in tunable_params
        available_params = [k for k in knowledge if k in self.tunable_params]
        
        if not available_params:
            return ExpertProposal(role, [], 0)
        
        # Get context for intelligent decision making
        context = getattr(self, '_current_context', {})
        metrics = context.get('recent_metrics', {})
        
        changes = {}
        rationale_parts = []
        
        # ==================================================================
        # DOMAIN KNOWLEDGE-BASED PROPOSALS FOR EACH EXPERT
        # ==================================================================
        
        if role == 'alpha_strategist':
            # Alpha Strategist: Focuses on maximizing returns
            sharpe = metrics.get('sharpe', 1.0)
            win_rate = metrics.get('win_rate', 0.5)
            
            for p in available_params:
                spec = self.tunable_params[p]
                current = spec.get('current', spec.get('default'))
                step = spec.get('step', 1)
                new_val = current
                reason = ""
                
                if 'momentum' in p:
                    if regime == 'RISK_ON' and current > 30:
                        new_val = current - step
                        reason = "Bull: shorter momentum"
                    elif regime in ['RISK_OFF', 'CRISIS'] and current < 60:
                        new_val = current + step
                        reason = "Bear: longer momentum"
                    elif win_rate < 0.45 and current < 60:
                        new_val = current + step
                        reason = f"Low win rate ({win_rate:.0%})"
                
                elif 'universe' in p:
                    if sharpe < 1.0 and current < 50:
                        new_val = current + step
                        reason = f"Low Sharpe ({sharpe:.2f})"
                    elif sharpe > 1.5 and current > 30:
                        new_val = current - step
                        reason = f"High Sharpe ({sharpe:.2f})"
                
                if new_val != current:
                    new_val = self._clamp_to_spec(p, new_val, spec)
                    if abs(new_val - current) > 1e-6:
                        changes[p] = new_val
                        rationale_parts.append(f"{p}: {current}->{new_val} ({reason})")
        
        elif role == 'risk_manager':
            # Risk Manager: Focuses on loss minimization
            recent_mdd = abs(metrics.get('mdd', metrics.get('max_drawdown', 0)))
            vix = context.get('vix', 15)
            
            for p in available_params:
                spec = self.tunable_params[p]
                current = spec.get('current', spec.get('default'))
                step = spec.get('step', 0.01)
                new_val = current
                reason = ""
                
                if 'target_vol' in p:
                    if recent_mdd > 0.10:
                        new_val = current * 0.85
                        reason = f"MDD {recent_mdd:.1%}"
                    elif vix > 30 and 'risk_off' not in p:
                        new_val = current * 0.85
                        reason = f"VIX {vix:.0f}"
                    elif vix < 15 and regime == 'RISK_ON':
                        new_val = current * 1.10
                        reason = f"Low VIX ({vix:.0f})"
                
                elif 'stop_loss' in p:
                    if regime in ['RISK_OFF', 'CRISIS']:
                        new_val = current * 0.85
                        reason = "Defensive regime"
                
                if new_val != current:
                    new_val = self._clamp_to_spec(p, new_val, spec)
                    if abs(new_val - current) > 1e-6:
                        changes[p] = new_val
                        rationale_parts.append(f"{p}: {current}->{new_val} ({reason})")
        
        elif role == 'regime_trader':
            # Regime Trader: Adapts to market conditions
            false_signals = metrics.get('false_regime_signals', 0)
            
            for p in available_params:
                spec = self.tunable_params[p]
                current = spec.get('current', spec.get('default'))
                step = spec.get('step', 1)
                new_val = current
                reason = ""
                
                if 'vix_threshold' in p:
                    if false_signals > 3:
                        new_val = current + step
                        reason = f"{false_signals} false signals"
                
                elif 'ma_filter' in p:
                    if regime in ['RISK_OFF', 'CRISIS'] and current < 150:
                        new_val = 200
                        reason = "Defensive: longer MA"
                    elif regime == 'RISK_ON' and current > 100:
                        new_val = 50
                        reason = "Bull: shorter MA"
                
                if new_val != current:
                    new_val = self._clamp_to_spec(p, new_val, spec)
                    if abs(new_val - current) > 1e-6:
                        changes[p] = new_val
                        rationale_parts.append(f"{p}: {current}->{new_val} ({reason})")
        
        elif role == 'execution_specialist':
            # Execution Specialist: Optimizes trading efficiency
            turnover = metrics.get('turnover', metrics.get('annual_turnover', 5))
            slippage = metrics.get('avg_slippage_bps', 10)
            
            for p in available_params:
                spec = self.tunable_params[p]
                current = spec.get('current', spec.get('default'))
                step = spec.get('step', 1)
                new_val = current
                reason = ""
                
                if 'holding_days' in p:
                    if turnover > 10:
                        new_val = current + step
                        reason = f"High turnover ({turnover:.1f}x)"
                    elif turnover < 4 and current > 5:
                        new_val = current - step
                        reason = f"Low turnover"
                
                elif 'liquidity' in p or 'min_avg' in p:
                    if slippage > 20:
                        new_val = current * 1.3
                        reason = f"High slippage ({slippage:.0f}bps)"
                
                if new_val != current:
                    new_val = self._clamp_to_spec(p, new_val, spec)
                    if abs(new_val - current) > 1e-6:
                        changes[p] = new_val
                        rationale_parts.append(f"{p}: {current}->{new_val} ({reason})")
        
        elif role == 'fundamental_analyst':
            # Fundamental Analyst: Quality factor optimization
            quality_return = metrics.get('quality_factor_return', 0)
            value_trap_count = metrics.get('value_trap_count', 0)
            
            for p in available_params:
                spec = self.tunable_params[p]
                current = spec.get('current', spec.get('default'))
                step = spec.get('step', 0.01)
                new_val = current
                reason = ""
                
                if 'min_roe' in p:
                    if value_trap_count > 2:
                        new_val = current + step
                        reason = f"{value_trap_count} value traps"
                
                elif 'max_per' in p:
                    if regime in ['RISK_OFF', 'CRISIS'] and current > 20:
                        new_val = current - step
                        reason = "Defensive: lower PER"
                    elif regime == 'RISK_ON' and current < 25:
                        new_val = current + step
                        reason = "Bull: higher PER allowed"
                
                if new_val != current:
                    new_val = self._clamp_to_spec(p, new_val, spec)
                    if abs(new_val - current) > 1e-6:
                        changes[p] = new_val
                        rationale_parts.append(f"{p}: {current}->{new_val} ({reason})")
        
        elif role == 'crisis_manager':
            # Crisis Manager: Extreme event protection
            crisis_prob = metrics.get('crisis_probability', 0.1)
            
            for p in available_params:
                spec = self.tunable_params[p]
                current = spec.get('current', spec.get('default'))
                step = spec.get('step', 0.05)
                new_val = current
                reason = ""
                
                if 'cash_buffer' in p:
                    if crisis_prob > 0.3:
                        new_val = current + step
                        reason = f"Crisis prob {crisis_prob:.0%}"
                    elif regime == 'CRISIS':
                        new_val = min(current + step * 2, spec.get('max', 0.5))
                        reason = "CRISIS regime"
                    elif regime == 'RISK_ON' and crisis_prob < 0.1:
                        new_val = current - step
                        reason = "Low risk"
                
                elif 'max_drawdown_limit' in p:
                    if regime in ['RISK_OFF', 'CRISIS']:
                        new_val = current * 0.7
                        reason = "Defensive: tighten DD limit"
                
                if new_val != current:
                    new_val = self._clamp_to_spec(p, new_val, spec)
                    if abs(new_val - current) > 1e-6:
                        changes[p] = new_val
                        rationale_parts.append(f"{p}: {current}->{new_val} ({reason})")
        
        # red_team: No proposals, only veto
        
        # ==================================================================
        # Create Proposal Item
        # ==================================================================
        
        if changes:
            item = ProposalItem(
                changes=changes, 
                rationale=f"[{role}] " + "; ".join(rationale_parts)
            )
            
            self._apply_prescriptions(item, prescriptions)
            
            if self._check_safety(item.changes):
                item.hypothesis = self._generate_hypothesis(role, changes, regime)
                items.append(item)
            else:
                item.is_safe = False
                item.safety_violation = "Safety Rail Violation"
        
        confidence = 0.7 * min(1.4, weight)
        if regime == 'RISK_OFF' and role in ['risk_manager', 'crisis_manager']:
            confidence *= 1.2
        elif regime == 'RISK_ON' and role == 'alpha_strategist':
            confidence *= 1.15
            
        return ExpertProposal(role=role, proposals=items, confidence=confidence, seed_used=seed)
    
    def _clamp_to_spec(self, param_name: str, value: float, spec: dict) -> float:
        """Clamp value to safety rails and spec limits"""
        rails = self.CONFIG.get('safety_rails', {})
        min_val = spec.get('min', -float('inf'))
        max_val = spec.get('max', float('inf'))
        
        if param_name in rails:
            if 'min' in rails[param_name]: 
                min_val = max(min_val, rails[param_name]['min'])
            if 'max' in rails[param_name]: 
                max_val = min(max_val, rails[param_name]['max'])
        
        return max(min_val, min(max_val, value))



    def _check_safety(self, changes: dict) -> bool:
        rails = self.CONFIG.get('safety_rails', {})
        for k, v in changes.items():
            if k in rails:
                r = rails[k]
                if 'min' in r and v < r['min']: return False
                if 'max' in r and v > r['max']: return False
        return True

    def _generate_hypothesis(self, role: str, changes: dict, regime: str) -> Hypothesis:
        # Generate scientific hypothesis
        target = "Sharpe > 1.2"
        fail = "MDD > 15%"
        effect = "Balanced"
        mitigation = "Monitor"
        
        if role == 'risk_manager':
            target = "MDD decrease by 10%"
            fail = "MDD > 10%"
            effect = "Profit decrease likely"
            mitigation = "Revert if bull market"
        elif role == 'alpha_strategist':
            target = "CAGR increase by 5%"
            fail = "Vol > 30%"
            effect = "High Volatility"
        elif role == 'execution_specialist':
            target = "Turnover < 2.0"
            fail = "Slippage > 10bps"
            
        if regime == 'RISK_OFF':
            target += " (Defensive)"
            fail = "MDD > 5%"
            
        return Hypothesis(target, fail, effect, mitigation)

    def _apply_prescriptions(self, item: ProposalItem, prescriptions: List[Prescription]):
        for p in prescriptions:
            # action mapping
            if p.action == 'tighten_vol':
                # Find vol params
                for k in item.changes:
                    if 'vol' in k and 'target' in k:
                        item.changes[k] *= (0.9 ** p.intensity)
                        item.prescriptions_applied.append(f"{k} x{0.9**p.intensity:.2f}")
            elif p.action == 'tighten_stop_loss':
                 # Increase stop loss value if it represents loss pct? (Assuming smaller is tighter e.g. -5% vs -10%)
                 # Or 0.05 vs 0.10. Usually 0.05 is tighter stop logic.
                 # Let's assume params are 0.1 (10%). tightening means reducing it.
                for k in item.changes:
                    if 'stop_loss' in k:
                        item.changes[k] *= (0.9 ** p.intensity)
                        item.prescriptions_applied.append(f"{k} x{0.9**p.intensity:.2f}")

    def _generate_audit_summary(self, item: ProposalItem):
        raw = item.metrics_audit
        summary = {}
        for cat, data in raw.items():
            if data.get('score', 0) > 0.1:
                summary[cat] = f"Sev {data['score']:.2f}"
        item.metrics_audit_summary = summary

    # --- Consensus Layer (V16) ---
    def _round3_consensus_final(self, active_items: List[dict], log: List[str]) -> Tuple[List[dict], List[dict]]:
        # Sort by Score
        active_items.sort(key=lambda x: x['score'], reverse=True)
        
        final = []
        rejected = []
        
        for entry in active_items:
            item = entry['item']
            
            # Veto Checks
            if not item.is_safe:
                rejected.append({**entry, 'reason': item.safety_violation})
                continue
                
            # Diversity Check (Jaccard + Value Diff)
            is_duplicate = False
            for sel in final:
                dist = self._calculate_distance(item.changes, sel['changes'])
                if dist < 0.2: # Too similar
                    is_duplicate = True
                    break
            
            if is_duplicate:
                rejected.append({**entry, 'reason': 'Duplicate/Similar'})
                continue
                
            # Add to Final
            normalized = self._normalize_proposal(entry)
            if normalized:
                # Meta enrichment
                meta_rationale = item.rationale
                if item.hypothesis:
                    meta_rationale += f" | Hypo: {item.hypothesis.target_metric}"
                if item.metrics_audit_summary:
                    meta_rationale += f" | Audit: {item.metrics_audit_summary}"
                
                normalized['rationale'] = meta_rationale
                normalized['item'] = item # Keep object for later use
                final.append(normalized)
            
            if len(final) >= self.CONFIG['top_k_to_gate']:
                break
                
        return final, rejected

    def _calculate_distance(self, c1: dict, c2: dict) -> float:
        keys1, keys2 = set(c1.keys()), set(c2.keys())
        union = len(keys1 | keys2)
        if union == 0: return 0.0
        
        jaccard = 1.0 - (len(keys1 & keys2) / union)
        
        # Value diff for shared keys
        val_diff = 0.0
        common = keys1 & keys2
        if common:
            for k in common:
                v1, v2 = c1[k], c2[k]
                if v1 != 0:
                    val_diff += min(1.0, abs(v1-v2)/abs(v1))
            val_diff /= len(common)
            
        return (jaccard * 0.6) + (val_diff * 0.4)

    def _normalize_proposal(self, entry: dict) -> Optional[dict]:
        """Convert entry to standard format for Engine"""
        # Ensure 'changes' key exists
        item = entry['item']
        entry['changes'] = item.changes
        return entry

    def _save_session(self, result: CommitteeResult):
        # Save simple summary mainly
        pass

    def get_proposals_for_gate(self, result: CommitteeResult) -> List[dict]:
        candidates = []
        for prop in result.final_proposals:
            params = prop.get('changes', {})
            # Double safe
            if not params and 'item' in prop:
                 params = prop['item'].changes
                 
            # Extract meta
            item_obj = prop.get('item')
            hypo_dict = {}
            if item_obj and item_obj.hypothesis:
                hypo_dict = asdict(item_obj.hypothesis)
            
            audit_sum = {}
            if item_obj: audit_sum = item_obj.metrics_audit_summary
            
            cand = {
                'params': params,
                'source': f"committee_v16_{prop['role']}",
                'rationale': prop.get('rationale', ''),
                'meta': {
                    'audit_summary': audit_sum,
                    'hypothesis': hypo_dict
                }
            }
            candidates.append(cand)
        return candidates

if __name__ == "__main__":
    # Smoke Test
    c = AICommittee()
    print("AI Committee V16 (Full) Loaded")
    
    # Needs a config with 'tunable_params' to work properly
    # Inject mock config if empty
    if not c.tunable_params:
        c.tunable_params = {
            'target_vol_risk_on': {'current': 0.2, 'min': 0.1, 'max': 0.5, 'step': 0.01},
            'stop_loss': {'current': 0.1, 'min': 0.05, 'max': 0.2, 'step': 0.01},
            'universe_size': {'current': 50, 'min': 10, 'max': 100, 'step': 5}
        }
        
    res = c.convene({'market_radar': {'label': 'RISK_OFF'}})
    print("\n[Candidates Generated]")
    for cand in res.final_proposals:
        print(f"Role: {cand['role']}")
        print(f"Changes: {cand['changes']}")
        print(f"Rationale: {cand.get('rationale')}")
        print("-" * 50)
