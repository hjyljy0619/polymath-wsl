from __future__ import annotations

import re
from typing import Tuple


FACT_OPERATOR_TOKENS = (
    "확인해 주세요",
    "확인이 필요",
    "같은 방향",
    "후속 공식 발표",
    "관찰",
    "보류",
    "적용 범위",
    "공식 수치",
)

FACT_INTERPRETIVE_TOKENS = (
    "퍼펙트 스톰",
    "오일 쇼크급",
    "대란",
    "패닉",
    "충격",
)


def classify_event_type(
    *,
    axis: str,
    topic: str,
    signal_blob: str,
    factual_blob: str,
    healthcare_geo: bool,
    investment_non_macro: bool,
    geo_macro_allowed: bool,
) -> str:
    blob = f"{signal_blob} {factual_blob}".lower()
    axis_norm = str(axis or "").strip().lower()
    topic_norm = str(topic or "").strip()

    has_policy_actor = any(
        k in blob
        for k in ["중앙은행", "통화당국", "한은", "한국은행", "연준", "당국", "정부", "금융위"]
    )
    has_fx_rates = any(
        k in blob
        for k in ["환율", "원달러", "원/달러", "달러", "금리", "국채", "외환", "채권"]
    )
    has_energy = any(
        k in blob
        for k in [
            "유가",
            "원유",
            "wti",
            "브렌트",
            "brent",
            "crude",
            "에너지",
            "오일",
            "oil",
            "스태그플레이션",
            "stagflation",
        ]
    )
    has_supply_disruption = any(
        k in blob for k in ["공급 차질", "통항", "운송 리스크", "해상", "봉쇄", "마비", "병목"]
    )
    has_regulatory_action = any(
        k in blob
        for k in [
            "가격상한제",
            "상한제",
            "정유업계",
            "소환",
            "소집",
            "규제",
            "행정조치",
            "긴급회의",
            "개입",
            "정책 대응",
        ]
    )
    is_geo_or_policy = axis_norm.startswith("geo_") or topic_norm == "정책/지정학"
    is_macro_topic = axis_norm in {"fx", "rates", "energy"} or topic_norm in {"환율", "금리/채권", "에너지"}

    if healthcare_geo:
        return "healthcare_geo_support"
    if investment_non_macro:
        return "investment_execution"
    if axis_norm.startswith("semi") or "반도체" in topic_norm:
        return "semi_execution"
    if has_regulatory_action and has_energy:
        return "energy_policy_intervention"
    if has_regulatory_action:
        return "regulatory_action"
    if is_geo_or_policy and has_energy and has_supply_disruption:
        return "geo_energy_supply_risk"
    if has_energy and has_supply_disruption:
        return "energy_supply_disruption"
    if has_policy_actor and has_fx_rates:
        return "macro_policy_stabilization"
    if is_geo_or_policy:
        return "geo_macro_spillover" if geo_macro_allowed else "policy_execution_watch"
    if is_macro_topic:
        return "macro_transmission"
    if has_energy:
        return "commodity_cost_pass_through"
    return "generic_confirmation"


def build_causal_triplet(
    *,
    event_type: str,
    focus: str,
    channel: str,
    checkpoints: str,
) -> Tuple[str, str, str]:
    if event_type in {"geo_energy_supply_risk", "energy_supply_disruption"}:
        return (
            "지정학적 공급·운송 차질 우려가 에너지 시장 불안을 자극",
            "해상 운송 리스크 확대 → 국제유가 급등 → 수입단가 상승 압력",
            "항공·화학 원가 부담과 위험회피 심리 확대로 국내 수급 변동성이 커질 수 있습니다",
        )
    if event_type == "macro_policy_stabilization":
        return (
            "중앙은행·통화당국의 시장안정 시그널이 환율·금리 기대를 재조정",
            "정책 커뮤니케이션 → 단기 변동성 완화 기대와 경계 심리 병행 → 외환·채권 가격 재탐색",
            "원/달러와 국채금리의 동행 강도가 약해지면 불안 신호가 완화될 수 있습니다",
        )
    if event_type == "energy_policy_intervention":
        return (
            "정부·당국의 에너지 가격 개입 시그널이 업종 손익 기대를 재조정",
            "정책 예고·소집 → 정제마진·유통가격 기대 재평가 → 정유·운송·물가 민감 업종 변동성 확대",
            "실행 강도에 따라 정유 마진과 기대 인플레 경로가 갈리며 업종 반응이 분화될 수 있습니다",
        )
    if event_type == "regulatory_action":
        return (
            "정책·규제 조치 시그널이 해당 산업의 수익구조 기대를 재조정",
            "규제 예고 → 비용·가격 전가 경로 점검 → 업종별 실적 기대 재평가",
            "조치 강도와 시행 일정이 구체화되면 종목별 반응 차이가 커질 수 있습니다",
        )
    if event_type == "healthcare_geo_support":
        return (
            "보건의료 대응 조치가 실제 지원 집행으로 이어지는지 여부",
            "지원 발표 → 지원 대상/시행 지침 확정 → 의약품·물류 운영 안정 확인",
            "집행이 확인되면 공급 차질 리스크가 완화되고, 미확인 시 관찰 상태가 유지될 수 있습니다",
        )
    if event_type == "investment_execution":
        return (
            "투자·증설 뉴스는 계획 발표보다 집행·계약 확정 여부가 핵심",
            "투자 발표 → 계약/집행 일정 확인 → 공급망·실적 기대 재평가",
            "집행이 지연되면 기대 프리미엄이 약화되고 관련 업종 반응이 둔화될 수 있습니다",
        )
    if event_type == "semi_execution":
        return (
            "AI/반도체 투자 기대가 가이던스에 반영되는지 여부",
            "투자 발표 → 수주/재고/가동률 지표 확인 → 실적 추정치 재조정",
            "지표가 확인되면 밸류체인 내 강·약세가 분리될 수 있습니다",
        )
    if event_type == "policy_execution_watch":
        return (
            "정책·정치 이슈의 실제 실행 강도와 일정이 핵심",
            "발언/회의 → 후속 공식 문서·시행 일정 확인 → 정책 체감도 반영",
            "일정과 범위가 구체화되면 영향이 커지고, 불명확하면 단기 이슈로 소멸될 수 있습니다",
        )
    if event_type == "geo_macro_spillover":
        return (
            "중동 긴장·정책 수위 변화가 리스크 프리미엄을 자극",
            "정책 불확실성 확대 → 유가·달러 변동성 확대 → 위험자산 선호 약화",
            f"{checkpoints} 변동이 동시에 확대되면 국내 비용·수급 부담이 커질 수 있습니다",
        )
    if event_type == "macro_transmission":
        return (
            f"{focus} 변동이 거시 민감 업종 심리를 자극",
            f"{focus} 변화 → {channel} 경로 전이 → 업종별 자금 흐름 차별화",
            f"{checkpoints} 동행 여부가 확인되면 방향 신뢰도가 올라감",
        )
    if event_type == "commodity_cost_pass_through":
        return (
            "원자재 가격 변동이 비용·물가 기대를 자극",
            "원자재 가격 변화 → 기업 비용·소비자 가격 기대 전이 → 업종별 마진 기대 재조정",
            f"{checkpoints} 동행 여부가 확인되면 가격 전이 압력의 신뢰도가 높아질 수 있습니다",
        )
    return (
        "핵심 이벤트가 기대 경로를 다시 흔들기 시작",
        "이벤트 발생 → 가격·수급 기대 재조정 → 관련 자산 변동성 반영",
        "동행 지표가 붙으면 단기 노이즈를 넘어 추세 신호로 이어질 수 있습니다",
    )


def build_fact_fallback(*, event_type: str, headline: str, focus: str = "") -> str:
    clean_headline = str(headline or "").strip()
    focus_label = str(focus or "").strip() or "핵심 변수"

    if event_type in {"geo_energy_supply_risk", "energy_supply_disruption"}:
        if clean_headline:
            return f"{clean_headline} 이슈로 공급·운송 리스크와 에너지 가격 급변 구간이 동시에 부각됐습니다."
        return "공급·운송 리스크와 에너지 가격 급변 구간이 동시에 부각됐습니다."
    if event_type == "macro_policy_stabilization":
        return "통화당국 발언 이후 환율·금리 변동성이 함께 흔들리며 가격 재조정 구간이 형성됐습니다."
    if event_type == "energy_policy_intervention":
        if clean_headline:
            return f"{clean_headline} 이슈로 정부·당국의 가격 개입 가능성과 업종 손익 재평가가 부각됐습니다."
        return "정부·당국의 에너지 가격 개입 가능성과 업종 손익 재평가가 부각됐습니다."
    if event_type == "regulatory_action":
        if clean_headline:
            return f"{clean_headline} 이슈로 규제·정책 조치와 적용 범위 쟁점이 부각됐습니다."
        return "규제·정책 조치와 적용 범위 쟁점이 부각됐습니다."
    if event_type == "healthcare_geo_support":
        if clean_headline:
            return f"{clean_headline} 이슈로 보건의료 지원 조치와 시행 범위가 동시에 부각됐습니다."
        return "보건의료 지원 조치와 시행 범위가 동시에 부각됐습니다."
    if event_type in {"investment_execution", "semi_execution"}:
        if clean_headline:
            return f"{clean_headline} 이슈로 투자 발표와 실제 집행 확인 포인트가 함께 부각됐습니다."
        return "투자 발표와 실제 집행 확인 포인트가 함께 부각됐습니다."
    if event_type in {"policy_execution_watch", "geo_macro_spillover"}:
        if clean_headline:
            return f"{clean_headline} 이슈로 정책·지정학 수위 변화와 시장 연결 축이 동시에 부각됐습니다."
        return "정책·지정학 수위 변화와 시장 연결 축이 동시에 부각됐습니다."
    if event_type == "commodity_cost_pass_through":
        if clean_headline:
            return f"{clean_headline} 이슈로 원자재 가격 변동과 비용 전이 압력이 부각됐습니다."
        return "원자재 가격 변동과 비용 전이 압력이 부각됐습니다."
    if event_type == "macro_transmission":
        if clean_headline:
            return f"{clean_headline} 이슈로 {focus_label} 변동과 전이 경로 점검 포인트가 부각됐습니다."
        return f"{focus_label} 변동과 전이 경로 점검 포인트가 부각됐습니다."
    if clean_headline:
        return f"{clean_headline} 이슈의 핵심 쟁점과 시장 연결 포인트가 부각됐습니다."
    return "핵심 사실은 기사 원문 기준으로 사건 축과 시장 연결 포인트가 정리됐습니다."


def build_conclusion_fallback(
    *,
    event_type: str,
    focus: str,
    channel: str,
    evidence_count: int,
) -> str:
    focus_label = str(focus or "").strip() or "핵심 변수"
    channel_label = str(channel or "").strip() or "전이 경로"

    if event_type == "macro_policy_stabilization":
        core = "핵심은 발언 자체보다 원/달러·국채금리 반응이 실제로 안정되는지입니다."
    elif event_type in {"geo_energy_supply_risk", "energy_supply_disruption"}:
        core = "핵심은 유가 숫자보다 수입단가·원가 부담이 업종별로 실제 전이되는지입니다."
    elif event_type == "energy_policy_intervention":
        core = "핵심은 정책 예고보다 실행 강도와 정유 마진·물가 반응이 어떻게 갈리는지입니다."
    elif event_type == "regulatory_action":
        core = "핵심은 규제 문구보다 시행 일정·적용 범위가 실적 경로를 어떻게 바꾸는지입니다."
    elif event_type == "commodity_cost_pass_through":
        core = "핵심은 원자재 가격이 기대 인플레·마진 경로로 실제 전이되는지입니다."
    elif event_type in {"investment_execution", "semi_execution"}:
        core = "핵심은 발표 자체보다 계약·집행 데이터가 후속으로 확인되는지입니다."
    elif event_type == "healthcare_geo_support":
        core = "핵심은 지원 발표보다 시행 지침과 실제 공급 안정으로 이어지는지입니다."
    elif event_type in {"geo_macro_spillover", "policy_execution_watch"}:
        core = "핵심은 헤드라인보다 정책 수위와 시장 변수 반응이 동시에 확대되는지입니다."
    elif event_type == "macro_transmission":
        core = f"핵심은 {focus_label}의 단일 수치보다 {channel_label}로의 실제 전이입니다."
    else:
        core = "핵심은 단정적 해석보다 확정 근거와 가격 반응의 일치 여부입니다."

    if int(evidence_count or 0) < 2:
        return f"현재 상태: 관찰 유지. 결국 {core}"
    return f"결국 {core}"


def compact_causal_for_display(
    *,
    cause: str,
    path: str,
    impact: str,
) -> Tuple[str, str, str]:
    def _clean(text: str) -> str:
        return re.sub(r"\s+", " ", str(text or "").strip().rstrip(" .,:;"))

    def _trim_phrase(text: str, limit: int) -> str:
        txt = _clean(text)
        if not txt:
            return txt
        # Keep the leading semantic chunk to improve scan readability.
        parts = re.split(r"\s*(?:,|;| 그리고 | 또한 | 이며 | 이고 | 하며 | 하거나 | 할 수 | 가능성)\s*", txt, maxsplit=1)
        head = parts[0].strip() if parts else txt
        if len(head) >= 10:
            txt = head
        return txt[:limit].rstrip(" .,:;")

    clean_cause = _trim_phrase(cause, 42)
    clean_impact = _trim_phrase(impact, 52)

    raw_path = _clean(path).replace("->", "→")
    path_parts = [p.strip() for p in raw_path.split("→") if p.strip()]
    if len(path_parts) >= 4:
        keep = [0, 1, len(path_parts) - 1]
    elif len(path_parts) == 3:
        keep = [0, 1, 2]
    elif len(path_parts) == 2:
        keep = [0, 1]
    else:
        keep = [0] if path_parts else []
    compact_parts = []
    for idx in keep:
        part = _trim_phrase(path_parts[idx], 24)
        if part and (not compact_parts or compact_parts[-1] != part):
            compact_parts.append(part)
    clean_path = " → ".join(compact_parts) if compact_parts else _trim_phrase(raw_path, 56)
    clean_path = clean_path[:56].rstrip(" .,:;")

    return clean_cause, clean_path, clean_impact
