# -*- coding: utf-8 -*-
"""
Regime analog inference (lightweight heuristic).

Purpose:
- Provide "과거-현재-미래" 연결의 발판을 evidence로 제공
- 창발 아이디어가 평범해지는 것을 막기 위한 '비선형 연결' 후보를 시스템이 먼저 제시
"""
from __future__ import annotations
from typing import Dict, Any, List, Tuple
import re

_REGIMES = [
    {
        "id": "R_AI_PLATFORM_1999",
        "name": "플랫폼 과열(1998~2000) ↔ AI 인프라 과열/확산",
        "signals": ["ai", "gpu", "hbm", "data center", "semiconductor", "nvidia", "openai", "모델", "추론", "데이터센터", "반도체", "hbm"],
        "watch": ["밸류에이션/멀티플 급등", "공급병목(전력/칩/패키징)", "규제/수출통제", "대체 기술(효율화)"],
        "implications": ["2차/3차 수혜(전력, 냉각, 장비, 패키징)", "과열-정화 사이클에서 헤지(현금흐름/퀄리티)", "낙관/비관 양극화 심리 활용"],
    },
    {
        "id": "R_TIGHTENING_1979",
        "name": "긴축 전환(1979~1982) ↔ 고금리/인플레 재점화 리스크",
        "signals": ["inflation", "rate", "yield", "fed", "tightening", "금리", "물가", "인플레", "채권금리", "연준"],
        "watch": ["실질금리", "장단기 금리차", "달러 강세", "신용스프레드"],
        "implications": ["듀레이션 관리", "현금흐름/프라이싱 파워 선호", "원자재/금리 민감 섹터 리밸런싱"],
    },
    {
        "id": "R_SUPPLY_SHOCK_2021",
        "name": "공급망 충격(2020~2022) ↔ 지정학/해운/원자재 변동성",
        "signals": ["supply", "shipping", "sanction", "export control", "oil", "lng", "rare earth", "공급망", "해운", "제재", "수출규제", "원유", "lng", "희토류"],
        "watch": ["운임지수", "원자재 재고", "대체 조달"],
        "implications": ["수입 의존도/재고 전략 차별화", "국가별 winner/loser 분기", "재고·CAPEX 사이클"],
    },
]

def _collect_text(bundle: Dict[str, Any]) -> str:
    txt=[]
    top3 = (bundle.get("news_top3") or {})
    if isinstance(top3, dict):
        for sc, themes in top3.items():
            for th in (themes or []):
                txt.append(str(th.get("label") or ""))
                for kw in (th.get("keywords") or []):
                    txt.append(str(kw))
    return " ".join(txt).lower()

def infer_regime_analogs(bundle: Dict[str, Any], topk: int = 3) -> List[Dict[str, Any]]:
    if not bundle:
        return []
    text = _collect_text(bundle)
    scored=[]
    for r in _REGIMES:
        hits=0
        for s in r["signals"]:
            if s.lower() in text:
                hits += 1
        if hits<=0:
            continue
        score = hits / max(4, len(r["signals"]) * 0.35)
        scored.append((score, r))
    scored.sort(key=lambda x: -x[0])
    out=[]
    for score, r in scored[:topk]:
        out.append({
            "id": r["id"],
            "name": r["name"],
            "similarity": round(float(score), 3),
            "why": " | ".join(r["signals"][:6]),
            "watchpoints": r["watch"],
            "implications": r["implications"],
        })
    return out
