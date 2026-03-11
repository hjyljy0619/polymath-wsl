# -*- coding: utf-8 -*-
"""레드액터(마스킹): 키/토큰/개인정보/경로를 제거"""
import re

RULES = [
    (re.compile(r"(sk-)[A-Za-z0-9]{20,}"), r"\1***REDACTED***"),
    (re.compile(r"(AIza)[0-9A-Za-z\-_]{20,}"), r"\1***REDACTED***"),
    (re.compile(r"(?i)(GEMINI_API_KEY\s*=\s*)(.+)"), r"\1***REDACTED***"),
    (re.compile(r"(?i)(GROQ_API_KEY\s*=\s*)(.+)"), r"\1***REDACTED***"),
    (re.compile(r"-----BEGIN [A-Z ]+ PRIVATE KEY-----[\s\S]*?-----END [A-Z ]+ PRIVATE KEY-----"), r"***REDACTED_PRIVATE_KEY***"),
    (re.compile(r"\b\d{6}-\d{7}\b"), r"***REDACTED_RRN***"),
    (re.compile(r"\b\d{3}-\d{4}-\d{4}\b"), r"***REDACTED_PHONE***"),
    (re.compile(r"[A-Za-z]:\\[^\s]+"), r"***REDACTED_PATH***"),
    (re.compile(r"/[^\s]+"), r"***REDACTED_PATH***"),
]

def redact(text: str) -> str:
    out = text or ""
    for rgx, repl in RULES:
        out = rgx.sub(repl, out)
    return out
