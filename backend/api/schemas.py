from __future__ import annotations

from typing import Any, Literal, Optional
from pydantic import BaseModel, Field

Mode = Literal["build", "audit", "idea"]

class ContextPackRequest(BaseModel):
    query: str
    sources: list[Literal["vault", "code"]] = Field(default_factory=lambda: ["vault", "code"])
    # code 소스에서 읽을 파일/폴더 경로 (옵션)
    paths: Optional[list[str]] = None
    budget_tokens: int = 6000  # 4k~8k 권장 범위의 중간값
    top_k: int = 12

class ContextPackItem(BaseModel):
    source: str               # "vault" | "code"
    title: str
    text: str
    score: float

class ContextPackResponse(BaseModel):
    packed_text: str
    token_estimate: int
    items: list[ContextPackItem]

class ChatRequest(BaseModel):
    mode: Mode
    message: str
    include_context_pack: bool = True
    context_budget_tokens: int = 6000
    run_tests_before_answer: bool = True

class ChatResponse(BaseModel):
    mode: Mode
    selected_engine: str
    assistant_message: str
    context_pack: Optional[ContextPackResponse] = None

class GateRunRequest(BaseModel):
    preset: Literal["quick", "full", "custom"] = "quick"
    custom_commands: Optional[list[list[str]]] = None  # [["pytest","-q"], ["ruff","check","."]] 형태

class GateCommandResult(BaseModel):
    cmd: list[str]
    exit_code: int
    duration_ms: int
    stdout: str
    stderr: str

class GateRunResponse(BaseModel):
    results: list[GateCommandResult]

class StatusResponse(BaseModel):
    ok: bool
    engines: dict[str, Any]
    last_gates: dict[str, Any] = Field(default_factory=dict)

# --- v2: Robustness Enhanced Models ---
class ContextPackRequestV2(BaseModel):
    query: str = Field(..., min_length=1, description="Analysis query string")
    sources: list[Literal["vault", "code"]] = Field(default_factory=lambda: ["vault", "code"])
    paths: Optional[list[str]] = Field(None, description="Target file paths for code analysis")
    budget_tokens: int = Field(6000, ge=1000, le=128000, description="Token budget for context")
    top_k: int = Field(12, ge=1, le=50)

class ChatRequestV2(BaseModel):
    mode: Mode
    message: str = Field(..., min_length=1)
    session_id: str = Field("default", pattern=r"^[a-zA-Z0-9_-]+$")
    include_context_pack: bool = True
    context_budget_tokens: int = Field(6000, ge=1000)
    run_tests_before_answer: bool = True

