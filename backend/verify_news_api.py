
import sys
import os
import json
from pathlib import Path

# Add backend to path
sys.path.append("c:\\Polymath\\backend")

try:
    from main import app
    from fastapi.testclient import TestClient
    
    client = TestClient(app)
    
    print("Registered Routes:")
    for route in app.routes:
        if hasattr(route, 'path'):
            print(f" - {route.path}")
    
    print("Testing POST /news/refresh ...")
    response = client.post(
        "/news/refresh", 
        json={"scopes": ["KR"]}
    )
    
    print(f"Status Code: {response.status_code}")
    print(f"Response Body: {response.json()}")
    
    if response.status_code == 200:
        res_json = response.json()
        if res_json.get("status") == "ok":
            print("[SUCCESS] News refresh endpoint is working.")
            inserted = res_json.get("inserted", {})
            print(f"[INFO] Inserted Items: {inserted}")
            # Check if actual news were fetched (inserted > 0)
            total = sum(inserted.values()) if inserted else 0
            if total > 0:
                print("[VERIFIED] News fetch successful (Items > 0).")
            else:
                print("[INFO] No new items (might be up to date or empty feed).")
        else:
            print("[FAIL] Endpoint returned status != ok")
    else:
        print("[FAIL] HTTP Request failed")
        
except Exception as e:
    print(f"[CRITICAL FAIL] API Test crashed: {e}")
