
import requests
import json

try:
    resp = requests.get("http://localhost:8000/api/status")
    print(f"Status Code: {resp.status_code}")
    try:
        data = resp.json()
        print("JSON Output:")
        print(json.dumps(data, indent=2))
        
        # Verify keys as per user requirement
        if "builder" in data and "auditor" in data:
            print("VERIFICATION SUCCESS: Models declared correctly.")
        else:
            print("VERIFICATION WARNING: Missing expected keys.")
            
    except json.JSONDecodeError:
        print("Error: Response is not valid JSON")
        print(resp.text)
except Exception as e:
    print(f"Request failed: {e}")
