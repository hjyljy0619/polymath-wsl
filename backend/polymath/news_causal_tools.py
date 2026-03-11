from __future__ import annotations

import re
from typing import Any, Dict, List, Tuple


_MACRO_PATH_TOKENS = [
    "유가",
    "원유",
    "브렌트",
    "wti",
    "달러",
    "원달러",
    "원/달러",
    "환율",
    "금리",
    "국채",
    "연준",
    "dxy",
    "fx",
    "yield",
]

_LOCAL_POLITICS_TOKENS = [
    "부산시장",
    "시장 출마",
    "시장선거",
    "지방선거",
    "여당",
    "야당",
    "정당",
    "후보",
    "국회",
    "총선",
    "대선",
    "지지율",
]

_GEO_TENSION_TOKENS = [
    "중동",
    "이란",
    "이스라엘",
    "공습",
    "미사일",
    "보복",
    "군사",
    "확전",
    "전쟁",
    "제재",
]

_SUPPLY_CHAIN_TOKENS = [
    "공급망",
    "원가",
    "비용",
    "수입",
    "수출",
    "물류",
    "운임",
    "재고",
    "수주",
    "집행",
]

_STOP_TOKENS = {
    "오늘",
    "관련",
    "뉴스",
    "핵심",
    "확인",
    "기사",
    "시장",
    "가능성",
    "필요",
    "보고",
    "발표",
}

_TOKEN_ALIASES = {
    "원달러": "원/달러",
    "usdkrw": "원/달러",
    "dxy": "달러인덱스",
    "brent": "브렌트",
    "fx": "환율",
    "yield": "금리",
}


def _normalize_token(token: str) -> str:
    raw = str(token or "").strip().lower()
    if not raw:
        return ""
    return str(_TOKEN_ALIASES.get(raw, raw))


def _tokenize(text: str) -> List[str]:
    raw = re.findall(r"[0-9A-Za-z가-힣/]{2,}", str(text or "").lower())
    out: List[str] = []
    seen = set()
    for tok in raw:
        norm = _normalize_token(tok)
        if not norm:
            continue
        if norm in seen:
            continue
        seen.add(norm)
        out.append(norm)
    return out


def _content_tokens(text: str) -> List[str]:
    return [tok for tok in _tokenize(text) if tok not in _STOP_TOKENS]


def _contains_any(text: str, keywords: List[str]) -> bool:
    lowered = str(text or "").lower()
    return any(k in lowered for k in keywords)


def _extract_entities(text: str, limit: int = 8) -> List[str]:
    raw = str(text or "").strip()
    if not raw:
        return []
    ents: List[str] = []
    seen = set()
    for token in re.findall(r"[A-Z][A-Za-z0-9&\.-]{1,}|[가-힣]{2,}", raw):
        t = str(token or "").strip()
        if len(t) < 2:
            continue
        low = t.lower()
        if low in _STOP_TOKENS:
            continue
        if t in seen:
            continue
        seen.add(t)
        ents.append(t)
        if len(ents) >= limit:
            break
    return ents


def _extract_time_refs(text: str) -> List[str]:
    raw = str(text or "")
    out: List[str] = []
    for pat in [
        r"\b20\d{2}[./-]\d{1,2}[./-]\d{1,2}\b",
        r"\b\d{1,2}월\s*\d{1,2}일\b",
        r"\b오늘\b",
        r"\b내일\b",
        r"\b어제\b",
        r"\b이번\s*주\b",
        r"\b다음\s*주\b",
        r"\b금일\b",
    ]:
        for hit in re.findall(pat, raw):
            val = str(hit).strip()
            if val and val not in out:
                out.append(val)
    return out[:4]


def _extract_who(text: str) -> str:
    raw = str(text or "")
    who_hits = re.findall(
        r"(미국|중국|일본|한국|정부|당국|연준|국회|백악관|국방부|이란|이스라엘|오픈ai|openai|삼성전자|sk하이닉스)",
        raw,
        flags=re.IGNORECASE,
    )
    if who_hits:
        return str(who_hits[0]).strip()
    ents = _extract_entities(raw, limit=2)
    return ents[0] if ents else ""


def _extract_what(text: str) -> str:
    raw = re.sub(r"\s+", " ", str(text or "").strip())
    if not raw:
        return ""
    raw = re.sub(r"(오늘|내일|어제|이번 주|다음 주)", " ", raw)
    raw = re.sub(r"\s+", " ", raw).strip()
    return raw[:180]


def _extract_fact_rows(card: Dict[str, Any], limit: int = 4) -> List[Dict[str, Any]]:
    headline = str(card.get("headline") or "").strip()
    fact_lines: List[str] = []
    if headline:
        fact_lines.append(headline)
    for source in [card.get("what_happened"), card.get("summary")]:
        text = str(source or "").strip()
        if text:
            fact_lines.extend([p.strip() for p in re.split(r"(?<=[.!?])\s+", text) if p.strip()])
    for row in (card.get("facts") or []):
        text = str(row or "").strip()
        if text:
            fact_lines.append(text)
    out: List[Dict[str, Any]] = []
    seen = set()
    for idx, line in enumerate(fact_lines, start=1):
        norm = re.sub(r"\s+", " ", line).strip().lower()
        if not norm or norm in seen:
            continue
        seen.add(norm)
        out.append(
            {
                "id": idx,
                "who": _extract_who(line),
                "when": _extract_time_refs(line),
                "what": _extract_what(line),
                "entities": _extract_entities(line),
                "time_refs": _extract_time_refs(line),
                "evidence_span": line[:220],
            }
        )
        if len(out) >= limit:
            break
    return out


def _factual_blob(card: Dict[str, Any]) -> str:
    facts = " ".join([str(x) for x in (card.get("facts") or []) if str(x).strip()])
    return " ".join(
        [
            str(card.get("headline") or ""),
            str(card.get("what_happened") or ""),
            str(card.get("summary") or ""),
            facts,
            str(card.get("topic") or ""),
            str(card.get("category") or ""),
        ]
    ).lower()


def _macro_hits(text: str) -> List[str]:
    hits: List[str] = []
    lowered = str(text or "").lower()
    for tok in _MACRO_PATH_TOKENS:
        if tok in lowered:
            hits.append(tok)
    return hits


def build_event_graph(*, card: Dict[str, Any], axis: str = "", topic: str = "") -> Dict[str, Any]:
    blob = _factual_blob(card)
    facts = _extract_fact_rows(card)
    macro_tokens = _macro_hits(blob)
    local_politics = _contains_any(blob, _LOCAL_POLITICS_TOKENS)
    geo_tension = _contains_any(blob, _GEO_TENSION_TOKENS)
    supply_chain = _contains_any(blob, _SUPPLY_CHAIN_TOKENS)
    axis_key = str(axis or "").strip().lower()
    topic_key = str(topic or "").strip().lower()
    evidence_count = int(card.get("evidence_count", 0) or 0)
    trusted_outlet_count = int(card.get("trusted_outlet_count", 0) or 0)

    if axis_key in {"fx", "rates", "energy"}:
        news_type = "매크로"
    elif axis_key.startswith("geo_"):
        news_type = "로컬정치" if local_politics else "지정학"
    elif axis_key in {"trade_industry", "ai_policy"} or axis_key.startswith("semi"):
        news_type = "산업"
    elif axis_key.startswith("housing"):
        news_type = "정책"
    elif axis_key == "weather":
        news_type = "기상"
    elif local_politics:
        news_type = "로컬정치"
    else:
        news_type = "정책"

    if axis_key in {"fx", "rates", "energy"}:
        market_link = "direct"
    elif axis_key.startswith("semi") or axis_key in {"ai_policy", "trade_industry"}:
        market_link = "direct"
    elif len(macro_tokens) >= 2:
        market_link = "direct"
    elif axis_key.startswith("geo_") and not local_politics:
        market_link = "indirect"
    elif axis_key == "weather" and supply_chain:
        market_link = "indirect"
    elif geo_tension and not local_politics:
        market_link = "indirect"
    else:
        market_link = "watch"

    if evidence_count >= 2 and trusted_outlet_count >= 1:
        confidence = "high"
    elif evidence_count >= 1:
        confidence = "medium"
    else:
        confidence = "low"

    return {
        "axis": axis_key,
        "topic": topic_key,
        "news_type": news_type,
        "confidence": confidence,
        "macro_tokens": macro_tokens,
        "macro_signal_count": int(len(macro_tokens)),
        "geo_tension": bool(geo_tension),
        "local_politics": bool(local_politics),
        "supply_chain": bool(supply_chain),
        "market_link": market_link,
        "evidence_blob": blob,
        "facts": facts,
    }


def _slot_evidence_ids(claim: str, facts: List[Dict[str, Any]]) -> List[int]:
    claim_tokens = set(_content_tokens(claim))
    if not claim_tokens:
        return []
    ids: List[int] = []
    scored_candidates: List[Tuple[int, int]] = []
    claim_low = str(claim or "").lower()
    claim_macro_hits = set(_macro_hits(claim_low))
    for fact in facts:
        fid = int(fact.get("id", 0) or 0)
        if fid <= 0:
            continue
        f_blob = " ".join(
            [
                str(fact.get("who") or ""),
                str(fact.get("what") or ""),
                " ".join([str(x) for x in (fact.get("entities") or []) if str(x).strip()]),
                " ".join([str(x) for x in (fact.get("time_refs") or []) if str(x).strip()]),
                str(fact.get("evidence_span") or ""),
            ]
        )
        f_tokens = set(_content_tokens(f_blob))
        if not f_tokens:
            continue
        overlap = len(claim_tokens.intersection(f_tokens))
        if overlap >= 1:
            ids.append(fid)
        # Keep a relaxed semantic score for fallback when token overlap is sparse.
        soft_score = overlap
        f_blob_low = f_blob.lower()
        fact_macro_hits = set(_macro_hits(f_blob_low))
        soft_score += len(claim_macro_hits.intersection(fact_macro_hits))
        if ("달러" in claim_low or "환율" in claim_low) and any(
            k in f_blob_low for k in ["dxy", "달러", "환율", "원/달러", "원달러"]
        ):
            soft_score += 1
        if ("금리" in claim_low or "국채" in claim_low) and any(k in f_blob_low for k in ["금리", "국채", "yield"]):
            soft_score += 1
        if ("유가" in claim_low or "원유" in claim_low) and any(k in f_blob_low for k in ["유가", "원유", "wti", "브렌트", "brent"]):
            soft_score += 1
        entities = [str(x).strip() for x in (fact.get("entities") or []) if str(x).strip()]
        for ent in entities[:4]:
            if ent.lower() in claim_low:
                soft_score += 2
        who = str(fact.get("who") or "").strip().lower()
        if who and who in claim_low:
            soft_score += 1
        scored_candidates.append((soft_score, fid))
    if not ids and scored_candidates:
        scored_candidates.sort(key=lambda x: (x[0], -x[1]), reverse=True)
        best_score = int(scored_candidates[0][0] or 0)
        if best_score > 0:
            relaxed = [fid for score, fid in scored_candidates if int(score or 0) == best_score][:2]
            ids.extend(relaxed)
    return sorted(set(ids))


def build_causal_chain(*, graph: Dict[str, Any], sections: Dict[str, str]) -> Dict[str, Dict[str, Any]]:
    facts = graph.get("facts") if isinstance(graph.get("facts"), list) else []
    slot_map = {
        "cause": str(sections.get("why_important") or "").strip(),
        "pathway": str(sections.get("market_impact") or "").strip(),
        "impact_target": str(sections.get("conclusion") or "").strip(),
        "checkpoint": str(sections.get("checkpoint") or "").strip(),
    }
    out: Dict[str, Dict[str, Any]] = {}
    for slot, text in slot_map.items():
        out[slot] = {
            "text": text,
            "evidence_ids": _slot_evidence_ids(text, facts),
        }
    return out


def _entailment_score(*, claim: str, evidence: str) -> float:
    claim_tokens = _content_tokens(claim)
    if not claim_tokens:
        return 0.0
    evidence_tokens = set(_content_tokens(evidence))
    if not evidence_tokens:
        return 0.0

    overlap = len(set(claim_tokens).intersection(evidence_tokens))
    overlap_ratio = overlap / max(1.0, float(len(set(claim_tokens))))
    causal_bonus = 0.0
    if any(k in claim for k in ["때문", "그래서", "이어", "경로", "영향", "전이", "압력", "수급"]):
        causal_bonus += 0.08
    if "때문" in claim and ("그래서" in claim or "결과" in claim):
        causal_bonus += 0.08
    score = min(1.0, max(0.0, overlap_ratio * 0.84 + causal_bonus))
    return float(score)


def _claim_has_macro_path(text: str) -> bool:
    return bool(_macro_hits(text))


def _ts_support_score(card: Dict[str, Any], enabled: bool) -> Tuple[float, bool]:
    if not enabled:
        return 0.5, False
    series = card.get("market_series")
    if not isinstance(series, dict):
        return 0.5, False
    cause = series.get("cause")
    effect = series.get("effect")
    if not isinstance(cause, list) or not isinstance(effect, list):
        return 0.5, False
    if len(cause) < 8 or len(effect) < 8:
        return 0.5, False
    try:
        try:
            from tigramite import data_processing as pp  # type: ignore
            from tigramite.independence_tests.parcorr import ParCorr  # type: ignore
            from tigramite.pcmci import PCMCI  # type: ignore
        except Exception:
            return 0.5, False
        import numpy as np  # type: ignore

        n = min(len(cause), len(effect), 80)
        arr = np.array([cause[-n:], effect[-n:]], dtype=float).T
        if arr.shape[0] < 8:
            return 0.5, False
        dataframe = pp.DataFrame(arr)
        pcmci = PCMCI(dataframe=dataframe, cond_ind_test=ParCorr())
        results = pcmci.run_pcmci(tau_min=1, tau_max=2, pc_alpha=None)
        p_mat = results.get("p_matrix")
        val_mat = results.get("val_matrix")
        if p_mat is None or val_mat is None:
            return 0.5, False
        p_val = float(p_mat[0, 1, 1])
        val = abs(float(val_mat[0, 1, 1]))
        sig = 1.0 if p_val < 0.1 else 0.0
        score = max(0.0, min(1.0, 0.35 + val * 0.5 + sig * 0.15))
        return float(score), True
    except Exception:
        return 0.5, False


def evaluate_causal_chain(
    *,
    card: Dict[str, Any],
    axis: str,
    topic: str,
    sections: Dict[str, str],
    enable_nli: bool = True,
    min_entailment_score: float = 0.16,
    macro_overreach_block: bool = True,
    enable_ts: bool = False,
) -> Dict[str, Any]:
    graph = build_event_graph(card=card, axis=axis, topic=topic)
    evidence = str(graph.get("evidence_blob") or "")
    chain = build_causal_chain(graph=graph, sections=sections)
    rewrite_slots: List[str] = []
    reasons: List[str] = []
    slot_scores: Dict[str, float] = {}

    per_slot_min = {
        "why_important": min_entailment_score,
        "market_impact": max(0.10, min_entailment_score - 0.02),
        "checkpoint": max(0.08, min_entailment_score - 0.04),
        "conclusion": max(0.08, min_entailment_score - 0.04),
    }

    macro_allowed = bool(
        (graph.get("confidence") in {"high", "medium"})
        and (
            graph.get("macro_signal_count", 0)
            or graph.get("axis") in {"fx", "rates", "energy"}
            or graph.get("market_link") == "direct"
        )
    )

    slot_to_chain = {
        "why_important": "cause",
        "market_impact": "pathway",
        "conclusion": "impact_target",
        "checkpoint": "checkpoint",
    }

    for slot in ["why_important", "market_impact", "checkpoint", "conclusion"]:
        claim = str(sections.get(slot) or "").strip()
        if not claim:
            slot_scores[slot] = 0.0
            continue
        chain_slot = slot_to_chain.get(slot, "")
        evidence_ids = (
            chain.get(chain_slot, {}).get("evidence_ids", [])
            if isinstance(chain.get(chain_slot), dict)
            else []
        )
        if not evidence_ids:
            rewrite_slots.append(slot)
            reasons.append(f"{slot}:missing_evidence_id")
            continue
        score = _entailment_score(claim=claim, evidence=evidence)
        slot_scores[slot] = score

        if enable_nli and score < per_slot_min.get(slot, min_entailment_score):
            rewrite_slots.append(slot)
            reasons.append(f"{slot}:low_entailment:{score:.3f}")
            continue

        if macro_overreach_block and _claim_has_macro_path(claim) and not macro_allowed:
            rewrite_slots.append(slot)
            reasons.append(f"{slot}:macro_overreach")
            continue

        if graph.get("local_politics") and _claim_has_macro_path(claim):
            rewrite_slots.append(slot)
            reasons.append(f"{slot}:local_politics_macro_overreach")
            continue

    ts_score, ts_available = _ts_support_score(card, enable_ts)
    base_scores = [slot_scores.get("why_important", 0.0), slot_scores.get("market_impact", 0.0)]
    base = sum(base_scores) / max(1, len(base_scores))
    overall = base
    if ts_available:
        overall = (base * 0.85) + (ts_score * 0.15)
    overall = max(0.0, min(1.0, overall))

    return {
        "overall_score": float(round(overall, 4)),
        "slot_scores": slot_scores,
        "rewrite_slots": sorted(set(rewrite_slots)),
        "reasons": reasons,
        "macro_overreach": any("overreach" in r for r in reasons),
        "route": {
            "news_type": str(graph.get("news_type") or ""),
            "market_link": str(graph.get("market_link") or ""),
            "confidence": str(graph.get("confidence") or ""),
        },
        "graph": graph,
        "chain": chain,
        "ts": {
            "enabled": 1 if enable_ts else 0,
            "available": 1 if ts_available else 0,
            "score": float(round(ts_score, 4)),
        },
    }
