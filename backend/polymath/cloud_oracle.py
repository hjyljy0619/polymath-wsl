"""
Polymath - 초학문적 천재 AI
Cloud Oracle: Google Gemini 연동 모듈
"""

import os
import json
import datetime
from pathlib import Path
from .diversity_matcher import select_pairs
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
    
    def __init__(self, api_key: str = None, model_name: str = "gemini-3-flash-preview"):
        self.api_key = api_key or os.environ.get("GEMINI_API_KEY")
        
        # 설정 파일에서 키 로드 시도
        if not self.api_key:
            try:
                # 1. 같은 패키지 내 dna 폴더 검색 (backend/polymath/dna/gemini_config.json)
                current_dir = Path(__file__).parent
                config_path = current_dir / "dna" / "gemini_config.json"
                
                # 2. 상위 폴더 검색 (Fallback)
                if not config_path.exists():
                    config_path = current_dir.parent / "dna" / "gemini_config.json"

                if config_path.exists():
                    text = config_path.read_text(encoding="utf-8")
                    config = json.loads(text)
                    self.api_key = config.get("api_key")
                else:
                    pass
            except Exception as e:
                pass

        # [UPDATE] 2026-01-22: Gemini v3 Update
        # 기본값: gemini-3-flash-preview (빠름)
        # 옵션: gemini-3-pro-preview (깊은 추론)
        self.model_name = model_name
        self.client = None
        self._chat_session = None  # [NEW] Stateful Chat Session
        
        if GEMINI_AVAILABLE and self.api_key:
            genai.configure(api_key=self.api_key)
            self.model = genai.GenerativeModel(model_name)
            
            # [Debug] List available models
            try:
                print(f"[INFO] Initialized Gemini Model: {model_name}")
            except Exception as e:
                print(f"[WARN] Failed to list Gemini models: {e}")
    
    def is_available(self) -> bool:
        """Gemini 사용 가능 여부"""
        return GEMINI_AVAILABLE and bool(self.api_key)
    
    def reset_chat(self):
        """[NEW] 대화 세션 초기화 (주제 변경 시 사용)"""
        self._chat_session = None
        
    def _inject_date_context(self, system_prompt: str) -> str:
        """시스템 프롬프트에 현재 날짜 컨텍스트 자동 주입"""
        now = datetime.datetime.now()
        date_prefix = DATE_CONTEXT_PREFIX.format(
            current_date=now.strftime("%Y-%m-%d")
        )
        return date_prefix + (system_prompt or "")  # None 방어
    
    def generate(
        self,
        prompt: str,
        image_path: str = None,  # 📸 이미지 경로 추가
        system_prompt: str = "",
        temperature: float = 0.3,
        max_tokens: int = None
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

            # GenerationConfig 설정
            gen_config = {"temperature": temperature}
            if max_tokens is not None:
                gen_config["max_output_tokens"] = max_tokens

            response = self.model.generate_content(
                inputs,
                generation_config=genai.types.GenerationConfig(**gen_config),
                safety_settings={
                    HarmCategory.HARM_CATEGORY_HARASSMENT: HarmBlockThreshold.BLOCK_NONE,
                    HarmCategory.HARM_CATEGORY_HATE_SPEECH: HarmBlockThreshold.BLOCK_NONE,
                    HarmCategory.HARM_CATEGORY_SEXUALLY_EXPLICIT: HarmBlockThreshold.BLOCK_NONE,
                    HarmCategory.HARM_CATEGORY_DANGEROUS_CONTENT: HarmBlockThreshold.BLOCK_NONE,
                }
            )
            
            # [UPDATE] Thought Signature Handling + None 방어
            if hasattr(response, 'text'):
                return response.text or ""
            elif hasattr(response, 'parts'):
                return "".join([part.text for part in response.parts if part.text]) or ""
            else:
                return str(response) or ""

        except Exception as e:
            return f"❌ Gemini 오류: {str(e)}"
    
    def chat(
        self,
        messages: list,
        system_prompt: str = "",
        temperature: float = 0.3
    ) -> str:
        """
        대화형 인터페이스 (통합 수정)
        - 외부에서 전달된 messages 리스트를 전체 히스토리로 사용
        - 매 호출마다 로컬 세션을 생성하여 히스토리 반영
        - 라이브러리가 세션 내에서 Thought Signature 관리
        """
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
            # 매 호출마다 전체 히스토리로 로컬 세션 생성
            # (라이브러리가 세션 내에서 Thought Signature 관리)
            chat_session = self.model.start_chat(history=history)
            
            final_prompt = last_user_message
            if enhanced_system and not history: # 첫 대화면 시스템 프롬프트 포함
                final_prompt = f"System: {enhanced_system}\n\nUser: {last_user_message}"
            
            response = chat_session.send_message(
                final_prompt,
                generation_config=genai.types.GenerationConfig(
                    temperature=temperature
                )
            )
            
            # Thought Signature 안전 처리 + None 방어
            if hasattr(response, 'text'):
                return response.text or ""
            elif hasattr(response, 'parts'):
                return "".join([part.text for part in response.parts if hasattr(part, 'text') and part.text]) or ""
            else:
                return str(response) or ""
            
        except Exception as e:
            return f"❌ Gemini 오류: {str(e)}"

if __name__ == "__main__":
    print("Gemini Module Loaded.")
