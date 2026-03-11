# -*- coding: utf-8 -*-
"""
Polymath Data Contracts V1
==========================
Unified schemas for MarketSnapshots, IdeaCards, and GateReports.
Following the user-provided JSON schema definitions.
"""
from typing import List, Dict, Optional, Any, Literal
from pydantic import BaseModel, Field, validator
from datetime import datetime
import uuid

# 1. MarketSnapshotV1
class SnapshotSource(BaseModel):
    kind: str
    note: str

class MarketSnapshotV1(BaseModel):
    snapshot_id: str = Field(..., min_length=8)
    captured_at: str = Field(default_factory=lambda: datetime.now().isoformat())
    markets: List[Literal["KR", "US"]]
    symbols: List[str]
    sources: List[SnapshotSource]
    quotes: Dict[str, Dict[str, Any]] = {}
    v34: Optional[Dict[str, Any]] = None

# 2. IdeaCardV1
class AssetInfo(BaseModel):
    ticker: str
    asset_class: Literal["equity", "etf", "bond", "fx", "commodity", "crypto", "real_estate_proxy"]

class ActionPlan(BaseModel):
    entry: str = Field(..., min_length=30)
    adds: str
    stop: str = Field(..., min_length=10)
    take_profit: str = Field(..., min_length=10)
    horizon: str
    plan_b: Optional[str] = None

class RiskPlan(BaseModel):
    risks: List[str] = Field(..., min_items=6)
    invalidation: List[str] = Field(..., min_items=3)

class EvidenceItem(BaseModel):
    kind: Literal["market_snapshot", "v34_snapshot", "metric", "news_url", "filing_url", "note"]
    content: str
    ref: Optional[str] = None

class IdeaCardV1(BaseModel):
    id: str
    type: Literal["emergent_opportunity", "systematic_opportunity"]
    title: str = Field(..., min_length=8)
    market: Literal["KR", "US"]
    created_at: str = Field(default_factory=lambda: datetime.now().isoformat())
    status: Literal["DRAFT", "APPROVED", "REJECTED", "ABSTAIN"]
    asset: Optional[AssetInfo] = None
    thesis: str = Field(..., min_length=80)
    action_plan: ActionPlan
    risk_plan: RiskPlan
    evidence: List[EvidenceItem] = Field(..., min_items=3)
    snapshot_id: Optional[str] = None
    signature: Optional[str] = None

# 3. GateReportV1
class GateResult(BaseModel):
    gate_id: Literal[
        "G0_SCHEMA",
        "G1_MARKET_SCOPE",
        "G2_FRESHNESS_EVIDENCE",
        "G3_ACTIONABILITY",
        "G4_RISK_INVALIDATION",
        "G5_NOVELTY",
        "G6_REALITY_FEASIBILITY"
    ]
    passed: bool
    reason_code: str
    reason_text: str
    metrics: Optional[Dict[str, Any]] = None

class GateReportV1(BaseModel):
    idea_id: str
    passed: bool
    score: int = Field(..., ge=0, le=100)
    gates: List[GateResult] = Field(..., min_items=3)
