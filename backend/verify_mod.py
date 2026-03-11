import requests
import json

URL = "http://localhost:8000/chat"
PAYLOAD = {
    "message": "응",
    "pinned": None
}

print("--- Requesting Code Modification ---")
response = requests.post(URL, json=PAYLOAD)
if response.status_code == 200:
    data = response.json()
    print("Response Received:")
    import sys
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
    print(data.get("answer") or data.get("assistant_message"))
else:
    print(f"Error: {response.status_code}")
    print(response.text)
