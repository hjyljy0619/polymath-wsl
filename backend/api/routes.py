from __future__ import annotations

import os
import time
import subprocess
from typing import Optional

from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse

from api.schemas import (
    ChatRequest, ChatResponse,
    ContextPackRequest, ContextPackResponse, ContextPackItem,
    GateRunRequest, GateRunResponse, GateCommandResult,
    StatusResponse,
)

from rag.packer import build_context_pack

router = APIRouter(prefix="/api", tags=["api"])

# -----------------------------
# Adapters: 엔진 라우터 / 오라클 호출
# -----------------------------
def get_engine_router():
    """
    기존 Polymath의 engine_router.py를 가져오는 어댑터.
    """
    from polymath.engine_router import EngineRouter
    return EngineRouter()

def oracle_chat_openai_compat(base_url: str, model: str, messages: list[dict], temperature: float = 0.2):
    """
    LM Studio(OpenAI compatible)로 chat completions 호출.
    """
    try:
        from openai import OpenAI
    except Exception as e:
        raise RuntimeError("openai SDK가 필요합니다. pip install openai") from e

    client = OpenAI(base_url=base_url, api_key="lm-studio")
    resp = client.chat.completions.create(
        model=model,
        messages=messages,
        temperature=temperature,
    )
    return resp.choices[0].message.content

# -----------------------------
# Vault adapter (검색) - Fallback safe
# -----------------------------
def get_vault_search_fn():
    """
    vault_db.py에 search 함수가 있다고 가정.
    없으면 None 반환 (RAG 동작 안함)
    """
    try:
        from polymath.vault_db import vault
        if vault and hasattr(vault, "search"):
            return vault.search
    except Exception:
        pass
    return None

# -----------------------------
# Gates (safe command runner)
# -----------------------------
ALLOWED_PREFIXES = {
    "pytest",
    "ruff",
    "python",
}

def _run_cmd(cmd: list[str], cwd: Optional[str] = None, timeout_s: int = 600) -> GateCommandResult:
    if not cmd:
        raise HTTPException(400, "Empty command")
    if cmd[0] not in ALLOWED_PREFIXES:
        raise HTTPException(400, f"Command not allowed: {cmd[0]}")

    t0 = time.time()
    try:
        p = subprocess.run(
            cmd,
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=timeout_s,
            shell=True, # Windows needs shell=True often for path resolution, careful
        )
        dt = int((time.time() - t0) * 1000)
        return GateCommandResult(
            cmd=cmd,
            exit_code=p.returncode,
            duration_ms=dt,
            stdout=p.stdout[-20000:],
            stderr=p.stderr[-20000:],
        )
    except Exception as e:
         return GateCommandResult(
            cmd=cmd,
            exit_code=-1,
            duration_ms=int((time.time() - t0) * 1000),
            stdout="",
            stderr=str(e),
        )

def default_gate_commands(preset: str) -> list[list[str]]:
    if preset == "quick":
        return [
            ["python", "-m", "pytest", "-q"],
        ]
    if preset == "full":
        return [
            ["python", "-m", "pytest", "-v"],
        ]
    return []

# -----------------------------
# Endpoints
# -----------------------------
@router.get("/status", response_model=StatusResponse)
def status():
    return StatusResponse(
        ok=True,
        engines={
            "learner": {"provider": "lmstudio", "status": "unknown"},
            "builder": {"provider": "lmstudio", "status": "unknown"},
            "auditor": {"provider": "lmstudio", "status": "unknown"},
        },
        last_gates={},
    )

@router.post("/rag/pack", response_model=ContextPackResponse)
def rag_pack(req: ContextPackRequest):
    vault_search = get_vault_search_fn() if "vault" in req.sources else None
    code_paths = req.paths if ("code" in req.sources) else None

    packed, token_est, items = build_context_pack(
        query=req.query,
        budget_tokens=req.budget_tokens,
        top_k=req.top_k,
        vault_search_fn=vault_search,
        code_paths=code_paths,
    )

    return ContextPackResponse(
        packed_text=packed,
        token_estimate=token_est,
        items=[ContextPackItem(source=i.source, title=i.title, text=i.text, score=i.score) for i in items],
    )

@router.post("/gates/run", response_model=GateRunResponse)
def gates_run(req: GateRunRequest):
    cwd = os.getcwd()
    cmds = []
    if req.preset in ("quick", "full"):
        cmds = default_gate_commands(req.preset)
    elif req.preset == "custom":
        if not req.custom_commands:
            raise HTTPException(400, "custom_commands required when preset=custom")
        cmds = req.custom_commands
    else:
        raise HTTPException(400, "invalid preset")

    results = []
    for c in cmds:
        results.append(_run_cmd(c, cwd=cwd, timeout_s=900))
    return GateRunResponse(results=results)

@router.post("/chat", response_model=ChatResponse)
def chat(req: ChatRequest):
    router_obj = get_engine_router()

    try:
        # Route logic
        engine = router_obj.route(req.mode)
    except Exception as e:
        raise HTTPException(500, f"EngineRouter route error: {e}")

    try:
        selected_engine = engine.get("role", "unknown")
        base_url = engine["base_url"]
        model = engine["model"]
        temperature = float(engine.get("temperature", 0.2))
    except Exception as e:
         raise HTTPException(500, f"Engine config invalid: {engine} ({e})")

    # context pack
    pack_resp = None
    packed_text = ""
    if req.include_context_pack:
        vault_search = get_vault_search_fn()
        code_paths = engine.get("code_paths") 
        packed_text, token_est, items = build_context_pack(
            query=req.message,
            budget_tokens=req.context_budget_tokens,
            top_k=12,
            vault_search_fn=vault_search,
            code_paths=code_paths,
        )
        pack_resp = ContextPackResponse(
            packed_text=packed_text,
            token_estimate=token_est,
            items=[ContextPackItem(source=i.source, title=i.title, text=i.text, score=i.score) for i in items],
        )

    sys_prompt = {
        "build": (
            "You are Builder (Polymath). Output MUST be a structured plan + unified diff patch + tests to add. "
            "Never propose running unsafe commands. Prefer minimal changes."
        ),
        "audit": (
            "You are Auditor. Find contradictions, missing tests, edge cases, security/perf risks. "
            "Provide concrete patch suggestions and required gates."
        ),
        "idea": (
            "You are Learner. Generate grounded hypotheses with citations from CONTEXT PACK. "
            "Format: evidence -> hypothesis -> counterexample -> experiment."
        ),
    }.get(req.mode, "You are a helpful assistant.")

    messages = [{"role": "system", "content": sys_prompt}]
    if packed_text:
        messages.append({"role": "system", "content": packed_text})
    messages.append({"role": "user", "content": req.message})

    try:
        assistant = oracle_chat_openai_compat(
            base_url=base_url,
            model=model,
            messages=messages,
            temperature=temperature,
        )
    except Exception as e:
        # Fallback message
        assistant = f"[Error calling AI Model: {str(e)}]\n\nCheck if LM Studio is running and models are loaded."
        
    return ChatResponse(
        mode=req.mode,
        selected_engine=selected_engine,
        assistant_message=assistant,
        context_pack=pack_resp,
    )
