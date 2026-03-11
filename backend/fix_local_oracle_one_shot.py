from __future__ import annotations
import datetime, shutil, textwrap
from pathlib import Path
import py_compile

TS = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")

CANON = textwrap.dedent("""\
# -*- coding: utf-8 -*-
\"\"\"Polymath LocalOracle (Ollama native)
- Ollama: POST /api/chat, GET /api/tags
- base_url이 http://localhost:11434 또는 .../api 또는 .../api/chat 로 들어와도 안전하게 처리
\"\"\"

from __future__ import annotations

import os
from typing import Any, Dict, List, Optional

DEFAULT_MODEL = os.getenv("OLLAMA_MODEL", "deepseek-r1:1.5b")
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")

try:
    import httpx  # type: ignore
    _HAS_HTTPX = True
except Exception:
    httpx = None
    _HAS_HTTPX = False

try:
    import requests  # type: ignore
    _HAS_REQUESTS = True
except Exception:
    requests = None
    _HAS_REQUESTS = False


def _norm(url: str) -> str:
    url = (url or "").strip()
    if not url:
        return "http://localhost:11434"
    return url.rstrip("/")


def _chat_url(base_url: str) -> str:
    base = _norm(base_url)
    # 이미 /api/chat 까지 들어온 경우
    if base.endswith("/api/chat"):
        return base
    # base가 /api 로 끝나면 /chat만 붙임
    if base.endswith("/api"):
        return base + "/chat"
    # base가 /chat 로 끝나면 그대로 사용(혹시 사용자가 완전 URL을 준 경우)
    if base.endswith("/chat"):
        return base
    return base + "/api/chat"


def _tags_url(base_url: str) -> str:
    base = _norm(base_url)
    if base.endswith("/api/tags"):
        return base
    if base.endswith("/api"):
        return base + "/tags"
    if base.endswith("/tags"):
        return base
    return base + "/api/tags"


class LocalOracle:
    def __init__(self, base_url: Optional[str] = None, model: Optional[str] = None, timeout: float = 60.0):
        self.base_url = _norm(base_url or OLLAMA_BASE_URL)
        self.model = model or DEFAULT_MODEL
        self.timeout = timeout

        if _HAS_HTTPX:
            self.client = httpx.Client(timeout=timeout)
        elif _HAS_REQUESTS:
            self.client = requests.Session()
        else:
            raise RuntimeError("Neither httpx nor requests is installed.")

    def is_available(self) -> bool:
        try:
            url = _tags_url(self.base_url)
            r = self.client.get(url, timeout=5) if _HAS_REQUESTS else self.client.get(url)
            return getattr(r, "status_code", 0) == 200
        except Exception:
            return False

    def list_models(self) -> List[str]:
        try:
            url = _tags_url(self.base_url)
            r = self.client.get(url, timeout=10) if _HAS_REQUESTS else self.client.get(url)
            if getattr(r, "status_code", 0) != 200:
                return []
            data = r.json()
            out: List[str] = []
            for m in (data.get("models") or []):
                name = m.get("name")
                if name:
                    out.append(name)
            return out
        except Exception:
            return []

    def generate(
        self,
        prompt: str,
        system_prompt: str = "",
        messages: Optional[List[Dict[str, str]]] = None,
        temperature: float = 0.2,
        **kwargs: Any,
    ) -> str:
        msg_list: List[Dict[str, str]] = []
        if system_prompt:
            msg_list.append({"role": "system", "content": system_prompt})

        if messages:
            for m in messages:
                role = (m or {}).get("role") or "user"
                content = (m or {}).get("content") or ""
                msg_list.append({"role": role, "content": content})
        else:
            msg_list.append({"role": "user", "content": prompt})

        payload: Dict[str, Any] = {
            "model": self.model,
            "messages": msg_list,
            "stream": False,
            "options": {"temperature": float(temperature)},
        }

        url = _chat_url(self.base_url)

        try:
            r = self.client.post(url, json=payload, timeout=self.timeout) if _HAS_REQUESTS else self.client.post(url, json=payload)
            if getattr(r, "status_code", 0) != 200:
                txt = getattr(r, "text", "")
                return "[오류] ollama 응답 실패: {} | url={} | model={} | text={}".format(
                    getattr(r, "status_code", None),
                    url,
                    getattr(self, "model", None),
                    (txt or "")[:400],
                )
            data = r.json()
            return (data.get("message") or {}).get("content", "") or ""
        except Exception as e:
            return "[오류] {}".format(str(e))
""")

TARGETS = [
    Path("tmp_v15/backend/polymath/cortex/local_oracle.py"),
    Path("tmp_v15/backend/polymath/local_oracle.py"),
]

print("=== WRITE CANONICAL LocalOracle ===")
for p in TARGETS:
    if not p.exists():
        print("SKIP(not found):", p)
        continue
    bak = p.with_suffix(p.suffix + f".bak_auto_{TS}")
    shutil.copy2(p, bak)
    p.write_text(CANON, encoding="utf-8")
    print("WROTE:", p, "| BACKUP:", bak)

print("\n=== COMPILE CHECK ===")
for p in TARGETS:
    if p.exists():
        py_compile.compile(str(p), doraise=True)
        print("OK:", p)

print("\nDONE. (이제 서버 재시작 후 테스트하세요)")
