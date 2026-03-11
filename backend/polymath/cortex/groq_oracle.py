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
        return date_prefix + system_prompt
    
    def generate(
        self, 
        prompt: str, 
        system_prompt: str = "",
        temperature: float = 0.5
    ) -> str:
        """텍스트 생성"""
        if not self.is_available():
            return "❌ Groq API 키가 설정되지 않았습니다."
        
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
                max_tokens=4096,
            )
            return response.choices[0].message.content
            
        except Exception as e:
            return f"❌ Groq 오류: {str(e)}"

if __name__ == "__main__":
    print("Groq Module Loaded.")
