# -*- coding: utf-8 -*-
"""
IntentClassifier - LLM 기반 의도 분류기 v2.0

키워드 매칭이 아닌 LLM이 문맥을 이해하고 분류합니다.
빠른 응답을 위해 Groq(Flash) 엔진을 우선 사용합니다.

v2.0 변경사항:
- 기억 관련 의도 추가 (MEMORY_NAME, MEMORY_LIKES, MEMORY_CORRECTION)
- 맥락 기반 분류 강화
"""

from typing import Literal

# 기억 관련 의도 추가
IntentType = Literal[
    "CODE_MODIFY",      # 코드 수정 요청 (v4.3)
    "CHAT", 
    "FILE_ANALYSIS", 
    "EMERGENT_ANALYSIS",
    "EMERGENT_IDEA",     # 창발적 아이디어 요청 (v4.2)
    "TRANSLATION",
    "MEMORY_NAME",       # 이름 질문: "내가 누구야", "내 이름 뭐야"
    "MEMORY_LIKES",      # 좋아하는것 질문: "내가 뭘 좋아해", "또 있는데", "다른거는"
    "MEMORY_CORRECTION", # 지적/피드백: "왜 하나만 답해", "다 알면서"
    "POSITIVE_FEEDBACK", # 긍정 피드백: "이제 기억하네", "잘했어", "맞아"
]

INTENT_PROMPT = """사용자 메시지를 분류하세요. 다음 중 하나만 출력:

[기억 관련]
- MEMORY_NAME: 사용자 이름 질문 ("내가 누구야", "내 이름 뭐야", "날 뭐라고 불러")
- MEMORY_LIKES: 좋아하는 것 질문 또는 후속 질문 ("내가 뭘 좋아해", "또 있는데", "다른거는", "더 없어?", "그게 다야?")
- MEMORY_CORRECTION: 지적/피드백 ("왜 하나만 답해", "다 알면서", "빠뜨렸잖아")

[일반]
- CODE_MODIFY: 코드 수정/변경 요청 ("수정해줘", "코드 고쳐줘", "바꿔봐")
- CHAT: 일상 대화, 인사, 정보 공유, 본인 소개
- FILE_ANALYSIS: 파일/폴더/코드 분석 (경로 포함)
- EMERGENT_ANALYSIS: 다학문적 분석, 창발성, 뉴스, 깊은 사고
- EMERGENT_IDEA: 창발적 아이디어 요청 ("아이디어 있어", "창발적 아이디어", "영감 줘")
- TRANSLATION: 번역, 해석 요청

메시지: "{user_input}"
분류:"""


class IntentClassifier:
    """LLM 기반 의도 분류기 v2.0"""
    
    def __init__(self, fast_oracle=None, fallback_oracle=None):
        """
        Args:
            fast_oracle: 빠른 분류용 (Groq 권장)
            fallback_oracle: 백업 (Gemini 또는 Local)
        """
        self.fast_oracle = fast_oracle
        self.fallback_oracle = fallback_oracle
    
    def classify(self, user_input: str) -> IntentType:
        """
        사용자 입력을 분류합니다.
        
        Returns:
            의도 타입 문자열
        """
        # 빈 입력 처리
        if not user_input or not user_input.strip():
            return "CHAT"
        
        # 빠른 휴리스틱 (확실한 케이스만)
        quick_result = self._quick_classify(user_input)
        if quick_result:
            return quick_result
        
        # LLM 분류
        prompt = INTENT_PROMPT.format(user_input=user_input[:200])
        
        response = None
        for oracle in [self.fast_oracle, self.fallback_oracle]:
            if oracle and oracle.is_available():
                try:
                    response = oracle.generate(prompt, temperature=0.1, max_tokens=30)
                    break
                except Exception as e:
                    print(f"IntentClassifier error: {e}")
                    continue
        
        if response:
            return self._parse_response(response)
        
        # 모든 LLM 실패 시 기본값
        return "CHAT"
    
    def classify_memory(self, user_input: str, context: str = "") -> IntentType:
        """
        기억 관련 의도를 더 정확하게 분류 (맥락 포함)
        
        Args:
            user_input: 사용자 입력
            context: 이전 대화 맥락 (선택)
        """
        # 빠른 휴리스틱 - 결과가 있으면 바로 반환 (LLM 호출 방지)
        quick = self._quick_classify(user_input)
        if quick:
            return quick
        
        # 맥락 포함 프롬프트
        memory_prompt = f"""이전 대화 맥락을 고려해서 사용자 의도를 분류하세요.

[이전 대화]
{context[:300] if context else "없음"}

[현재 메시지]
{user_input}

분류 (하나만):
- MEMORY_NAME: 이름 관련 질문
- MEMORY_LIKES: 좋아하는 것 질문/후속 질문 (또, 더, 다른거 등)
- MEMORY_CORRECTION: 지적/피드백
- CHAT: 일반 대화

분류:"""

        for oracle in [self.fast_oracle, self.fallback_oracle]:
            if oracle and oracle.is_available():
                try:
                    response = oracle.generate(memory_prompt, temperature=0.1, max_tokens=30)
                    return self._parse_response(response)
                except:
                    continue
        
        return "CHAT"
    
    def _quick_classify(self, user_input: str) -> IntentType | None:
        """확실한 케이스만 빠르게 분류 (LLM 호출 없이)"""
        text = user_input.lower().strip()
        
        # === 기억 관련 빠른 분류 ===
        # 이름 질문 (확실한 패턴)
        if any(kw in text for kw in ["내 이름", "내가 누구", "나 누구", "날 뭐라고"]):
            return "MEMORY_NAME"
        
        # === 뉴스/요약/오늘 -> 창발적 아이디어 (EMERGENT_IDEA)로 라우팅 ===
        # 단순 채팅이 아니라 '뉴스 요약'을 원하면 창발 파이프라인을 태움
        if any(kw in text for kw in ["뉴스", "오늘", "요약", "헤드라인", "소식"]):
            return "EMERGENT_IDEA"

        # === 긍정 피드백 → CHAT (지적으로 오인 방지) ===
        positive_patterns = [
            "이제 기억", "기억하는구나", "기억하네", "잘 기억", "맞아", "그래 맞아", 
            "잘했어", "오 좋아", "좋네", "됐어", "고마워", "땡큐", "감사"
        ]
        if any(kw in text for kw in positive_patterns):
            return "POSITIVE_FEEDBACK"
        
        # 지적/피드백 (확실한 패턴)
        if any(kw in text for kw in ["왜 하나만", "다 알면서", "빠뜨렸", "왜 안 말해"]):
            return "MEMORY_CORRECTION"
        
        # === 파일 분석 ===
        import re
        if re.search(r'[a-zA-Z]:[/\\]', user_input):
            return "FILE_ANALYSIS"
        
        # === 번역 ===
        if any(kw in text for kw in ["번역", "translate", "해석해"]):
            return "TRANSLATION"
        
        # === 코드 수정 ===
        if any(kw in text for kw in ["수정해", "고쳐줘", "바꿔줘", "업데이트해", "코드 수정", "코드 변경"]):
            return "CODE_MODIFY"
        
        # === 창발적 아이디어 요청 (v4.3 - 패턴 확장) ===
        emergent_idea_keywords = [
            "창발적 아이디어", "창발적인 아이디어", "아이디어 있어", "아이디어 줘",
            "창발적인 내용", "창발적 내용", "창발적인 것", "창발적인 거",
            "영감", "인사이트", "새로운 생각", "혁신적", "창의적 아이디어",
            "오늘 창발", "창발 있어", "창발 줘",
            "투자 아이디어", "투자 기회", "투자 추천", "투자 종목", "투자 전략", # [NEW] Investment keywords
        ]
        if any(kw in text for kw in emergent_idea_keywords):
            return "EMERGENT_IDEA"
        
        # === 창발/심층 분석 ===
        if any(kw in text for kw in ["창발", "다학문", "트렌드", "뉴스로", "심층 분석"]):
            return "EMERGENT_ANALYSIS"
        
        # === 인사/짧은 메시지 → CHAT ===
        if len(text) < 10:
            return "CHAT"
        
        greeting_patterns = ["안녕", "하이", "hi", "hello", "뭐해", "잘 지냈"]
        if any(kw in text for kw in greeting_patterns):
            return "CHAT"
        
        # 확실하지 않으면 None → LLM이 판단
        return None
    
    def _parse_response(self, response: str) -> IntentType:
        """LLM 응답에서 의도 추출"""
        response = response.strip().upper()
        
        # 기억 관련 먼저 확인
        if "MEMORY_NAME" in response or "NAME" in response:
            return "MEMORY_NAME"
        if "MEMORY_LIKES" in response or "LIKES" in response:
            return "MEMORY_LIKES"
        if "MEMORY_CORRECTION" in response or "CORRECTION" in response:
            return "MEMORY_CORRECTION"
        
        # 일반 분류
        if "CHAT" in response:
            return "CHAT"
        if "FILE" in response or ("ANALYSIS" in response and "EMERGENT" not in response and "IDEA" not in response):
            return "FILE_ANALYSIS"
        if "EMERGENT_IDEA" in response or "IDEA" in response:
            return "EMERGENT_IDEA"
        if "EMERGENT" in response:
            return "EMERGENT_ANALYSIS"
        if "TRANSLATION" in response:
            return "TRANSLATION"
        
        return "CHAT"


