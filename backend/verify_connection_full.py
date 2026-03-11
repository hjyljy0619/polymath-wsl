import requests
import sys
import time

def test_endpoint(url, desc):
    print(f"Testing {desc} at {url}...", end=" ")
    try:
        resp = requests.get(url, timeout=5)
        print(f"[{resp.status_code}]")
        if resp.status_code == 200:
            print(f"  > Success! Response: {resp.text[:100]}...")
            return True
        else:
            print(f"  > Failed with status code {resp.status_code}")
            return False
    except Exception as e:
        print(f"  > Error: {e}")
        return False

print("=== Backend Connection Verification ===")

# 1. Test Localhost (Standard)
print("\n[Target: localhost:8000]")
test_endpoint("http://localhost:8000/", "Root Endpoint")
test_endpoint("http://localhost:8000/api/status", "API Status")
test_endpoint("http://localhost:8000/health", "Health Check")

# 2. Test 127.0.0.1 (IPv4 Loopback)
print("\n[Target: 127.0.0.1:8000]")
test_endpoint("http://127.0.0.1:8000/", "Root Endpoint")
test_endpoint("http://127.0.0.1:8000/api/status", "API Status")

if __name__ == "__main__":
    pass
