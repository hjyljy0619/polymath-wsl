from enum import Enum
from typing import List, Dict, Any, Optional, Literal
from datetime import datetime
from pydantic import BaseModel, Field, constr

# --- Common Types ---

class Market(str, Enum):
    US = "US"
    KR = "KR"
    GLOBAL = "GLOBAL"

class Regime(str, Enum):
    RISK_ON = "RISK_ON"
    CAUTION = "CAUTION"
    RISK_OFF = "RISK_OFF"
    CRISIS = "CRISIS"
    UNKNOWN = "UNKNOWN"

class GateStatus(str, Enum):
    PASS = "PASS"
    ABSTAIN = "ABSTAIN"
    FAIL = "FAIL"

class SourceType(str, Enum):
    # Enhanced Sources
    USER = "user"
    LOCAL_FILE = "local_file"
    DATASET = "dataset"
    WEB = "web"
    API = "api"
    CALCULATION = "calculation"
    MODEL_INFERENCE = "model_inference"
    # Legacy
    MARKET_DATA = "market_data"
    FUNDAMENTALS = "fundamentals"
    NEWS = "news"
    MACRO = "macro"
    PORTFOLIO = "portfolio"
    USER_NOTE = "user_note"
    SYSTEM = "system"

class EvidenceReliabilityLevel(str, Enum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    UNKNOWN = "unknown"
    # Legacy
    HIGH_CAPS = "HIGH"
    MEDIUM_CAPS = "MEDIUM"
    LOW_CAPS = "LOW"

class EvidenceReliability(BaseModel):
    level: EvidenceReliabilityLevel
    rationale: Optional[str] = None

class Domain(str, Enum):
    EQUITIES = "equities"
    BONDS = "bonds"
    COMMODITIES = "commodities"
    CRYPTO = "crypto"
    REAL_ESTATE = "real_estate"
    MACRO = "macro"
    CROSS_ASSET = "cross_asset"
    OTHER = "other"

class HypothesisType(str, Enum):
    CAUSAL = "causal"
    PREDICTIVE = "predictive"
    MECHANISTIC = "mechanistic"

class TestMethod(str, Enum):
    BACKTEST = "backtest"
    PAPER_TRADE = "paper_trade"
    EVENT_STUDY = "event_study"
    REGRESSION = "regression"
    SCENARIO = "scenario"
    EXPERT_REVIEW = "expert_review"
    OTHER = "other"

class RiskControlType(str, Enum):
    MAX_LOSS = "max_loss"
    STOP_LOSS = "stop_loss"
    TIME_STOP = "time_stop"
    POSITION_LIMIT = "position_limit"
    LIQUIDITY = "liquidity"
    VOLATILITY_TARGET = "volatility_target"
    OTHER = "other"

class ActionType(str, Enum):
    DATA_PULL = "data_pull"
    RESEARCH = "research"
    MODELING = "modeling"
    BACKTEST = "backtest"
    PAPER_TRADE = "paper_trade"
    EXECUTION = "execution"
    MONITORING = "monitoring"

# --- EvidenceItemV1 ---

class EvidenceItemV1(BaseModel):
    evidence_id: str = Field(..., min_length=6)
    source_type: SourceType
    source_ref: Optional[str] = None
    retrieved_at: Optional[datetime] = None
    excerpt: str = Field(..., min_length=1)
    reliability: Optional[EvidenceReliability] = None 
    hash_sha256: Optional[str] = None
    # Legacy
    source_name: Optional[str] = None
    timestamp: Optional[datetime] = None
    payload: Optional[Dict[str, Any]] = None

# --- EvidenceBundleV1 ---

class EvidenceBundleV1(BaseModel):
    schema_version: Literal["evidence_bundle.v1"] = Field("evidence_bundle.v1")
    items: List[EvidenceItemV1] = Field(..., min_items=0)
    # Legacy
    bundle_id: Optional[str] = None
    created_at: Optional[datetime] = None
    market: Optional[Market] = None
    regime: Optional[Regime] = None
    dq_score: Optional[float] = None
    constraints: Optional[Dict[str, Any]] = None

# --- GateDecisionV1 ---

class GateDecisionV1(BaseModel):
    gate_name: str = Field(..., min_length=3)
    status: GateStatus
    reason_codes: List[str] = Field(..., min_items=1)
    reasons: List[str] = Field(..., min_items=1)
    score_delta: Optional[float] = None
    required_fixes: Optional[List[str]] = None
    timestamp: datetime

# --- IdeaCard Components ---

class Hypothesis(BaseModel):
    hypothesis_id: str
    statement: str = Field(..., min_length=10)
    type: HypothesisType
    expected_effect: Optional[str] = None
    falsifiers: List[str] = Field(..., min_items=1)

class Claim(BaseModel):
    claim_id: str
    text: str = Field(..., min_length=5)
    confidence: Optional[float] = Field(None, ge=0, le=1)
    evidence_ids: List[str] = Field(..., min_items=1)

class ValidationTest(BaseModel):
    test_id: str
    method: TestMethod
    metric: str
    pass_condition: str = Field(..., min_length=3)
    data_sources: List[str] = Field(..., min_items=1)

class ValidationPlan(BaseModel):
    tests: List[ValidationTest] = Field(..., min_items=1)
    kill_criteria: List[str] = Field(..., min_items=1)

class RiskControl(BaseModel):
    control_id: str
    type: RiskControlType
    rule: str = Field(..., min_length=3)

class NextAction(BaseModel):
    step_id: str
    action_type: ActionType
    description: str = Field(..., min_length=5)
    due_in_days: Optional[int] = Field(None, ge=0)

# --- IdeaCardV1 ---

class IdeaCardV1(BaseModel):
    schema_version: Literal["idea_card.v1"] = Field("idea_card.v1")
    idea_id: str = Field(..., min_length=8)
    title: str = Field(..., min_length=3)
    domain: Domain
    asset_universe: Optional[List[str]] = None
    thesis_one_liner: str = Field(..., min_length=10)
    horizon_days: int = Field(..., ge=1)
    lenses_used: Optional[List[str]] = None
    
    hypotheses: Optional[List[Hypothesis]] = None
    claims: List[Claim] = Field(..., min_items=1)
    validation_plan: Optional[ValidationPlan] = None
    risk_controls: Optional[List[RiskControl]] = Field(None, min_items=1)
    next_actions: Optional[List[NextAction]] = Field(None, min_items=1)
    
    notes: Optional[str] = None
    tags: Optional[List[str]] = None
    
    # Runtime fields
    created_at: Optional[datetime] = None
    confidence: Optional[float] = None
    market: Optional[Market] = None
    regime: Optional[Regime] = None
    gate_trace: List[GateDecisionV1] = Field(default_factory=list)
    audit_refs: Optional[Dict[str, Any]] = None
    abstain: bool = False

# --- StockCandidateV1 ---

class ScoresV1(BaseModel):
    core: float
    risk: float
    anti_grind: float
    final: float

class StockCandidateV1(BaseModel):
    ticker: str = Field(..., min_length=1)
    market: Market
    asof: datetime
    liquidity_ok: bool
    dq_score: float = Field(..., ge=0, le=100)
    features: Optional[Dict[str, Any]] = None
    scores: ScoresV1
    penalties: Optional[List[str]] = None
    gate_trace: List[GateDecisionV1] = Field(default_factory=list)

# --- GateReportV1 (Defined Strict) ---

class GateResultItem(BaseModel):
    object_id: str
    gate_id: str
    status: GateStatus
    fail_codes: Optional[List[str]] = None
    notes: Optional[str] = None
    required_fixes: Optional[List[str]] = None

class GateReportV1(BaseModel):
    schema_version: Literal["gate_report.v1"] = Field("gate_report.v1")
    overall_status: GateStatus
    results: List[GateResultItem]

# --- IdeaPackageV1 ---

class IdeaPackageV1(BaseModel):
    schema_version: Literal["idea_package.v1"] = Field("idea_package.v1")
    evidence: EvidenceBundleV1
    idea_cards: List[IdeaCardV1] = Field(default_factory=list)
    gate_report: Optional[GateReportV1] = None

# --- AuditV1 ---

class AuditV1(BaseModel):
    run_id: str = Field(..., min_length=8)
    started_at: datetime
    ended_at: datetime
    seed: Optional[int] = None
    bundle_hash: Optional[str] = None
    config_hash: Optional[str] = None
    module_versions: Optional[Dict[str, str]] = None
    stage_timings_ms: Optional[Dict[str, int]] = None
    errors: Optional[List[str]] = None

# --- RunEnvelopeV1 ---

class RunInputV1(BaseModel):
    user_message: str = Field(..., min_length=1)
    pinned_context: Optional[str] = None
    image_ref: Optional[str] = None

class RunRoutingV1(BaseModel):
    intent: Optional[str] = None
    plan_label: Optional[str] = None
    engines: Optional[List[str]] = None

class RunOutputV1(BaseModel):
    answer_markdown: str
    package: IdeaPackageV1 

class RunEnvelopeV1(BaseModel):
    schema_version: Literal["run_envelope.v1"] = Field("run_envelope.v1")
    run_id: str = Field(..., min_length=6)
    created_at: datetime
    input: RunInputV1
    routing: Optional[RunRoutingV1] = None
    output: RunOutputV1
