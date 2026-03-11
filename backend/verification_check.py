
import sys
import os

# Add backend to path
sys.path.append("c:/Polymath/backend")

try:
    print("[1] Testing Imports...")
    from api import polymathpro_router
    from polymath.news import news_ingestor
    from emergence import invest_validator
    print(" -> Imports Successful.")

    print("[2] Testing Validator Logic...")
    # Test case: Invalid IdeaCard (missing execution plan)
    bad_data = {
        "clusters": [{"id": "c1"} for _ in range(6)],
        "ideas": [
            {
                "lens_combo": ["lens1"],
                "thesis": "test",
                "economic_channels": ["growth"],
                "news_cluster_ids": ["c1", "c1"], # Duplicate but ID exists
                "past_anchor": 123, # Wrong type (should be str)
                "asset_mapping": [
                    {
                        "asset_class": "equity",
                        "entry_triggers": ["t1"], # Too few
                        "invalidators": ["i1", "i2"],
                        # Missing execution
                    }
                ]
            }
        ]
    }
    failures = invest_validator.validate(bad_data)
    print(f" -> Validation Failures Detected: {len(failures)}")
    for f in failures:
        print(f"    - {f['path']}: {f['reason']}")

    # Expect failures: past_anchor type, entry_triggers len, execution missing, asset_mapping hedge
    expected_substrings = ["past_anchor", "entry_triggers", "execution", "hedge"]
    all_caught = all(any(sub in str(f) for f in failures) for sub in expected_substrings)
    
    if all_caught:
        print(" -> Validator caught all expected errors. PASS.")
    else:
        print(" -> Validator missed some errors. FAIL.")

except Exception as e:
    print(f"[CRITICAL] Verification Failed: {e}")
    import traceback
    traceback.print_exc()
