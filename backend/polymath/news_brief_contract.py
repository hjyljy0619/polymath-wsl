from __future__ import annotations

import re
from typing import Any, Dict, List, Tuple


_RE_SPACES = re.compile(r"\s+")

_SLOT_TO_TYPE = {
    "fact": "fact",
    "why_important": "interpretation",
    "market_impact": "interpretation",
    "checkpoint": "fact",
    "conclusion": "hypothesis",
}

_DEFAULT_SLOT_FALLBACKS = {
    "fact": "기사 원문 핵심 팩트를 추가 확인해 주세요.",
    "why_important": "근거가 충분한지 확인한 뒤 방향을 판단하는 편이 안전합니다.",
    "market_impact": "시장 영향은 후속 지표 확인 뒤 판단하는 편이 안전합니다.",
    "checkpoint": "후속 공식 발표와 가격 반응을 우선 확인해 주세요.",
    "conclusion": "근거가 약하면 보류/관찰로 두는 판단이 맞습니다.",
}

_MECHANISM_TOKENS = [
    "→",
    "영향",
    "경로",
    "전이",
    "수급",
    "원가",
    "금리",
    "환율",
    "유가",
    "수요",
    "공급",
    "집행",
    "확산",
]


def _clean_line(text: Any, max_len: int = 220) -> str:
    line = _RE_SPACES.sub(" ", str(text or "")).strip()
    if not line:
        return ""
    return line[:max_len].rstrip()


def _has_mechanism(pathway: str) -> bool:
    line = str(pathway or "")
    if not line:
        return False
    lower = line.lower()
    return any(tok in line or tok in lower for tok in _MECHANISM_TOKENS)


def _slot_reference_coverage(item: Dict[str, Any]) -> float:
    ref_map = item.get("causal_slot_evidence_ids") if isinstance(item.get("causal_slot_evidence_ids"), dict) else {}
    present = 0
    total = 4
    for slot_key in ("cause", "pathway", "impact_target", "checkpoint"):
        refs = ref_map.get(slot_key) if isinstance(ref_map.get(slot_key), list) else []
        if refs:
            present += 1
    return float(present / max(1, total))


def _confidence_label(item: Dict[str, Any]) -> str:
    try:
        score = float(item.get("causal_effective_score", item.get("causal_gate_score", 0.5)) or 0.5)
    except Exception:
        score = 0.5
    evidence_count = int(item.get("evidence_count", 0) or 0)
    trusted_count = int(item.get("trusted_outlet_count", 0) or 0)
    route_conf = str((item.get("causal_route") or {}).get("confidence") or "").strip().lower()
    slot_cov = _slot_reference_coverage(item)

    if score >= 0.74 and evidence_count >= 2 and trusted_count >= 1 and route_conf == "high":
        return "high"
    if score >= 0.46 and evidence_count >= 1 and route_conf in {"high", "medium"}:
        return "medium"
    if score >= 0.42 and evidence_count >= 2 and slot_cov >= 0.75:
        return "medium"
    return "low"


def _status_label(item: Dict[str, Any], confidence_label: str) -> str:
    evidence_count = int(item.get("evidence_count", 0) or 0)
    conclusion = str(item.get("conclusion") or "")
    if evidence_count < 2 or "(관찰)" in conclusion or confidence_label == "low":
        return "watch"
    return "core"


def _slot_value(item: Dict[str, Any], slot: str) -> str:
    line = _clean_line(item.get(slot, ""))
    if line:
        return line
    return str(_DEFAULT_SLOT_FALLBACKS.get(slot, "")).strip()


def _typed_sentences(item: Dict[str, Any]) -> List[Dict[str, str]]:
    out: List[Dict[str, str]] = []
    seen = set()
    for slot in ("fact", "why_important", "market_impact", "checkpoint", "conclusion"):
        text = _slot_value(item, slot)
        norm = text.lower()
        if not text or norm in seen:
            continue
        seen.add(norm)
        out.append({"type": str(_SLOT_TO_TYPE.get(slot, "fact")), "text": text})
    return out


def _chain_contract(item: Dict[str, Any]) -> Dict[str, Any]:
    cause = _slot_value(item, "why_important")
    pathway = _slot_value(item, "market_impact")
    impact_target = _slot_value(item, "conclusion")
    checkpoint = _slot_value(item, "checkpoint")
    # Primary: market_impact pathway should carry mechanism tokens.
    # Fallback: strict-causal why line("원인/경로/영향") is also a valid mechanism source.
    mechanism_present = _has_mechanism(pathway) or (
        ("원인:" in str(cause or "")) and ("경로:" in str(cause or "")) and ("영향:" in str(cause or ""))
    )
    valid = bool(cause and pathway and impact_target and checkpoint and mechanism_present)
    return {
        "cause": cause,
        "pathway": pathway,
        "impact_target": impact_target,
        "checkpoint": checkpoint,
        "mechanism_present": 1 if mechanism_present else 0,
        "valid": 1 if valid else 0,
    }


def enforce_news_brief_contract(items: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    normalized: List[Dict[str, Any]] = []
    rewritten_slots = 0
    chain_valid_count = 0
    typed_sentence_total = 0
    watch_count = 0
    low_confidence_count = 0
    active_count = 0
    low_confidence_active_count = 0

    for raw in (items or []):
        if not isinstance(raw, dict):
            continue
        row = dict(raw)

        for slot in ("fact", "why_important", "market_impact", "checkpoint", "conclusion"):
            before = _clean_line(row.get(slot, ""))
            after = _slot_value(row, slot)
            if before != after:
                rewritten_slots += 1
            row[slot] = after

        typed = _typed_sentences(row)
        chain = _chain_contract(row)
        confidence = _confidence_label(row)
        status = _status_label(row, confidence)

        if int(chain.get("valid", 0) or 0) == 1:
            chain_valid_count += 1
        if confidence == "low":
            low_confidence_count += 1
        if status == "watch":
            watch_count += 1
        else:
            active_count += 1
            if confidence == "low":
                low_confidence_active_count += 1

        typed_sentence_total += len(typed)
        row["typed_sentences"] = typed
        row["slot_labels"] = dict(_SLOT_TO_TYPE)
        row["causal_chain_contract"] = chain
        row["confidence_label"] = confidence
        row["idea_status"] = status
        normalized.append(row)

    total = len(normalized)
    stats = {
        "total_items": total,
        "rewritten_slots": int(rewritten_slots),
        "typed_sentence_total": int(typed_sentence_total),
        "typed_sentence_ratio": round(min(1.0, typed_sentence_total / max(1, total * 5)), 3),
        "chain_valid_count": int(chain_valid_count),
        "chain_valid_ratio": round((chain_valid_count / max(1, total)), 3),
        "watch_ratio": round((watch_count / max(1, total)), 3),
        "active_item_count": int(active_count),
        "low_confidence_total_ratio": round((low_confidence_count / max(1, total)), 3),
        "low_confidence_ratio": round(
            (low_confidence_active_count / max(1, active_count if active_count > 0 else total)),
            3,
        ),
    }
    return normalized, stats
