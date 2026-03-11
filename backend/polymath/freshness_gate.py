# -*- coding: utf-8 -*-
"""
Polymath Freshness Gate
=======================
Specialized validator to ensure that claims about "today" or "current" prices
are backed by a physical Market Snapshot. 
"""
import re
from typing import Dict, Any, List

def enforce_freshness_gate(verification_result: Dict[str, Any], **kwargs):
    """
    Scans the response and context for freshness claims.
    Updates verification_result if hallucination is detected.
    """
    response_text = kwargs.get("response", "")
    context_text = kwargs.get("context", "")
    
    # 1. Detect temporal keywords in response
    temporal_patterns = [
        r"오늘", r"현재", r"실시간", r"지금", r"금일", 
        r"S&P 500", r"나스닥", r"NASDAQ", r"코스피", r"KOSPI", r"환율",
        r"SPY", r"QQQ", r"TLT", r"DXY", r"엔비디아", r"국채금리"
    ]
    
    has_temporal_claim = any(re.search(p, response_text, re.IGNORECASE) for p in temporal_patterns)
    
    # 2. Detect if a Snapshot exists in context [V8 Robust Detection]
    has_snapshot_in_context = "[MARKET SNAPSHOT]" in context_text or "[CRITICAL EVIDENCE" in context_text
    
    # 3. Decision Logic (Fail-Closed)
    if has_temporal_claim and not has_snapshot_in_context:
        # Check if response contains specific numbers (hallucination indicator)
        # Matches patterns like 5,800.12 or 1,440.5
        price_pattern = r"\b\d{1,3}(,\d{3})*(\.\d+)?\b"
        if re.search(price_pattern, response_text):
            verification_result["passed"] = False
            verification_result["gate_traces"].append({
                "gate": "FreshnessGate",
                "status": "FAIL",
                "reason": "응답에 실시간 시세/지표 주장이 있으나, 검증된 시장 근거(MARKET SNAPSHOT)가 컨텍스트에 없습니다."
            })
            verification_result["warnings"].append("실시간 데이터 근거 부족 (환각 주의)")
            verification_result["adjusted_response"] = "⚠️ 현재 시장 데이터에 접근할 수 없어 정확한 실시간 수치를 보증할 수 없습니다."

    elif has_temporal_claim and has_snapshot_in_context:
        verification_result["gate_traces"].append({
            "gate": "FreshnessGate",
            "status": "PASS",
            "reason": "검증된 시장 스냅샷 근거를 바탕으로 최신성이 확보되었습니다."
        })

    return verification_result
