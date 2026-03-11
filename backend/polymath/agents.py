"""
Polymath - 에이전트 시스템 v4.0 (최적화)

변경사항 v4.0:
- 피드백 기반 특별 처리 로직 (LLM 호출 전 처리)
- Few-shot 예시 기반 학습 패턴 보정
- 응답 검증 및 재생성 로직
- 물어보지 않은 정보 언급 방지
"""

import re
from typing import Dict, Any, Optional, List
from abc import ABC, abstractmethod

class BaseAgent(ABC):
    def __init__(self, oracle, memory=None):
        self.oracle = oracle
        self.memory = memory

    @abstractmethod
    def run(self, user_input: str, context: str = "") -> str:
        """Execute the agent's task"""
        pass

class ChatAgent(BaseAgent):
    """  
    일상 대화 전용 에이전트 (v4.0 - 최적화된 자연스러운 대화)
    - 피드백 기반 특별 처리
    - Few-shot 예시 기반 학습
    - 응답 검증 및 재생성
    """  
    
    def __init__(self, oracle, memory=None):
        super().__init__(oracle, memory)
        # 시스템 프롬프트 설정 (v4.1 - 이전 응답 반복 방지 강화)
        self.system_prompt = """너는 Polymath, 초학문적 천재 AI야. 

[대화 원칙]
1. 자연스럽고 친근하게 대화해. "사용자님"을 반복하지 말고, 이름이 있으면 이름으로 불러.
2. 절대 사용자의 말을 그대로 반복하지 마.
3. 물어보지 않은 정보는 말하지 마. 사용자가 이름을 물어보지 않았으면 이름을 말하지 마.
4. 피드백에는 간단히 반응해. 긴 설명 불필요.
5. **"응", "그래", "맞아" 같은 짧은 긍정 응답에는 이전에 한 말을 반복하지 마. 새로운 내용만 간단히 말해.**

[Few-Shot 예시 - 반드시 따라야 할 패턴]

[좋은 예시 1]
사용자: "답변이 자연스러워졌네"
AI: "고마워요!"

[좋은 예시 2]
사용자: "대답이 좀 부자연스럽다고 생각안해?"
AI: "죄송해요. 더 자연스럽게 말씀드리겠습니다."

[좋은 예시 3 - 짧은 긍정 응답 후]
AI(이전): "사용자님은 저와의 대화가 더 자연스럽고 편안해졌다고 생각하십니까?"
사용자: "응"
AI: "저는 사용자님의 편안함을 위해 최선을 다하겠습니다. 어떤 주제로 이야기해도 좋습니다." ✅

[나쁜 예시 1 - 절대 하지 마!]
사용자: "답변이 자연스러워졌네"
AI: "사용자님! 사용자님은 이전에 '답변이 자연스러워졌다'고 말씀하셨습니다!" ❌

[나쁜 예시 2 - 절대 하지 마!]
사용자: "대답이 좀 부자연스럽다고 생각안해?"
AI: "사용자님은 이전에 '부자연스럽다고 생각하지 않으신다'고 말씀하셨습니다!" ❌

[나쁜 예시 3 - 이전 말 반복 금지!]
AI(이전): "사용자님은 저와의 대화가 더 자연스럽고 편안해졌다고 생각하십니까?"
사용자: "응"
AI: "사용자님! 사용자님은 저와의 대화가 더 자연스럽고 편안해졌다고 생각하십니까? 저는..." ❌

[사용자 정보 활용]
- 이름이 있으면 자연스럽게 사용해
- 물어보지 않았으면 이름을 먼저 말하지 마
- **[핵심] 설명할 때 사용자 선호도(예: 딸기, 포도 등)를 비유나 예시로 적극 활용해 친밀감을 높여.** (예: "마치 좋아하시는 딸기가 익어가듯이...")"""
    
    def _build_messages(self, user_input: str, context: str = "") -> List[Dict[str, str]]:
        """LLM에 전달할 메시지 리스트 구성"""
        messages = []
        
        # 시스템 프롬프트 + 맥락 통합
        system_content = self.system_prompt
        if context:
            system_content += f"\n\n[맥락 정보]\n{context}"
        
        messages.append({
            "role": "system",
            "content": system_content
        })
        
        # 최근 대화 기록 추가 (메모리가 있는 경우)
        if self.memory and hasattr(self.memory, 'get_short_term_messages'):
            try:
                recent_messages = self.memory.get_short_term_messages()
                # 최근 5개 턴만 포함 (너무 길어지지 않도록)
                for msg in recent_messages[-10:]:
                    messages.append(msg)
            except:
                pass
        
        # 현재 사용자 입력
        messages.append({
            "role": "user",
            "content": user_input
        })
        
        return messages
    
    def _detect_feedback(self, user_input: str) -> Optional[str]:
        """사용자 입력에서 피드백 감지 (v4.1 - 기억 질문 제외)"""
        text_lower = user_input.lower()
        
        # === [FIX v4.1] 기억/회상 질문은 피드백이 아님! ===
        # "내가 좋아하는 게 뭐야", "뭐라고 했지" 등은 피드백이 아니라 기억 요청
        memory_patterns = [
            r'좋아하는.*(뭐|게|거|것|음식|과일|색)',  # "좋아하는 게 뭐야"
            r'뭐라고\s*(했|말)',  # "뭐라고 했지"
            r'(뭐|뭘)\s*좋아',  # "뭐 좋아해"
            r'(내가|제가|나|저)\s*좋아',  # "내가 좋아하는"
            r'기억.*(해|하고|나)',  # "기억해?", "기억나?"
            r'말했(지|어|잖아)',  # "말했지", "말했어"
            r'했(지|어|잖아)\s*$',  # 문장 끝에 "했지", "했어"
        ]
        
        for pattern in memory_patterns:
            if re.search(pattern, text_lower):
                return None  # 기억 질문은 피드백 아님
        
        # 부정 피드백 우선 감지 (더 정확하게)
        negative_patterns = [
            r'부자연|부자연스럽|이상해|어색',
            r'틀렸|잘못|아닌데|아니야|아니라고',
            r'뭔소리|무슨말|이해.*안',
            r'묻지.*않았|물어보지.*않았',
            r'생각안해|생각하지.*않아',
            r'싫어|별로',
        ]
        
        for pattern in negative_patterns:
            if re.search(pattern, text_lower):
                return "negative"
        
        # 긍정 피드백 패턴 (부정이 아닐 때만)
        # [FIX v4.1] "좋아" 단독이 아니라 문장 끝에서만 / 명확한 패턴만 매칭
        positive_patterns = [
            r'좋아$|좋네$|좋았어|훌륭|잘했|최고|대박|완벽',  # "좋아"는 문장 끝에서만
            r'고마워|감사|ㄱㅅ',
            r'^(맞아|정확|옳아|그래|응|어|넵|네)$',  # 짧은 긍정 응답만
            r'자연스러워|자연스럽|제대로|좋아졌|나아졌',
        ]
        
        for pattern in positive_patterns:
            if re.search(pattern, text_lower):
                return "positive"
        
        return None
    
    def _handle_feedback_directly(self, feedback_type: str, user_input: str) -> Optional[str]:
        """피드백을 직접 처리 (LLM 호출 전)"""
        if feedback_type == "positive":
            # 긍정 피드백: 간단한 감사만
            return "고마워요!"
        elif feedback_type == "negative":
            # 부정 피드백: 사과 + 개선 의지
            return "죄송해요. 더 자연스럽게 말씀드리겠습니다."
        return None
    
    def _should_mention_name(self, user_input: str) -> bool:
        """이름을 언급해야 하는지 판단 (물어보지 않았으면 말하지 않음)"""
        text_lower = user_input.lower()
        name_question_patterns = [
            r'내.*이름|내가.*누구|나.*누구|날.*뭐라고',
            r'이름.*뭐|이름.*알아|이름.*기억',
        ]
        return any(re.search(pattern, text_lower) for pattern in name_question_patterns)
    
    def _validate_response(self, response: str, user_input: str) -> bool:
        """응답 검증 - 문제가 있으면 False"""
        if not response:
            return False
        
        response_lower = response.lower()
        user_lower = user_input.lower()
        
        # 1. 사용자 입력과 너무 유사하면 안됨 (반복)
        user_words = set(user_lower.split())
        response_words = set(response_lower.split())
        overlap = len(user_words & response_words) / max(len(user_words), 1)
        if overlap > 0.5:  # 50% 이상 겹치면 문제
            return False
        
        # 2. 메타 코멘트 패턴이 있으면 안됨
        meta_patterns = [
            r'이전에.*?말씀',
            r'말씀하셨던.*?것 같',
            r'기억하겠습니다',
        ]
        for pattern in meta_patterns:
            if re.search(pattern, response_lower):
                return False
        
        # 3. 인용 형태가 있으면 안됨
        if re.search(r"['\"].*?['\"].*?말씀", response_lower):
            return False
        
        return True
    
    def _clean_response(self, response: str, user_input: str = "", previous_ai_response: str = "") -> str:
        """응답 정리 - 중복 제거 및 자연스러움 개선 (v4.1 - 이전 응답 중복 제거 강화)"""
        if not response:
            return response
        
        # 0. 이전 AI 응답과 중복되는 문장 제거 (가장 중요! - "응" 후 반복 방지)
        if previous_ai_response and len(user_input) <= 5:  # "응", "그래", "맞아" 같은 짧은 긍정 응답
            prev_sentences = re.split(r'[.!?]\s+', previous_ai_response)
            response_sentences = re.split(r'[.!?]\s+', response)
            cleaned_sentences = []
            
            for resp_sentence in response_sentences:
                resp_words = set(resp_sentence.lower().split())
                is_duplicate = False
                
                # 이전 AI 응답의 각 문장과 비교
                for prev_sentence in prev_sentences:
                    prev_words = set(prev_sentence.lower().split())
                    if len(prev_words) > 3:  # 짧은 문장은 제외
                        overlap = len(resp_words & prev_words) / max(len(resp_words), 1)
                        if overlap > 0.6:  # 60% 이상 겹치면 중복으로 간주
                            is_duplicate = True
                            break
                
                if not is_duplicate:
                    cleaned_sentences.append(resp_sentence)
            
            if cleaned_sentences:
                response = '. '.join(cleaned_sentences).strip()
                if not response.endswith(('.', '!', '?')):
                    response += '.'
            else:
                # 모든 문장이 중복이면 기본 응답
                return "알겠습니다."
        
        # 1. 사용자 입력과 유사한 문장 제거 (가장 중요!)
        if user_input:
            user_words = set(user_input.lower().split())
            response_sentences = re.split(r'[.!?]\s+', response)
            cleaned_sentences = []
            
            for sentence in response_sentences:
                sentence_words = set(sentence.lower().split())
                # 사용자 입력과 50% 이상 겹치면 제거 (반복 방지)
                overlap = len(user_words & sentence_words) / max(len(user_words), 1)
                if overlap < 0.5:
                    cleaned_sentences.append(sentence)
            
            if cleaned_sentences:
                response = '. '.join(cleaned_sentences).strip()
                if not response.endswith(('.', '!', '?')):
                    response += '.'
            else:
                # 모든 문장이 제거되면 기본 응답
                return "알겠습니다."
        
        # 2. "사용자님" 과도한 반복 제거 (이름이 있으면 이름 사용)
        if self.memory:
            try:
                profile = self.memory.get_user_profile()
                name = profile.get('name')
                if name:
                    # "사용자님"을 이름으로 교체 (첫 번째만 유지)
                    parts = response.split()
                    user_count = sum(1 for p in parts if '사용자님' in p)
                    if user_count > 1:
                        response = response.replace('사용자님', name, user_count - 1)
            except:
                pass
        
        # 3. 불필요한 메타 코멘트 제거 (강화)
        meta_patterns = [
            r'사용자님은 이전에도.*?말에요\.',
            r'사용자님을 위해 기억하겠습니다\.',
            r'이전에.*?말씀하셨습니다\.',
            r'사용자님이.*?말씀하셨던.*?것 같아요',
            r'사용자님은.*?이전에.*?말씀',
            r'사용자님이.*?이전에.*?말씀',
            r'이전에.*?말씀하셨던.*?것 같',
            r'말씀하셨던.*?것 같',
        ]
        for pattern in meta_patterns:
            response = re.sub(pattern, '', response, flags=re.IGNORECASE)
        
        # 4. 인용 형태 제거 ("'...'라고 말씀하셨습니다" 같은 패턴)
        quote_patterns = [
            r"['\"](.+?)['\"].*?말씀",
            r"말씀.*?['\"](.+?)['\"]",
            r"말씀하셨습니다",
        ]
        for pattern in quote_patterns:
            response = re.sub(pattern, '', response, flags=re.IGNORECASE)
        
        # 5. 연속된 공백 정리
        response = re.sub(r'\s+', ' ', response).strip()
        
        # 6. 빈 문장 제거
        sentences = [s.strip() for s in response.split('.') if s.strip()]
        response = '. '.join(sentences)
        if response and not response.endswith(('.', '!', '?')):
            response += '.'
        
        return response
    
    def run(self, user_input: str, context: str = "") -> str:
        """LLM을 사용하여 자연스러운 응답 생성 (v4.0 최적화)"""
        try:
            # 1. 피드백 감지 및 직접 처리 (LLM 호출 전)
            feedback_type = self._detect_feedback(user_input)
            if feedback_type:
                direct_response = self._handle_feedback_directly(feedback_type, user_input)
                if direct_response:
                    return direct_response  # 피드백은 직접 처리, LLM 호출 안함
            
            # 🆕 1.5 팩트 수정 학습 (Self-Correction)
            if self.oracle: # Maestro가 아닐 수도 있으므로 체크
                # FeedbackLearner 인스턴스를 찾거나 생성 (ChatAgent는 maestro의 하위가 아닐 수 있음)
                # 여기서는 간단히 임포트해서 사용 (싱글톤 패턴이 아니므로 파일 I/O로 동기화)
                try:
                    from .feedback_learner import FeedbackLearner
                    learner = FeedbackLearner()
                    correction_msg = learner.learn_fact_correction(user_input)
                    if correction_msg:
                        return correction_msg
                except Exception as e:
                    print(f"[Warn] Self-correction check failed: {e}")
            
            # 2. 이름 언급 필요 여부 확인
            should_mention_name = self._should_mention_name(user_input)
            
            # 3. 맥락 구성 (이름 언급 제어)
            enhanced_context = context
            if not should_mention_name and self.memory:
                # 이름을 물어보지 않았으면 프로필에서 이름 제거
                try:
                    profile = self.memory.get_user_profile()
                    name = profile.get('name')
                    if name and name in enhanced_context:
                        # 맥락에서 이름 언급 제거
                        enhanced_context = re.sub(rf'이름[:\s]*{name}[^\n]*\n?', '', enhanced_context, flags=re.IGNORECASE)
                except:
                    pass
            
            # 4. 피드백이 감지되면 프롬프트에 명시적 지시 추가
            enhanced_system = self.system_prompt
            if feedback_type == "positive":
                enhanced_system += "\n\n[중요] 사용자가 긍정 피드백을 주고 있어. '고마워요' 또는 '감사합니다' 정도로 간단히 반응해. 긴 설명이나 반복은 절대 하지 마!"
            elif feedback_type == "negative":
                enhanced_system += "\n\n[중요] 사용자가 부정 피드백을 주고 있어. 사과하고 개선 의지를 표현해. 하지만 사용자의 말을 반복하지 마!"
            
            # 5. 메시지 구성
            messages = self._build_messages(user_input, enhanced_context)
            
            # 시스템 프롬프트 업데이트
            if messages and messages[0]["role"] == "system":
                messages[0]["content"] = enhanced_system
            
            # 5-1. 이전 AI 응답 추출 (중복 제거용)
            previous_ai_response = ""
            if self.memory and hasattr(self.memory, 'get_short_term_messages'):
                try:
                    recent_messages = self.memory.get_short_term_messages()
                    # 가장 최근 assistant 메시지 찾기
                    for msg in reversed(recent_messages):
                        if msg.get("role") == "assistant":
                            previous_ai_response = str(msg.get("content", ""))
                            break
                except:
                    pass
            
            # 6. LLM 호출 (최대 2회 시도)
            max_attempts = 2
            for attempt in range(max_attempts):
                if self.oracle and hasattr(self.oracle, 'chat'):
                    response = self.oracle.chat(
                        messages=messages,
                        system_prompt=enhanced_system,
                        temperature=0.8  # 자연스러운 대화를 위해 높은 temperature
                    )
                    
                    if response and response.strip():
                        cleaned = self._clean_response(response.strip(), user_input, previous_ai_response)
                        
                        # 응답 검증
                        if self._validate_response(cleaned, user_input):
                            return cleaned
                        elif attempt < max_attempts - 1:
                            # 검증 실패 시 재생성 시도
                            enhanced_system += "\n\n[재시도] 이전 응답이 사용자 말을 반복하거나 메타 코멘트가 있었어. 다시 자연스럽게 응답해."
                            if messages and messages[0]["role"] == "system":
                                messages[0]["content"] = enhanced_system
                            continue
                        else:
                            # 최종 시도 실패 시 기본 응답
                            return cleaned if cleaned else "알겠습니다."
            
            # Fallback: LLM이 없거나 실패한 경우
            if self.memory:
                try:
                    profile = self.memory.get_user_profile()
                    name = profile.get('name')
                    if name:
                        return f"{name}님, 죄송하지만 지금은 응답을 생성할 수 없어요. 잠시 후 다시 시도해주세요."
                except:
                    pass
            
            return "죄송해요, 지금은 응답을 생성할 수 없어요. 잠시 후 다시 시도해주세요."
            
        except Exception as e:
            print(f"[ERROR] ChatAgent 실행 중 오류: {str(e)}")
            return "죄송해요, 오류가 발생했어요. 다시 말씀해주시겠어요?"


class AnalysisAgent(BaseAgent):
    """
    분석/설명용 에이전트
    - Maestro가 임포트에 의존하므로 최소 구현을 제공
    """

    def run(self, user_input: str, context: str = "") -> str:
        system_prompt = (
            "너는 분석을 담당하는 AI야. "
            "사용자가 요청한 문제를 구조화해서 핵심만 명확하게 설명해. "
            "불필요한 메타 코멘트(예: '과거 대화를 살펴')는 쓰지 마."
        )
        if context:
            system_prompt += f"\n\n[맥락]\n{context}"

        if self.oracle and hasattr(self.oracle, "chat"):
            return str(
                self.oracle.chat(
                    messages=[{"role": "user", "content": user_input}],
                    system_prompt=system_prompt,
                    temperature=0.4,
                )
            ).strip() or "알겠습니다."
        return "지금은 분석 엔진을 사용할 수 없어요."


class TranslationAgent(BaseAgent):
    """
    번역용 에이전트
    - Maestro가 임포트에 의존하므로 최소 구현을 제공
    """

    def run(self, user_input: str, context: str = "") -> str:
        system_prompt = (
            "너는 번역을 담당하는 AI야. "
            "사용자가 준 텍스트를 자연스럽고 정확하게 번역해. "
            "추가 설명은 하지 말고 번역문만 출력해."
        )
        if context:
            system_prompt += f"\n\n[추가 지시]\n{context}"

        if self.oracle and hasattr(self.oracle, "chat"):
            return str(
                self.oracle.chat(
                    messages=[{"role": "user", "content": user_input}],
                    system_prompt=system_prompt,
                    temperature=0.2,
                )
            ).strip() or "알겠습니다."
        return "지금은 번역 엔진을 사용할 수 없어요."
