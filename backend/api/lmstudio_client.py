"""
LM Studio Client - Robust API Wrapper
Fixed: stream parameter, error handling, detailed logging
"""
from __future__ import annotations
from typing import Dict, Any
import os
import httpx
import json

def _base_url() -> str:
    """LM Studio base URL (default: http://localhost:1234/v1)"""
    return os.getenv("LMSTUDIO_BASE_URL", "http://localhost:1234/v1").rstrip("/")

def _model_for(role: str) -> str:
    """Get model ID for given role"""
    if role == "Builder":
        return os.getenv("LMSTUDIO_BUILDER_MODEL", "qwen/qwen3-30b-a3b-2507")
    if role == "Learner":
        return os.getenv("LMSTUDIO_LEARNER_MODEL", "qwen/qwen3-30b-a3b-2507")
    return os.getenv("LMSTUDIO_AUDITOR_MODEL", "qwen/qwen3-30b-a3b-2507")

def chat(role: str, system: str, user: str, max_tokens: int = 4096, temperature: float = 0.2) -> str:
    """
    Send chat request to LM Studio API
    
    Args:
        role: Engine role (Builder/Auditor/Learner)
        system: System prompt
        user: User message
        max_tokens: Max response tokens (increased from 1400)
        temperature: Sampling temperature
    
    Returns:
        Assistant response string
    """
    url = f"{_base_url()}/chat/completions"
    model = _model_for(role)
    
    # OpenAI-compatible payload with ALL required fields
    # Vision Support: Check if user message contains image data (markers)
    # Note: The caller (Router) should format the 'user' content as a list if images are present.
    # But for simplicity, we assume 'user' is string here. If we want full vision,
    # we need to accept 'messages' list directly or parse internal markers.
    
    # Simple Vision Hack: If user string starts with `{"type":_`, assume it's JSON dump of content list
    messages = [
        {"role": "system", "content": system},
    ]
    
    try:
        if user.startswith('[{"type":'):
            # It's a vision payload!
            content_list = json.loads(user)
            messages.append({"role": "user", "content": content_list})
        else:
            # Normal text
            messages.append({"role": "user", "content": user})
    except:
         messages.append({"role": "user", "content": user})


    # [Robustness] Prevent Context Overflow (502 Error)
    # Estimate tokens (conservative: 1 token ~= 3-4 chars). 
    # Limit input to ~12000 chars (~3000-4000 tokens) to be safe for standard 4k/8k models.
    # If using larger models, this limit can be increased via env var.
    SAFE_INPUT_LIMIT = int(os.getenv("LMSTUDIO_INPUT_LIMIT", "12000"))
    
    total_len = sum(len(str(m.get("content", ""))) for m in messages)
    if total_len > SAFE_INPUT_LIMIT:
        print(f"[WARN] Input too long ({total_len} chars). Truncating 'user' message to fit.")
        # Keep system prompt, truncate user message from the END (or Keep beginning? usually beginning is better for task)
        # Strategy: Keep System. Truncate User.
        # System length
        sys_len = len(system)
        allowed_user = max(1000, SAFE_INPUT_LIMIT - sys_len)
        
        # If user is list (vision), we can't easily truncate. Logic simplified for string.
        if isinstance(messages[-1]["content"], str):
             messages[-1]["content"] = messages[-1]["content"][:allowed_user] + "... [TRUNCATED]"

    payload: Dict[str, Any] = {
        "model": model,
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": temperature,
        "stream": False,
        "top_p": 1.0,
        "frequency_penalty": 0.0,
        "presence_penalty": 0.0,
    }
    
    print(f"[DEBUG] LM Studio request: model={model}, url={url}")
    
    try:
        with httpx.Client(timeout=1200.0) as client:  # 타임아웃을 20분으로 대폭 상향 (DeepSeek 추론 대응)
            response = client.post(url, json=payload)
            
            # Log response status
            print(f"[DEBUG] LM Studio response status: {response.status_code}")
            
            if response.status_code != 200:
                error_text = response.text
                print(f"[ERROR] LM Studio error: {error_text}")
                raise Exception(f"LM Studio returned {response.status_code}: {error_text}")
            
            data = response.json()
            content = data["choices"][0]["message"]["content"]
            print(f"[DEBUG] LM Studio response length: {len(content)} chars")
            return content
            
    except httpx.ConnectError as e:
        print(f"[ERROR] Cannot connect to LM Studio: {e}")
        raise Exception(f"Cannot connect to LM Studio at {url}. Is it running?")
    except httpx.TimeoutException as e:
        print(f"[ERROR] LM Studio timeout: {e}")
        raise Exception(f"LM Studio의 답변이 너무 길어지고 있습니다(20분 초과). 하드웨어 성능 혹은 컨텍스트 길이를 체크해 주세요.")
    except Exception as e:
        print(f"[ERROR] LM Studio call failed: {e}")
        raise
