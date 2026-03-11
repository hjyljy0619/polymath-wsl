import requests
import json
import time

URL = "http://127.0.0.1:8000/api/emergence/run"

print(f"Testing POST {URL}...")
try:
    # We send a dummy command. The backend might try to actually run LLM, 
    # so we expect a 500 or timeout if LLM is not ready, BUT NOT 404.
    # 404 means route missing. Anything else means route exists.
    resp = requests.post(URL, json={"command": "Test Ping", "mode": "single"}, timeout=30)
    
    print(f"Status Code: {resp.status_code}")
    if resp.status_code == 404:
        print("FAIL: Endpoint still 404 (Not Found). Restart backend?")
    elif resp.status_code == 200:
        print("SUCCESS: Endpoint works!")
        print(resp.json())
    else:
        print(f"SUCCESS (Partial): Endpoint exists (Not 404), but returned {resp.status_code}. This confirms routing fix.")
        print(resp.text[:200])

except Exception as e:
    print(f"Error: {e}")
