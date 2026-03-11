import sys
import os

# Add backend to path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

try:
    from polymath.maestro import Maestro
    print("[INFO] Imported Maestro")
    
    # Mock project root
    from pathlib import Path
    root = Path(__file__).parent
    
    maestro = Maestro(project_root=root)
    print(f"[INFO] Maestro Instantiated")
    
    if hasattr(maestro, "rss_collector"):
        rc = maestro.rss_collector
        print(f"[INFO] maestro.rss_collector type: {type(rc)}")
        print(f"[INFO] maestro.rss_collector: {rc}")
        if rc:
            try:
                 # Try calling with keyword args to reproduce the main.py scenario
                 # Note: "per_scope_limit" is wrong, should be "per_query_limit"
                 # checking if we get "missing self" or "unexpected keyword"
                 res = rc.refresh(scopes=["KR"], per_scope_limit=20)
                 print(f"[INFO] Refresh Result: {res}")
            except Exception as e:
                 print(f"[ERROR] Refresh Failed: {e}")
    else:
        print("[INFO] maestro.rss_collector NOT present")

except Exception as e:
    print(f"[CRITICAL] Failed: {e}")
