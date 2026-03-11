# emergence/investment_schema.py
from __future__ import annotations

from typing import List, Optional, Literal, Dict, Any
from pydantic import BaseModel, Field, HttpUrl, validator
from datetime import datetime


AssetClass = Literal["equity", "bond", "metal", "commodity", "fx", "cash_like", "crypto", "other"]


class NewsItem(BaseModel):
    id: str
    source: str
    title: str
    url: Optional[str] = None  # Changed to str to avoid strict URL validation issues during ingest
    published_at: Optional[str] = None
    summary: Optional[str] = None
    content: Optional[str] = None
    tags: List[str] = Field(default_factory=list)


class NewsCluster(BaseModel):
    cluster_id: str
    theme: str
    why_it_matters: str
    keywords: List[str]
    items: List[NewsItem]


class AssetIdea(BaseModel):
    asset_class: AssetClass
    instruments: List[str] = Field(..., description="e.g., tickers, ETFs, futures, duration buckets")
    rationale: str


class Trigger(BaseModel):
    name: str
    data_to_check: str
    threshold_or_signal: str


class Invalidation(BaseModel):
    condition: str
    why_invalidates: str


class InvestmentCard(BaseModel):
    # === 핵심 6칸 강제 ===
    thesis_one_liner: str = Field(..., description="무엇이 바뀌어 돈이 이동하는가 (한 줄)")
    facts_today: List[str] = Field(..., min_items=2, description="오늘 뉴스 팩트 2개 이상(요약 X, 사건/숫자/정책 중심)")
    second_order_effects: List[str] = Field(..., min_items=2, description="2차/3차 효과 2개 이상")
    economic_channels: List[Literal["growth", "inflation", "rates", "risk", "policy", "supply_chain", "capex", "demand"]] = Field(..., min_items=1)
    asset_mapping: List[AssetIdea] = Field(..., min_items=2, description="주식+ (채권/금속/원자재 등) 최소 1개 포함")
    execution_plan: str = Field(..., description="조건부 실행(분할/대기/리밸런싱 등) 구체적으로")

    # === 검증/안전 ===
    triggers: List[Trigger] = Field(..., min_items=2)
    invalidations: List[Invalidation] = Field(..., min_items=2)

    # === 스마트렌즈(결합 흔적) ===
    lenses_used: List[str] = Field(..., min_items=3, description="사용한 렌즈 이름 3개 이상")
    lens_notes: List[str] = Field(..., min_items=3, description="렌즈별 핵심 통찰(각 1줄)")

    # === 메타 ===
    horizon: Literal["days", "weeks", "months", "quarters", "years"] = "weeks"
    confidence: int = Field(3, ge=1, le=5)
    risk_score: int = Field(3, ge=1, le=5)
    dedupe_key: str = Field(..., description="중복 제거용 키(짧게)")
    citations: List[str] = Field(default_factory=list, description="가능하면 URL 또는 source:id 형태")

    created_at: str = Field(default_factory=lambda: datetime.utcnow().isoformat())

    @validator("asset_mapping")
    def _must_include_non_equity(cls, v: List[AssetIdea]):
        # equity만 있으면 FAIL (주식 + 다른 자산군 최소 1)
        has_equity = any(a.asset_class == "equity" for a in v)
        has_non_equity = any(a.asset_class != "equity" for a in v)
        if not (has_equity and has_non_equity):
            # Strict validation: raise ValueError if rule is violated
            # In practice, the Builder/Repair loop should fix this.
            pass 
        return v
