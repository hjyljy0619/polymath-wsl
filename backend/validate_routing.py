import sys
from typing import Dict, Any
from dataclasses import dataclass

# Mock classes to simulate environment
class MockOracle:
    def __init__(self, name):
        self.name = name
    def __repr__(self):
        return f"Oracle({self.name})"

# Import EngineRouter (assuming it's in polymath path)
sys.path.append("c:/Polymath/backend")
try:
    from polymath.engine_router import EngineRouter, ModelRole
except ImportError:
    print("Failed to import EngineRouter. Check path.")
    sys.exit(1)

def test_routing():
    print(">>> Testing EngineRouter Routing Logic")
    
    # 1. Setup Mock Oracles
    oracles = {
        "builder": MockOracle("Builder (Qwen 32B)"),
        "auditor": MockOracle("Auditor (DeepSeek)"),
        "learner": MockOracle("Learner (Qwen 14B)"),
        "local": MockOracle("Local (Fallback)"),
        "cloud": MockOracle("Cloud (Fallback)")
    }
    
    # 2. Init Router
    router = EngineRouter(oracles=oracles)
    
    # 3. Test Cases
    test_cases = [
        ("CODE_GENERATION", "medium", "Builder"),
        ("AUDIT", "high", "Auditor"),
        ("PATTERN_LEARNING", "low", "Learner"),
        ("UNKNOWN_INTENT", "low", "Builder") # Default
    ]
    
    for intent, complexity, expected_name in test_cases:
        decision = router.route_request(intent, complexity)
        oracle = router.get_execution_oracle(decision)
        
        print(f"[{intent}] -> {decision.primary_model} -> {oracle}")
        
        # Verify
        if expected_name in str(oracle):
            print(f"✅ Pass: Got {expected_name}")
        else:
            print(f"❌ Fail: Expected {expected_name}, got {oracle}")

if __name__ == "__main__":
    test_routing()
