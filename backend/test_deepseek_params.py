import requests
import json
import time

URL = "http://127.0.0.1:1234/v1/chat/completions"
MODEL = "deepseek-r1-distill-qwen-32b"

base_payload = {
    "model": MODEL,
    "messages": [
        {"role": "user", "content": "Hi"}
    ],
    "stream": False
}

scenarios = [
    {"name": "No Params", "params": {}},
    {"name": "MaxTokens=2048", "params": {"max_tokens": 2048}},
    {"name": "Temp=0.6", "params": {"temperature": 0.6}},
    {"name": "Temp=0.6, MaxTokens=2048", "params": {"temperature": 0.6, "max_tokens": 2048}},
    {"name": "MaxTokens=-1", "params": {"max_tokens": -1}},
]

print(f"Testing Model: {MODEL}")
for sc in scenarios:
    print(f"\n--- Testing: {sc['name']} ---")
    p = base_payload.copy()
    p.update(sc['params'])
    
    try:
        resp = requests.post(URL, json=p, timeout=10)
        print(f"Status: {resp.status_code}")
        if resp.status_code != 200:
            print(f"Error: {resp.text}")
        else:
            print("Success!")
    except Exception as e:
        print(f"Exception: {e}")
