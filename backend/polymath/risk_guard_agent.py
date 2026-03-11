# -*- coding: utf-8 -*-
"""
RiskGuardAgent (The Shield) - V2 Universal Risk-Guardrail
======================================================
"Universal Risk-Guardrail Logic (URG)"
Implements 3-layer defense: Hard Veto, Soft Penalty, Constraint Tightening.
"""

from typing import List, Dict, Set, Optional, Tuple
from dataclasses import dataclass, field
import pandas as pd
import numpy as np

@dataclass
class RiskReport:
    veto: bool = False
    veto_reason: str = ""
    soft_penalty: int = 0
    penalty_details: List[str] = field(default_factory=list)
    constraints: Dict[str, float] = field(default_factory=dict) # tightened limits

class RiskGuardAgent:
    
    # Text Analysis Rules
    KEYWORDS = {
        'US': {
            'fraud': ["embezzlement", "audit fail", "fraud", "accounting irregularity", "ponzi", "sec investigation"],
            'owner': ["ceo scandal", "dispute", "arrest", "lawsuit", "sexual harassment"],
            'delist': ["suspended", "delisted", "bankruptcy", "chapter 11"]
        },
        'KR': {
            'fraud': ["횡령", "배임", "분식회계", "감사의견 거절", "한정", "검찰 조사"],
            'owner': ["오너 리스크", "경영권 분쟁", "구속", "사퇴", "폭행"],
            'delist': ["거래정지", "상장폐지", "관리종목", "환기종목"]
        }
    }
    
    def __init__(self):
        pass
        
    def check_risk(self, candidate: Dict, df: pd.DataFrame, fundamentals: Dict, news: List[str], market_state: Dict) -> RiskReport:
        """
        Run 3-Layer Check with Localization.
        """
        # Determine Market Context
        if not candidate: return RiskReport(veto=True, veto_reason="Empty Candidate")
        ticker = candidate.get('ticker', '')
        is_kr = '.KS' in ticker or '.KQ' in ticker
        market_code = 'KR' if is_kr else 'US'
        
        # 1. Hard Veto (The Wall)
        veto, reason = self._check_hard_veto(candidate, df, fundamentals, news, is_kr, market_code)
        if veto:
            return RiskReport(veto=True, veto_reason=reason)
            
        # 2. Soft Penalty (The Weight)
        penalty, reasons = self._calc_soft_penalty(candidate, df, fundamentals, news, market_state, is_kr, market_code)
        
        # 3. Constraint Tightening (The Leash)
        constraints = self._calc_constraints(penalty, market_state)
        
        return RiskReport(
            veto=False, 
            soft_penalty=penalty, 
            penalty_details=reasons,
            constraints=constraints
        )

    def _check_hard_veto(self, cand: Dict, df: pd.DataFrame, fund: Dict, news: List[str], is_kr: bool, market_code: str) -> Tuple[bool, str]:
        # [CS] Data Quality
        if df.empty or df['close'].isnull().any():
            return True, "Data Quality Fail (NaN)"
        if (df['volume'] == 0).sum() > 5: # Too many zero volume days
            return True, "Data Quality Fail (Zero Vol)"
            
        # [Financial] Insolvency
        debt_ratio = fund.get('debt_to_equity', 0)
        icr = fund.get('interest_coverage', 10)
        
        # KR might tolerate higher debt for some sectors, but universal safety rule applies
        if debt_ratio > 400 and icr < 1:
            return True, f"Insolvency Risk (Debt={debt_ratio:.0f}%, ICR={icr})"
            
        # [Market] Liquidity (Dual Currency)
        avg_val = (df['close'] * df['volume']).rolling(20).mean().iloc[-1]
        
        if is_kr:
            # KRW: 10억 (1B KRW)
            limit = 1_000_000_000
            unit = "B KRW"
            disp_val = avg_val / 1e9
        else:
            # USD: 100만불 (1M USD) approx 1.4B KRW
            limit = 1_000_000
            unit = "M USD"
            disp_val = avg_val / 1e6
            
        if avg_val < limit:
            return True, f"Liquidity Crunch (Value={disp_val:.1f}{unit} < {limit})"
            
        # [Legal/Accounting] Keywords in News (Localized)
        text = " ".join(news).lower()
        kw_set = self.KEYWORDS[market_code]
        
        for k in kw_set['delist']:
            if k in text: return True, f"Regulatory Ban ({k})"
            
        for k in kw_set['fraud']:
            if k in text: return True, f"Fraud Risk ({k})"
                
        # [Physics] Volatility
        ret = df['close'].pct_change()
        vol = ret.std() # daily
        if vol > 0.20: # 20% daily sigma is huge
            return True, f"Hyper-Volatility (Daily {vol*100:.1f}%)"
            
        # [History] Crash
        high_52 = df['close'].rolling(250).max().iloc[-1]
        curr = df['close'].iloc[-1]
        dd = (curr - high_52) / high_52
        if dd < -0.70:
            return True, f"Crash Pattern (DD={dd*100:.1f}%)"
            
        return False, ""

    def _calc_soft_penalty(self, cand: Dict, df: pd.DataFrame, fund: Dict, news: List[str], mkt: Dict, is_kr: bool, market_code: str) -> Tuple[int, List[str]]:
        penalty = 0
        reasons = []
        
        # [Valuation] Overheat
        per = fund.get('per', 10)
        per_hist = 20 # Mock historical high
        if per > per_hist * 1.2:
            penalty += 10
            reasons.append("Valuation Overheat")
            
        # [Momentum] Exhaustion (RSI)
        rsi = self._calc_rsi(df)
        if rsi > 85:
            penalty += 10
            reasons.append(f"RSI Overheat ({rsi:.0f})")
            
        # [Chemistry] Bubble Speed (Vol Spike)
        vol_curr = df['volume'].iloc[-1]
        vol_avg = df['volume'].rolling(20).mean().iloc[-1]
        if vol_avg > 0 and vol_curr > vol_avg * 5:
            penalty += 10
            reasons.append("Volume Spike (5x)")
            
        # [Narrative] Density
        if len(news) > 20: 
            penalty += 10
            reasons.append("Narrative Density High")
            
        # [Macro] Risk-Off
        if mkt.get('vix', 15) > 30:
            penalty += 10
            reasons.append("Macro Risk-Off (VIX>30)")
            
        # [Governance] Owner Risk (Localized)
        text = " ".join(news).lower()
        kw_set = self.KEYWORDS[market_code]
        for k in kw_set['owner']:
            if k in text:
                penalty += 10
                reasons.append(f"Owner Risk ({k})")
                
        return penalty, reasons

    def _calc_constraints(self, penalty: int, mkt: Dict) -> Dict[str, float]:
        cons = {}
        # Apply tightening if penalty is high
        if penalty >= 20:
             cons['turnover_limit_factor'] = 0.5
             cons['position_size_limit'] = 0.10 # Max 10% per stock
             cons['mdd_limit_factor'] = 0.8
             
        # Market Emergence Level overrides?
        if penalty >= 40:
             cons['change_budget_factor'] = 0.5
             cons['cash_buffer'] = 0.20 # Force 20% Cash
             
        return cons

    def _calc_rsi(self, df: pd.DataFrame, period=14):
        delta = df['close'].diff()
        gain = (delta.where(delta > 0, 0)).rolling(period).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(period).mean()
        rs = gain / (loss + 1e-9)
        return 100 - (100 / (1 + rs)).iloc[-1]
