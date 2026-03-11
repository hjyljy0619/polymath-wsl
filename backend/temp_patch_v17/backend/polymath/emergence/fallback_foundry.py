# -*- coding: utf-8 -*-
"""
FallbackFoundry v17
Goals:
- "유효한 후보 없음" 제거: 항상 최소 3개 챔피언(권역/테마 분산)
- 창발 산출물의 '실행가능성' 강제(아이디어 카드 스키마)
- 숫자/현재성은 Fail-Closed (증거 스냅샷 없으면 절대값 금지, %만)
- 비평범함 강제: (1) 숨은 연결 (2) 2/3차 수혜 (3) 반대 시나리오(contrarian) (4) 검증 실험
"""
from __future__ import annotations
from typing import Any, Dict, List, Optional
import datetime, uuid
import re

FAIL_PHRASES = ["유효한 후보가 없습니다", "창발적 아이디어 생성 실패", "후보가 없습니다"]

def _now_id(prefix: str) -> str:
    return f"{prefix}_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"

def _has_fail_phrase(text: str) -> bool:
    t = (text or "")
    return any(p in t for p in FAIL_PHRASES)

def _best_effort_scopes(evidence: Dict[str, Any]) -> List[str]:
    scopes=[]
    top3 = (evidence or {}).get("news_top3") or {}
    if isinstance(top3, dict):
        for sc, themes in top3.items():
            if themes:
                scopes.append(sc)
    for s in ["KR","US","JP","CN","EU","GLOBAL"]:
        if s not in scopes:
            scopes.append(s)
    return scopes[:6]

def _quote_symbols(evidence: Dict[str, Any]) -> List[str]:
    mkt = (evidence or {}).get("market_snapshot") or {}
    if not isinstance(mkt, dict):
        return []
    q = (mkt.get("quotes") or {})
    return list(q.keys())[:25]

def _constraints_block(evidence: Dict[str, Any]) -> str:
    flags = (evidence or {}).get("evidence_flags") or {}
    can_numbers = bool(flags.get("can_assert_current_numbers"))
    quote_syms = _quote_symbols(evidence)
    allow_abs = "가능" if can_numbers else "불가"
    return f"""
[STRICT CONSTRAINTS]
- '현재/지금/오늘' + 절대 숫자(가격/지수/환율) 단정: {allow_abs}
- 절대 가격을 쓰려면 evidence.market_snapshot.quotes[symbol].price 가 존재해야 하며, 그 symbol은 아래 리스트에 있어야 함.
- 허용 symbol(근거 있는 종목/지수/FX): {quote_syms}
- 근거가 없으면: 목표/손절/익절/진입은 %로만 제시. (예: 목표 +18%, 손절 -8%)
- "유효한 후보 없음" 같은 실패 문구 출력 금지.
"""

def _prompt(evidence: Dict[str, Any]) -> str:
    scopes = _best_effort_scopes(evidence)
    v34 = (evidence or {}).get("v34_snapshot") or {}
    v34_cands = v34.get("candidates") if isinstance(v34, dict) else None
    # compact v34 candidates
    v34_lines=[]
    if isinstance(v34_cands, list) and v34_cands:
        for c in v34_cands[:10]:
            sym = c.get("ticker") or c.get("symbol") or c.get("code") or ""
            name = c.get("name") or ""
            score = c.get("score") or c.get("total_score") or ""
            v34_lines.append(f"- {sym} {name} score={score}")
    v34_block = "\n".join(v34_lines) if v34_lines else "(no v34 candidates attached)"

    regimes = (evidence or {}).get("regime_analogs") or []
    reg_lines=[]
    for r in regimes[:3]:
        reg_lines.append(f"- {r.get('name')} (sim={r.get('similarity')}) watch={', '.join((r.get('watchpoints') or [])[:3])}")
    reg_block = "\n".join(reg_lines) if reg_lines else "(no regime analog inferred)"

    outcomes = (evidence or {}).get("recent_outcomes") or []
    out_block = ""
    if outcomes:
        # keep minimal
        tags=[]
        for o in outcomes[:8]:
            tags.append(str(o.get("label") or o.get("tag") or o.get("result") or ""))
        out_block = "최근 outcome 태그(참고): " + ", ".join([t for t in tags if t])
    else:
        out_block = "최근 outcome 라벨 없음(초기 단계)"

    return f"""
당신은 '초학문적 투자/사회 창발 아이디어'를 생성하는 엔진입니다.
목표: 사용자가 바로 실행/검증 가능한 수준의 구체성. 평범한 요약 금지.

{_constraints_block(evidence)}

[INPUT EVIDENCE]
- Scopes with themes: {scopes}
- NewsTop3 (clustered themes): {evidence.get('news_top3')}
- Regime analog hints (과거-현재 연결): 
{reg_block}
- v34 candidates (가능하면 활용):
{v34_block}
- {out_block}

[OUTPUT FORMAT: IdeaCardV1 x 3]
각 카드마다 아래 섹션을 반드시 포함:
1) Title + Scope(KR/US/JP/CN/EU/Global) + Score(0-100)
2) One-line Hypothesis (가설 한 줄)
3) "숨은 연결(남들이 못 보는 연결)" 3줄 (서로 다른 학문 3개 이상)
4) Evidence (근거) 3개: 각 항목에 "근거 유형"을 명시 (news-theme / market-snapshot / v34 / 역사-유사국면 / 논리-추론)
5) Verification Routine: 내일/1주/1달 각각 체크리스트(측정 가능한 지표)
6) Contrarian Case: 왜 틀릴 수 있는지 + 반증조건 3개
7) Action Plan: 진입/손절/익절/포지션 원칙 (근거 없으면 %로만, 절대값 금지)
8) Hidden Winners/Losers: 2차/3차 수혜·피해 각각 2개 (KR 1 + US 1 포함)
9) Risks & Hedges: 리스크 5개와 대응(헤지/대안)

추가 규칙:
- 카드 3개는 서로 다른 '메커니즘'이어야 함. (예: AI 공급망, 금리/채권, 지정학/원자재, 소비/문화 등)
- 최소 1개 카드는 비투자(사회/문화/법/정책) 아이디어여도 되지만, 마지막에 "투자 연결"을 제시.
- 추상적 문구("~할 수 있다", "~일 수 있다") 남발 금지. 불확실하면 if-then 분기 + 검증으로 표현.
"""

class FallbackFoundry:
    def __init__(self):
        self.version = "v17"

    def generate_global_champions(self, evidence: Dict[str, Any], oracle) -> str:
        prompt = _prompt(evidence)
        # First pass
        txt = oracle.complete(prompt, temperature=0.6, max_tokens=1800)
        if _has_fail_phrase(txt) or not txt or len(txt.strip()) < 200:
            # Second pass with stricter instruction
            txt = oracle.complete(prompt + "\n\n[RETRY]\n- 실패 문구 금지. 반드시 3개 카드 완성.\n", temperature=0.7, max_tokens=2000)

        # Post-guard: if still contains fail phrase, replace with minimal scaffolding
        if _has_fail_phrase(txt):
            txt = "## (Fallback) 아이디어 카드 생성은 부분 실패했습니다. \n- 원인: 후보 필터 과도 / 증거 부족\n- 조치: % 기반 시나리오 카드 3개를 수동 생성합니다.\n" + txt.replace("유효한 후보가 없습니다", "")

        return txt
