#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""테스트 스크립트 - 응답 품질 개선 v4.1 검증"""

import sys
import os

# Add backend to path
sys.path.insert(0, os.path.dirname(__file__))

# Load .env
from dotenv import load_dotenv
load_dotenv()

print("=" * 80)
print("응답 품질 개선 v4.1 테스트")
print("=" * 80)

# Test 1: 깊이 모드 감지
print("\n[Test 1] 깊이 모드 감지")
print("-" * 80)
try:
    from polymath.maestro import Maestro, ANALYSIS_DEPTH, DEEP_MODE_KEYWORDS
    from pathlib import Path
    
    maestro = Maestro(project_root=Path(__file__).parent)
    
    # Quick 모드 테스트
    quick_inputs = ["비트코인 뭐야?", "날씨 어때?", "안녕"]
    for inp in quick_inputs:
        mode = maestro._detect_depth_mode(inp)
        print(f"  '{inp}' → {mode}")
        assert mode == "quick", f"Expected quick, got {mode}"
    
    # Deep 모드 테스트
    deep_inputs = ["비트코인 자세히 분석해줘", "detailed analysis", "심층 보고서"]
    for inp in deep_inputs:
        mode = maestro._detect_depth_mode(inp)
        print(f"  '{inp}' → {mode}")
        assert mode == "deep", f"Expected deep, got {mode}"
    
    print("✅ 깊이 모드 감지 테스트 통과!")

except Exception as e:
    print(f"❌ 깊이 모드 테스트 실패: {e}")

# Test 2: Brave Search API
print("\n\n[Test 2] Brave Search API")
print("-" * 80)
try:
    from polymath.search_tool import SearchTool
    
    search = SearchTool()
    
    if search.is_brave_available():
        print(f"✅ Brave API Key 로드됨: {search.brave_api_key[:8]}...")
        
        # 실제 검색 테스트
        result = search.search("Python news 2026", k=2)
        print("\n검색 결과:")
        print(result[:500])
        
        if "Brave 검색" in result:
            print("\n✅ Brave Search 작동 확인!")
        elif "DuckDuckGo 검색" in result:
            print("\n⚠️ Fallback 작동: DuckDuckGo 사용 중")
    else:
        print("⚠️ BRAVE_API_KEY 없음 - DuckDuckGo 사용")
        result = search.search("Python news 2026", k=2)
        print(result[:500])

except Exception as e:
    print(f"❌ 검색 테스트 실패: {e}")

# Test 3: Alchemist 깊이 모드
print("\n\n[Test 3] Alchemist 깊이 모드")
print("-" * 80)
try:
    from polymath.alchemist import Alchemist
    
    alchemist = Alchemist()
    
    # Quick 모드 테스트
    quick_result = alchemist.analyze_with_lens("비트코인", "economics", depth_mode="quick")
    print("Quick 모드 결과 키:", list(quick_result.keys()))
    
    # Deep 모드 테스트 (렌즈만 확인)
    deep_result = alchemist.analyze_with_lens("비트코인", "economics", depth_mode="deep")
    print("Deep 모드 결과 키:", list(deep_result.keys()))
    
    print("✅ Alchemist 깊이 모드 파라미터 작동!")

except Exception as e:
    print(f"❌ Alchemist 테스트 실패: {e}")

# Test 4: ANALYSIS_DEPTH 상수 확인
print("\n\n[Test 4] ANALYSIS_DEPTH 상수")
print("-" * 80)
try:
    print(f"Quick 설정: {ANALYSIS_DEPTH['quick']}")
    print(f"Deep 설정: {ANALYSIS_DEPTH['deep']}")
    print(f"Deep 키워드: {DEEP_MODE_KEYWORDS[:5]}...")
    print("✅ 상수 정의 확인!")

except Exception as e:
    print(f"❌ 상수 테스트 실패: {e}")

print("\n" + "=" * 80)
print("테스트 완료!")
print("=" * 80)
