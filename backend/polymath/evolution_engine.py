# -*- coding: utf-8 -*-
"""
Evolution Engine V20 (The Meta Controller)
==========================================
"Full System Integration"
Integrates all V20 modules:
- 4 Agents (Alpha, Radar, Shield, Verifier)
- 7 Committee (AICommittee)
- New V20 Modules (Quality, Shadow, Cost, MultiRegime, Sector, Event, HRP)
"""

import json
import os
import random
import pandas as pd
import numpy as np
from pathlib import Path
from datetime import datetime
from typing import List, Dict, Tuple, Any
from dataclasses import asdict, dataclass

# V19 Agents
from market_emergence_agent import MarketEmergenceAgent
from risk_guard_agent import RiskGuardAgent
from quant_signal_agent import QuantSignalAgent
from stress_test_agent import StressTestAgent
from ai_committee import AICommittee

# V20 Modules
from data_quality_handler import DataQualityHandler
from shadow_tracker import ShadowTracker
from dynamic_cost_model import DynamicCostModel
from multi_regime_signal import MultiRegimeSignal
from sector_controller import SectorController
from event_calendar import EventCalendar
from portfolio_optimizer import HRPOptimizer

# V4: Drift Integration
try:
    from drift_detector import DriftDetector
    HAS_DRIFT_DETECTOR = True
except ImportError:
    HAS_DRIFT_DETECTOR = False

@dataclass
class DefensiveOrder:
    ticker: str
    action: str
    target_reduction_pct: float
    reason: str

class EvolutionEngine:
    """
    Evolution Engine V21 (Drift-Coupled + Adaptive Operations)
    
    V21 Features:
    - Drift state machine coupling (freeze/unfreeze evolution)
    - VIX-based adaptive cooldown
    - Regime-based change budget
    """
    
    def __init__(self, config_path: str = 'deployment_config.json'):
        self.config_path = Path(config_path)
        self.config = self._load_config()
        
        # Load Specs
        self.gate_spec = self.config.get('gate_hard_spec', {})
        self.cost_config = self.config.get('cost_model', {})
        self.position_adjuster = self.config.get('position_adjuster', {})
        
        # V19 Agents
        self.radar = MarketEmergenceAgent()
        self.shield = RiskGuardAgent()
        self.alpha = QuantSignalAgent()
        self.verifier = StressTestAgent()
        self.committee = AICommittee(config_path)
        
        # V20 Modules
        self.quality = DataQualityHandler()
        self.shadow = ShadowTracker()
        self.cost_model = DynamicCostModel(self.cost_config)
        self.multi_regime = MultiRegimeSignal()
        self.sector = SectorController(max_sector_weight=0.30)
        self.events = EventCalendar()
        self.hrp = HRPOptimizer()
        
        # V21: Drift Detector Integration
        if HAS_DRIFT_DETECTOR:
            self.drift = DriftDetector()
        else:
            self.drift = None
        
        # V21: Adaptive Operations Config
        self.adaptive_ops = self.config.get('adaptive_operations', {})
        self.base_cooldown = self.config.get('evolution_settings', {}).get('cooldown_days', 7)
        self.base_change_budget = self.config.get('evolution_settings', {}).get('change_budget_monthly', 2)
        
        self.thresholds = self.config.get('evolution_settings', {}).get('thresholds', {})

    def _load_config(self) -> dict:
        if self.config_path.exists():
            try:
                with open(self.config_path, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except: pass
        return {}
    
    def get_adaptive_cooldown(self, current_vix: float = None) -> int:
        """
        [V21] VIX-based adaptive cooldown
        
        Returns:
            Adjusted cooldown days
        """
        if not self.adaptive_ops.get('vix_based_cooldown'):
            return self.base_cooldown
        
        vix_config = self.adaptive_ops.get('vix_based_cooldown', {})
        
        if current_vix is None:
            try:
                import yfinance as yf
                vix_data = yf.download('^VIX', period='5d', progress=False)
                current_vix = vix_data['Close'].iloc[-1] if len(vix_data) > 0 else 20
            except:
                current_vix = 20
        
        if current_vix > vix_config.get('vix_high_threshold', 30):
            multiplier = vix_config.get('cooldown_multiplier_high', 2.0)
        elif current_vix < vix_config.get('vix_low_threshold', 15):
            multiplier = vix_config.get('cooldown_multiplier_low', 0.5)
        else:
            multiplier = 1.0
        
        adjusted = int(self.base_cooldown * multiplier)
        print(f"[Evolution] Adaptive cooldown: {adjusted} days (VIX={current_vix:.1f})")
        return adjusted
    
    def get_regime_change_budget(self, regime: str = None) -> int:
        """
        [V21] Regime-based change budget
        
        Returns:
            Allowed parameter changes for this regime
        """
        if not self.adaptive_ops.get('regime_based_budget'):
            return self.base_change_budget
        
        budget_map = self.adaptive_ops.get('regime_based_budget', {})
        
        if regime is None:
            try:
                regime_sig = self.multi_regime.get_signals()
                regime = regime_sig.regime
            except:
                regime = 'CAUTION'
        
        budget = budget_map.get(regime, self.base_change_budget)
        print(f"[Evolution] Regime budget: {budget} changes ({regime})")
        return budget
    
    def is_evolution_allowed(self) -> tuple:
        """
        [V21] Check if evolution is allowed (Drift-coupled)
        
        Returns:
            (allowed, reason)
        """
        if self.drift is not None:
            allowed, reason = self.drift.is_evolution_allowed()
            if not allowed:
                print(f"[Evolution] ⚠️ Blocked: {reason}")
                return False, reason
        return True, "OK"

    # =========================================================================
    # 1. Main Pipeline (V20)
    # =========================================================================
    
    def run_pipeline(self, current_holdings: List[Dict] = None):
        print("\n" + "="*60)
        print(" Evolution Engine V20 Pipeline")
        print("="*60)
        
        # A. Multi-Regime Signal
        regime_sig = self.multi_regime.get_signals()
        print(f"[MultiRegime] {regime_sig.regime} (Confidence: {regime_sig.confidence:.2f})")
        if regime_sig.drivers:
            for d in regime_sig.drivers[:3]:
                print(f"   - {d}")
        
        # B. Event Calendar Check
        event_adj, event_reasons = self.events.get_risk_adjustment()
        if event_adj > 0:
            print(f"[Events] Risk Adjustment: -{event_adj*100:.0f}% ({len(event_reasons)} events)")
            
        # C. Market Diagnosis (Radar)
        main, universe_ret = self._get_market_data()
        text_data = self._get_mock_news_keywords()
        radar_out = self.radar.detect(universe_ret, text_data)
        level = radar_out.regime_level
        print(f"[Radar] Level {level} ({radar_out.regime_label}) | Alignment: {radar_out.alignment_score}")
        
        # D. Committee Consultation
        committee_context = {
            'regime': regime_sig.regime,
            'radar_level': level,
            'event_adjustment': event_adj
        }
        # committee_result = self.committee.convene(committee_context)  # Full run
        print(f"[Committee] 7-Expert consultation ready (context attached)")
        
        # E. Defensive Orders (Position Adjuster)
        defensive_orders = self._generate_defensive_orders(level, current_holdings or [])
        if defensive_orders:
            print(f"[Adjuster] Generated {len(defensive_orders)} Defensive Orders")
                
        # F. Candidate Generation (Alpha + Shield)
        candidates = self._generate_candidates_v20(level, radar_out)
        print(f"[Alpha] Candidates passed Alpha & Shield: {len(candidates)}")
        
        # G. Portfolio Optimization (HRP)
        # Note: Optimization should happen BEFORE Sector Constraints to establish baseline weights.
        if len(candidates) >= 2:
            print(f"[HRP] Optimizing weights for {len(candidates)} candidates")
            # In real use, feed returns data (mock logic for now)
            # HRP returns dict {ticker: weight}
            hrp_weights = self.hrp.optimize(pd.DataFrame()) # Mock dataframe
            
            # Apply initial weights
            for cand in candidates:
                cand['weight'] = hrp_weights.get(cand['ticker'], 1.0/len(candidates))
        else:
             # Fallback Equal Weight
             for cand in candidates:
                 cand['weight'] = 1.0 / max(1, len(candidates))
            
        # H. Sector Concentration Check (Post-HRP)
        violated, violations = self.sector.check_concentration(candidates)
        if violated:
            print(f"[Sector] Concentration warning: {violations}")
            # Rebalance naturally handles sum=1 enforcement via Iterative Loop (P0-1 Fix)
            candidates = self.sector.rebalance_sectors(candidates)
            
        # I. Gatekeeper (Evaluation with Cost)
        approved = []
        for cand in candidates:
             metrics = self._mock_backtest(cand)
             metrics = self.cost_model.apply_to_metrics(metrics, metrics.get('turnover', 10))
             
             passed, info, msg = self.evaluate_candidate(cand, metrics, radar_out)
             if passed:
                 approved.append(cand)
                 net_sharpe = metrics.get('net_sharpe', 0)
                 print(f" -> Approved: {cand['ticker']} | Net Sharpe: {net_sharpe:.2f}")
             else:
                 print(f" -> Rejected: {cand['ticker']} ({msg})")
                 
        # J. Shadow Tracking
        if approved:
            rec_ids = self.shadow.log_recommendations([
                {'ticker': c['ticker'], 'score': c['score'], 'price': 50000, 'regime': regime_sig.regime}
                for c in approved
            ])
            print(f"[Shadow] Logged {len(rec_ids)} recommendations for tracking")
                 
        print("="*60)
        print(f" Pipeline Complete. Approved: {len(approved)}")
        print("="*60 + "\n")
        
        return {
            'approved': approved,
            'defensive_orders': defensive_orders,
            'radar_level': level,
            'regime': regime_sig.regime
        }

    # =========================================================================
    # 2. Candidate Generation (V20)
    # =========================================================================

    def _generate_candidates_v20(self, regime_level: int, radar_out: Any) -> List[Dict]:
        raw_candidates = []
        cache = {} 
        
        for i in range(6):
            ticker = f"STK_{i}"
            trend = 'bear' if i == 3 or i == 5 else 'bull'
            df = self._generate_stock_data(trend=trend, force_breakout=(trend=='bull'))
            
            # Data Quality Check
            df, warnings = self.quality.validate_ohlcv(df, ticker)
            for w in warnings:
                print(f"[Quality] {w}")
            
            funda = {'per': 10 * (i+1), 'roe': 20 - i, 'debt_to_equity': 100, 'interest_coverage': 5}
            funda, funda_warnings = self.quality.fill_fundamentals(funda, ticker)
            
            if i == 1: funda['debt_to_equity'] = 500; funda['interest_coverage'] = 0.5
            if i == 4:
                avg_vol = df['volume'].mean()
                df.iloc[-1, df.columns.get_loc('volume')] = avg_vol * 6
                
            # Tradability Check
            tradeable, reason = self.quality.is_tradeable(df, funda)
            if not tradeable:
                print(f"[Quality] {ticker}: Not tradeable - {reason}")
                continue
                
            cache[ticker] = (df, funda)
            q_cand = self.alpha.check_candidate(ticker, df, funda, regime_level)
            if q_cand: raw_candidates.append(asdict(q_cand))
                
        print(f"[Alpha] Raw Signals: {len(raw_candidates)}")
        
        # Shield
        shielded = []
        news_map = {"STK_2": ["Embezzlement scandal"], "STK_0": ["Good earnings"]}
        market_state = {'vix': 15}
        
        for c in raw_candidates:
            ticker = c['ticker']
            df, funda = cache.get(ticker, (pd.DataFrame(), {}))
            news = news_map.get(ticker, [])
            report = self.shield.check_risk(c, df, funda, news, market_state)
            if report.veto: 
                print(f"[Shield] Vetoed {ticker}: {report.veto_reason}")
                continue
            c['score_penalty'] = report.soft_penalty
            c['risk_constraints'] = report.constraints
            shielded.append(c)
            
        print(f"[Shield] Survivors: {len(shielded)}")
        
        # StressTest
        if shielded:
            stress_res = self.verifier.run_tests(shielded, market_vol=0.2)
            final = [c for c in shielded if c['ticker'] in stress_res['survivors']]
        else: 
            final = []
            
        return final

    # =========================================================================
    # 3. Gate Logic (V20)
    # =========================================================================

    def evaluate_candidate(self, candidate: Dict, metrics: Dict, radar_out: Any) -> Tuple[bool, Dict, str]:
        level = radar_out.regime_level
        
        cvar_limit = 0.10
        mdd_limit = 0.15
        net_sharpe_min = self.gate_spec.get('cost_adjusted_metrics', {}).get('min_net_sharpe', 0.2)
        
        if level == 1: cvar_limit = 0.09
        elif level == 2: cvar_limit = 0.08; mdd_limit = 0.12
        elif level == 3: return False, metrics, "Gate Freeze (Level 3)"
            
        risk_cons = candidate.get('risk_constraints', {})
        if 'mdd_limit_factor' in risk_cons:
            mdd_limit *= risk_cons['mdd_limit_factor']
            
        if metrics['cvar'] > cvar_limit: return False, metrics, f"CVaR {metrics['cvar']:.2f} > {cvar_limit}"
        if metrics['mdd'] > mdd_limit: return False, metrics, f"MDD {metrics['mdd']:.2f} > {mdd_limit}"
        
        net_sharpe = metrics.get('net_sharpe', metrics.get('sharpe', 0))
        if net_sharpe < net_sharpe_min:
            return False, metrics, f"Net Sharpe {net_sharpe:.2f} < {net_sharpe_min}"
        
        return True, metrics, "Promoted"

    def _generate_defensive_orders(self, level: int, holdings: List[Dict]) -> List[DefensiveOrder]:
        if not self.position_adjuster.get('enabled', False):
            return []
        rules = self.position_adjuster.get('emergence_rules', {})
        rule = rules.get(f"level_{level}", rules.get('level_0', {}))
        reduction_pct = rule.get('position_reduction', 0.0)
        orders = []
        if reduction_pct > 0 and holdings:
            for h in holdings:
                action = 'LIQUIDATE' if reduction_pct >= 0.5 else 'REDUCE'
                orders.append(DefensiveOrder(h.get('ticker', '?'), action, reduction_pct, f"Level {level}"))
        return orders

    # =========================================================================
    # Helpers
    # =========================================================================
    
    def _get_market_data(self):
        dates = pd.date_range(end=datetime.now(), periods=300)
        main = pd.Series(np.random.normal(0, 0.01, 300).cumsum() + 100, index=dates)
        univ = pd.DataFrame({f's{i}': main + np.random.normal(0, 5, 300) for i in range(5)}, index=dates)
        return main, univ.pct_change().fillna(0)

    def _get_mock_news_keywords(self):
        return ["AI", "Rate", "Bond"]

    def _generate_stock_data(self, trend='bull', force_breakout=False):
        dates = pd.date_range(end=datetime.now(), periods=300)
        if trend == 'bull': price = np.linspace(30000, 50000, 300) 
        else: price = np.linspace(50000, 30000, 300)
        price += np.random.normal(0, 500, 300) 
        vol = np.random.randint(100000, 300000, 300)
        df = pd.DataFrame({'close': price, 'high': price*1.02, 'low': price*0.98, 'volume': vol}, index=dates)
        if force_breakout:
            high_20d = df['high'].iloc[-22:-1].max()
            df.iloc[-1, df.columns.get_loc('close')] = high_20d * 1.05
        return df

    def _mock_backtest(self, cand):
        q = cand['details']['quality_score']
        return {'cvar': 0.05 if q >= 50 else 0.15, 'mdd': 0.10 if q >= 50 else 0.20, 'sharpe': 2.0 if q >= 50 else 0.5, 'turnover': 10.0}

if __name__ == "__main__":
    engine = EvolutionEngine()
    result = engine.run_pipeline(current_holdings=[{'ticker': 'AAPL'}, {'ticker': 'GOOG'}])
