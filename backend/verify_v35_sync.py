import sys
import os
from datetime import datetime

# Add project root to sys.path
sys.path.append(os.getcwd())

from polymath.schemas_v35 import (
    IdeaCardV1, EvidenceBundleV1, EvidenceItemV1, 
    SourceType, Domain, Claim, Market, Regime,
    Hypothesis, HypothesisType, RiskControl, RiskControlType,
    NextAction, ActionType, ValidationPlan, ValidationTest, TestMethod
)
from polymath.gates_v35 import ValidatedGatePipeline

def test_sync():
    print("--- Running V35 Sync Test ---")
    
    # 1. Create a valid bundle
    bundle = EvidenceBundleV1(
        items=[
            EvidenceItemV1(
                evidence_id="E_0001",
                source_type=SourceType.API,
                excerpt="KOSPI is at 2500"
            )
        ]
    )
    
    # 2. Create an IdeaCardV1 that SHOULD PASS
    card = IdeaCardV1(
        idea_id="IDEA_2026_01",
        title="Valid Test Idea",
        domain=Domain.EQUITIES,
        thesis_one_liner="This is a valid thesis for testing purposes.",
        horizon_days=30,
        hypotheses=[
            Hypothesis(hypothesis_id="H1", statement="Market will go up due to liquidity", type=HypothesisType.PREDICTIVE, falsifiers=["Interest rates hike"]),
            Hypothesis(hypothesis_id="H2", statement="Tech sector will lead", type=HypothesisType.PREDICTIVE, falsifiers=["Supply chain issues"])
        ],
        claims=[
            Claim(claim_id="C1", text="KOSPI is stable", confidence=0.9, evidence_ids=["E_0001"])
        ],
        risk_controls=[
            RiskControl(control_id="R1", type=RiskControlType.STOP_LOSS, rule="Sell if -5%"),
            RiskControl(control_id="R2", type=RiskControlType.MAX_LOSS, rule="Max cumulative loss 10%")
        ],
        next_actions=[
            NextAction(step_id="S1", action_type=ActionType.RESEARCH, description="Check earnings report"),
            NextAction(step_id="S2", action_type=ActionType.MODELING, description="Update DCF model"),
            NextAction(step_id="S3", action_type=ActionType.EXECUTION, description="Execute buy order")
        ],
        validation_plan=ValidationPlan(
            tests=[
                ValidationTest(test_id="V1", method=TestMethod.BACKTEST, metric="Sharpe", pass_condition=">1.5", data_sources=["Yahoo"]),
                ValidationTest(test_id="V2", method=TestMethod.PAPER_TRADE, metric="Return", pass_condition="Positive", data_sources=["Local"])
            ],
            kill_criteria=["Max Drawdown exceeds 10% in a month"]
        ),
        market=Market.KR,
        regime=Regime.RISK_ON,
        created_at=datetime.now()
    )
    
    pipeline = ValidatedGatePipeline()
    print("\nStarting pipeline evaluation...")
    result_card = pipeline.run(card, bundle)
    
    all_pass = True
    print("\nGate Trace Results:")
    for decision in result_card.gate_trace:
        # Check if decision.status is actually the Enum or a string
        status_val = decision.status.value if hasattr(decision.status, 'value') else decision.status
        print(f"Gate: {decision.gate_name: <15} | Status: {status_val: <8} | Reasons: {decision.reasons}")
        if status_val == "FAIL":
            all_pass = False
            
    if all_pass:
        print("\n✅ Verification Success: All gates passed valid input.")
    else:
        print("\n❌ Verification Failed: Gates failed valid input.")
        sys.exit(1)

if __name__ == "__main__":
    try:
        test_sync()
    except Exception as e:
        print(f"\n❌ Execution Error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
