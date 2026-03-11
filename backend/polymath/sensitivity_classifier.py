# -*- coding: utf-8 -*-
"""간단 민감도 분류기(휴리스틱).

- code/keys/pii 등을 감지하면 'confidential'
- 그렇지 않으면 'public'
"""
import re

KEY_PATTERNS = [
    r"sk-[A-Za-z0-9]{20,}",  # OpenAI-like
    r"AIza[0-9A-Za-z\-_]{20,}",  # Google API key
    r"(?i)GEMINI_API_KEY\s*=",
    r"(?i)GROQ_API_KEY\s*=",
    r"(?i)SECRET\s*=",
    r"(?i)TOKEN\s*=",
    r"-----BEGIN [A-Z ]+ PRIVATE KEY-----",
]
PII_PATTERNS = [
    r"\b\d{6}-\d{7}\b",  # KR RR-like
    r"\b\d{3}-\d{4}-\d{4}\b",  # phone
    r"\b\d{2,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b",  # IP
]

def classify(text: str) -> str:
    t = text or ""
    for p in KEY_PATTERNS + PII_PATTERNS:
        if re.search(p, t):
            return "confidential"
    if "```" in t or re.search(r"\b(import|def|class|SELECT|INSERT|UPDATE)\b", t):
        # 코드/쿼리 포함은 'redacted_ok'로 처리
        return "redacted_ok"
    return "public"
