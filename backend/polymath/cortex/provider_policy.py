# -*- coding: utf-8 -*-
"""ProviderPolicy: 외부 전송(특히 DeepSeek 원격) 시 보안/프라이버시 정책.

현재 번들에서 DeepSeekOracle은 로컬(Ollama) 전제이지만,
향후 원격 API를 붙일 때도 안전하게 동작하도록 정책 레이어를 제공합니다.
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import Dict, Any, Optional

@dataclass
class ProviderRules:
    allow_memory: bool = True
    require_redaction: bool = False
    allow_code: bool = True
    allow_files: bool = True

class ProviderPolicy:
    def __init__(self, rules: Optional[Dict[str, ProviderRules]] = None):
        self.rules = rules or {
            # 기본값: Gemini/Groq는 외부 전송이므로 민감정보가 있으면 레드액션 권장
            "gemini": ProviderRules(allow_memory=True, require_redaction=False, allow_code=True, allow_files=True),
            "groq": ProviderRules(allow_memory=True, require_redaction=False, allow_code=True, allow_files=True),
            # DeepSeek 원격 사용 시 안전 기본값(노메모리/레드액션)
            "deepseek_remote": ProviderRules(allow_memory=False, require_redaction=True, allow_code=False, allow_files=False),
            # 로컬은 자유
            "local": ProviderRules(allow_memory=True, require_redaction=False, allow_code=True, allow_files=True),
            "deepseek_local": ProviderRules(allow_memory=True, require_redaction=False, allow_code=True, allow_files=True),
        }

    def get(self, provider: str) -> ProviderRules:
        key = (provider or "").lower()
        return self.rules.get(key, ProviderRules())
