# -*- coding: utf-8 -*-
"""
Polymath - LM Studio Oracle
OpenAI-compatible local server integration for role-based orchestration.
"""

import base64
import datetime
import json
import mimetypes
import os
import time
from pathlib import Path
from typing import Any, Dict, Generator, List, Optional
from urllib.parse import urlsplit, urlunsplit

import httpx


LMSTUDIO_BASE_URL = os.getenv("LMSTUDIO_BASE_URL", "http://127.0.0.1:1234/v1").rstrip("/")
LMSTUDIO_ADMIN_URL = os.getenv("LMSTUDIO_ADMIN_URL", "http://127.0.0.1:1234").rstrip("/")

# 날짜 컨텍스트 Prefix
DATE_CONTEXT_PREFIX = """[오늘 날짜: {current_date}]

"""


def _env_flag(name: str, default: str = "0") -> bool:
    return str(os.getenv(name, default)).strip().lower() in {"1", "true", "yes", "on"}


def _normalize_base_url(base_url: Optional[str]) -> str:
    raw = (base_url or LMSTUDIO_BASE_URL or "http://127.0.0.1:1234/v1").strip().rstrip("/")
    if not raw:
        return "http://127.0.0.1:1234/v1"
    return raw


def _swap_host(url: str, host: str) -> str:
    try:
        parts = urlsplit(url)
        if not parts.netloc:
            return url
        if "@" in parts.netloc:
            auth, netloc = parts.netloc.rsplit("@", 1)
            auth_prefix = auth + "@"
        else:
            netloc = parts.netloc
            auth_prefix = ""
        if ":" in netloc:
            _, port = netloc.rsplit(":", 1)
            new_netloc = f"{auth_prefix}{host}:{port}"
        else:
            new_netloc = f"{auth_prefix}{host}"
        return urlunsplit((parts.scheme, new_netloc, parts.path, parts.query, parts.fragment))
    except Exception:
        return url


def _base_url_aliases(base_url: str) -> List[str]:
    base = _normalize_base_url(base_url)
    out = [base]
    if "localhost" in base:
        out.append(_swap_host(base, "127.0.0.1"))
    if "127.0.0.1" in base:
        out.append(_swap_host(base, "localhost"))
    seen = set()
    uniq: List[str] = []
    for item in out:
        key = item.rstrip("/")
        if key in seen:
            continue
        seen.add(key)
        uniq.append(key)
    return uniq


def _models_url_candidates(base_url: str) -> List[str]:
    out: List[str] = []
    for base in _base_url_aliases(base_url):
        b = base.rstrip("/")
        if b.endswith("/v1"):
            out.append(f"{b}/models")
        elif b.endswith("/v1/"):
            out.append(f"{b}models")
        else:
            out.append(f"{b}/models")
            out.append(f"{b}/v1/models")
    return list(dict.fromkeys(out))


def _chat_url_from_models_url(models_url: str) -> str:
    base = models_url.rsplit("/models", 1)[0]
    return f"{base}/chat/completions"


def _admin_load_url_candidates(base_url: str) -> List[str]:
    out: List[str] = []
    admin = (os.getenv("LMSTUDIO_ADMIN_URL", LMSTUDIO_ADMIN_URL) or "").strip().rstrip("/")
    if admin:
        out.append(f"{admin}/api/v1/models/load")
        if "localhost" in admin:
            out.append(f"{_swap_host(admin, '127.0.0.1')}/api/v1/models/load")
        if "127.0.0.1" in admin:
            out.append(f"{_swap_host(admin, 'localhost')}/api/v1/models/load")
    for base in _base_url_aliases(base_url):
        if base.endswith("/v1"):
            root = base[:-3].rstrip("/")
        else:
            root = base.rstrip("/")
        out.append(f"{root}/api/v1/models/load")
    return list(dict.fromkeys(out))


class LMStudioOracle:
    """
    LM Studio local server client (OpenAI-compatible API).

    Supports:
    - endpoint auto-probe (`localhost` <-> `127.0.0.1`)
    - optional model autoload via `/api/v1/models/load`
    """

    def __init__(
        self,
        model: str = "qwen/qwen3-30b-a3b-2507",
        base_url: Optional[str] = None,
        role: str = "builder",
    ):
        self.model = str(model or "").strip()
        self.base_url = _normalize_base_url(base_url or os.getenv("LMSTUDIO_BASE_URL", LMSTUDIO_BASE_URL))
        self.role = role  # builder, auditor, learner, reasoner, vision
        self.client = httpx.Client(timeout=600.0)
        self._models_url_cache: Optional[str] = None
        self._chat_url_cache: Optional[str] = None
        self._admin_load_url_cache: Optional[str] = None
        self._model_ready: bool = False
        self._autoload_enabled = _env_flag("POLYMATH_LMSTUDIO_AUTOLOAD", "1")
        self._autoload_timeout_sec = int(os.getenv("POLYMATH_LMSTUDIO_AUTOLOAD_TIMEOUT_SEC", "90") or "90")

        print(f"[INFO] LMStudioOracle initialized: {self.model} (role: {self.role}, base: {self.base_url})")

    def _inject_date_context(self, system_prompt: str) -> str:
        """시스템 프롬프트에 현재 날짜 컨텍스트 자동 주입"""
        now = datetime.datetime.now()
        date_prefix = DATE_CONTEXT_PREFIX.format(current_date=now.strftime("%Y-%m-%d"))
        return date_prefix + (system_prompt or "")

    def _resolve_models_url(self, timeout_sec: float = 2.0) -> Optional[str]:
        if self._models_url_cache:
            try:
                r = self.client.get(self._models_url_cache, timeout=timeout_sec)
                if r.status_code == 200:
                    return self._models_url_cache
            except Exception:
                pass

        for url in _models_url_candidates(self.base_url):
            try:
                r = self.client.get(url, timeout=timeout_sec)
                if r.status_code == 200:
                    self._models_url_cache = url
                    self._chat_url_cache = _chat_url_from_models_url(url)
                    self.base_url = url.rsplit("/models", 1)[0]
                    return url
            except Exception:
                continue
        return None

    def _resolve_chat_url(self) -> Optional[str]:
        if self._chat_url_cache:
            return self._chat_url_cache
        models_url = self._resolve_models_url(timeout_sec=2.0)
        if not models_url:
            return None
        self._chat_url_cache = _chat_url_from_models_url(models_url)
        return self._chat_url_cache

    def _resolve_admin_load_url(self, timeout_sec: float = 2.0) -> Optional[str]:
        if self._admin_load_url_cache:
            return self._admin_load_url_cache
        for load_url in _admin_load_url_candidates(self.base_url):
            try:
                admin_root = load_url.rsplit("/api/v1/models/load", 1)[0]
                probe_url = f"{admin_root}/v1/models"
                r = self.client.get(probe_url, timeout=timeout_sec)
                if r.status_code == 200:
                    self._admin_load_url_cache = load_url
                    return load_url
            except Exception:
                continue
        candidates = _admin_load_url_candidates(self.base_url)
        if candidates:
            self._admin_load_url_cache = candidates[0]
        return self._admin_load_url_cache

    def is_available(self) -> bool:
        """LM Studio 서버가 실행 중인지 확인"""
        return bool(self._resolve_models_url(timeout_sec=2.0))

    def list_models(self) -> List[str]:
        """로드된 모델 목록 조회"""
        models_url = self._resolve_models_url(timeout_sec=3.0)
        if not models_url:
            return []
        try:
            response = self.client.get(models_url, timeout=6.0)
            response.raise_for_status()
            data = response.json()
            return [str(m.get("id", "unknown")) for m in data.get("data", []) if isinstance(m, dict) and m.get("id")]
        except Exception:
            return []

    def ensure_model_loaded(self, timeout_sec: Optional[float] = None) -> bool:
        """현재 oracle의 모델이 로드되어 있는지 점검하고, 필요시 로드 요청"""
        if self._model_ready:
            return True
        if not self.is_available():
            return False

        loaded = set(self.list_models())
        if self.model in loaded:
            self._model_ready = True
            return True

        load_url = self._resolve_admin_load_url(timeout_sec=2.0)
        if not load_url:
            return False

        timeout = float(timeout_sec if timeout_sec is not None else self._autoload_timeout_sec)
        deadline = time.time() + max(5.0, timeout)
        try:
            resp = self.client.post(load_url, json={"model": self.model}, timeout=min(30.0, timeout))
            if resp.status_code not in {200, 201, 202, 204, 409}:
                return False
        except Exception:
            return False

        while time.time() < deadline:
            loaded = set(self.list_models())
            if self.model in loaded:
                self._model_ready = True
                return True
            time.sleep(0.8)
        return False

    def _build_user_content(self, prompt: str, image_path: Optional[str] = None):
        text = str(prompt or "")
        if not image_path:
            return text
        try:
            path = Path(image_path)
            if not path.exists():
                return text
            mime_type, _ = mimetypes.guess_type(path.name)
            mime_type = mime_type or "image/png"
            encoded = base64.b64encode(path.read_bytes()).decode("ascii")
            return [
                {"type": "text", "text": text},
                {"type": "image_url", "image_url": {"url": f"data:{mime_type};base64,{encoded}"}},
            ]
        except Exception:
            return text

    def _generate_once(self, payload: Dict[str, Any]) -> str:
        chat_url = self._resolve_chat_url()
        if not chat_url:
            return "[오류] LM Studio 서버에 연결할 수 없습니다. LM Studio를 실행하고 서버를 시작하세요."
        response = self.client.post(chat_url, json=payload)
        if response.status_code == 200:
            data = response.json()
            choices = data.get("choices", [])
            if choices:
                return choices[0].get("message", {}).get("content", "")
            return ""
        return f"[오류] LM Studio 응답 실패: {response.status_code}"

    def generate(
        self,
        prompt: str,
        system_prompt: str = "",
        temperature: float = 0.2,
        max_tokens: int = 4096,
        image_path: Optional[str] = None,
    ) -> str:
        """텍스트 생성 (Non-streaming, OpenAI 호환)"""
        enhanced_system = self._inject_date_context(system_prompt)
        messages: List[Dict[str, Any]] = []
        if enhanced_system:
            messages.append({"role": "system", "content": enhanced_system})
        messages.append({"role": "user", "content": self._build_user_content(prompt, image_path=image_path)})

        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": False,
        }

        try:
            if self._autoload_enabled and not self._model_ready:
                self.ensure_model_loaded(timeout_sec=self._autoload_timeout_sec)

            answer = self._generate_once(payload)
            if answer.startswith("[오류] LM Studio 응답 실패: 400") or answer.startswith("[오류] LM Studio 응답 실패: 404"):
                if self._autoload_enabled and self.ensure_model_loaded(timeout_sec=self._autoload_timeout_sec):
                    answer = self._generate_once(payload)
            return answer
        except httpx.TimeoutException:
            return "[지연] 분석 중... 시간이 걸리고 있습니다. (타임아웃 발생)"
        except httpx.ConnectError:
            return "[오류] LM Studio 서버에 연결할 수 없습니다. LM Studio를 실행하고 서버를 시작하세요."
        except Exception as e:
            return f"[오류] 예상치 못한 오류: {str(e)}"

    def generate_response(self, system_prompt: str, user_prompt: str, temperature: float = 0.2) -> str:
        """
        EmergenceInvestPipeline 호환용 메서드
        Args:
            system_prompt: 시스템 프롬프트 (지시사항)
            user_prompt: 사용자 입력 (뉴스 데이터 등)
        Returns:
            생성된 텍스트
        """
        return self.generate(prompt=user_prompt, system_prompt=system_prompt, temperature=temperature)

    def chat(self, messages: list, system_prompt: str = "", temperature: float = 0.2) -> str:
        """대화형 인터페이스 (OpenAI 호환)"""
        enhanced_system = self._inject_date_context(system_prompt)
        formatted_messages: List[Dict[str, Any]] = []
        if enhanced_system:
            formatted_messages.append({"role": "system", "content": enhanced_system})

        for msg in messages:
            formatted_messages.append({"role": msg.get("role", "user"), "content": msg.get("content", "")})

        payload = {
            "model": self.model,
            "messages": formatted_messages,
            "temperature": temperature,
            "stream": False,
        }

        try:
            if self._autoload_enabled and not self._model_ready:
                self.ensure_model_loaded(timeout_sec=self._autoload_timeout_sec)
            return self._generate_once(payload)
        except Exception as e:
            return f"[오류] {str(e)}"

    def generate_stream(self, prompt: str, system_prompt: str = "", temperature: float = 0.2) -> Generator[str, None, None]:
        """텍스트 생성 (Streaming)"""
        enhanced_system = self._inject_date_context(system_prompt)

        messages = []
        if enhanced_system:
            messages.append({"role": "system", "content": enhanced_system})
        messages.append({"role": "user", "content": prompt})

        payload = {"model": self.model, "messages": messages, "temperature": temperature, "stream": True}

        if self._autoload_enabled and not self._model_ready:
            self.ensure_model_loaded(timeout_sec=self._autoload_timeout_sec)
        chat_url = self._resolve_chat_url()
        if not chat_url:
            yield "[오류] LM Studio 서버에 연결할 수 없습니다. LM Studio를 실행하고 서버를 시작하세요."
            return

        try:
            with self.client.stream("POST", chat_url, json=payload) as response:
                for line in response.iter_lines():
                    if line.startswith("data: "):
                        data_str = line[6:]
                        if data_str.strip() == "[DONE]":
                            break
                        try:
                            data = json.loads(data_str)
                            delta = data.get("choices", [{}])[0].get("delta", {})
                            content = delta.get("content", "")
                            if content:
                                yield content
                        except json.JSONDecodeError:
                            continue
        except Exception as e:
            yield f"[오류] {str(e)}"

    def complete(self, prompt: str, temperature: float = 0.2, max_tokens: int = 4096) -> str:
        """CloudOracle 인터페이스 호환용 (generate Alias)"""
        return self.generate(prompt=prompt, system_prompt="", temperature=temperature, max_tokens=max_tokens)


def _factory_base_url() -> str:
    return _normalize_base_url(os.getenv("LMSTUDIO_BASE_URL", LMSTUDIO_BASE_URL))


# === 역할별 Oracle 팩토리 ===
def create_builder_oracle() -> LMStudioOracle:
    """Builder Oracle 생성 (코딩/구현 담당)"""
    model_name = os.getenv("LMSTUDIO_BUILDER_MODEL", "qwen/qwen3-30b-a3b-2507")
    return LMStudioOracle(model=model_name, base_url=_factory_base_url(), role="builder")


def create_auditor_oracle() -> LMStudioOracle:
    """Auditor Oracle 생성 (감리/검증 담당)"""
    model_name = os.getenv("LMSTUDIO_AUDITOR_MODEL", "qwen/qwen3-30b-a3b-2507")
    return LMStudioOracle(model=model_name, base_url=_factory_base_url(), role="auditor")


def create_learner_oracle() -> LMStudioOracle:
    """Learner Oracle 생성 (진화/학습 담당)"""
    model_name = os.getenv("LMSTUDIO_LEARNER_MODEL", "qwen/qwen3-30b-a3b-2507")
    return LMStudioOracle(model=model_name, base_url=_factory_base_url(), role="learner")


def create_reasoner_oracle() -> LMStudioOracle:
    """Reasoner Oracle 생성 (추론/가설 검증 담당)"""
    model_name = os.getenv("LMSTUDIO_REASONER_MODEL", os.getenv("LMSTUDIO_AUDITOR_MODEL", "qwen/qwen3-30b-a3b-2507"))
    return LMStudioOracle(model=model_name, base_url=_factory_base_url(), role="reasoner")


def create_vision_oracle() -> LMStudioOracle:
    """Vision Oracle 생성 (이미지 해석 담당)"""
    model_name = os.getenv("LMSTUDIO_VISION_MODEL", "llava-v1.5-7b-llamafile")
    return LMStudioOracle(model=model_name, base_url=_factory_base_url(), role="vision")


# === 테스트 ===
def test_lmstudio_oracle():
    """LM Studio Oracle 테스트"""
    print("=" * 50)
    print("LM Studio Oracle Test")
    print("=" * 50)

    oracle = LMStudioOracle()

    if oracle.is_available():
        print(f"[OK] LM Studio Connected: {oracle.base_url}")
        print(f"Loaded Models: {oracle.list_models()}")

        print("\nTesting generation...")
        response = oracle.generate(
            prompt="Hello! Who are you? Answer in one sentence.",
            system_prompt="You are Polymath, a genius AI.",
            temperature=0.3,
        )
        print(f"Response: {response[:200]}...")
    else:
        print("[X] LM Studio not available")
        print("    Please start LM Studio and enable the local server.")


if __name__ == "__main__":
    test_lmstudio_oracle()
