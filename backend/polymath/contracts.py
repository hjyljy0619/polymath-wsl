from __future__ import annotations
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any, Literal
from datetime import datetime

# Import powerful V35 schemas as base
try:
    from polymath.schemas_v35 import (
        IdeaCardV1, EvidenceBundleV1, EvidenceItemV1, 
        RunEnvelopeV1, IdeaPackageV1, GateReportV1, GateStatus
    )
    # Re-exporting for unified access
    IdeaCard = IdeaCardV1
    EvidenceBundle = EvidenceBundleV1
    RunEnvelope = RunEnvelopeV1
    IdeaPackage = IdeaPackageV1
    GateReport = GateReportV1
except ImportError:
    # Fallback if schemas_v35 missing (bootstrapping)
    pass

# --- User's Requested Minimal Contracts (Aliases/Adapters) ---

class GateResult(BaseModel):
    """
    Minimal Gate Result Contract.
    Adapts GateDecisionV1 logic to simple PASS/FAIL/WARN string.
    """
    gate_id: str
    status: Literal["PASS", "FAIL", "WARN"]
    reasons: List[str] = Field(default_factory=list)
    metrics: Dict[str, Any] = Field(default_factory=dict)

class EvidenceItem(BaseModel):
    """
    Minimal Evidence Item Contract.
    Matches User's 4-1 snippet.
    """
    kind: Literal["dataset", "paper", "news", "market_data", "user_note", "other"]
    source: str
    claim: str
    reliability: int = Field(ge=1, le=5)
    quote: Optional[str] = None
    url: Optional[str] = None
    as_of: Optional[str] = None

# We can keep IdeaCard as the full IdeaCardV1 (which is robust) 
# or implement a lighter one if strictly requested.
# For now, aliasing IdeaCardV1 is safer as it contains Thesis/RiskPlan etc.
