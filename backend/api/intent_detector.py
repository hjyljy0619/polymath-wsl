"""
Intent Detector - 질문 의도 자동 분석기
질문을 분석하여 최적의 모드(build/audit/idea)와 설정을 자동 결정합니다.

Usage:
  from api.intent_detector import detect_intent
  intent = detect_intent("이 코드 버그 좀 찾아줘")
  # Returns: {"mode": "audit", "needs_context": True, "needs_tests": False, "model_role": "auditor"}
"""
from __future__ import annotations
from typing import TypedDict
import re

class Intent(TypedDict):
    mode: str           # "build" | "audit" | "idea"
    model_role: str     # "builder" | "auditor" | "learner" | "vision"
    needs_context: bool # Context Pack 필요 여부
    needs_tests: bool   # 테스트 실행 필요 여부
    needs_web_search: bool  # [NEW] 웹 검색 필요 여부

# 패턴 정의 (한국어 + 영어)
PATTERNS = {
    "greeting": [
        "안녕", "hi", "hello", "헬로", "반가워", "ㅎㅇ", "하이", "안뇽", 
        "뭐해", "잘 지내", "고마워", "감사", "bye", "잘가", "ㅂㅂ", "굿", "ㅋㅋ"
    ],
    "coding": [
        "코드", "코딩", "구현", "만들어", "짜줘", "작성", "개발", "프로그램",
        "함수", "클래스", "모듈", "API", "버튼", "페이지", "컴포넌트",
        "code", "implement", "create", "build", "develop", "function", "class"
    ],
    "audit": [
        "검토", "검증", "버그", "오류", "에러", "문제", "수정", "고쳐", "fix",
        "review", "audit", "check", "debug", "error", "bug", "issue", "wrong"
    ],
    "idea": [
        "아이디어", "창의", "브레인스토밍", "상상", "생각", "제안", "추천", 
        "어떨까", "어때", "좋을까", "방법", "전략", "계획",
        "idea", "creative", "suggest", "recommend", "brainstorm", "think"
    ],
    "reasoning": [
        "왜", "이유", "논리", "분석", "해석", "의미", "철학", "추론", "논증",
        "why", "reason", "analyze", "logic", "philosophy", "meaning", "explain"
    ],
    "vision": [
        "이미지", "그림", "사진", "차트", "그래프", "스크린샷", "화면",
        "image", "picture", "photo", "chart", "graph", "screenshot", "visual"
    ],
    # [NEW] 실시간 정보 및 뉴스
    "news": [
        "뉴스", "news", "소식", "보도", "기사", "헤드라인", "요약해줘"
    ],
    # [NEW] 웹 검색이 필요한 실시간 정보 키워드
    "web_search": [
        "최신", "latest", "오늘", "today", "어제", "yesterday",
        "날씨", "weather", "기온", "temperature",
        "주가", "stock", "주식", "코인", "비트코인", "bitcoin", "환율", "exchange rate",
        "경기", "game", "스코어", "score", "결과", "result",
        "현재", "current", "지금", "now", "실시간", "live",
        "검색", "search", "찾아줘", "알려줘"
    ]
}

def detect_intent(message: str) -> Intent:
    """
    메시지를 분석하여 Intent를 반환합니다.
    
    Logic (우선순위):
    0. 웹 검색 필요 (뉴스/날씨/주가 등) -> 웹 검색 자동 호출
    1. 간단한 인사 -> 빠른 응답 (Context 불필요)
    2. Vision -> LlaVA
    3. 추론/분석 -> Auditor
    4. 버그/검토 -> Auditor + Tests
    5. 아이디어 -> Learner
    6. 코딩 -> Builder + Tests
    7. 기본값 -> Builder
    """
    msg_lower = message.strip().lower()
    msg_len = len(message)
    
    # 0. [NEW] 실시간 정보 및 뉴스 감지
    is_news = any(kw in msg_lower for kw in PATTERNS["news"])
    needs_search = any(kw in msg_lower for kw in PATTERNS["web_search"]) or is_news
    
    # 1. 간단한 인사 감지 (20자 미만 + 인사 키워드)
    if msg_len < 20 and any(g in msg_lower for g in PATTERNS["greeting"]):
        return {
            "mode": "build",
            "model_role": "learner",  # 가벼운 모델로 빠르게 응답
            "needs_context": False,
            "needs_tests": False,
            "needs_web_search": False
        }
    
    # 2. Vision 감지 (이미지 키워드 또는 JSON Payload)
    if any(kw in msg_lower for kw in PATTERNS["vision"]) or msg_lower.startswith('[{"type":'):
        return {
            "mode": "build",
            "model_role": "vision",
            "needs_context": True,
            "needs_tests": False,
            "needs_web_search": False
        }
    
    # 2.5 [NEW] 뉴스 의도 감지 (상향: 창발성 극대화를 위해 Auditor(32B/R1)급 투입)
    if is_news:
        return {
            "mode": "idea", # 뉴스 분석은 Idea 모드
            "model_role": "auditor", # 14B(Learner) 대신 32B(Auditor) 투입
            "needs_context": True, 
            "needs_tests": False,
            "needs_web_search": True 
        }

    # 3. 추론/분석 질문 감지 (DeepSeek)
    if any(kw in msg_lower for kw in PATTERNS["reasoning"]):
        return {
            "mode": "audit",
            "model_role": "auditor",
            "needs_context": True,
            "needs_tests": False,
            "needs_web_search": needs_search  # 추론 + 웹검색 가능
        }
    
    # ... (생략된 기존 로직 그대로 유지) ...
    
    # 7. 기본값: Builder (웹 검색 필요 시 포함)
    return {
        "mode": "build",
        "model_role": "learner" if needs_search else "builder",  # 웹검색은 가벼운 모델로
        "needs_context": True if is_news else (not needs_search),  # ✅ 뉴스면 무조건 컨텍스트 로드
        "needs_tests": False,
        "needs_web_search": needs_search
    }

# Test
if __name__ == "__main__":
    test_cases = [
        "안녕!",
        "이 코드 좀 구현해줘",
        "버그 찾아줘",
        "새로운 아이디어 없을까?",
        "왜 이렇게 되는 거야?",
        "이 차트 분석해줘",
    ]
    for tc in test_cases:
        print(f"{tc!r} -> {detect_intent(tc)}")
