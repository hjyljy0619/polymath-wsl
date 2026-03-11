import sys
import os
from pathlib import Path

# Add project root
sys.path.append(os.getcwd())

try:
    from polymath.emergence.pipeline import EmergencePipeline
    print("[PASS] Import Successful")
    
    # Mock Maestro
    class MockMaestro:
        project_root = "."
        
    p = EmergencePipeline(MockMaestro())
    print("[PASS] Instantiation Successful")
    
    # Check Redaction Logic
    text = "Check 005930.KS and NVDA and WATCH status."
    specs = {"v34": {"tickers": []}}
    ev = type('obj', (object,), {"market": {"005930.KS": 1}})
    
    res, notes = p._grounding_guard(text, ev, specs)
    print(f"Redaction Result: {res}")
    
    if "[TICKER_REMOVED]" not in res and "005930.KS" in res and "WATCH" in res:
        print("[PASS] Redaction Logic Fixed (WATCH preserved, Known Ticker preserved)")
    elif "[TICKER_REMOVED]" in res:
        print("[FAIL] Unexpected redaction")
    else:
        print(f"[WARN] Result: {res}")
        
except Exception as e:
    print(f"[FAIL] Error: {e}")
    import traceback
    traceback.print_exc()
