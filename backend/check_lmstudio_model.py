import requests
import sys

try:
    print("Connecting to LM Studio...")
    resp = requests.get("http://127.0.0.1:1234/v1/models", timeout=5)
    if resp.status_code == 200:
        data = resp.json()
        print("Loaded Models:")
        for model in data.get('data', []):
            print(f"- {model['id']}")
    else:
        print(f"Failed to get models. Status: {resp.status_code}")
except Exception as e:
    print(f"Error connecting to LM Studio: {e}")
