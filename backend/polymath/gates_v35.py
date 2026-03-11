from typing import List, Optional, Dict, Any
from datetime import datetime
import json

# Placeholder references for V35 schemas
try:
    from polymath.schemas_v35 import IdeaCardV1, GateDecisionV1, GateStatus, EvidenceBundleV1
except ImportError:
    pass

class BaseGate:
    def __init__(self, gate_id: str, name: str):
        self.gate_id = gate_id
        self.name = name

    def evaluate(self, card: 'IdeaCardV1', bundle: 'EvidenceBundleV1') -> 'GateDecisionV1':
        raise NotImplementedError

def create_decision(gate_name: str, status: str, reasons: List[str], codes: List[str], score_delta: float = 0.0) -> 'GateDecisionV1':
    from polymath.schemas_v35 import GateDecisionV1, GateStatus
    return GateDecisionV1(
        gate_name=gate_name,
        status=GateStatus(status),
        reason_codes=codes,
        reasons=reasons,
        score_delta=score_delta,
        timestamp=datetime.now()
    )

# --- G0: SchemaGate ---
class SchemaGate(BaseGate):
    """G0_SCHEMA: 스키마 정합성 (필수 필드 및 최소 요건)"""
    def __init__(self):
        super().__init__("G0_SCHEMA", "스키마 정합성")

    def evaluate(self, card: 'IdeaCardV1', bundle: 'EvidenceBundleV1') -> 'GateDecisionV1':
        reasons = []
        codes = []
        
        # F_G0_001: Required Fields & Sub-fields Validation
        if not card.risk_controls:
            reasons.append("risk_controls missing")
            codes.append("F_G0_001")
            
        if not card.next_actions:
            reasons.append("next_actions missing")
            codes.append("F_G0_001")
            
        # F_G0_002: Count Validation
        if card.hypotheses and len(card.hypotheses) < 2:
            reasons.append("hypotheses < 2")
            codes.append("F_G0_002")
            
        if card.next_actions and len(card.next_actions) < 3:
            reasons.append("next_actions < 3")
            codes.append("F_G0_002")

        if reasons:
            return create_decision(self.gate_id, "FAIL", reasons, codes)
        return create_decision(self.gate_id, "PASS", ["Schema Integrity OK"], ["SCHEMA_OK"])

# --- G1: RealityGate ---
class RealityGate(BaseGate):
    """G1_REALITY: 현실성/실행가능성 (구체적 계획, 비용, 시간)"""
    def __init__(self):
        super().__init__("G1_REALITY", "현실성/실행가능성")

    def evaluate(self, card: 'IdeaCardV1', bundle: 'EvidenceBundleV1') -> 'GateDecisionV1':
        reasons = []
        codes = []
        na = card.next_actions
        
        if not na:
            return create_decision(self.gate_id, "FAIL", ["No Next Actions"], ["F_G1_001"])

        # F_G1_001: Abstract steps check
        abstract_keywords = ["알아서", "자동으로", "나중에", "적절히", "TBD", "미정"]
        for action in na:
            if any(kw in action.description for kw in abstract_keywords):
                reasons.append(f"Action '{action.step_id}' contains abstract terms")
                codes.append("F_G1_001")
        
        # F_G1_003: Time Horizon check (Indirectly using horizon_days)
        if card.horizon_days <= 0:
            reasons.append("Horizon days must be positive")
            codes.append("F_G1_003")

        if codes:
            return create_decision(self.gate_id, "FAIL", reasons, list(set(codes))) # Dedup
        return create_decision(self.gate_id, "PASS", ["Plan is Concrete"], ["REALITY_OK"], score_delta=10.0)

# --- G2: RiskGate ---
class RiskGate(BaseGate):
    """G2_RISK: 리스크 Fail-Closed (최대손실, 무효화 조건)"""
    def __init__(self):
        super().__init__("G2_RISK", "리스크 통제")

    def evaluate(self, card: 'IdeaCardV1', bundle: 'EvidenceBundleV1') -> 'GateDecisionV1':
        reasons = []
        codes = []
        rc = card.risk_controls
        
        if not rc:
             return create_decision(self.gate_id, "FAIL", ["No Risk Controls"], ["F_G2_001"])

        # F_G2_001: Risk Control Check
        for control in rc:
            if len(control.rule) < 5 or "없음" in control.rule:
                reasons.append(f"Vague risk rule: {control.rule}")
                codes.append("F_G2_001")

        # F_G2_002: Validation Plan context check
        if not card.validation_plan or not card.validation_plan.kill_criteria:
            reasons.append("No kill_criteria in validation_plan")
            codes.append("F_G2_002")

        if codes:
            return create_decision(self.gate_id, "FAIL", reasons, list(set(codes)))
        return create_decision(self.gate_id, "PASS", ["Risk Controls Robust"], ["RISK_OK"], score_delta=10.0)

# --- G3: VerificationGate ---
class VerificationGate(BaseGate):
    """G3_VERIFICATION: 검증 계획 (최소 2개 항목 + 명확한 합격 기준)"""
    def __init__(self):
        super().__init__("G3_VERIFICATION", "검증 계획")

    def evaluate(self, card: 'IdeaCardV1', bundle: 'EvidenceBundleV1') -> 'GateDecisionV1':
        reasons = []
        codes = []
        vp = card.validation_plan
        
        if not vp:
            return create_decision(self.gate_id, "FAIL", ["No Validation Plan"], ["F_G3_001"])

        # F_G3_001: Check Count >= 2
        if not vp.tests or len(vp.tests) < 2:
            reasons.append("Verification tests < 2")
            codes.append("F_G3_001")
            
        # F_G3_002: Clear Acceptance Criteria / Kill Criteria
        if not vp.kill_criteria:
             reasons.append("No kill criteria")
             codes.append("F_G3_002")
        else:
             for crit in vp.kill_criteria:
                 if len(crit) < 10:
                     reasons.append(f"Kill criteria too vague: {crit}")
                     codes.append("F_G3_002")

        if codes:
            return create_decision(self.gate_id, "FAIL", reasons, list(set(codes)))
        return create_decision(self.gate_id, "PASS", ["Verification Plan Solid"], ["VERIFY_OK"], score_delta=10.0)

# --- G4: NoveltyGate ---
class NoveltyGate(BaseGate):
    """G4_NOVELTY: 중복/재탕 방지 (WARN/FAIL)"""
    def __init__(self):
        super().__init__("G4_NOVELTY", "중복 방지")

    def evaluate(self, card: 'IdeaCardV1', bundle: 'EvidenceBundleV1') -> 'GateDecisionV1':
        # Logic: In a real system, this queries the Vector DB for similar ideas.
        # Here we simulate or check for obvious repetition keywords if provided in bundle history
        reasons = []
        codes = []
        
        # Simulated check: if title contains generic buzzwords only
        if "AI 반도체 수요" in card.title and len(card.title) < 15:
             reasons.append("Generic title detected (AI 반도체 수요)")
             codes.append("W_G4_001")
             
        if codes:
             # Spec says WARN or FAIL. Let's return FAIL but marks as Warn in reason
             return create_decision(self.gate_id, "FAIL", reasons, codes, score_delta=-5.0)
             
        return create_decision(self.gate_id, "PASS", ["Idea is Novel"], ["NOVELTY_OK"], score_delta=5.0)

        return create_decision(self.gate_id, "PASS", ["Idea is Novel"], ["NOVELTY_OK"], score_delta=5.0)

# --- G5: FactualityGate (Fail-Closed) ---
class FactualityGate(BaseGate):
    """G5_FACTUALITY: 데이터 근거 확인 (날짜, 수치, 출처 검증)"""
    def __init__(self):
        super().__init__("G5_FACTUALITY", "데이터 근거 확인")

    def evaluate(self, card: 'IdeaCardV1', bundle: 'EvidenceBundleV1') -> 'GateDecisionV1':
        reasons = []
        codes = []
        from polymath.schemas_v35 import SourceType
        
        # 1. Check for Hallucinated Dates (e.g., 2026-xx-xx without evidence)
        import re
        content_str = str(card.dict())
        
        # 2024년 이후의 미래 날짜가 포함되어 있는데 Evidence가 없으면 Fail
        future_year_match = re.search(r'202[5-9]', content_str) 
        if future_year_match and (not bundle or not bundle.items):
             reasons.append(f"Future date {future_year_match.group(0)} used without evidence")
             codes.append("F_G5_001")

        # 2. Check for Financial Figures without Snapshot
        financial_keywords = ["코스피", "다우", "나스닥", "금리", "환율", "KRW", "USD"]
        has_financial_term = any(kw in content_str for kw in financial_keywords)
        
        has_dataset_evidence = False
        if bundle and bundle.items:
            for item in bundle.items:
                if item.source_type in [SourceType.API, SourceType.DATASET, SourceType.MARKET_DATA]:
                    has_dataset_evidence = True
                    break
        
        if has_financial_term and not has_dataset_evidence:
            reasons.append("Financial terms used without dataset/snapshot/api evidence")
            codes.append("F_G5_002")
            
        if codes:
            return create_decision(self.gate_id, "FAIL", reasons, list(set(codes)), score_delta=-20.0)
            
        return create_decision(self.gate_id, "PASS", ["Factuality Verified"], ["FACT_OK"], score_delta=10.0)

# --- Validated Pipeline ---
class ValidatedGatePipeline:
    def __init__(self):
        self.gates = [
            SchemaGate(),
            RealityGate(),
            RiskGate(),
            VerificationGate(),
            NoveltyGate(),
            FactualityGate()
        ]

    def run(self, card: 'IdeaCardV1', bundle: 'EvidenceBundleV1') -> 'IdeaCardV1':
        card.gate_trace = []
        overall_status = "PASS"
        
        for gate in self.gates:
            decision = gate.evaluate(card, bundle)
            card.gate_trace.append(decision)
            
            # G0~G3 and G5 (Factuality) must pass
            if decision.status == "FAIL":
                 if gate.gate_id in ["G0_SCHEMA", "G1_REALITY", "G2_RISK", "G3_VERIFICATION", "G5_FACTUALITY"]:
                     overall_status = "FAIL"
                     # Break early or continue? Continue for full report but mark fail.
        
        # Update card metadata if needed
        # card.status = overall_status (not directly in schema but implied)
        return card
