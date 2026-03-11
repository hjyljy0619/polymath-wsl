# -*- coding: utf-8 -*-
"""
FallbackFoundry v20
Fixes:
- Fail-Closed 숫자 강제(스냅샷 없으면 절대값/현재지수/가격대 언급 제거)
- v34 연계 상태를 사용자에게 "명시"
- 다양성/비평범함 강제: 서로 다른 메커니즘 3카드(주식/거시/제도·사회) + 2/3차 수혜
- IdeaCardV1 스키마 파싱 오류 방지: 각 카드에 `status:` 필드 강제
"""
from __future__ import annotations
from typing import Any, Dict, List
import datetime, uuid, re

FAIL_PHRASES = ["유효한 후보가 없습니다", "창발적 아이디어 생성 실패", "후보가 없습니다"]

# --- number scrubbers (hard guard) ---
_CURRENCY_RE = re.compile(r"(?:₩\s*)?\b\d{1,3}(?:,\d{3})+(?:\.\d+)?\s*(?:원|KRW|달러|USD|EUR|JPY|CNY)?\b")
_BIGINT_RE = re.compile(r"\b\d{4,}(?:\.\d+)?\b")  # 4+ digits often price/index
_INDEX_NEAR_RE = re.compile(
    r"(?P<idx>(?:KOSPI|코스피|KOSDAQ|코스닥|S&P\s*500|S&P|나스닥|NASDAQ|DOW|다우|NIKKEI|닛케이|STOXX|유로스톡스|HSI|항셍|상해지수|Shanghai|DAX|FTSE))"
    r"(?P<gap>[^%\n]{0,20}?)"
    r"(?P<num>\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d{3,6}(?:\.\d+)?)"
)
_PRICE_BAND_RE = re.compile(r"\b(십|백)?만원대|\b\d+만원대\b")

def _has_fail_phrase(text: str) -> bool:
    t = (text or "")
    return any(p in t for p in FAIL_PHRASES)

def _quote_symbols(evidence: Dict[str, Any]) -> List[str]:
    mkt = (evidence or {}).get("market_snapshot") or {}
    if not isinstance(mkt, dict):
        return []
    q = (mkt.get("quotes") or {})
    return list(q.keys())[:25]

def _v34_status_line(evidence: Dict[str, Any]) -> str:
    st = (evidence or {}).get("v34_status") or {}
    if not isinstance(st, dict):
        return "v34: unknown"
    if not st.get("exists"):
        return "v34: ❌ (미연결)"
    c = st.get("candidates_count")
    hint = st.get("hint") or ""
    src = st.get("source_file") or "unknown"
    return f"v34: ✅ src={src} / candidates={c} / {hint}".strip()

def _constraints_block(evidence: Dict[str, Any]) -> str:
    flags = (evidence or {}).get("evidence_flags") or {}
    can_numbers = bool(flags.get("can_assert_current_numbers"))
    quote_syms = _quote_symbols(evidence)
    allow_abs = "가능" if can_numbers else "불가"
    return f"""
[STRICT CONSTRAINTS]
- '현재/지금/오늘' + 절대 숫자(가격/지수/환율) 단정: {allow_abs}
- 절대 가격/지수 숫자를 쓰려면 evidence.market_snapshot.quotes[symbol].price 근거가 있어야 함.
- 허용 symbol(근거 있는 종목/지수/FX): {quote_syms}
- 근거가 없으면: 진입/손절/익절/목표는 %/규칙 기반으로만 제시. (절대값/특정 지수 레벨 금지)
- "만원대/xx원" 같은 가격대 언급도 금지(근거 없을 때).
- v34 연계 상태는 매번 '명시'해야 함. (후보0이면 '오늘 스크리너 미실행/후보없음'으로 기록)
- 실패 문구 출력 금지.
"""

def _prompt(evidence: Dict[str, Any]) -> str:
    seed_mechs = [
        "AI/반도체 공급망(장비/소재/패키징/전력/냉각)",
        "금리/채권/환율/유동성(리스크패리티/헤지)",
        "원자재(금/은/구리/에너지)와 지정학",
        "부동산/리츠/건설(금리·정책 연동)",
        "정책/규제/표준 경쟁(법·정치·국제관계)",
        "소비/문화/행동경제(심리·네트워크 효과)",
    ]
    v34_line = _v34_status_line(evidence)
    return f"""
당신은 '초학문적 창발 아이디어'를 생성하는 엔진입니다.
목표: 사용자가 '내일 바로 검증/실행' 가능한 수준의 구체성.
평범한 요약(컨센서스 요약) 금지. 남들이 놓치는 제약·2차/3차 효과를 찾아라.

{_constraints_block(evidence)}

[EVIDENCE SUMMARY]
- news_top3: {evidence.get('news_top3')}
- regime_analogs: {evidence.get('regime_analogs')}
- {v34_line}
- recent_outcomes(tags): {[ (o.get('label') or o.get('tag') or '') for o in (evidence.get('recent_outcomes') or [])[:8] ]}

[DIVERSITY SEEDS]
- {chr(10).join([f"* {s}" for s in seed_mechs])}

[OUTPUT FORMAT: IdeaCardV1 x 3]  (반드시 3개)
카드 1: KR 중심(주식/산업) + v34 연계 시도
카드 2: US 중심(주식 또는 거시/채권/FX)
카드 3: Cross-asset 또는 제도/사회(투자 연결 포함)

각 카드의 맨 위에 반드시 아래 '키-값' 줄을 그대로 포함:
id: <string>
status: proposed
scope: KR|US|JP|CN|EU|GLOBAL
score: 0-100
title: <string>

그리고 본문에 반드시 포함(누락 금지):
- hypothesis: (한 줄)
- hidden_connection: 3줄(서로 다른 학문 3개 이상)
- v34_link: 후보 0~2개 또는 "v34 후보 없음/오늘 미실행" + 이유
- evidence: 3개(근거 유형 명시)
- verify: 내일/1주/1달 체크리스트
- falsify: 반증조건 3개
- action: 진입/손절/익절/포지션 (%/규칙 기반, 절대값 금지)
- 2nd_3rd_order: 수혜/피해 각 2개 (KR 1 + US 1 포함)
- risks_hedges: 5개

추가 규칙:
- 불확실하면 if-then 분기로 쓰고, '어떤 데이터가 확인되면 확신이 올라가는지'를 명시.
- '현재 지수/현재 주가' 숫자 단정은 금지(근거 없을 때).
- 출력은 Markdown으로, 카드 사이에는 구분선(---)을 넣어라.
"""

def _hard_scrub_numbers(text: str, evidence: Dict[str, Any]) -> str:
    flags = (evidence or {}).get("evidence_flags") or {}
    can_numbers = bool(flags.get("can_assert_current_numbers"))
    if can_numbers:
        return text

    t = text or ""

    def _idx_sub(m):
        idx = m.group("idx")
        return f"{idx}(근거 미확보: 수치 생략)"
    t = _INDEX_NEAR_RE.sub(_idx_sub, t)

    t = _CURRENCY_RE.sub("[근거 미확보: 절대값 생략]", t)
    t = _PRICE_BAND_RE.sub("가격대 언급 생략(근거 미확보)", t)

    lines=[]
    for line in t.splitlines():
        if ("손절" in line or "목표" in line or "익절" in line or "진입" in line) and _BIGINT_RE.search(line) and "%" not in line:
            if "손절" in line:
                line = re.sub(_BIGINT_RE, "", line).strip()
                line = line + " (근거 미확보 → 예: 진입가 대비 -8% 또는 1.5*ATR)"
            elif "익절" in line or "목표" in line:
                line = re.sub(_BIGINT_RE, "", line).strip()
                line = line + " (근거 미확보 → 예: +15~25% 구간 분할익절 + 트레일링)"
            elif "진입" in line:
                line = re.sub(_BIGINT_RE, "", line).strip()
                line = line + " (근거 미확보 → 예: 분할매수/돌파매수 조건형)"
        lines.append(line)
    return "\n".join(lines)

def _looks_generic(txt: str) -> bool:
    if not txt:
        return True
    # heuristics: missing required keys or too few "hidden_connection" lines etc.
    required = ["status:", "hidden_connection", "v34_link", "2nd_3rd_order", "risks_hedges"]
    if any(r not in txt for r in required):
        return True
    # too many generic words and too few constraints
    generic_hits = sum(1 for w in ["성장", "확대", "수혜", "기대", "강세", "우려"] if w in txt)
    if generic_hits >= 18 and "남들이" not in txt and "숨은" not in txt:
        return True
    return False

class FallbackFoundry:
    def __init__(self):
        self.version = "v20"

    def generate_global_champions(self, evidence: Dict[str, Any], oracle) -> str:
        prompt = _prompt(evidence)

        txt = oracle.complete(prompt, temperature=0.65, max_tokens=2400)

        if _has_fail_phrase(txt) or _looks_generic(txt) or len((txt or "").strip()) < 600:
            txt = oracle.complete(
                prompt
                + "\n\n[RETRY]\n- 반드시 3카드 완성.\n- 컨센서스 요약 금지.\n- 각 카드 상단에 status: proposed 포함.\n"
                  "- v34_link를 카드마다 반드시 명시.\n- hidden_connection은 3개의 '서로 다른 학문'을 명확히 드러내라.\n",
                temperature=0.78,
                max_tokens=2600,
            )

        txt = _hard_scrub_numbers(txt, evidence)

        if _has_fail_phrase(txt):
            txt = txt.replace("유효한 후보가 없습니다", "").replace("창발적 아이디어 생성 실패", "")
        return txt
