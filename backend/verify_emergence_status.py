import requests
import json
import sys

def check_status():
    try:
        print("Checking /api/status...")
        resp = requests.get("http://localhost:8000/api/status")
        print(f"Status Code: {resp.status_code}")
        if resp.status_code != 200:
            print(f"FAILED: {resp.text}")
            return False
            
        data = resp.json()
        print(json.dumps(data, indent=2))
        
        models = data.get("models", {})
        required = ["learner", "builder", "auditor", "vision"]
        missing = [m for m in required if m not in models]
        
        if missing:
            print(f"FAILED: Missing models in status: {missing}")
            return False
            
        print("SUCCESS: API Status OK with all models listed.")
        return True
    except Exception as e:
        print(f"ERROR: {e}")
        return False

if __name__ == "__main__":
    if check_status():
        sys.exit(0)
    else:
        sys.exit(1)
