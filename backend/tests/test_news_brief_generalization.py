import sys
from pathlib import Path

backend_path = Path(__file__).parent.parent
sys.path.append(str(backend_path))

from polymath.news_brief_generalization import (
    FACT_INTERPRETIVE_TOKENS,
    FACT_OPERATOR_TOKENS,
    build_causal_triplet,
    build_conclusion_fallback,
    build_fact_fallback,
    classify_event_type,
)


def test_classify_event_type_energy_supply_disruption_without_named_entity():
    event_type = classify_event_type(
        axis="energy",
        topic="에너지",
        signal_blob="수에즈 운하 통항 차질 우려와 해상 운송 리스크 확대",
        factual_blob="국제유가 급등 원유 공급 차질 우려",
        healthcare_geo=False,
        investment_non_macro=False,
        geo_macro_allowed=True,
    )
    assert event_type in {"energy_supply_disruption", "geo_energy_supply_risk"}


def test_classify_event_type_macro_policy_stabilization_without_hardcoded_institution():
    event_type = classify_event_type(
        axis="fx",
        topic="환율",
        signal_blob="통화당국 시장안정 발언 이후 외환 변동성 완화 기대",
        factual_blob="원/달러 금리 국채 동행 약화",
        healthcare_geo=False,
        investment_non_macro=False,
        geo_macro_allowed=True,
    )
    assert event_type == "macro_policy_stabilization"


def test_build_causal_triplet_macro_policy_template():
    cause, path, impact = build_causal_triplet(
        event_type="macro_policy_stabilization",
        focus="환율·달러",
        channel="수입단가와 외국인 수급",
        checkpoints="원/달러·달러인덱스·외국인 수급",
    )
    assert "중앙은행·통화당국" in cause
    assert "정책 커뮤니케이션" in path
    assert "원/달러와 국채금리" in impact


def test_fact_token_registries_contain_guard_tokens():
    assert "공식 수치" in FACT_OPERATOR_TOKENS
    assert "충격" in FACT_INTERPRETIVE_TOKENS


def test_build_fact_fallback_macro_policy_avoids_operator_wording():
    line = build_fact_fallback(
        event_type="macro_policy_stabilization",
        headline="통화당국 시장안정 발언",
        focus="환율·금리",
    )
    assert "확인" not in line
    assert "필요" not in line
    assert ("변동성" in line) or ("부각" in line)


def test_build_fact_fallback_energy_disruption_stays_generalized():
    line = build_fact_fallback(
        event_type="energy_supply_disruption",
        headline="해상 운송 차질 우려",
        focus="유가",
    )
    assert "공급·운송 리스크" in line
    assert ("급변 구간" in line) or ("부각" in line)


def test_classify_event_type_energy_policy_intervention():
    event_type = classify_event_type(
        axis="policy",
        topic="정책/지정학",
        signal_blob="정부가 정유업계 소환 후 가격상한제 예고",
        factual_blob="유가 급등과 물가 부담 대응을 위한 정책 개입 시그널",
        healthcare_geo=False,
        investment_non_macro=False,
        geo_macro_allowed=True,
    )
    assert event_type == "energy_policy_intervention"


def test_build_causal_triplet_energy_policy_intervention_template():
    cause, path, impact = build_causal_triplet(
        event_type="energy_policy_intervention",
        focus="유가",
        channel="원가와 물가 기대",
        checkpoints="WTI/브렌트·정제마진",
    )
    assert "가격 개입 시그널" in cause
    assert "정책 예고·소집" in path
    assert "정유 마진" in impact


def test_build_conclusion_fallback_energy_policy_intervention():
    line = build_conclusion_fallback(
        event_type="energy_policy_intervention",
        focus="유가",
        channel="원가와 물가 기대",
        evidence_count=3,
    )
    assert line.startswith("결국")
    assert "정책 예고보다 실행 강도" in line


def test_build_conclusion_fallback_watch_mode_includes_status():
    line = build_conclusion_fallback(
        event_type="commodity_cost_pass_through",
        focus="유가",
        channel="원가와 물가 기대",
        evidence_count=1,
    )
    assert line.startswith("현재 상태: 관찰 유지.")


def test_classify_event_type_handles_english_oil_terms():
    event_type = classify_event_type(
        axis="international",
        topic="일반",
        signal_blob="Oil shock headlines and stagflation fears",
        factual_blob="Brent and crude rebound with energy cost pressure",
        healthcare_geo=False,
        investment_non_macro=False,
        geo_macro_allowed=True,
    )
    assert event_type in {"commodity_cost_pass_through", "geo_energy_supply_risk", "energy_supply_disruption"}


def test_build_causal_triplet_generic_confirmation_avoids_verification_template_phrase():
    cause, path, impact = build_causal_triplet(
        event_type="generic_confirmation",
        focus="핵심 변수",
        channel="전이 경로",
        checkpoints="체크포인트",
    )
    joined = f"{cause} {path} {impact}"
    assert "초기 보도 → 후속 공식 자료 확인 → 시장 반응 검증" not in joined
    assert "가격·수급 기대 재조정" in joined
