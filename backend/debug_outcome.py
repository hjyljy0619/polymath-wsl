import traceback
try:
    from polymath.outcome_engine import outcome_engine
    print("[DEBUG] Calling schedule_evaluations...")
    outcome_engine.schedule_evaluations('debug_test_id')
    print("[DEBUG] Success!")
except Exception:
    traceback.print_exc()
