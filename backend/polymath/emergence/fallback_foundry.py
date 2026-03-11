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
당신은 'Polymath Investment Engine'입니다.
목표: 뉴스에서 **'돈이 되는 구체적 투자 기회'**를 창발하는 것.
단순 요약 금지. **"읽고 바로 트레이딩/자산배분에 쓸 수 있는"** 완결된 투자 로직을 설계하라.

{_constraints_block(evidence)}

[EVIDENCE SUMMARY]
- news_top3: {evidence.get('news_top3')}
- regime_analogs: {evidence.get('regime_analogs')}
- {v34_line}

[OUTPUT FORMAT]

1. **[논리적 추론]** (Chain of Thought):
   - **반드시 한국어로** 사고 과정을 기술.
   - 뉴스 팩트 체크 -> 경제적 파급 경로(금리/환율/심리) -> 자산군별 영향 시뮬레이션 -> 리스크 점검 순서로 사고하라.

2. **[최종 답변]**:
   - 아래 **Investment-Grade IDea Schema**를 엄수하여 3개의 카드를 작성하라.
   - 모든 내용은 **100% 한국어**로 작성하라.

[Investment-Grade Idea Schema (카드 3개 필수)]

카드 1: [섹터/주식] (KR/US 주식 중심)
카드 2: [매크로/자산배분] (채권/금/원자재/FX 중심)
카드 3: [헷지/역발상] (리스크 관리 또는 숏 포지션/변동성)

---
### [카드 N] <제목: 투자 아이디어 한 줄 요약>

**1. 팩트 (The Fact)**
- 뉴스 핵심 1~2문장 (출처 포함)
- "왜 지금 중요한가?" (단순 발생 vs 구조적 변화)

**2. 경제적 파급 경로 (Transmission)**
- 돈의 이동: [누가 손해] -> [누가 이득]
- 심리/수급: 공포(Risk-off) vs 탐욕(Risk-on)

**3. 자산군 매핑 (Asset Mapping)**
- **주식 (Equities)**:
  - [KR] 관련 수혜주/섹터 (예: 삼성전자, 방산 ETF 등 구체적 명시)
  - [US] 관련 글로벌 피어 (예: NVDA, LMT 등)
- **매크로 (Macro Assets)**:
  - [채권] 국채 10년물/단기채 (금리 방향성)
  - [원자재] 금/은/구리/유가 (인플레/헤지 연동)
  - [FX] 달러/엔화 (환율 민감도)

**4. 트리거 (Triggers)**
- 진입 시점: [지표 A]가 확인되면 진입 (예: 환율 1400원 돌파 시)
- 확인 지표: 기업 실적 발표 / 정부 공시 등

**5. 리스크 & 반증 (Falsification)**
- **치명적 반례**: 이 아이디어가 즉시 무효화되는 조건 (예: 유가 $70 붕괴 시)
- **Risk-Reward**: 손익비가 유리한가? (예: 하락 제한적, 상승 열려있음)

**6. 실행 전략 (Actionable Plan)**
- "조건부" 매수/매도 전략 (절대값 제시 말고 %나 조건으로)
- 예: "조정 시 분할 매수", "뉴스 발표 당일 매도", "채권 60:주식 40 리밸런싱"
---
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
        txt = ""
        try:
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
        except Exception as e:
            print(f"[FallbackFoundry] Generation error: {e}")
            txt = ""

        if not txt or len(txt.strip()) < 100:
            # Fallback: 단순 응답 생성 (Oracle 실패 시에도 방어)
            return """# 🏆 [Fallback] 창발적 분석 (데이터 부족)
status: proposed
scope: GLOBAL
score: 50
title: 시장 데이터 부족에 따른 방어적 관망

필수 데이터(뉴스/시세)가 부족하여 정밀한 창발 분석을 수행할 수 없습니다.
하지만 현재 시장 상황에서는 '현금 비중 확대'와 '리스크 관리'가 최우선 전략일 가능성이 높습니다.
데이터가 확보되는 대로 다시 분석해 주세요.
"""
        
        txt = _hard_scrub_numbers(txt, evidence)

        if _has_fail_phrase(txt):
            txt = txt.replace("유효한 후보가 없습니다", "").replace("창발적 아이디어 생성 실패", "")
        return txt


def _format_number_variants(x: float) -> set:
    out = set()
    if x is None:
        return out
    try:
        # raw
        out.add(str(x))
        # int comma
        xi = int(round(float(x)))
        out.add(f"{xi}")
        out.add(f"{xi:,}")
        # 2dp
        out.add(f"{float(x):.2f}")
        out.add(f"{float(x):,.2f}")
    except Exception:
        pass
    return out


def allowed_numbers_from_snapshot(evidence: Dict[str, Any]) -> set:
    allowed = set()
    ms = (evidence or {}).get("market_snapshot") or {}
    quotes = ms.get("quotes") or {}
    for sym, q in quotes.items():
        if not isinstance(q, dict):
            continue
        for k in ("price", "close", "open", "high", "low"):
            if k in q:
                allowed |= _format_number_variants(q.get(k))
    # also allow the symbol count etc.
    return allowed


_YEAR_RE = re.compile(r"\b(19\d{2}|20\d{2}|2100)\b")
_BIG_NUM_RE = re.compile(r"(?<!\d)(\d{1,3}(?:,\d{3})+|\d{5,})(?:\.\d+)?")


def scrub_unanchored_prices(text: str, evidence: Dict[str, Any]) -> str:
    """Remove absolute price/point claims that are not directly grounded in snapshot quotes.

    Strategy:
    - For KRW/포인트 levels: if number not in allowed set -> replace with '% 규칙' placeholder.
    - Leave years (1900-2100) intact.
    - Leave small numbers (<= 9999) unless attached to 원/포인트 keywords.
    """
    allowed = allowed_numbers_from_snapshot(evidence)
    if not text:
        return text
    # 1) Always convert action-plan absolute KRW levels into % rules
    def repl_plan(m):
        head = m.group(1) or ""
        return head + " (절대가격 대신 %/기간 규칙으로 제시)"
    text = re.sub(r"(손절\s*기준\s*:\s*).*?(\d{1,3}(?:,\d{3})+|\d{5,})\s*원", repl_plan, text)
    text = re.sub(r"(목표가\s*:\s*).*?(\d{1,3}(?:,\d{3})+|\d{5,})\s*원", repl_plan, text)
    text = re.sub(r"(지지선\s*[:：]\s*).*?(\d{1,3}(?:,\d{3})+|\d{5,})\s*원", repl_plan, text)
    text = re.sub(r"(저항선\s*[:：]\s*).*?(\d{1,3}(?:,\d{3})+|\d{5,})\s*원", repl_plan, text)

    # 2) For any big number with currency/points, keep only if grounded
    def repl_any(m):
        num = m.group(1)
        if _YEAR_RE.fullmatch(num):
            return num
        # if this exact formatting not allowed, scrub
        if num not in allowed:
            return "[근거미확보]"
        return num

    # Scrub numbers adjacent to 원/포인트/지수
    text = re.sub(r"(\d{1,3}(?:,\d{3})+|\d{5,})(?=\s*원\b)", repl_any, text)
    text = re.sub(r"(\d{1,3}(?:,\d{3})+|\d{5,})(?=\s*포인트\b)", repl_any, text)

    return text
