from __future__ import annotations
import os, json, base64
from typing import Optional
import requests

class LMStudioOracle:
    """
    LM Studio OpenAI-compatible server
    ex) http://127.0.0.1:1234/v1
    """
    def __init__(self, base_url: Optional[str] = None, api_key: Optional[str] = None, timeout: int = 180):
        # Default Base URL (Builder/Learner -> LM Studio)
        self.base_url = (base_url or os.getenv("LMSTUDIO_BASE_URL", "http://127.0.0.1:1234/v1")).rstrip("/")
        # Auditor Base URL (Auditor -> Ollama)
        self.auditor_base_url = os.getenv("AUDITOR_BASE_URL", "http://127.0.0.1:11434/v1").rstrip("/")
        self.api_key = api_key or os.getenv("LMSTUDIO_API_KEY", "lm-studio")
        self.timeout = timeout
        
        # Load Model IDs for routing check
        self.auditor_model_id = os.getenv("LMSTUDIO_AUDITOR_MODEL", "")

    def _headers(self) -> dict:
        return {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}

    def chat(self, model: str, system: str, user: str, temperature: float = 0.2, max_tokens: int = 1800) -> str:
        # Routing Logic: If model matches Auditor ID, use Ollama URL
        target_url = self.base_url
        if model == self.auditor_model_id:
            target_url = self.auditor_base_url
            # print(f"[Oracle] Routing to Auditor (Ollama): {model} -> {target_url}")
            
        url = f"{target_url}/chat/completions"
        payload = {
            "model": model,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }
        r = requests.post(url, headers=self._headers(), data=json.dumps(payload), timeout=self.timeout)
        r.raise_for_status()
        return r.json()["choices"][0]["message"]["content"]

    def vision_chat(self, model: str, system: str, user_text: str, image_bytes: bytes, mime="image/png",
                    temperature: float = 0.2, max_tokens: int = 1200) -> str:
        url = f"{self.base_url}/chat/completions"
        b64 = base64.b64encode(image_bytes).decode("utf-8")
        img_url = f"data:{mime};base64,{b64}"
        payload = {
            "model": model,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": [
                    {"type": "text", "text": user_text},
                    {"type": "image_url", "image_url": {"url": img_url}},
                ]},
            ],
        }
        r = requests.post(url, headers=self._headers(), data=json.dumps(payload), timeout=self.timeout)
        r.raise_for_status()
        return r.json()["choices"][0]["message"]["content"]

    def generate_response(self, system_prompt: str, user_prompt: str, temperature: float = 0.2) -> str:
        """Adapter: generate_response(system, user) -> chat(model, system, user)"""
        # Default to builder model if not specified, but here we don't know the role easily.
        # But this method is usually called by adapters which might expect a specific behavior.
        # Let's use self.chat with a default model or the builder model if we can infer it.
        # Actually, LMStudioOracle instance in polymathpro_router is initialized without specific model role (just base_url).
        # We need a model. Keep single-model default aligned with project baseline.
        model = "qwen/qwen3-30b-a3b-2507"
        return self.chat(model, system_prompt, user_prompt, temperature=temperature)
