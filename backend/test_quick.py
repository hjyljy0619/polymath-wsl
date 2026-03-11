#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Quick test"""

import requests
import json

url = "http://127.0.0.1:8000/chat"

# Simpler/shorter query to reduce processing time
test_query = "양자컴퓨팅을 창발적으로 분석해줘"

payload = {
    "message": test_query
}

print(f"Testing: {test_query}")

try:
    response = requests.post(url, json=payload, timeout=300)  # 5 min timeout

    if response.status_code == 200:
        result = response.json()
        answer = result.get("answer", "")

        print(f"\nStatus: SUCCESS (200 OK)")
        print(f"Answer length: {len(answer)} chars")

        # Check for duplicates
        count_cross = answer.count("초학문적 창발 분석")
        count_deep = answer.count("천리안 심층 분석")

        print(f"\nDuplicate check:")
        print(f"  '초학문적 창발 분석': {count_cross} times")
        print(f"  '천리안 심층 분석': {count_deep} times")

        if count_cross <= 1 and count_deep <= 1:
            print("✅ No duplicates!")
        else:
            print(f"⚠️ Duplicates found!")

        print(f"\nFirst 1000 chars:")
        print("-" * 80)
        print(answer[:1000])

    else:
        print(f"❌ HTTP {response.status_code}")
        print(response.text[:500])

except requests.Timeout:
    print("❌ Timeout (300s)")
except Exception as e:
    print(f"❌ Error: {e}")
