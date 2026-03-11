import requests
import json

URL = "http://127.0.0.1:1234/v1/chat/completions"
MODEL = "deepseek-r1-distill-qwen-32b"

payload = {
    "model": MODEL,
    "messages": [
        {"role": "system", "content": "You are a helpful assistant."},
        {"role": "user", "content": "Hello, are you working?"}
    ],
    "temperature": 0.2,
    "max_tokens": 1200
}

print(f"Sending request to {URL} with model {MODEL}...")
try:
    resp = requests.post(URL, json=payload, timeout=30)
    print(f"Status Code: {resp.status_code}")
    if resp.status_code == 200:
        print("Success!")
        print(resp.json()['choices'][0]['message']['content'])
    else:
        print("Error Response:")
        print(resp.text)
except Exception as e:
    print(f"Exception: {e}")
