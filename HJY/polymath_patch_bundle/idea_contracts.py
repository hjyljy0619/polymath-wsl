# -*- coding: utf-8 -*-
"""
Idea Contracts (v1)

목표:
- "매일 창발 아이디어"를 반드시 구조화된 JSON으로 고정 (데이터 계약)
- 게이트(통과/탈락 사유)를 기계적으로 기록
- Tauri(PC 로컬) 환경에서 Notion 없이 파일 저장으로 운영 가능

주의:
- 이 파일은 Polymath Pro(초학문적 에이전트)용입니다.
- 투자 판단은 사용자의 최종 책임이며, 본 시스템은 '연구/아이디어' 생산에 초점이 있습니다.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field, conint, confloat

# -------------------------
# Core structures
# -------------------------

AssetClass = Literal["equity", "bond", "fx", "commodity", "crypto", "real_estate", "alt", "macro", "other"]
IdeaDomain = Literal[
    "investing", "economy", "policy", "law", "technology", "science", "culture", "sports",
    "geography", "business", "operations", "career", "education", "other"
]
GateDecision = Literal["PASS", "FAIL", "WARN"]

class Evidence(BaseModel):
    """근거/출처 단위(웹 검색이 없더라도 내부 데이터셋/메모리/사용자 제공 자료를 명시)."""
    kind: Literal["internal_memory", "user_provided", "dataset", "calculation", "assumption", "other"] = "other"
    source: str = Field(..., description="예: datasets/SP500.csv, memory:dialogue, user:file:xxx.pdf 등")
    excerpt: Optional[str] = Field(None, description="핵심 인용/요약(짧게)")
    reliability: conint(ge=0, le=5) = 2  # 0=불명확, 5=매우 신뢰
    freshness_days: Optional[int] = Field(None, description="자료 최신성(일) - 모르면 null")

class Claim(BaseModel):
    """인과/가설/주장 단위."""
    statement: str
    rationale: str = Field(..., description="왜 그렇게 보는지(논리)")
    evidence: List[Evidence] = Field(default_factory=list)
    falsifiable_test: Optional[str] = Field(None, description="반증가능한 테스트(가능하면)")

class ActionStep(BaseModel):
    """실행가능한 다음 행동."""
    step: str
    owner: Literal["user", "agent", "both"] = "user"
    due_days: Optional[int] = Field(None, description="며칠 내 실행 권장(없으면 null)")
    cost: Optional[str] = Field(None, description="시간/금전/리소스 비용(대략)")
    success_metric: Optional[str] = Field(None, description="완료/성공 판단 기준")

class RiskItem(BaseModel):
    risk: str
    impact: Literal["low", "medium", "high"]
    likelihood: Literal["low", "medium", "high"]
    mitigation: str

class VerificationStep(BaseModel):
    """검증 루틴(게이트 통과를 위한 체크)."""
    check: str
    method: Literal["data_check", "backtest", "paper_trade", "sanity", "expert_review", "other"] = "data_check"
    pass_criteria: str

class InvestmentMapping(BaseModel):
    """투자 아이디어로 연결되는 경우에만 채움(없으면 null)."""
    asset_class: AssetClass
    tickers_or_instruments: List[str] = Field(default_factory=list, description="티커/상품명(확실하지 않으면 빈 리스트)")
    horizon: Literal["days", "weeks", "months", "years"] = "months"
    thesis_one_liner: str = Field(..., description="공리 5: 한 줄 설명 가능해야 함")
    entry_signals: List[str] = Field(default_factory=list)
    exit_signals: List[str] = Field(default_factory=list)
    sizing_hint: Optional[str] = Field(None, description="리스크 기반 비중 힌트(예: 역변동성, 최대 10% 등)")
    key_risks: List[str] = Field(default_factory=list)

class IdeaCard(BaseModel):
    """창발 아이디어 카드(데이터 계약)."""
    schema_version: Literal["idea_card.v1"] = "idea_card.v1"
    idea_id: str = Field(..., description="예: idea_20260124_153045_ab12")
    created_at: datetime = Field(default_factory=datetime.utcnow)
    title: str
    domain: IdeaDomain = "other"
    tags: List[str] = Field(default_factory=list)
    lenses_used: List[str] = Field(default_factory=list, description="27학문/렌즈 이름 리스트")
    user_prompt: str
    context_summary: Optional[str] = Field(None, description="사용자/시장 맥락 요약(짧게)")

    # Core content
    summary: str = Field(..., description="핵심 요약(1~3문단)")
    claims: List[Claim] = Field(default_factory=list)
    assumptions: List[str] = Field(default_factory=list)
    data_needed: List[str] = Field(default_factory=list, description="추가로 확보하면 좋은 데이터/자료")
    action_plan: List[ActionStep] = Field(default_factory=list)
    verification_plan: List[VerificationStep] = Field(default_factory=list)
    risks: List[RiskItem] = Field(default_factory=list)

    # Scoring
    novelty: conint(ge=0, le=100) = 50
    realism: conint(ge=0, le=100) = 50
    actionability: conint(ge=0, le=100) = 50
    confidence: conint(ge=0, le=100) = 45

    # Optional investing mapping
    investment: Optional[InvestmentMapping] = None

    # Traceability
    raw_output_excerpt: Optional[str] = Field(None, description="원문 응답의 일부(최대 몇천자)")

class GateResult(BaseModel):
    gate: str
    decision: GateDecision
    score: Optional[conint(ge=0, le=100)] = None
    reasons: List[str] = Field(default_factory=list)

class GateReport(BaseModel):
    schema_version: Literal["gate_report.v1"] = "gate_report.v1"
    idea_id: str
    created_at: datetime = Field(default_factory=datetime.utcnow)
    overall: GateDecision = "WARN"
    results: List[GateResult] = Field(default_factory=list)

    def summarize(self) -> Dict[str, Any]:
        return {
            "idea_id": self.idea_id,
            "overall": self.overall,
            "results": [r.model_dump() for r in self.results],
        }
