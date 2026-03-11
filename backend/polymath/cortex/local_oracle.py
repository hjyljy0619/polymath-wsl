import os
from typing import List, Dict, Optional, Any

try:
    import httpx
except Exception as e:
    httpx = None

OLLAMA_BASE_URL = os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/")
# 우선순위: 환경변수 OLLAMA_MODEL > 기본 deepseek
DEFAULT_MODEL = os.environ.get("OLLAMA_MODEL", "deepseek-r1:1.5b")

# 강제 정책(기본): 한국어 1문장
DEFAULT_SYSTEM_PROMPT = os.environ.get(
    "POLYMATH_SYSTEM_PROMPT",
    "너는 반드시 한국어로만 답한다. 반드시 한 문장으로만 답한다. "
    "영어/이모지/추가설명/여러 문장 금지. "
    "답이 불가능하면 '죄송합니다.' 한 단어로 끝낸다."
)

def _force_one_sentence(text: str, max_len: int = 220) -> str:
    s = " ".join((text or "").strip().split())
    if not s:
        return s
    # 너무 길면 우선 자르고, 문장 종결 후보에서 끊기
    cut = min(len(s), max_len)
    s2 = s[:cut]

    # 한국어 종결(다./요.) 우선, 그 다음 일반 구두점
    for token in ["다.", "요.", "니다.", ".", "!", "?", "…"]:
        idx = s2.find(token)
        if idx != -1:
            return s2[: idx + len(token)].strip()

    return s2.strip()

class LocalOracle:
    def __init__(self, base_url: str = OLLAMA_BASE_URL, model: str = DEFAULT_MODEL, timeout: float = 120.0):
        if httpx is None:
            raise RuntimeError("httpx가 필요합니다. pip install httpx 로 설치하세요.")
        self.base_url = (base_url or OLLAMA_BASE_URL).rstrip("/")
        self.model = model or DEFAULT_MODEL
        self.client = httpx.Client(timeout=timeout)

    def is_available(self) -> bool:
        try:
            r = self.client.get(self.base_url + "/api/tags")
            return r.status_code == 200
        except Exception:
            return False

    def list_models(self) -> List[str]:
        try:
            r = self.client.get(self.base_url + "/api/tags")
            if r.status_code != 200:
                return []
            data = r.json() or {}
            return [m.get("name") for m in (data.get("models") or []) if m.get("name")]
        except Exception:
            return []

    def _pick_model(self) -> str:
        models = self.list_models()
        if not models:
            return self.model

        if self.model in models:
            return self.model

        # 선호 순서
        for cand in ["deepseek-r1:1.5b", "llama3.2:latest", "llama3.1:8b-instruct-q4_K_M"]:
            if cand in models:
                self.model = cand
                return cand

        self.model = models[0]
        return self.model

    def generate(
        self,
        prompt: str,
        system_prompt: str = "",
        temperature: float = 0.3,
        messages: Optional[List[Dict[str, str]]] = None,
    ) -> str:
        sys_prompt = (system_prompt or DEFAULT_SYSTEM_PROMPT).strip()
        model = self._pick_model()

        if messages is None:
            msgs = [{"role": "system", "content": sys_prompt}, {"role": "user", "content": str(prompt)}]
        else:
            msgs = []
            has_system = False
            for m in messages:
                role = (m.get("role") or "user").strip()
                content = m.get("content") or ""
                if role == "system":
                    has_system = True
                msgs.append({"role": role, "content": content})
            if not has_system and sys_prompt:
                msgs = [{"role": "system", "content": sys_prompt}] + msgs

        payload: Dict[str, Any] = {
            "model": model,
            "messages": msgs,
            "stream": False,
            "options": {"temperature": float(temperature) if temperature is not None else 0.3},
        }

        url = self.base_url + "/api/chat"

        try:
            r = self.client.post(url, json=payload)
        except Exception as e:
            return "[오류] ollama 연결 실패: {}".format(e)

        if r.status_code != 200:
            body = (r.text or "")[:400]
            return "[오류] ollama 응답 실패: status={} url={} model={} body={}".format(r.status_code, url, model, body)

        try:
            data = r.json() or {}
        except Exception as e:
            body = (r.text or "")[:400]
            return "[오류] ollama JSON 파싱 실패: {} body={}".format(e, body)

        # Ollama /api/chat 포맷
        content = (data.get("message") or {}).get("content")
        if isinstance(content, str) and content.strip():
            return _force_one_sentence(content)

        # 혹시 OpenAI 스타일로 넘어오는 경우까지 방어
        choices = data.get("choices")
        if isinstance(choices, list) and choices:
            msg = (choices[0] or {}).get("message") or {}
            c = msg.get("content")
            if isinstance(c, str):
                return _force_one_sentence(c)

        return ""
