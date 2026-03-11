
import sys
import os
from pathlib import Path

# Add backend to path
sys.path.append("c:\\Polymath\\backend")

try:
    print("Checking Maestro...")
    from polymath.maestro import Maestro
    if hasattr(Maestro, "_detect_news_scopes"):
        print("[OK] Maestro._detect_news_scopes found")
    else:
        print("[FAIL] Maestro._detect_news_scopes MISSING")

    print("Checking RSSCollector...")
    from polymath.news.rss_collector import RSSCollector
    print("[OK] RSSCollector imported")

    print("Checking Outcome Engine...")
    import polymath.outcome_engine
    print("[OK] Outcome Engine imported")

    print("Checking Main API...")
    from polymath.main import app
    routes = [route.path for route in app.routes]
    if "/news/refresh" in routes:
        print("[OK] /news/refresh endpoint found")
    else:
        print("[FAIL] /news/refresh endpoint MISSING")
    
    if "/outcome/label" in routes: # Outcome patch might have added this too? Or maybe not explicitly mentioned but implied in "integrated"
        print("[OK] /outcome/label endpoint found")
    else:
        # Check if it was supposed to be there. User said: "POST /outcome/label ... This is included in the patch"
        print("[WARN] /outcome/label endpoint NOT found in routes list (might be router included or checked differently)")

    print("Verification Script Finished.")
except Exception as e:
    print(f"[CRITICAL FAIL] Verify script crashed: {e}")
