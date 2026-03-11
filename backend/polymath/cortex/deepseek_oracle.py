# -*- coding: utf-8 -*-
"""
Polymath - 초학문적 천재 AI
DeepSeek Oracle: DeepSeek R1 모델 전용 오라클 (추론/가설 생성)

역할: Reasoner - 깊은 추론과 가설 생성 담당
런타임: Ollama (로컬 구동, 보안 안전)
"""

import json
import httpx
import datetime
import re
from typing import Optional, Generator

# Ollama 기본 설정
OLLAMA_BASE_URL = "http://localhost:11434"

# DeepSeek 모델 옵션 (PC 사양별)
DEEPSEEK_MODELS = {
    "light": "deepseek-r1:1.5b",   # 현재 PC (iGPU) - 가장 가벼움
    "standard": "deepseek-r1:7b",  # RTX 4060급
    "advanced": "deepseek-r1:8b",  # RTX 4070급
    "full": "deepseek-r1:14b"      # RTX 4090급
}

# DeepSeek R1 전용 시스템 프롬프트
DEEPSEEK_SYSTEM_PROMPT = """You are a deep reasoning assistant specialized in hypothesis generation and critical analysis.

Your role:
1. Generate multiple hypotheses (at least 3) for any given topic
2. Identify potential counterarguments for each hypothesis
3. Provide verification questions to test each hypothesis
4. Think step-by-step, showing your reasoning process

Always respond in Korean (한국어) unless specifically asked otherwise.
Be rigorous, creative, and intellectually honest."""


class DeepSeekOracle:
    """
    DeepSeek R1 모델 전용 오라클
    
    역할: Reasoner (추론/가설 생성)
    특징:
    - 깊은 추론 (Chain-of-Thought)
    - 가설 생성 + 반례 탐색
    - <think> 태그 처리
    
    보안:
    - 로컬 Ollama 전용 (원격 API 사용 안 함)
    - 데이터가 외부로 전송되지 않음
    """
    
    def __init__(
        self, 
        model: str = None, 
        base_url: str = OLLAMA_BASE_URL,
        auto_detect_model: bool = True
    ):
        self.base_url = base_url
        self.client = httpx.Client(timeout=300.0)  # 추론은 오래 걸릴 수 있음
        
        # 모델 자동 감지 또는 지정
        if model:
            self.model = model
        elif auto_detect_model:
            self.model = self._detect_best_model()
        else:
            self.model = DEEPSEEK_MODELS["light"]
        
        print(f"🧠 DeepSeekOracle initialized: {self.model}")
    
    def _detect_best_model(self) -> str:
        """설치된 DeepSeek 모델 중 가장 좋은 것 선택"""
        try:
            response = self.client.get(f"{self.base_url}/api/tags")
            if response.status_code == 200:
                data = response.json()
                installed = [m["name"] for m in data.get("models", [])]
                
                # DeepSeek 모델 우선순위 (성능 순)
                priority = ["deepseek-r1:14b", "deepseek-r1:8b", "deepseek-r1:7b", "deepseek-r1:1.5b"]
                for model in priority:
                    if model in installed or any(model in m for m in installed):
                        print(f"✅ DeepSeek 모델 감지: {model}")
                        return model
                
                # DeepSeek 없으면 가장 가벼운 것 반환 (설치 필요)
                print(f"⚠️ DeepSeek 모델 미설치. 'ollama pull deepseek-r1:1.5b' 실행 필요")
                return DEEPSEEK_MODELS["light"]
        except Exception as e:
            print(f"⚠️ 모델 감지 실패: {e}")
        
        return DEEPSEEK_MODELS["light"]
    
    def is_available(self) -> bool:
        """DeepSeek 모델 사용 가능 여부"""
        try:
            response = self.client.get(f"{self.base_url}/api/tags")
            if response.status_code == 200:
                data = response.json()
                installed = [m["name"] for m in data.get("models", [])]
                # DeepSeek 계열 모델이 있는지 확인
                return any("deepseek" in m.lower() for m in installed)
        except Exception:
            pass
        return False
    
    def list_models(self) -> list:
        """설치된 DeepSeek 모델 목록"""
        try:
            response = self.client.get(f"{self.base_url}/api/tags")
            if response.status_code == 200:
                data = response.json()
                models = [m["name"] for m in data.get("models", [])]
                return [m for m in models if "deepseek" in m.lower()]
        except Exception:
            pass
        return []
    
    def _extract_thinking(self, response: str) -> tuple:
        """
        DeepSeek R1의 <think> 태그 처리
        
        Returns:
            (thinking_content, final_answer)
        """
        # <think>...</think> 추출
        think_pattern = r"<think>(.*?)</think>"
        think_match = re.search(think_pattern, response, re.DOTALL)
        
        if think_match:
            thinking = think_match.group(1).strip()
            # <think> 태그 제거 후 최종 답변
            final_answer = re.sub(think_pattern, "", response, flags=re.DOTALL).strip()
            return (thinking, final_answer)
        
        return (None, response)
    
    def generate(
        self,
        prompt: str,
        system_prompt: str = DEEPSEEK_SYSTEM_PROMPT,
        temperature: float = 0.6,
        max_tokens: int = 4096,
        include_thinking: bool = False
    ) -> str:
        """
        추론 생성 (Non-streaming)
        
        Args:
            prompt: 사용자 입력
            system_prompt: 시스템 프롬프트
            temperature: 창의성 (0.0-1.0)
            max_tokens: 최대 토큰
            include_thinking: 사고 과정 포함 여부
            
        Returns:
            생성된 응답 (include_thinking=True면 사고 과정 포함)
        """
        # 날짜 컨텍스트 추가
        now = datetime.datetime.now()
        date_context = f"[오늘 날짜: {now.strftime('%Y-%m-%d')}]\n\n"
        enhanced_system = date_context + (system_prompt or "")  # None 방어
        
        payload = {
            "model": self.model,
            "prompt": prompt,
            "system": enhanced_system,
            "stream": False,
            "options": {
                "temperature": temperature,
                "num_predict": max_tokens
            }
        }
        
        try:
            response = self.client.post(
                f"{self.base_url}/api/generate",
                json=payload
            )
            
            if response.status_code == 200:
                data = response.json()
                raw_response = data.get("response", "")
                
                # <think> 태그 처리
                thinking, final_answer = self._extract_thinking(raw_response)
                
                if include_thinking and thinking:
                    # Windows(cp949) 환경에서도 안전한 출력만 사용
                    return f"[사고 과정]\n{thinking}\n\n[결론]\n{final_answer}"
                else:
                    return final_answer
            else:
                return f"[오류] DeepSeek 응답 실패: {response.status_code}"
                
        except httpx.TimeoutException:
            return "[지연] 깊은 추론 중... 시간이 걸리고 있습니다. (타임아웃 발생)"
        except httpx.ConnectError:
            return "[오류] Ollama 서버에 연결할 수 없습니다. 'ollama serve' 실행 필요."
        except Exception as e:
            return f"[오류] DeepSeek 오류: {str(e)}"
    
    def generate_hypotheses(
        self,
        topic: str,
        n_hypotheses: int = 3,
        include_counterarguments: bool = True
    ) -> str:
        """
        가설 생성 (DeepSeek 특화 기능)
        
        Args:
            topic: 분석 주제
            n_hypotheses: 생성할 가설 수
            include_counterarguments: 반례 포함 여부
        """
        prompt = f"""주제: {topic}

이 주제에 대해 {n_hypotheses}개의 가설을 생성해주세요.

각 가설에 대해:
1. **가설 제목**: 간결하게
2. **핵심 주장**: 1-2문장
3. **근거**: 왜 이 가설이 가능한지
{"4. **반례/약점**: 이 가설이 틀릴 수 있는 조건" if include_counterarguments else ""}
5. **검증 방법**: 어떻게 테스트할 수 있는지

깊이 생각하고, 창의적이면서도 검증 가능한 가설을 제시하세요.
"""
        return self.generate(prompt, temperature=0.7, include_thinking=True)
    
    def deep_reasoning(self, question: str) -> str:
        """
        깊은 추론 (5-Whys 스타일)
        """
        prompt = f"""질문: {question}

이 질문의 본질을 파헤치기 위해 '5-Whys' 기법을 사용합니다.

1️⃣ 1st Why: 표면적 원인
2️⃣ 2nd Why: 그 원인의 원인
3️⃣ 3rd Why: 더 깊은 원인
4️⃣ 4th Why: 구조적/시스템적 원인
5️⃣ 5th Why: 근본 원인 (Root Cause)

🎯 **본질적 통찰**: 이 분석에서 얻은 핵심 인사이트

단계별로 깊이 사고하세요.
"""
        return self.generate(prompt, temperature=0.6, include_thinking=True)
    
    def generate_stream(
        self,
        prompt: str,
        system_prompt: str = DEEPSEEK_SYSTEM_PROMPT,
        temperature: float = 0.6
    ) -> Generator[str, None, None]:
        """텍스트 생성 (Streaming)"""
        now = datetime.datetime.now()
        date_context = f"[오늘 날짜: {now.strftime('%Y-%m-%d')}]\n\n"
        enhanced_system = date_context + (system_prompt or "")  # None 방어
        
        payload = {
            "model": self.model,
            "prompt": prompt,
            "system": enhanced_system,
            "stream": True,
            "options": {
                "temperature": temperature
            }
        }
        
        try:
            with self.client.stream(
                "POST",
                f"{self.base_url}/api/generate",
                json=payload
            ) as response:
                for line in response.iter_lines():
                    if line:
                        data = json.loads(line)
                        if "response" in data:
                            yield data["response"]
                        if data.get("done", False):
                            break
        except Exception as e:
            yield f"[오류] {str(e)}"


# 테스트
def test_deepseek_oracle():
    """DeepSeek Oracle 테스트"""
    print("=" * 50)
    print("🧠 DeepSeek Oracle 테스트")
    print("=" * 50)
    
    oracle = DeepSeekOracle()
    
    # 1. 사용 가능 여부
    if oracle.is_available():
        print(f"✅ DeepSeek 사용 가능: {oracle.model}")
        print(f"📦 설치된 DeepSeek 모델: {oracle.list_models()}")
        
        # 2. 간단한 추론 테스트
        print("\n🧪 추론 테스트...")
        response = oracle.generate(
            prompt="왜 하늘은 파란색일까? 간단히 설명해줘.",
            temperature=0.5
        )
        print(f"\n응답: {response[:500]}...")
        
        # 3. 가설 생성 테스트
        print("\n🔬 가설 생성 테스트...")
        hypotheses = oracle.generate_hypotheses(
            topic="AI가 인간의 창의성을 대체할 수 있을까?",
            n_hypotheses=2
        )
        print(f"\n가설: {hypotheses[:800]}...")
    else:
        print("❌ DeepSeek 사용 불가")
        print("   다음 명령으로 설치하세요:")
        print("   ollama pull deepseek-r1:1.5b")


if __name__ == "__main__":
    test_deepseek_oracle()
