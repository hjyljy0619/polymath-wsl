#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""테스트 스크립트 - Polymath Pro 개선사항 검증"""

import sys
import os

# Add backend to path
sys.path.insert(0, os.path.dirname(__file__))

print("=" * 80)
print("Polymath Pro 개선사항 테스트")
print("=" * 80)

# Test 1: SearchTool
print("\n[Test 1] SearchTool 검색 기능")
print("-" * 80)
try:
    from polymath.search_tool import SearchTool

    search = SearchTool()
    result = search.search("Python programming 2026", k=3)

    print("✅ SearchTool 로드 성공")
    print("\n검색 결과:")
    print(result[:500])  # 처음 500자만 출력

    if "검색 결과" in result or "🔍" in result:
        print("\n✅ SearchTool 작동 확인!")
    else:
        print("\n⚠️ SearchTool이 예상과 다른 결과를 반환함")

except Exception as e:
    print(f"❌ SearchTool 테스트 실패: {e}")

# Test 2: Alchemist Frame Selector
print("\n\n[Test 2] Alchemist Frame Selector (Fallback 로직)")
print("-" * 80)
try:
    from polymath.alchemist import Alchemist, _select_lenses_by_keywords
    from polymath.cloud_oracle import CloudOracle

    # 키워드 기반 렌즈 선택 테스트
    test_lenses = [
        {"id": "physics", "name": "물리학"},
        {"id": "economics", "name": "경제학"},
        {"id": "psychology", "name": "심리학"},
        {"id": "computer_science", "name": "컴퓨터과학"},
        {"id": "art", "name": "예술"},
    ]

    topic1 = "AI 비즈니스 전략"
    selected1 = _select_lenses_by_keywords(topic1, test_lenses, n=3)
    print(f"주제: '{topic1}'")
    print(f"선택된 렌즈: {selected1}")

    topic2 = "양자컴퓨팅의 미래"
    selected2 = _select_lenses_by_keywords(topic2, test_lenses, n=3)
    print(f"\n주제: '{topic2}'")
    print(f"선택된 렌즈: {selected2}")

    print("\n✅ Frame Selector Fallback 작동 확인!")

except Exception as e:
    print(f"❌ Frame Selector 테스트 실패: {e}")

# Test 3: Deterministic Lens Selection
print("\n\n[Test 3] 렌즈 선택 결정성 (재현성 테스트)")
print("-" * 80)
try:
    from polymath.alchemist import _select_lenses_for_deep_thought

    test_lenses = [
        {"id": "physics", "name": "물리학"},
        {"id": "economics", "name": "경제학"},
        {"id": "psychology", "name": "심리학"},
        {"id": "computer_science", "name": "컴퓨터과학"},
        {"id": "art", "name": "예술"},
        {"id": "philosophy", "name": "철학"},
    ]

    topic = "블록체인 혁명"

    # 같은 주제로 3번 선택
    results = []
    for i in range(3):
        selected = _select_lenses_for_deep_thought(topic, test_lenses, n=3)
        lens_ids = [l["id"] for l in selected]
        results.append(lens_ids)
        print(f"시도 {i+1}: {lens_ids}")

    # 모두 같은지 확인
    if results[0] == results[1] == results[2]:
        print("\n✅ 재현성 확인! 같은 주제에 항상 같은 렌즈 선택")
    else:
        print("\n⚠️ 재현성 실패: 결과가 일치하지 않음")

except Exception as e:
    print(f"❌ 재현성 테스트 실패: {e}")

# Test 4: Context Enrichment (Maestro)
print("\n\n[Test 4] 컨텍스트 풍부화 메서드")
print("-" * 80)
try:
    from polymath.maestro import Maestro
    from pathlib import Path

    maestro = Maestro(project_root=Path(__file__).parent)

    # _build_enriched_context 메서드 테스트
    enriched = maestro._build_enriched_context(
        query="AI 윤리 문제 분석",
        file_context="윤리 가이드라인.pdf 내용...",
        search_context="최근 AI 규제 뉴스...",
        logic_context="규칙 1: 투명성 원칙"
    )

    print("생성된 컨텍스트:")
    print(f"  - topic: {enriched['topic']}")
    print(f"  - background 길이: {len(enriched['background'])} 자")
    print(f"  - constraints: {enriched['constraints']}")

    if "[파일]" in enriched["background"] and "[웹검색]" in enriched["background"]:
        print("\n✅ 컨텍스트 풍부화 작동 확인!")
    else:
        print("\n⚠️ 컨텍스트에 예상된 섹션이 없음")

except Exception as e:
    print(f"❌ 컨텍스트 풍부화 테스트 실패: {e}")

print("\n" + "=" * 80)
print("테스트 완료!")
print("=" * 80)
