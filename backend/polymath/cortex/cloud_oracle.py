"""
Polymath - 초학문적 천재 AI
Cloud Oracle: Google Gemini 연동 모듈
"""

import os
import json
import datetime
from pathlib import Path
from typing import Optional, Generator

try:
    import google.generativeai as genai
    from google.generativeai.types import HarmCategory, HarmBlockThreshold
    GEMINI_AVAILABLE = True
except ImportError:
    GEMINI_AVAILABLE = False

# 날짜 컨텍스트 Prefix (가볍게 - 과도한 강조 금지)
DATE_CONTEXT_PREFIX = """[오늘 날짜: {current_date}]

"""


class CloudOracle:
    """클라우드 LLM (Gemini) 연동 클래스"""
    
    def __init__(self, api_key: str = None, model_name: str = "gemini-1.5-pro"):
        self.api_key = api_key or os.environ.get("GEMINI_API_KEY")
        
        # 설정 파일에서 키 로드 시도
        if not self.api_key:
            try:
                config_path = Path(__file__).parent.parent / "dna" / "gemini_config.json"
                if config_path.exists():
                    text = config_path.read_text(encoding="utf-8")
                    config = json.loads(text)
                    self.api_key = config.get("api_key")
                else:
                    pass
            except Exception as e:
                pass

        self.model_name = model_name
        self.client = None
        
        if GEMINI_AVAILABLE and self.api_key:
            genai.configure(api_key=self.api_key)
            self.model = genai.GenerativeModel(model_name)
    
    def is_available(self) -> bool:
        """Gemini 사용 가능 여부"""
        return GEMINI_AVAILABLE and bool(self.api_key)
    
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
        image_path: str = None, # 📸 이미지 경로 추가
        system_prompt: str = "",
        temperature: float = 0.3
    ) -> str:
        """텍스트 생성 (멀티모달 지원)"""
        if not self.is_available():
            return "❌ Gemini API 키가 설정되지 않았습니다."
        
        # 날짜 컨텍스트 자동 주입
        enhanced_system = self._inject_date_context(system_prompt)
            
        try:
            # 시스템 프롬프트는 1.5 Pro에서 system_instruction으로 지원하지만
            # 호환성을 위해 프롬프트 앞에 붙이는 방식 사용
            full_prompt = f"{enhanced_system}\n\nUser: {prompt}" if enhanced_system else prompt
            
            inputs = [full_prompt]
            if image_path:
                import PIL.Image
                try:
                    img = PIL.Image.open(image_path)
                    inputs.append(img)
                except Exception as e:
                    pass

            response = self.model.generate_content(
                inputs,
                generation_config=genai.types.GenerationConfig(
                    temperature=temperature
                ),
                safety_settings={
                    HarmCategory.HARM_CATEGORY_HARASSMENT: HarmBlockThreshold.BLOCK_NONE,
                    HarmCategory.HARM_CATEGORY_HATE_SPEECH: HarmBlockThreshold.BLOCK_NONE,
                    HarmCategory.HARM_CATEGORY_SEXUALLY_EXPLICIT: HarmBlockThreshold.BLOCK_NONE,
                    HarmCategory.HARM_CATEGORY_DANGEROUS_CONTENT: HarmBlockThreshold.BLOCK_NONE,
                }
            )
            return response.text
            
        except Exception as e:
            return f"❌ Gemini 오류: {str(e)}"
    
    def chat(
        self,
        messages: list,
        system_prompt: str = "",
        temperature: float = 0.3
    ) -> str:
        """대화형 인터페이스"""
        if not self.is_available():
            return "❌ Gemini API 키가 설정되지 않았습니다."
        
        # 날짜 컨텍스트 자동 주입
        enhanced_system = self._inject_date_context(system_prompt)

        # 메시지 변환 (Gemini 포맷)
        history = []
        last_user_message = ""
        
        for msg in messages:
            role = "user" if msg["role"] == "user" else "model"
            content = msg["content"]
            
            if msg == messages[-1] and msg["role"] == "user":
                last_user_message = content
            else:
                history.append({"role": role, "parts": [content]})
        
        try:
            # 시스템 프롬프트 설정 (모델 생성 시점에 하는 게 정석이나 간단하게 처리)
            # 여기서는 편의상 히스토리 앞에 시스템 프롬프트를 user 메시지로 주입하거나
            # 1.5 Pro의 system_instruction을 쓸 수 있음.
            # 가장 안전한 방법: 마지막 메시지에 문맥 포함
            
            chat = self.model.start_chat(history=history)
            
            final_prompt = last_user_message
            if enhanced_system and not history: # 첫 대화면 시스템 프롬프트 포함
                final_prompt = f"System: {enhanced_system}\n\nUser: {last_user_message}"
            
            response = chat.send_message(
                final_prompt,
                generation_config=genai.types.GenerationConfig(
                    temperature=temperature
                )
            )
            return response.text
            
        except Exception as e:
            return f"❌ Gemini 오류: {str(e)}"

if __name__ == "__main__":
    print("Gemini Module Loaded.")
