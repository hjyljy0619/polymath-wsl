#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""API 통합 테스트 - Alchemist 중복 제거 및 전체 워크플로우"""

import requests
import json

print("=" * 80)
print("Polymath Pro API 통합 테스트")
print("=" * 80)

# Test chat endpoint with Alchemist trigger
url = "http://127.0.0.1:8000/chat"

test_query = "AI의 미래를 창발적으로 분석해줘"

payload = {
    "message": test_query,
    "pinned": None
}

print(f"\n질문: {test_query}")
print("-" * 80)

try:
    response = requests.post(url, json=payload, timeout=120)

    if response.status_code == 200:
        result = response.json()
        assistant_reply = result.get("reply", "")

        print("\n응답 받음!")
        print(f"응답 길이: {len(assistant_reply)} 자")

        # Check for duplicates
        count_cross = assistant_reply.count("초학문적 창발 분석")
        count_deep = assistant_reply.count("천리안 심층 분석")

        print(f"\n중복 검사:")
        print(f"  '초학문적 창발 분석' 출현 횟수: {count_cross}")
        print(f"  '천리안 심층 분석' 출현 횟수: {count_deep}")

        if count_cross <= 1 and count_deep <= 1:
            print("\n✅ 중복 제거 성공! 각 섹션이 1번만 출현")
        else:
            print(f"\n⚠️ 중복 발견! 초학문적:{count_cross}, 천리안:{count_deep}")

        # Check for search results
        if "🔍" in assistant_reply or "검색" in assistant_reply:
            print("✅ SearchTool 결과가 응답에 반영됨")

        # Show first 800 chars of response
        print("\n응답 미리보기 (처음 800자):")
        print("-" * 80)
        print(assistant_reply[:800])
        if len(assistant_reply) > 800:
            print("\n...(생략)...")

    else:
        print(f"❌ API 오류: HTTP {response.status_code}")
        print(response.text)

except requests.Timeout:
    print("❌ 요청 타임아웃 (120초 초과)")
except Exception as e:
    print(f"❌ 테스트 실패: {e}")

print("\n" + "=" * 80)
print("테스트 완료!")
print("=" * 80)
