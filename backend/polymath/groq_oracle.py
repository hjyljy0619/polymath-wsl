"""
Polymath - 초학문적 천재 AI
Groq Oracle: 초고속 추론 (Llama 3 70B via Groq API)
"""

import os
import json
import datetime
from pathlib import Path

try:
    from groq import Groq
    GROQ_AVAILABLE = True
except ImportError:
    GROQ_AVAILABLE = False

# 날짜 컨텍스트 Prefix (가볍게 - 과도한 강조 금지)
DATE_CONTEXT_PREFIX = """[오늘 날짜: {current_date}]

"""


class GroqOracle:
    """Groq API 연동 클래스 (미친 속도 담당)"""
    
    def __init__(self, api_key: str = None, model_name: str = "llama-3.1-8b-instant"):
        self.api_key = api_key or os.environ.get("GROQ_API_KEY")
        
        # 설정 파일에서 키 로드 시도
        if not self.api_key:
            try:
                config_path = Path(__file__).parent.parent / "dna" / "groq_config.json"
                if config_path.exists():
                    config = json.loads(config_path.read_text(encoding="utf-8"))
                    self.api_key = config.get("api_key")
            except Exception:
                pass

        self.model_name = model_name
        self.client = None
        
        if GROQ_AVAILABLE and self.api_key:
            self.client = Groq(api_key=self.api_key)
    
    def is_available(self) -> bool:
        """Groq 사용 가능 여부"""
        return GROQ_AVAILABLE and bool(self.client)
    
    def _inject_date_context(self, system_prompt: str) -> str:
        """시스템 프롬프트에 현재 날짜 컨텍스트 자동 주입"""
        now = datetime.datetime.now()
        date_prefix = DATE_CONTEXT_PREFIX.format(
            current_date=now.strftime("%Y-%m-%d")
        )
        return date_prefix + (system_prompt or "")  # None 방어
    
    def _truncate(self, text: str, max_chars: int = 6000) -> str:
        """프롬프트 길이 제한 (API 오류 방지: Groq TPM Limit 6000 대응)"""
        if len(text) <= max_chars:
            return text
        return text[:max_chars] + "\n...(truncated due to length limit)..."

    def generate(
        self,
        prompt: str,
        system_prompt: str = "",
        temperature: float = 0.5,
        max_tokens: int = 4096
    ) -> str:
        """텍스트 생성"""
        if not self.is_available():
            return "❌ Groq API 키가 설정되지 않았습니다."

        # Input Truncation (Safety)
        prompt = self._truncate(prompt)
        system_prompt = self._truncate(system_prompt, max_chars=5000)

        # 날짜 컨텍스트 자동 주입
        enhanced_system = self._inject_date_context(system_prompt)

        try:
            messages = []
            if enhanced_system:
                messages.append({"role": "system", "content": enhanced_system})
            messages.append({"role": "user", "content": prompt})

            response = self.client.chat.completions.create(
                messages=messages,
                model=self.model_name,
                temperature=temperature,
                max_tokens=max_tokens,
            )
            return response.choices[0].message.content or ""

        except Exception as e:
            return f"❌ Groq 오류: {str(e)}"
    
    def chat(
        self,
        messages: list,
        system_prompt: str = "",
        temperature: float = 0.5
    ) -> str:
        """대화형 인터페이스 (ChatAgent 호환)"""
        if not self.is_available():
            return "❌ Groq API 키가 설정되지 않았습니다."
        
        # 날짜 컨텍스트 자동 주입
        enhanced_system = self._inject_date_context(system_prompt)
        
        # messages 리스트에서 system 메시지가 있으면 enhanced_system으로 교체
        # 없으면 맨 앞에 추가
        formatted_messages = []
        has_system = False
        for msg in messages:
            if msg.get("role") == "system":
                formatted_messages.append({"role": "system", "content": enhanced_system})
                has_system = True
            else:
                formatted_messages.append(msg)
        
        if not has_system and enhanced_system:
            formatted_messages.insert(0, {"role": "system", "content": enhanced_system})
        
        try:
            # History Truncation (Deep Safety)
            # 1. Truncate individual messages
            safe_messages = []
            total_chars = 0
            MAX_TOTAL_CHARS = 12000  # Leave room for system prompt + generic buffer

            # Process in reverse (keep latest)
            for msg in reversed(formatted_messages):
                content = msg.get("content", "") or ""
                # Truncate overly long single messages
                truncated_content = self._truncate(content, max_chars=4000)
                
                if total_chars + len(truncated_content) > MAX_TOTAL_CHARS:
                    break
                
                total_chars += len(truncated_content)
                safe_messages.insert(0, {"role": msg["role"], "content": truncated_content})

            response = self.client.chat.completions.create(
                messages=safe_messages,
                model=self.model_name,
                temperature=temperature,
                max_tokens=4096,
            )
            return response.choices[0].message.content or ""
        except Exception as e:
            return f"❌ Groq 오류: {str(e)}"

if __name__ == "__main__":
    print("Groq Module Loaded.")
