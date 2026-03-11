#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Detailed API test with full response inspection"""

import requests
import json

url = "http://127.0.0.1:8000/chat"

test_query = "AI의 미래를 창발적으로 분석해줘"

payload = {
    "message": test_query
}

print(f"Sending: {test_query}")

try:
    response = requests.post(url, json=payload, timeout=120)

    print(f"\nStatus Code: {response.status_code}")
    print(f"Headers: {response.headers}")

    if response.status_code == 200:
        try:
            result = response.json()
            print(f"\nResponse JSON keys: {result.keys()}")
            print(f"\nFull response:")
            print(json.dumps(result, indent=2, ensure_ascii=False)[:2000])
        except:
            print(f"\nRaw response text:")
            print(response.text[:1000])
    else:
        print(f"\nError response:")
        print(response.text)

except Exception as e:
    print(f"Error: {e}")
    import traceback
    traceback.print_exc()
