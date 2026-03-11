import json
import sys
import re
from pathlib import Path


backend_path = Path(__file__).parent.parent
sys.path.append(str(backend_path))

import api.polymathpro_router as pr


def _mk_card(
    *,
    headline: str,
    category: str,
    topic: str,
    evidence_count: int,
    trusted_outlet_count: int,
    final_score: int,
    impact_score: int,
    density_score: int = 70,
    general_relevance: int = 4,
    priority_story: bool = False,
) -> dict:
    what = f"{headline} 관련 사실이 확인됐습니다."
    return {
        "headline": headline,
        "summary": what,
        "what_happened": what,
        "facts": [f"{headline} 1차 사실", f"{headline} 2차 사실"],
        "why_important": "원인과 경로가 시장 가격 형성에 직접 연결되는지 확인이 필요합니다.",
        "insight": "후속 지표를 점검해야 합니다.",
        "cause": "핵심 수급/정책 변화가 관측됐습니다.",
        "pathway": "환율과 원가, 수요 기대 경로로 전이됩니다.",
        "result": "관련 업종 밸류에이션 재평가 가능성이 있습니다.",
        "category": category,
        "topic": topic,
        "region": "GLOBAL",
        "theme_tags": ["에너지"] if "유가" in headline else (["반도체AI"] if "반도체" in headline else ["환율"]),
        "priority_story": priority_story,
        "general_relevance": general_relevance,
        "final_score": final_score,
        "impact_score": impact_score,
        "density_score": density_score,
        "evidence_count": evidence_count,
        "trusted_outlet_count": trusted_outlet_count,
        "evidence_ids": [1, 2][: max(1, evidence_count)],
        "confidence": "high" if evidence_count >= 2 else "medium",
        "specificity_score": 60,
        "generic_penalty": 12,
        "cause_confidence_score": 60,
        "impact_reliability_score": 60,
    }


def test_noise_story_filters_tourist_repatriation_without_market_signal():
    assert pr._is_general_news_noise_story(
        title="정부, 중동 체류 관광객 귀국편 확보 지원",
        summary="전세기 운영과 귀환 수송 계획을 발표했다.",
        topic="정책/지정학",
        category="정치",
        outlet="연합뉴스",
        theme_tags=["외교안보"],
    )


def test_tourist_story_with_market_signal_is_not_auto_noise():
    assert not pr._is_general_news_noise_story(
        title="항공사 귀국편 확대에 유가·운임 변동성 주목",
        summary="항공주 실적과 연료비 원가 민감도가 동시에 점검되고 있다.",
        topic="에너지",
        category="경제",
        outlet="Reuters",
        theme_tags=["에너지"],
    )


def test_noise_story_filters_tourist_repatriation_headline_without_market_terms():
    assert pr._is_general_news_noise_story(
        title="두바이 고립 관광객들 귀국길…내일 전세기도 추진",
        summary="두바이 고립 관광객 30여명 입국, 귀국 행렬이 이어졌다.",
        topic="정책/지정학",
        category="국제",
        outlet="연합뉴스",
        theme_tags=["외교안보"],
    )


def test_noise_story_filters_civil_service_exam_attendance_news():
    assert pr._is_general_news_noise_story(
        title="올해 국가공무원 5급·외교관 1차 시험 응시율 67.8%",
        summary="국가공무원 5급 공채와 외교관 후보자 1차 시험 응시율을 발표했다.",
        topic="정책/지정학",
        category="정치",
        outlet="연합뉴스",
        theme_tags=["정책"],
    )


def test_final_card_rank_penalizes_weak_single_evidence():
    weak = _mk_card(
        headline="유가 급등 우려 기사",
        category="경제",
        topic="에너지",
        evidence_count=1,
        trusted_outlet_count=0,
        final_score=92,
        impact_score=92,
        priority_story=True,
    )
    strong = _mk_card(
        headline="반도체 수급 확인 기사",
        category="과학/기술",
        topic="기술/반도체",
        evidence_count=2,
        trusted_outlet_count=1,
        final_score=72,
        impact_score=70,
        priority_story=False,
    )
    assert pr._final_card_rank(strong) > pr._final_card_rank(weak)


def test_rebalance_reduces_axis_bias_and_expands_category():
    selected = [
        _mk_card(headline="국제 유가 급등 1", category="경제", topic="에너지", evidence_count=2, trusted_outlet_count=1, final_score=90, impact_score=88),
        _mk_card(headline="국제 유가 급등 2", category="국제", topic="에너지", evidence_count=2, trusted_outlet_count=1, final_score=89, impact_score=87),
        _mk_card(headline="국제 유가 급등 3", category="경제", topic="에너지", evidence_count=2, trusted_outlet_count=1, final_score=88, impact_score=86),
        _mk_card(headline="국제 유가 급등 4", category="국제", topic="에너지", evidence_count=2, trusted_outlet_count=1, final_score=87, impact_score=85),
        _mk_card(headline="원달러 환율 변동", category="경제", topic="환율", evidence_count=2, trusted_outlet_count=1, final_score=84, impact_score=80),
        _mk_card(headline="미 국채 금리 상승", category="국제", topic="금리/채권", evidence_count=2, trusted_outlet_count=1, final_score=83, impact_score=79),
    ]
    candidate_pool = selected + [
        _mk_card(headline="반도체 수요 회복 신호", category="과학/기술", topic="기술/반도체", evidence_count=2, trusted_outlet_count=1, final_score=78, impact_score=76),
        _mk_card(headline="사회 인프라 복구 일정", category="사회", topic="정책/지정학", evidence_count=2, trusted_outlet_count=1, final_score=74, impact_score=68),
    ]

    out, stats = pr._rebalance_final_news_cards(
        selected,
        candidate_pool,
        max_cards=6,
        axis_cap=2,
        target_categories=["과학/기술"],
    )

    energy_count = sum(1 for c in out if pr._story_event_axis(c) == "energy")
    categories = {str(c.get("category", "")) for c in out}
    assert energy_count <= 2
    assert "과학/기술" in categories
    assert int(stats.get("axis_replaced", 0)) >= 1
    assert int(stats.get("axis_replaced", 0)) + int(stats.get("category_replaced", 0)) >= 1


def test_rebalance_force_target_replace_prioritizes_watch_categories():
    selected = [
        _mk_card(headline="원달러 변동성 확대", category="경제", topic="환율", evidence_count=2, trusted_outlet_count=1, final_score=84, impact_score=78),
        _mk_card(headline="정부 정책 점검 회의", category="정치", topic="정책/지정학", evidence_count=2, trusted_outlet_count=1, final_score=82, impact_score=74),
    ]
    pool = selected + [
        _mk_card(headline="중동 긴장 고조로 유가 급등", category="국제", topic="에너지", evidence_count=2, trusted_outlet_count=1, final_score=88, impact_score=82),
        _mk_card(headline="중국 AI 반도체 ETF 코스피 상장", category="과학/기술", topic="기술/반도체", evidence_count=2, trusted_outlet_count=1, final_score=86, impact_score=80),
    ]

    out, stats = pr._rebalance_final_news_cards(
        selected,
        pool,
        max_cards=2,
        axis_cap=0,
        target_categories=["국제", "과학/기술", "경제", "정치"],
        force_target_replace=True,
    )
    cats = {str(c.get("category") or "").strip() for c in out}
    assert {"국제", "과학/기술"}.issubset(cats)
    assert int(stats.get("category_replaced", 0) or 0) >= 1


def test_story_entity_tokens_drop_generic_english_noise():
    tokens = pr._story_entity_tokens("Korean chipmakers signal higher risks amid inflation", limit=6)
    lowers = {str(t).lower() for t in tokens}
    assert "korean" not in lowers
    assert "chipmakers" not in lowers
    assert "signal" not in lowers
    assert "inflation" not in lowers


def test_blocked_news_card_filters_schedule_and_local_promo():
    schedule_card = _mk_card(
        headline="오늘 글로벌 경제지표와 일정",
        category="국제",
        topic="일반",
        evidence_count=2,
        trusted_outlet_count=1,
        final_score=65,
        impact_score=42,
    )
    promo_card = _mk_card(
        headline="울산 기업·기관 지역상품권 구매 확약서 전달",
        category="국제",
        topic="일반",
        evidence_count=3,
        trusted_outlet_count=1,
        final_score=66,
        impact_score=40,
    )
    assert pr._is_blocked_news_card(schedule_card)
    assert pr._is_blocked_news_card(promo_card)


def test_blocked_news_card_filters_disaster_recovery_story():
    disaster_card = _mk_card(
        headline="제주항공 참사 잔해서 희생자 추정 유해 또 발견",
        category="국제",
        topic="일반",
        evidence_count=2,
        trusted_outlet_count=1,
        final_score=66,
        impact_score=41,
    )
    disaster_card["what_happened"] = "현장에서 유해 수습과 신원 확인 작업이 이어지고 있다."
    assert pr._is_blocked_news_card(disaster_card)


def test_skip_card_in_final_mix_rejects_weak_single_evidence():
    weak = _mk_card(
        headline="단일 출처 일반 이슈",
        category="국제",
        topic="일반",
        evidence_count=1,
        trusted_outlet_count=0,
        final_score=62,
        impact_score=50,
        general_relevance=4,
    )
    trusted = _mk_card(
        headline="단일 출처지만 신뢰 출처 이슈",
        category="국제",
        topic="일반",
        evidence_count=1,
        trusted_outlet_count=1,
        final_score=62,
        impact_score=50,
        general_relevance=4,
    )
    assert pr._skip_card_in_final_mix(weak) is True
    assert pr._skip_card_in_final_mix(trusted) is False


def test_cards_too_similar_does_not_merge_distinct_same_axis_events():
    card_a = _mk_card(
        headline="미국, 이란 핵시설 공습 가능성 검토",
        category="국제",
        topic="정책/지정학",
        evidence_count=2,
        trusted_outlet_count=1,
        final_score=86,
        impact_score=78,
    )
    card_b = _mk_card(
        headline="이스라엘, 레바논 접경지 교전 확산",
        category="국제",
        topic="정책/지정학",
        evidence_count=2,
        trusted_outlet_count=1,
        final_score=84,
        impact_score=76,
    )
    assert pr._cards_too_similar(card_a, card_b) is False


def test_merge_final_cards_relaxed_minimum_can_fill_observe_card():
    core = _mk_card(
        headline="미국 오늘 밤 대이란 최대규모 폭격 작전",
        category="국제",
        topic="정책/지정학",
        evidence_count=2,
        trusted_outlet_count=1,
        final_score=90,
        impact_score=84,
    )
    weak = _mk_card(
        headline="지역 생활 SOC 공청회 개최",
        category="사회",
        topic="일반",
        evidence_count=2,
        trusted_outlet_count=1,
        final_score=69,
        impact_score=55,
        general_relevance=2,
        priority_story=False,
    )
    weak["theme_tags"] = ["정책"]
    weak["what_happened"] = "지역 생활 SOC 공청회가 열렸고 후속 추진 일정이 논의됐습니다."
    weak["summary"] = weak["what_happened"]
    weak["facts"] = [weak["what_happened"]]

    assert pr._skip_card_in_final_mix(weak) is True
    assert pr._allow_card_for_minimum_display(weak) is True

    strict = pr._merge_final_news_cards([core], [weak], max_cards=4, stats={})
    relaxed = pr._merge_final_news_cards([core], [weak], max_cards=4, stats={}, allow_relaxed_minimum=True)

    assert len(strict) == 1
    assert len(relaxed) == 2


def test_structured_summary_contains_fixed_beginner_template():
    cards = [
        _mk_card(headline="브렌트유 급등과 환율 압력", category="경제", topic="에너지", evidence_count=2, trusted_outlet_count=1, final_score=86, impact_score=76),
        _mk_card(headline="미국 장기금리 상승과 달러 강세", category="국제", topic="금리/채권", evidence_count=2, trusted_outlet_count=1, final_score=84, impact_score=74),
        _mk_card(headline="HBM 수요와 반도체 공급 조정", category="과학/기술", topic="기술/반도체", evidence_count=2, trusted_outlet_count=1, final_score=82, impact_score=72),
    ]
    payload = pr._build_structured_news_summary_payload(
        today_kst="2026-03-06",
        final_cards=cards,
        covered_categories=["경제", "국제", "과학/기술"],
        covered_themes=["에너지", "환율", "반도체AI"],
        missing_categories=["정치", "사회", "문화/예술"],
    )
    text = str(payload.get("text") or "")
    assert "## 오늘 3줄 요약" in text
    assert re.search(r"## 핵심 뉴스 [2-4]건", text)
    assert "## 오늘 액션 3개" in text
    assert ("브렌트유" in text) or ("장기금리" in text) or ("HBM" in text)


def test_structured_summary_scopes_watch_candidates_to_selected_event_ids():
    card_a = _mk_card(
        headline="중동 분쟁발 기름값 쇼크",
        category="국제",
        topic="에너지",
        evidence_count=2,
        trusted_outlet_count=1,
        final_score=86,
        impact_score=77,
    )
    card_b = _mk_card(
        headline="삼성, 상반기 공채 오늘부터 시작",
        category="경제",
        topic="기업",
        evidence_count=3,
        trusted_outlet_count=1,
        final_score=84,
        impact_score=70,
    )
    event_a = pr._ensure_news_card_event_id(card_a)
    pr._ensure_news_card_event_id(card_b)

    payload = pr._build_structured_news_summary_payload(
        today_kst="2026-03-10",
        final_cards=[card_a],
        covered_categories=["국제"],
        covered_themes=["에너지"],
        missing_categories=["경제", "정치", "사회", "문화/예술", "과학/기술"],
        selection_contract={
            "semantic_core_cards": 0,
            "selected_event_ids": [event_a],
            "watch_candidates": [card_b],
            "enforce_binding": True,
        },
    )
    items = payload.get("items") if isinstance(payload.get("items"), list) else []
    headlines = {str(x.get("headline") or "").strip() for x in items if isinstance(x, dict)}
    assert "중동 분쟁발 기름값 쇼크" in headlines
    assert "삼성, 상반기 공채 오늘부터 시작" not in headlines
    qm = payload.get("quality_metrics") if isinstance(payload.get("quality_metrics"), dict) else {}
    assert int(qm.get("binding_mismatch_count", 0) or 0) >= 1


def test_structured_summary_rejects_entity_binding_mismatch_in_non_macro_card():
    bad = _mk_card(
        headline="삼성, 상반기 공채 오늘부터 시작",
        category="경제",
        topic="기업",
        evidence_count=3,
        trusted_outlet_count=1,
        final_score=86,
        impact_score=75,
    )
    bad["what_happened"] = "SK하이닉스가 상반기 신입사원 채용을 시작했다."
    bad["summary"] = bad["what_happened"]
    bad["facts"] = [bad["what_happened"]]
    bad["why_important"] = "SK하이닉스 채용 확대가 인건비와 인재 쏠림 경로에 영향을 줄 수 있습니다."

    good = _mk_card(
        headline="중동 분쟁발 기름값 쇼크",
        category="국제",
        topic="에너지",
        evidence_count=2,
        trusted_outlet_count=1,
        final_score=84,
        impact_score=73,
    )
    event_bad = pr._ensure_news_card_event_id(bad)
    event_good = pr._ensure_news_card_event_id(good)

    payload = pr._build_structured_news_summary_payload(
        today_kst="2026-03-10",
        final_cards=[bad, good],
        covered_categories=["경제", "국제"],
        covered_themes=["에너지"],
        missing_categories=["정치", "사회", "문화/예술", "과학/기술"],
        selection_contract={
            "semantic_core_cards": 1,
            "selected_event_ids": [event_bad, event_good],
            "enforce_binding": True,
        },
    )
    items = payload.get("items") if isinstance(payload.get("items"), list) else []
    headlines = {str(x.get("headline") or "").strip() for x in items if isinstance(x, dict)}
    assert "삼성, 상반기 공채 오늘부터 시작" not in headlines
    assert "중동 분쟁발 기름값 쇼크" in headlines
    qm = payload.get("quality_metrics") if isinstance(payload.get("quality_metrics"), dict) else {}
    assert int(qm.get("entity_alignment_fail_count", 0) or 0) >= 1


def test_binding_contract_hard_gate_switches_to_fail_closed_when_contract_kpis_fail():
    old_enforce = pr._enforce_news_brief_contract
    try:
        def _low_contract(items):
            out = []
            for row in items:
                item = dict(row)
                item["idea_status"] = "core"
                item["causal_chain_contract"] = {
                    "cause": str(item.get("why_important") or ""),
                    "pathway": str(item.get("market_impact") or ""),
                    "impact_target": str(item.get("conclusion") or ""),
                    "checkpoint": str(item.get("checkpoint") or ""),
                    "mechanism_present": 0,
                    "valid": 0,
                }
                item["causal_slot_evidence_ids"] = {"cause": [], "pathway": [], "impact_target": [], "checkpoint": []}
                out.append(item)
            return out, {
                "chain_valid_ratio": 0.0,
                "typed_sentence_ratio": 0.0,
                "watch_ratio": 0.0,
                "low_confidence_ratio": 1.0,
                "rewritten_slots": 0,
            }

        pr._enforce_news_brief_contract = _low_contract
        card = _mk_card(
            headline="중동 분쟁발 기름값 쇼크",
            category="국제",
            topic="에너지",
            evidence_count=3,
            trusted_outlet_count=1,
            final_score=88,
            impact_score=79,
        )
        event_id = pr._ensure_news_card_event_id(card)
        payload = pr._build_structured_news_summary_payload(
            today_kst="2026-03-10",
            final_cards=[card],
            covered_categories=["국제"],
            covered_themes=["에너지"],
            missing_categories=["경제", "정치", "사회", "문화/예술", "과학/기술"],
            selection_contract={
                "semantic_core_cards": 1,
                "selected_event_ids": [event_id],
                "enforce_binding": True,
            },
        )
        text = str(payload.get("text") or "")
        assert "## 자동 브리핑 제한" in text
        qm = payload.get("quality_metrics") if isinstance(payload.get("quality_metrics"), dict) else {}
        assert int(qm.get("binding_gate_failed", 0) or 0) == 1
        assert str(qm.get("output_mode") or "") == "fail_closed"
        reasons = qm.get("binding_fail_reasons") if isinstance(qm.get("binding_fail_reasons"), list) else []
        assert "contract_chain_valid_low" in reasons
        assert "contract_typed_sentence_low" in reasons
    finally:
        pr._enforce_news_brief_contract = old_enforce


def test_structured_summary_blocks_macro_why_when_card_is_not_macro_context():
    card = _mk_card(
        headline="일본 2차 대미투자 윤곽… 원전·구리정련·디스플레이 유력",
        category="경제",
        topic="정책/지정학",
        evidence_count=2,
        trusted_outlet_count=1,
        final_score=86,
        impact_score=76,
    )
    card["what_happened"] = "일본 대미 투자 2차 프로젝트로 원전·구리정련·디스플레이가 거론됐다."
    card["summary"] = card["what_happened"]
    card["facts"] = [card["what_happened"]]
    card["why_important"] = "미국 금리와 달러가 같이 오를 때 원화가 약해지는 건 금리차 때문에 달러 자산 선호가 강해지고, 위험회피가 겹치면 외국인 자금도 같은 방향으로 움직이기 쉽기 때문입니다."

    payload = pr._build_structured_news_summary_payload(
        today_kst="2026-03-07",
        final_cards=[card],
        covered_categories=["경제"],
        covered_themes=["공급망·통상"],
        missing_categories=["정치", "사회", "문화/예술", "과학/기술", "국제"],
    )
    text = str(payload.get("text") or "")
    assert "미국 금리와 달러가 같이 오를 때 원화가 약해지는 건" not in text


def test_structured_summary_blocks_numeric_stub_why_line():
    card = _mk_card(
        headline="서울 기름값 2천 원 목전… 내주도 상승 예상",
        category="국제",
        topic="에너지",
        evidence_count=2,
        trusted_outlet_count=1,
        final_score=83,
        impact_score=73,
    )
    card["what_happened"] = "서울 주유소 평균 가격이 상승 추세를 이어갔다."
    card["summary"] = card["what_happened"]
    card["facts"] = [card["what_happened"]]
    card["why_important"] = "881원, 9원."

    payload = pr._build_structured_news_summary_payload(
        today_kst="2026-03-07",
        final_cards=[card],
        covered_categories=["국제"],
        covered_themes=["에너지"],
        missing_categories=["경제", "정치", "사회", "문화/예술", "과학/기술"],
    )
    items = payload.get("items") if isinstance(payload.get("items"), list) else []
    assert items
    why_line = str(items[0].get("why_important") or "")
    assert why_line != "881원, 9원."
    assert not re.fullmatch(r"[\d\.,%\s원달러엔¥$~\-·:]+", why_line)


def test_structured_summary_blocks_macro_why_for_investment_headline_even_with_fx_topic():
    card = _mk_card(
        headline="일본 2차 대미투자 윤곽… 원전·구리정련·디스플레이 유력",
        category="경제",
        topic="환율",
        evidence_count=2,
        trusted_outlet_count=1,
        final_score=85,
        impact_score=75,
    )
    card["what_happened"] = "일본의 대미 투자 2차 프로젝트 윤곽이 공개됐다."
    card["summary"] = card["what_happened"]
    card["facts"] = [card["what_happened"]]
    card["why_important"] = "미국 금리와 달러가 같이 오를 때 원화가 약해지는 건 금리차 때문에 달러 자산 선호가 강해지기 때문입니다."

    payload = pr._build_structured_news_summary_payload(
        today_kst="2026-03-07",
        final_cards=[card],
        covered_categories=["경제"],
        covered_themes=["공급망·통상"],
        missing_categories=["정치", "사회", "문화/예술", "과학/기술", "국제"],
    )
    items = payload.get("items") if isinstance(payload.get("items"), list) else []
    assert items
    why_line = str(items[0].get("why_important") or "")
    checkpoint = str(items[0].get("checkpoint") or "")
    conclusion = str(items[0].get("conclusion") or "")
    assert "미국 금리와 달러가 같이 오를 때" not in why_line
    assert "투자·증설 뉴스" in why_line
    assert "집행 일정" in checkpoint
    assert "금리" not in conclusion
    assert "달러" not in conclusion


def test_structured_summary_blocks_macro_path_for_local_politics_card():
    card = _mk_card(
        headline="부산 찾은 한동훈, 전재수 부산시장 출마설에 제1야당이 역할 못해서",
        category="정치",
        topic="정책/지정학",
        evidence_count=2,
        trusted_outlet_count=1,
        final_score=82,
        impact_score=70,
    )
    card["what_happened"] = "부산시장 선거를 둘러싼 정치권 발언이 이어졌고, 당내 전략 논의가 진행됐다."
    card["summary"] = card["what_happened"]
    card["facts"] = [card["what_happened"]]
    card["why_important"] = "지정학 리스크가 커지면 유가와 달러가 동시에 오르며 위험회피 심리가 확산될 수 있습니다."

    payload = pr._build_structured_news_summary_payload(
        today_kst="2026-03-07",
        final_cards=[card],
        covered_categories=["정치"],
        covered_themes=["정책"],
        missing_categories=["경제", "국제", "사회", "문화/예술", "과학/기술"],
    )
    items = payload.get("items") if isinstance(payload.get("items"), list) else []
    assert items
    why_line = str(items[0].get("why_important") or "")
    checkpoint = str(items[0].get("checkpoint") or "")
    conclusion = str(items[0].get("conclusion") or "")
    assert "유가" not in why_line and "달러" not in why_line
    assert "유가" not in checkpoint and "달러" not in checkpoint
    assert "유가" not in conclusion and "달러" not in conclusion


def test_structured_summary_keeps_macro_path_when_macro_evidence_exists():
    card = _mk_card(
        headline="미국, 이란 공습 검토…브렌트유 급등·원달러 상승",
        category="국제",
        topic="정책/지정학",
        evidence_count=2,
        trusted_outlet_count=1,
        final_score=88,
        impact_score=79,
    )
    card["what_happened"] = "미국·이란 긴장 고조 보도 이후 브렌트유와 원달러가 동반 상승했다."
    card["summary"] = card["what_happened"]
    card["facts"] = [card["what_happened"]]
    card["why_important"] = "긴장 고조가 이어지면 유가와 달러가 동시에 반응하며 위험회피 심리가 강화될 수 있습니다."

    payload = pr._build_structured_news_summary_payload(
        today_kst="2026-03-07",
        final_cards=[card],
        covered_categories=["국제"],
        covered_themes=["외교안보", "에너지"],
        missing_categories=["경제", "정치", "사회", "문화/예술", "과학/기술"],
    )
    items = payload.get("items") if isinstance(payload.get("items"), list) else []
    assert items
    combined = " ".join(
        [
            str(items[0].get("why_important") or ""),
            str(items[0].get("checkpoint") or ""),
            str(items[0].get("conclusion") or ""),
        ]
    )
    assert ("유가" in combined) or ("달러" in combined) or ("원달러" in combined)


def test_causal_triplet_generalizes_energy_supply_disruption_without_specific_keyword():
    card = _mk_card(
        headline="수에즈 운하 통항 차질 우려에 국제유가 급등",
        category="국제",
        topic="에너지",
        evidence_count=2,
        trusted_outlet_count=1,
        final_score=86,
        impact_score=76,
    )
    card["what_happened"] = "해상 운송 리스크와 공급 차질 우려가 확대되며 국제유가가 급등했다."
    card["summary"] = card["what_happened"]
    card["facts"] = ["해상 운송 리스크 확대", "국제유가 급등"]

    payload = pr._build_structured_news_summary_payload(
        today_kst="2026-03-07",
        final_cards=[card],
        covered_categories=["국제"],
        covered_themes=["에너지", "외교안보"],
        missing_categories=["경제", "정치", "사회", "문화/예술", "과학/기술"],
    )
    items = payload.get("items") if isinstance(payload.get("items"), list) else []
    assert items
    why_line = str(items[0].get("why_important") or "")
    assert "지정학적 공급·운송 차질 우려" in why_line
    assert "해상 운송 리스크 확대" in why_line
    assert "호르무즈" not in why_line


def test_causal_triplet_generalizes_macro_policy_without_specific_institution_keyword():
    card = _mk_card(
        headline="통화당국 시장안정 발언에 원달러 변동성 완화 기대",
        category="경제",
        topic="환율",
        evidence_count=2,
        trusted_outlet_count=1,
        final_score=85,
        impact_score=75,
    )
    card["what_happened"] = "통화당국의 시장안정 발언 이후 환율과 채권 변동성 완화 기대가 형성됐다."
    card["summary"] = card["what_happened"]
    card["facts"] = ["통화당국 시장안정 발언", "원/달러 변동성 완화 기대"]

    payload = pr._build_structured_news_summary_payload(
        today_kst="2026-03-07",
        final_cards=[card],
        covered_categories=["경제"],
        covered_themes=["환율", "금리"],
        missing_categories=["국제", "정치", "사회", "문화/예술", "과학/기술"],
    )
    items = payload.get("items") if isinstance(payload.get("items"), list) else []
    assert items
    why_line = str(items[0].get("why_important") or "")
    assert "중앙은행·통화당국의 시장안정 시그널" in why_line
    assert "한은의 시장안정 시그널" not in why_line


def test_core_why_line_keeps_focus_and_causal_compact_format():
    card = _mk_card(
        headline="통화당국 시장안정 발언에 원달러 변동성 완화 기대",
        category="경제",
        topic="환율",
        evidence_count=3,
        trusted_outlet_count=1,
        final_score=85,
        impact_score=75,
    )
    card["what_happened"] = "통화당국의 시장안정 발언 이후 환율과 채권 변동성 완화 기대가 형성됐다."
    card["summary"] = card["what_happened"]
    card["facts"] = ["통화당국 시장안정 발언", "원/달러 변동성 완화 기대"]

    payload = pr._build_structured_news_summary_payload(
        today_kst="2026-03-07",
        final_cards=[card],
        covered_categories=["경제"],
        covered_themes=["환율", "금리"],
        missing_categories=["국제", "정치", "사회", "문화/예술", "과학/기술"],
    )
    items = payload.get("items") if isinstance(payload.get("items"), list) else []
    assert items
    why_line = str(items[0].get("why_important") or "")
    assert (
        ("핵심 축:" in why_line and "인과:" in why_line)
        or ("원인:" in why_line and "경로:" in why_line and "영향:" in why_line)
    )


def test_fact_line_rejects_generic_confirmation_phrase():
    card = _mk_card(
        headline="오일 쇼크 현실화되나… 스태그플레이션 우려 부상",
        category="국제",
        topic="에너지",
        evidence_count=3,
        trusted_outlet_count=1,
        final_score=86,
        impact_score=78,
    )
    card["what_happened"] = "오일 쇼크 현실화되나… 스태그플레이션 우려 부상 관련 사실이 확인됐습니다."
    card["summary"] = card["what_happened"]
    card["facts"] = ["오일 쇼크 현실화되나… 스태그플레이션 우려 부상 관련 사실이 확인됐습니다."]

    payload = pr._build_structured_news_summary_payload(
        today_kst="2026-03-07",
        final_cards=[card],
        covered_categories=["국제"],
        covered_themes=["에너지"],
        missing_categories=["경제", "정치", "사회", "문화/예술", "과학/기술"],
    )
    items = payload.get("items") if isinstance(payload.get("items"), list) else []
    assert items
    fact_line = str(items[0].get("fact") or "")
    assert "관련 사실이 확인" not in fact_line
    assert ("부각" in fact_line) or ("변동성" in fact_line) or ("급변" in fact_line)


def test_why_line_rewrites_generic_macro_template_to_causal_specific_line():
    card = _mk_card(
        headline="정부, 치솟는 유가에 정유업계 소환… 가격상한제 예고",
        category="정치",
        topic="정책/지정학",
        evidence_count=3,
        trusted_outlet_count=1,
        final_score=87,
        impact_score=80,
    )
    card["what_happened"] = "정부가 정유업계 소환과 가격상한제 예고를 내놨다."
    card["summary"] = card["what_happened"]
    card["facts"] = [card["what_happened"]]
    card["why_important"] = (
        "원인: 유가 변동이 거시 민감 업종 심리를 자극. "
        "경로: 유가 변화 → 원가와 물가 기대 경로 전이 → 업종별 자금 흐름 차별화. "
        "영향: WTI/브렌트·정제마진 동행 여부가 확인되면 방향 신뢰도가 올라감."
    )

    payload = pr._build_structured_news_summary_payload(
        today_kst="2026-03-09",
        final_cards=[card],
        covered_categories=["정치"],
        covered_themes=["에너지"],
        missing_categories=["경제", "국제", "사회", "문화/예술", "과학/기술"],
    )
    items = payload.get("items") if isinstance(payload.get("items"), list) else []
    assert items
    why_line = str(items[0].get("why_important") or "")
    compressed = re.sub(r"\s+", "", why_line.lower())
    assert "거시민감업종심리" not in compressed
    assert "업종별자금흐름차별화" not in compressed
    assert ("인과:" in why_line) or ("원인:" in why_line and "경로:" in why_line and "영향:" in why_line)


def test_structured_item_contains_route_and_slot_evidence_ids():
    card = _mk_card(
        headline="미국, 이란 공습 검토…브렌트유 급등·원달러 상승",
        category="국제",
        topic="정책/지정학",
        evidence_count=2,
        trusted_outlet_count=1,
        final_score=88,
        impact_score=79,
    )
    card["what_happened"] = "미국·이란 긴장 고조 보도 이후 브렌트유와 원달러가 동반 상승했다."
    card["summary"] = card["what_happened"]
    card["facts"] = [card["what_happened"]]

    payload = pr._build_structured_news_summary_payload(
        today_kst="2026-03-07",
        final_cards=[card],
        covered_categories=["국제"],
        covered_themes=["외교안보", "에너지"],
        missing_categories=["경제", "정치", "사회", "문화/예술", "과학/기술"],
    )
    items = payload.get("items") if isinstance(payload.get("items"), list) else []
    assert items
    route = items[0].get("causal_route") if isinstance(items[0].get("causal_route"), dict) else {}
    refs = items[0].get("causal_slot_evidence_ids") if isinstance(items[0].get("causal_slot_evidence_ids"), dict) else {}
    assert route.get("news_type") in {"지정학", "매크로", "정책", "산업", "기상", "로컬정치"}
    assert route.get("market_link") in {"direct", "indirect", "watch"}
    assert route.get("confidence") in {"high", "medium", "low"}
    assert isinstance(refs.get("cause"), list)
    assert isinstance(refs.get("pathway"), list)
    assert isinstance(refs.get("impact_target"), list)
    assert isinstance(refs.get("checkpoint"), list)
    assert any(len(refs.get(k) or []) >= 1 for k in ["cause", "pathway", "impact_target", "checkpoint"])


def test_strict_fallback_slots_keep_card_evidence_refs():
    card = _mk_card(
        headline="중동 제재 수위 추가 검토",
        category="정치",
        topic="정책/지정학",
        evidence_count=1,
        trusted_outlet_count=0,
        final_score=82,
        impact_score=72,
    )
    card["what_happened"] = ""
    card["summary"] = ""
    card["facts"] = []

    payload = pr._build_structured_news_summary_payload(
        today_kst="2026-03-10",
        final_cards=[card],
        covered_categories=["정치"],
        covered_themes=["외교안보"],
        missing_categories=["경제", "국제", "사회", "문화/예술", "과학/기술"],
    )
    items = payload.get("items") if isinstance(payload.get("items"), list) else []
    assert items
    refs = items[0].get("causal_slot_evidence_ids") if isinstance(items[0].get("causal_slot_evidence_ids"), dict) else {}
    assert all(len(refs.get(k) or []) >= 1 for k in ["cause", "pathway", "impact_target", "checkpoint"])


def test_structured_item_contains_fact_interpretation_hypothesis_contract():
    card = _mk_card(
        headline="미국, 이란 공습 검토…브렌트유 급등·원달러 상승",
        category="국제",
        topic="정책/지정학",
        evidence_count=2,
        trusted_outlet_count=1,
        final_score=88,
        impact_score=79,
    )
    card["what_happened"] = "미국·이란 긴장 고조 보도 이후 브렌트유와 원달러가 동반 상승했다."
    card["summary"] = card["what_happened"]
    card["facts"] = [card["what_happened"]]

    payload = pr._build_structured_news_summary_payload(
        today_kst="2026-03-07",
        final_cards=[card],
        covered_categories=["국제"],
        covered_themes=["외교안보", "에너지"],
        missing_categories=["경제", "정치", "사회", "문화/예술", "과학/기술"],
    )
    items = payload.get("items") if isinstance(payload.get("items"), list) else []
    assert items
    typed = items[0].get("typed_sentences") if isinstance(items[0].get("typed_sentences"), list) else []
    types = {str(row.get("type") or "") for row in typed if isinstance(row, dict)}
    assert "fact" in types
    assert "interpretation" in types
    assert "hypothesis" in types

    chain = items[0].get("causal_chain_contract") if isinstance(items[0].get("causal_chain_contract"), dict) else {}
    assert str(chain.get("cause") or "").strip()
    assert str(chain.get("pathway") or "").strip()
    assert str(chain.get("impact_target") or "").strip()
    assert str(chain.get("checkpoint") or "").strip()
    assert int(chain.get("valid", 0) or 0) in {0, 1}

    qm = payload.get("quality_metrics") if isinstance(payload.get("quality_metrics"), dict) else {}
    assert "contract_chain_valid_ratio" in qm
    assert "contract_typed_sentence_ratio" in qm


def test_core_item_downgrades_to_watch_when_contract_and_slot_are_weak():
    old_enforce = pr._enforce_news_brief_contract
    try:
        def _forced_watch(items):
            out = []
            for row in items:
                item = dict(row)
                item["idea_status"] = "watch"
                item["confidence_label"] = "low"
                item["causal_effective_score"] = 0.21
                item["causal_chain_contract"] = {
                    "cause": str(item.get("why_important") or ""),
                    "pathway": str(item.get("market_impact") or ""),
                    "impact_target": str(item.get("conclusion") or ""),
                    "checkpoint": str(item.get("checkpoint") or ""),
                    "mechanism_present": 0,
                    "valid": 0,
                }
                item["causal_slot_evidence_ids"] = {
                    "cause": [],
                    "pathway": [],
                    "impact_target": [],
                    "checkpoint": [],
                }
                out.append(item)
            return out, {
                "chain_valid_ratio": 0.0,
                "typed_sentence_ratio": 1.0,
                "watch_ratio": 1.0,
                "low_confidence_ratio": 1.0,
                "rewritten_slots": 0,
            }

        pr._enforce_news_brief_contract = _forced_watch

        top = _mk_card(
            headline="통화당국 시장안정 발언에 원달러 변동성 완화 기대",
            category="경제",
            topic="환율",
            evidence_count=3,
            trusted_outlet_count=1,
            final_score=92,
            impact_score=82,
        )
        top["what_happened"] = "통화당국 발언 이후 원/달러 변동성 완화 기대가 형성됐다."
        top["summary"] = top["what_happened"]
        top["facts"] = [top["what_happened"]]

        second = _mk_card(
            headline="해상 운송 차질 우려에 국제유가 급등",
            category="국제",
            topic="에너지",
            evidence_count=3,
            trusted_outlet_count=1,
            final_score=84,
            impact_score=78,
        )
        second["what_happened"] = "해상 운송 리스크가 확대되며 국제유가가 급등했다."
        second["summary"] = second["what_happened"]
        second["facts"] = [second["what_happened"]]

        payload = pr._build_structured_news_summary_payload(
            today_kst="2026-03-09",
            final_cards=[top, second],
            covered_categories=["경제", "국제"],
            covered_themes=["환율", "에너지"],
            missing_categories=["정치", "사회", "문화/예술", "과학/기술"],
        )
        core_items = payload.get("items") if isinstance(payload.get("items"), list) else []
        watch_items = payload.get("supplement_items") if isinstance(payload.get("supplement_items"), list) else []
        qm = payload.get("quality_metrics") if isinstance(payload.get("quality_metrics"), dict) else {}

        # One anchor core is kept for readability, others are downgraded to watch.
        assert len(core_items) == 1
        assert any(str(w.get("headline") or "") == "해상 운송 차질 우려에 국제유가 급등" for w in watch_items)
        assert int(qm.get("core_downgraded_to_watch_count", 0) or 0) >= 1
        assert int(qm.get("core_anchor_kept_count", 0) or 0) == 1
        assert "core_downgrade_base_slot_cov" in qm
        assert "core_downgrade_base_score_margin" in qm
        assert float(qm.get("core_downgrade_slot_cov_cutoff_effective", 0.0) or 0.0) >= 0.0
        assert float(qm.get("core_downgrade_score_cutoff_effective", 0.0) or 0.0) >= 0.0
        assert int(qm.get("core_downgrade_autotune_applied", 0) or 0) in {0, 1}
        assert str(qm.get("core_downgrade_autotune_source") or "")
        reason_counts = qm.get("core_downgrade_reason_counts") if isinstance(qm.get("core_downgrade_reason_counts"), dict) else {}
        assert int(reason_counts.get("contract_watch_status", 0) or 0) >= 1
    finally:
        pr._enforce_news_brief_contract = old_enforce


def test_structured_item_injects_card_level_evidence_ids_when_chain_empty():
    old_chain_builder = pr._build_news_causal_chain
    try:
        def _empty_chain(*, graph, sections):
            return {
                "cause": {"text": str(sections.get("why_important") or ""), "evidence_ids": []},
                "pathway": {"text": str(sections.get("market_impact") or ""), "evidence_ids": []},
                "impact_target": {"text": str(sections.get("conclusion") or ""), "evidence_ids": []},
                "checkpoint": {"text": str(sections.get("checkpoint") or ""), "evidence_ids": []},
            }

        pr._build_news_causal_chain = _empty_chain

        card = _mk_card(
            headline="부산 찾은 한동훈, 전재수 부산시장 출마설에 제1야당이 역할 못해서",
            category="정치",
            topic="정책/지정학",
            evidence_count=2,
            trusted_outlet_count=1,
            final_score=82,
            impact_score=70,
        )
        card["what_happened"] = "부산시장 선거를 둘러싼 정치권 발언이 이어졌다."
        card["summary"] = card["what_happened"]
        card["facts"] = [card["what_happened"]]

        payload = pr._build_structured_news_summary_payload(
            today_kst="2026-03-07",
            final_cards=[card],
            covered_categories=["정치"],
            covered_themes=["정책"],
            missing_categories=["경제", "국제", "사회", "문화/예술", "과학/기술"],
        )
        items = payload.get("items") if isinstance(payload.get("items"), list) else []
        assert items
        refs = items[0].get("causal_slot_evidence_ids") if isinstance(items[0].get("causal_slot_evidence_ids"), dict) else {}
        assert len(refs.get("cause") or []) >= 1
        assert len(refs.get("pathway") or []) >= 1
        assert len(refs.get("impact_target") or []) >= 1
        assert len(refs.get("checkpoint") or []) >= 1
        qm = payload.get("quality_metrics") if isinstance(payload.get("quality_metrics"), dict) else {}
        assert float(qm.get("causal_slot_reference_coverage", 0.0) or 0.0) > 0.0
    finally:
        pr._build_news_causal_chain = old_chain_builder


def test_causal_kpi_excludes_indirect_valid_chain_item():
    old_enforce = pr._enforce_news_brief_contract
    try:
        def _indirect_core(items):
            out = []
            for row in items:
                item = dict(row)
                item["idea_status"] = "core"
                item["confidence_label"] = "high"
                item["causal_gate_score"] = 0.18
                item["causal_effective_score"] = 0.18
                item["causal_macro_overreach"] = 1
                item["causal_route"] = {"market_link": "indirect", "confidence": "high"}
                item["causal_chain_contract"] = {
                    "cause": str(item.get("why_important") or ""),
                    "pathway": str(item.get("market_impact") or ""),
                    "impact_target": str(item.get("conclusion") or ""),
                    "checkpoint": str(item.get("checkpoint") or ""),
                    "mechanism_present": 1,
                    "valid": 1,
                }
                item["causal_slot_evidence_ids"] = {
                    "cause": [1],
                    "pathway": [1],
                    "impact_target": [1],
                    "checkpoint": [1],
                }
                out.append(item)
            return out, {
                "chain_valid_ratio": 1.0,
                "typed_sentence_ratio": 1.0,
                "watch_ratio": 0.0,
                "low_confidence_ratio": 0.0,
                "rewritten_slots": 0,
            }

        pr._enforce_news_brief_contract = _indirect_core

        card = _mk_card(
            headline="대외 지정학 변수에 원자재 변동성 확대",
            category="국제",
            topic="에너지",
            evidence_count=2,
            trusted_outlet_count=1,
            final_score=85,
            impact_score=76,
        )
        card["what_happened"] = "대외 리스크 확대로 원자재 가격과 환율 변동성이 동시에 확대됐다."
        card["summary"] = card["what_happened"]
        card["facts"] = [card["what_happened"]]

        payload = pr._build_structured_news_summary_payload(
            today_kst="2026-03-10",
            final_cards=[card],
            covered_categories=["국제"],
            covered_themes=["에너지", "환율"],
            missing_categories=["경제", "정치", "사회", "문화/예술", "과학/기술"],
        )
        qm = payload.get("quality_metrics") if isinstance(payload.get("quality_metrics"), dict) else {}
        assert int(qm.get("causal_kpi_item_count", -1)) == 0
        assert int(qm.get("causal_kpi_excluded_indirect_count", 0) or 0) >= 1
        assert float(qm.get("causal_gate_low_ratio", 1.0)) == 0.0
        assert float(qm.get("causal_macro_overreach_ratio", 1.0)) == 0.0
    finally:
        pr._enforce_news_brief_contract = old_enforce


def test_shadow_cutover_status_ready_when_all_kpis_pass():
    result = pr._shadow_cutover_status(
        quality_metrics={
            "causal_gate_low_ratio": 0.10,
            "causal_macro_overreach_ratio": 0.05,
            "causal_slot_reference_coverage": 0.90,
            "route_low_confidence_ratio": 0.20,
        },
        item_count=6,
    )
    assert result.get("ready") == 1
    assert result.get("failures") == []


def test_shadow_cutover_status_ready_with_two_items_when_kpis_pass():
    result = pr._shadow_cutover_status(
        quality_metrics={
            "causal_gate_low_ratio": 0.10,
            "causal_macro_overreach_ratio": 0.05,
            "causal_slot_reference_coverage": 0.90,
            "route_low_confidence_ratio": 0.20,
        },
        item_count=2,
    )
    assert result.get("ready") == 1
    assert result.get("failures") == []


def test_shadow_cutover_status_not_ready_when_kpi_fails():
    result = pr._shadow_cutover_status(
        quality_metrics={
            "causal_gate_low_ratio": 0.55,
            "causal_macro_overreach_ratio": 0.25,
            "causal_slot_reference_coverage": 0.20,
            "route_low_confidence_ratio": 0.60,
        },
        item_count=0,
    )
    assert result.get("ready") == 0
    fails = result.get("failures") if isinstance(result.get("failures"), list) else []
    assert "insufficient_samples" in fails
    assert "causal_mismatch_high" in fails
    assert "macro_overinjection_high" in fails
    assert "slot_reference_low" in fails
    assert "route_low_confidence_high" in fails


def test_shadow_cutover_status_not_ready_when_contract_kpi_fails():
    result = pr._shadow_cutover_status(
        quality_metrics={
            "causal_gate_low_ratio": 0.05,
            "causal_macro_overreach_ratio": 0.03,
            "causal_slot_reference_coverage": 0.92,
            "route_low_confidence_ratio": 0.10,
            "contract_chain_valid_ratio": 0.30,
            "contract_typed_sentence_ratio": 0.40,
            "contract_low_confidence_ratio": 0.90,
        },
        item_count=6,
    )
    assert result.get("ready") == 0
    fails = result.get("failures") if isinstance(result.get("failures"), list) else []
    assert "contract_chain_valid_low" in fails
    assert "contract_typed_sentence_low" in fails
    assert "contract_low_confidence_high" in fails


def test_shadow_window_cutover_status_ready_when_window_metrics_pass():
    result = pr._shadow_window_cutover_status(
        sample_count=12,
        mismatch_avg=0.12,
        macro_over_avg=0.06,
        slot_cov_avg=0.9,
        route_low_avg=0.2,
        ready_ratio=0.85,
    )
    assert result.get("ready") == 1
    assert result.get("warmup_ready") == 1
    assert result.get("failures") == []


def test_shadow_window_cutover_status_warmup_only():
    result = pr._shadow_window_cutover_status(
        sample_count=10,
        mismatch_avg=0.20,
        macro_over_avg=0.10,
        slot_cov_avg=0.80,
        route_low_avg=0.30,
        ready_ratio=0.60,
    )
    assert result.get("ready") == 0
    assert result.get("warmup_ready") == 1
    fails = result.get("failures") if isinstance(result.get("failures"), list) else []
    assert "window_ready_ratio_low" in fails


def test_shadow_window_cutover_status_not_ready_when_contract_window_kpi_fails():
    result = pr._shadow_window_cutover_status(
        sample_count=12,
        mismatch_avg=0.12,
        macro_over_avg=0.06,
        slot_cov_avg=0.9,
        route_low_avg=0.2,
        ready_ratio=0.85,
        contract_chain_avg=0.20,
        contract_typed_avg=0.35,
        contract_low_avg=0.90,
    )
    assert result.get("ready") == 0
    fails = result.get("failures") if isinstance(result.get("failures"), list) else []
    assert "window_contract_chain_valid_low" in fails
    assert "window_contract_typed_sentence_low" in fails
    assert "window_contract_low_confidence_high" in fails


def test_news_brief_dynamic_gate_config_promotes_when_window_ready():
    result = pr._news_brief_dynamic_gate_config(
        {
            "window_ready": 1,
            "warmup_ready": 1,
        }
    )
    assert str(result.get("active_profile") or "").startswith("cutover_")
    assert float(result.get("causal_gate_min_score") or 0.0) >= float(pr.POLYMATH_NEWS_BRIEF_CAUSAL_GATE_MIN_SCORE)
    assert float(result.get("causal_nli_min_score") or 0.0) >= float(pr.POLYMATH_NEWS_BRIEF_CAUSAL_NLI_MIN_SCORE)


def test_news_brief_dynamic_gate_config_stays_base_when_not_ready():
    result = pr._news_brief_dynamic_gate_config(
        {
            "window_ready": 0,
            "warmup_ready": 0,
        }
    )
    assert result.get("active_profile") == "base"
    assert float(result.get("causal_gate_min_score") or 0.0) == float(pr.POLYMATH_NEWS_BRIEF_CAUSAL_GATE_MIN_SCORE)


def test_news_brief_shadow_aggregate_ignores_zero_final_cards(tmp_path):
    path = tmp_path / "shadow_metrics.jsonl"
    path.write_text(
        "\n".join(
            [
                json.dumps(
                    {
                        "cache_hit": 0,
                        "final_cards": 0,
                        "shadow_cutover_ready": 0,
                        "causal_mismatch_ratio": 0.9,
                        "macro_overinjection_ratio": 0.9,
                        "slot_reference_coverage": 0.0,
                        "route_low_confidence_ratio": 0.9,
                    },
                    ensure_ascii=False,
                ),
                json.dumps(
                    {
                        "cache_hit": 0,
                        "final_cards": 4,
                        "shadow_cutover_ready": 1,
                        "causal_mismatch_ratio": 0.1,
                        "macro_overinjection_ratio": 0.05,
                        "slot_reference_coverage": 0.9,
                        "route_low_confidence_ratio": 0.2,
                    },
                    ensure_ascii=False,
                ),
            ]
        ),
        encoding="utf-8",
    )
    old_path = pr.NEWS_BRIEF_SHADOW_METRICS_PATH
    try:
        pr.NEWS_BRIEF_SHADOW_METRICS_PATH = path
        report = pr._news_brief_shadow_aggregate(window=10)
        assert int(report.get("sample_count") or 0) == 1
        means = report.get("means") if isinstance(report.get("means"), dict) else {}
        assert float(means.get("causal_mismatch_ratio", 0.0) or 0.0) == 0.1
        assert "core_downgraded_to_watch_count" in means
        assert "core_downgrade_rate" in means
        hint = report.get("tuning_hint") if isinstance(report.get("tuning_hint"), dict) else {}
        assert "recommended_core_downgrade_max_slot_coverage" in hint
    finally:
        pr.NEWS_BRIEF_SHADOW_METRICS_PATH = old_path


def test_news_brief_shadow_aggregate_emits_downgrade_tuning_hint(tmp_path):
    path = tmp_path / "shadow_metrics.jsonl"
    rows = []
    for i in range(max(3, int(pr.POLYMATH_NEWS_BRIEF_SHADOW_AGG_MIN_RUNS))):
        rows.append(
            json.dumps(
                {
                    "cache_hit": 0,
                    "final_cards": 2,
                    "shadow_cutover_ready": 1,
                    "causal_mismatch_ratio": 0.05,
                    "macro_overinjection_ratio": 0.03,
                    "slot_reference_coverage": 0.9,
                    "route_low_confidence_ratio": 0.1,
                    "contract_chain_valid_ratio": 0.9,
                    "contract_typed_sentence_ratio": 0.9,
                    "contract_low_confidence_ratio": 0.1,
                    "core_downgraded_to_watch_count": 2,
                    "core_anchor_kept_count": 0,
                    "core_downgrade_slot_cov_cutoff_effective": float(pr.POLYMATH_NEWS_BRIEF_CORE_DOWNGRADE_MAX_SLOT_COVERAGE),
                    "core_downgrade_score_cutoff_effective": float(pr.POLYMATH_NEWS_BRIEF_CAUSAL_GATE_MIN_SCORE),
                    "core_downgrade_reason_counts": {"contract_watch_status": 2},
                },
                ensure_ascii=False,
            )
        )
    path.write_text("\n".join(rows), encoding="utf-8")
    old_path = pr.NEWS_BRIEF_SHADOW_METRICS_PATH
    try:
        pr.NEWS_BRIEF_SHADOW_METRICS_PATH = path
        report = pr._news_brief_shadow_aggregate(window=10)
        hint = report.get("tuning_hint") if isinstance(report.get("tuning_hint"), dict) else {}
        assert float(hint.get("recommended_core_downgrade_max_slot_coverage", 1.0) or 1.0) <= float(
            pr.POLYMATH_NEWS_BRIEF_CORE_DOWNGRADE_MAX_SLOT_COVERAGE
        )
        reasons = hint.get("reasons") if isinstance(hint.get("reasons"), list) else []
        assert "high_downgrade_rate_with_healthy_slot_coverage" in reasons
    finally:
        pr.NEWS_BRIEF_SHADOW_METRICS_PATH = old_path


def test_resolve_core_downgrade_base_cutoffs_uses_shadow_hint_when_enabled(tmp_path):
    report_path = tmp_path / "shadow_report_latest.json"
    report_path.write_text(
        json.dumps(
            {
                "sample_count": max(3, int(pr.POLYMATH_NEWS_BRIEF_SHADOW_AGG_MIN_RUNS)),
                "tuning_hint": {
                    "recommended_core_downgrade_max_slot_coverage": 0.44,
                    "recommended_core_downgrade_score_margin": 0.07,
                    "reasons": ["high_downgrade_rate_with_healthy_slot_coverage"],
                },
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    old_report_path = pr.NEWS_BRIEF_SHADOW_REPORT_LATEST_PATH
    old_env = pr.os.environ.get("POLYMATH_NEWS_BRIEF_CORE_DOWNGRADE_AUTOTUNE_ENABLE")
    try:
        pr.NEWS_BRIEF_SHADOW_REPORT_LATEST_PATH = report_path
        pr.os.environ["POLYMATH_NEWS_BRIEF_CORE_DOWNGRADE_AUTOTUNE_ENABLE"] = "1"
        cfg = pr._resolve_core_downgrade_base_cutoffs()
        assert int(cfg.get("autotune_applied", 0) or 0) == 1
        assert float(cfg.get("slot_coverage", 0.0) or 0.0) == 0.44
        assert float(cfg.get("score_margin", 0.0) or 0.0) == 0.07
    finally:
        pr.NEWS_BRIEF_SHADOW_REPORT_LATEST_PATH = old_report_path
        if old_env is None:
            pr.os.environ.pop("POLYMATH_NEWS_BRIEF_CORE_DOWNGRADE_AUTOTUNE_ENABLE", None)
        else:
            pr.os.environ["POLYMATH_NEWS_BRIEF_CORE_DOWNGRADE_AUTOTUNE_ENABLE"] = old_env


def test_resolve_core_downgrade_base_cutoffs_prefers_passed_shadow_report():
    old_env = pr.os.environ.get("POLYMATH_NEWS_BRIEF_CORE_DOWNGRADE_AUTOTUNE_ENABLE")
    try:
        pr.os.environ["POLYMATH_NEWS_BRIEF_CORE_DOWNGRADE_AUTOTUNE_ENABLE"] = "1"
        cfg = pr._resolve_core_downgrade_base_cutoffs(
            shadow_report={
                "sample_count": max(3, int(pr.POLYMATH_NEWS_BRIEF_SHADOW_AGG_MIN_RUNS)),
                "tuning_hint": {
                    "recommended_core_downgrade_max_slot_coverage": 0.41,
                    "recommended_core_downgrade_score_margin": 0.06,
                    "reasons": ["high_downgrade_rate_with_healthy_slot_coverage"],
                },
            }
        )
        assert int(cfg.get("autotune_applied", 0) or 0) == 1
        assert float(cfg.get("slot_coverage", 0.0) or 0.0) == 0.41
        assert float(cfg.get("score_margin", 0.0) or 0.0) == 0.06
    finally:
        if old_env is None:
            pr.os.environ.pop("POLYMATH_NEWS_BRIEF_CORE_DOWNGRADE_AUTOTUNE_ENABLE", None)
        else:
            pr.os.environ["POLYMATH_NEWS_BRIEF_CORE_DOWNGRADE_AUTOTUNE_ENABLE"] = old_env


def test_local_politics_route_prefers_watch_link():
    card = _mk_card(
        headline="부산 찾은 한동훈, 전재수 부산시장 출마설에 제1야당이 역할 못해서",
        category="정치",
        topic="정책/지정학",
        evidence_count=2,
        trusted_outlet_count=1,
        final_score=82,
        impact_score=70,
    )
    card["what_happened"] = "부산시장 선거를 둘러싼 정치권 발언이 이어졌고, 당내 전략 논의가 진행됐다."
    card["summary"] = card["what_happened"]
    card["facts"] = [card["what_happened"]]

    payload = pr._build_structured_news_summary_payload(
        today_kst="2026-03-07",
        final_cards=[card],
        covered_categories=["정치"],
        covered_themes=["정책"],
        missing_categories=["경제", "국제", "사회", "문화/예술", "과학/기술"],
    )
    items = payload.get("items") if isinstance(payload.get("items"), list) else []
    assert items
    route = items[0].get("causal_route") if isinstance(items[0].get("causal_route"), dict) else {}
    assert route.get("news_type") == "로컬정치"
    assert route.get("market_link") == "watch"


def test_structured_summary_causal_gate_rewrites_low_score_why(tmp_path):
    model_path = tmp_path / "why_quality_linear.json"
    model_path.write_text(
        json.dumps(
            {
                "version": "test",
                "bias": 0.0,
                "weights": {
                    "macro:1": -2.0,
                },
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    old_enable = pr.POLYMATH_NEWS_BRIEF_CAUSAL_GATE_ENABLE
    old_threshold = pr.POLYMATH_NEWS_BRIEF_CAUSAL_GATE_MIN_SCORE
    old_model_path = pr.POLYMATH_NEWS_BRIEF_CAUSAL_GATE_MODEL_PATH
    try:
        pr.POLYMATH_NEWS_BRIEF_CAUSAL_GATE_ENABLE = True
        pr.POLYMATH_NEWS_BRIEF_CAUSAL_GATE_MIN_SCORE = 0.5
        pr.POLYMATH_NEWS_BRIEF_CAUSAL_GATE_MODEL_PATH = str(model_path)

        card = _mk_card(
            headline="일본 2차 대미투자 윤곽… 원전·구리정련·디스플레이 유력",
            category="경제",
            topic="정책/지정학",
            evidence_count=2,
            trusted_outlet_count=1,
            final_score=86,
            impact_score=76,
        )
        card["what_happened"] = "일본 대미 투자 2차 프로젝트가 거론됐다."
        card["summary"] = card["what_happened"]
        card["facts"] = [card["what_happened"]]
        card["why_important"] = "미국 금리와 달러가 같이 오를 때 원화가 약해지는 건 금리차 때문입니다."

        payload = pr._build_structured_news_summary_payload(
            today_kst="2026-03-07",
            final_cards=[card],
            covered_categories=["경제"],
            covered_themes=["공급망·통상"],
            missing_categories=["정치", "사회", "문화/예술", "과학/기술", "국제"],
        )
        items = payload.get("items") if isinstance(payload.get("items"), list) else []
        assert items
        why_line = str(items[0].get("why_important") or "")
        assert "미국 금리와 달러가 같이 오를 때" not in why_line
    finally:
        pr.POLYMATH_NEWS_BRIEF_CAUSAL_GATE_ENABLE = old_enable
        pr.POLYMATH_NEWS_BRIEF_CAUSAL_GATE_MIN_SCORE = old_threshold
        pr.POLYMATH_NEWS_BRIEF_CAUSAL_GATE_MODEL_PATH = old_model_path


def test_story_flags_weather_not_triggered_by_short_syllables():
    card = {
        "headline": "HD Korea Shipbuilding & Offshore Engineering 유조선 계약 확보",
        "what_happened": "서비스 운영과 장비 수급 관련 기사",
        "summary": "서비스와 장비 중심 내용",
    }
    flags = pr._story_flags(card)
    assert flags.get("weather") is False


def test_noise_story_filters_conscription_protest():
    assert pr._is_general_news_noise_story(
        title="지원자 부족하면 징병제?...독일 학생 반대 시위",
        summary="정책 반대 시위가 이어졌다.",
        topic="일반",
        category="국제",
        outlet="local",
        theme_tags=[],
    )


def test_noise_story_filters_disaster_casualty_non_market():
    assert pr._is_general_news_noise_story(
        title="제주항공 참사 잔해서 희생자 추정 유해 또 발견",
        summary="사고 현장에서 유해 수습 작업이 이어지고 있다.",
        topic="일반",
        category="국제",
        outlet="local",
        theme_tags=[],
    )


def test_structured_summary_demotes_single_evidence_with_observe_label():
    cards = []
    c1 = _mk_card(headline="환율 안정법 본회의 상정 가능성", category="경제", topic="환율", evidence_count=3, trusted_outlet_count=1, final_score=85, impact_score=78)
    c1["what_happened"] = "국회가 환율안정법 본회의 상정을 검토하며 원/달러 변동성 대응 조항을 논의했습니다."
    c1["why_important"] = "미국 금리와 달러가 같이 오르면 금리차 때문에 달러 자산 선호가 강해지고 외국인 수급도 같은 방향으로 움직일 수 있습니다."
    c1["result"] = "원화 약세와 외국인 자금 이탈 압력이 동시에 커져 국내 위험자산 변동성이 확대될 수 있습니다."
    c1["next_checks"] = [{"indicator": "미국 10년물 금리"}, {"indicator": "달러인덱스"}]
    c1["theme_tags"] = ["환율", "금리"]
    cards.append(c1)

    c2 = _mk_card(headline="중동 군사 긴장 고조", category="국제", topic="정책/지정학", evidence_count=2, trusted_outlet_count=1, final_score=82, impact_score=74)
    c2["what_happened"] = "중동 긴장으로 해상 운송 리스크와 원유 공급 불확실성이 다시 확대됐습니다."
    c2["why_important"] = "지정학 리스크가 커지면 유가와 달러가 동시에 오르며 위험회피 심리가 확산될 수 있습니다."
    c2["result"] = "정유·항공·화학 같은 비용 민감 업종의 수익 추정치가 빠르게 조정될 수 있습니다."
    c2["next_checks"] = [{"indicator": "브렌트유 가격"}, {"indicator": "원/달러"}]
    c2["theme_tags"] = ["에너지", "외교안보"]
    cards.append(c2)

    c3 = _mk_card(headline="유가·물가 비상 대응 검토", category="경제", topic="에너지", evidence_count=1, trusted_outlet_count=0, final_score=80, impact_score=72)
    c3["what_happened"] = "당국이 유가 급등에 따른 물가 대응책을 검토 중이라는 보도가 나왔습니다."
    c3["why_important"] = "유가가 오르면 물가와 기업 원가가 동시에 압박받아 업종별 마진 차이가 확대될 수 있습니다."
    c3["result"] = "운송·화학 업종의 단기 이익 전망이 보수적으로 재조정될 가능성이 있습니다."
    cards.append(c3)

    c4 = _mk_card(headline="조선 수주 계약 확보", category="국제", topic="에너지", evidence_count=1, trusted_outlet_count=0, final_score=79, impact_score=70)
    c4["what_happened"] = "유조선 수주 계약이 발표됐지만 추가 발주와 원가 조건은 아직 확인되지 않았습니다."
    c4["why_important"] = "단일 출처 수주 뉴스는 후속 공시와 발주 세부 조건 확인 전까지 변동성이 커질 수 있습니다."
    c4["result"] = "확정 근거가 부족하면 단기 주가 반응이 과대평가될 위험이 있습니다."
    cards.append(c4)
    payload = pr._build_structured_news_summary_payload(
        today_kst="2026-03-06",
        final_cards=cards,
        covered_categories=["경제", "국제"],
        covered_themes=["환율", "외교안보", "에너지"],
        missing_categories=["정치", "사회", "문화/예술", "과학/기술"],
    )
    text = str(payload.get("text") or "")
    items = payload.get("items") if isinstance(payload.get("items"), list) else []
    supplement = payload.get("supplement_items") if isinstance(payload.get("supplement_items"), list) else []
    assert len(items) >= 1
    assert any(int(item.get("evidence_count", 0) or 0) >= 2 for item in items)
    assert any(int(item.get("evidence_count", 0) or 0) < 2 for item in (items + supplement))
    assert len(supplement) >= 1
    assert "(관찰)" in text


def test_clean_display_sentence_fixes_grammar_suffix():
    payload = pr._build_structured_news_summary_payload(
        today_kst="2026-03-06",
        final_cards=[
            {
                **_mk_card(
                    headline="지정학 리스크 점검",
                    category="국제",
                    topic="정책/지정학",
                    evidence_count=2,
                    trusted_outlet_count=1,
                    final_score=80,
                    impact_score=72,
                ),
                "why_important": "이 뉴스는 지정학 리스크이 하루짜리 헤드라인으로 끝나지 않을 수 있음.",
                "result": "유가·달러 변동성 확대 가능.",
            }
        ],
        covered_categories=["국제"],
        covered_themes=["외교안보"],
        missing_categories=["경제", "정치", "사회", "문화/예술", "과학/기술"],
    )
    text = str(payload.get("text") or "")
    assert "리스크이" not in text
    assert "수 있음." not in text


def test_structured_summary_follows_beginner_contract_sections():
    cards = [
        _mk_card(headline="브렌트유 급등과 환율 압력", category="경제", topic="에너지", evidence_count=2, trusted_outlet_count=1, final_score=86, impact_score=76),
        _mk_card(headline="미국 장기금리 상승과 달러 강세", category="국제", topic="금리/채권", evidence_count=2, trusted_outlet_count=1, final_score=84, impact_score=74),
        _mk_card(headline="정부 통상 점검회의 개최", category="정치", topic="정책/지정학", evidence_count=2, trusted_outlet_count=1, final_score=82, impact_score=72),
        _mk_card(headline="HBM 수요와 반도체 공급 조정", category="과학/기술", topic="기술/반도체", evidence_count=2, trusted_outlet_count=1, final_score=81, impact_score=71),
    ]
    payload = pr._build_structured_news_summary_payload(
        today_kst="2026-03-06",
        final_cards=cards,
        covered_categories=["경제", "국제", "정치", "과학/기술"],
        covered_themes=["에너지", "환율", "반도체AI"],
        missing_categories=["사회", "문화/예술"],
    )
    text = str(payload.get("text") or "")
    assert "## 오늘 3줄 요약" in text
    assert re.search(r"## 핵심 뉴스 [2-4]건", text)
    assert "## 오늘 액션 3개" in text
    assert len(re.findall(r"\n1\) ", text)) >= 2


def test_strict_three_line_summary_rewrites_generic_top_lines_with_specific_fallback():
    card = _mk_card(
        headline="정부, 치솟는 유가에 정유업계 소환… 가격상한제 예고",
        category="정치",
        topic="정책/지정학",
        evidence_count=3,
        trusted_outlet_count=1,
        final_score=88,
        impact_score=80,
    )
    card["what_happened"] = "정부가 정유업계 소환과 가격상한제 예고를 발표했다."
    card["summary"] = card["what_happened"]
    card["facts"] = [card["what_happened"]]
    card["why_important"] = (
        "원인: 유가 변동이 거시 민감 업종 심리를 자극. "
        "경로: 유가 변화 → 원가와 물가 기대 경로 전이 → 업종별 자금 흐름 차별화. "
        "영향: WTI/브렌트·정제마진 동행 여부가 확인되면 방향 신뢰도가 올라감."
    )
    card["checkpoint"] = "후속 공식 발표와 가격 반응을 함께 확인해 주세요."

    payload = pr._build_structured_news_summary_payload(
        today_kst="2026-03-09",
        final_cards=[card],
        covered_categories=["정치"],
        covered_themes=["에너지"],
        missing_categories=["경제", "국제", "사회", "문화/예술", "과학/기술"],
    )
    text = str(payload.get("text") or "")
    m = re.search(r"## 오늘 3줄 요약\s*(.*?)\n## 핵심 뉴스", text, flags=re.S)
    assert m
    summary_block = m.group(1)
    compressed = re.sub(r"\s+", "", summary_block.lower())
    assert "거시민감업종심리" not in compressed
    assert "업종별자금흐름차별화" not in compressed
    assert "후속공식발표와가격반응" not in compressed
    assert ("핵심 축:" in summary_block) or ("핵심 흐름:" in summary_block)


def test_strict_summary_renders_four_rows_and_all_labels():
    cards = [
        _mk_card(
            headline="원달러 변동성 확대 가능성",
            category="경제",
            topic="환율",
            evidence_count=2,
            trusted_outlet_count=1,
            final_score=83,
            impact_score=73,
        ),
        _mk_card(
            headline="중동 긴장과 유가 변동",
            category="국제",
            topic="에너지",
            evidence_count=2,
            trusted_outlet_count=1,
            final_score=82,
            impact_score=72,
        ),
        _mk_card(
            headline="정부 물가 점검 회의",
            category="정치",
            topic="정책/지정학",
            evidence_count=2,
            trusted_outlet_count=1,
            final_score=81,
            impact_score=71,
        ),
    ]
    payload = pr._build_structured_news_summary_payload(
        today_kst="2026-03-06",
        final_cards=cards,
        covered_categories=["경제"],
        covered_themes=["환율"],
        missing_categories=["국제", "정치", "사회", "문화/예술", "과학/기술"],
    )
    text = str(payload.get("text") or "")
    row_count = len(re.findall(r"(?:^|\n)[1-4]\) \[[^\]]+\] ", text))
    assert 3 <= row_count <= 4
    assert text.count("- 핵심 사실:") == row_count
    assert text.count("- 왜 중요:") == row_count
    assert text.count("- 오늘 볼 지표:") == row_count
    assert text.count("- 한줄 결론:") == row_count


def test_strict_summary_respects_watch_bucket_even_with_high_evidence():
    core = _mk_card(
        headline="한은 금리·환율, 펀더멘털과 괴리…필요시 시장안정 조치",
        category="경제",
        topic="환율",
        evidence_count=3,
        trusted_outlet_count=1,
        final_score=90,
        impact_score=84,
    )
    core["what_happened"] = "한은이 중동 리스크로 금리·환율 변동성 확대를 언급했다."
    core["summary"] = core["what_happened"]
    core["facts"] = [core["what_happened"]]

    watch_like = _mk_card(
        headline="정부, 치솟는 유가에 정유업계 소환… 가격상한제 예고",
        category="정치",
        topic="정책/지정학",
        evidence_count=3,
        trusted_outlet_count=1,
        final_score=87,
        impact_score=80,
    )
    watch_like["selection_bucket"] = "watch"
    watch_like["what_happened"] = "정부가 정유업계 소환과 가격상한제 예고를 발표했다."
    watch_like["summary"] = watch_like["what_happened"]
    watch_like["facts"] = [watch_like["what_happened"]]

    payload = pr._build_structured_news_summary_payload(
        today_kst="2026-03-09",
        final_cards=[core, watch_like],
        covered_categories=["경제", "정치"],
        covered_themes=["금리", "에너지"],
        missing_categories=["국제", "사회", "문화/예술", "과학/기술"],
    )
    text = str(payload.get("text") or "")
    assert "### 핵심" in text
    assert "### 추가 관찰" in text
    watch_section = text.split("### 추가 관찰", 1)[1]
    assert "정부, 치솟는 유가에 정유업계 소환… 가격상한제 예고" in watch_section


def test_strict_summary_does_not_force_core_when_all_selected_are_watch():
    watch_a = _mk_card(
        headline="오늘 기름값 300원 내리나 보자 운전자들 으름장, 왜? 영상",
        category="국제",
        topic="에너지",
        evidence_count=2,
        trusted_outlet_count=1,
        final_score=86,
        impact_score=79,
    )
    watch_a["selection_bucket"] = "watch"
    watch_b = _mk_card(
        headline="중국 AI 반도체 투자 ETF, 코스피 상장",
        category="과학/기술",
        topic="기술/반도체",
        evidence_count=2,
        trusted_outlet_count=1,
        final_score=84,
        impact_score=77,
    )
    watch_b["selection_bucket"] = "watch"

    payload = pr._build_structured_news_summary_payload(
        today_kst="2026-03-10",
        final_cards=[watch_a, watch_b],
        covered_categories=["국제", "과학/기술"],
        covered_themes=["에너지", "반도체AI"],
        missing_categories=["경제", "정치", "사회", "문화/예술"],
        selection_contract={"semantic_core_cards": 0, "semantic_watch_cards": 2},
    )
    text = str(payload.get("text") or "")
    assert "## 관찰 뉴스 2건" in text
    assert "### 핵심" not in text
    assert "### 관찰" in text
    assert (
        "오늘은 강한 핵심 뉴스보다 관찰 이슈를 먼저 보셔야 하는 날입니다." in text
        or "오늘은 강한 핵심 뉴스보다 관찰 이슈를 먼저 확인하셔야 하는 날입니다." in text
    )
    qm = payload.get("quality_metrics") if isinstance(payload.get("quality_metrics"), dict) else {}
    assert str(qm.get("output_mode") or "") == "watch_only"
    reasons = qm.get("binding_fail_reasons") if isinstance(qm.get("binding_fail_reasons"), list) else []
    assert "selected_structured_order_mismatch" not in reasons
    assert "selected_rendered_order_mismatch" not in reasons


def test_watch_only_with_binding_enforced_does_not_fail_closed_on_zero_contract_kpi():
    watch_a = _mk_card(
        headline="오늘 기름값 300원 내리나 보자 운전자들 으름장, 왜? 영상",
        category="국제",
        topic="에너지",
        evidence_count=2,
        trusted_outlet_count=1,
        final_score=86,
        impact_score=79,
    )
    watch_b = _mk_card(
        headline="중국 AI 반도체 투자 ETF, 코스피 상장",
        category="과학/기술",
        topic="기술/반도체",
        evidence_count=2,
        trusted_outlet_count=1,
        final_score=74,
        impact_score=62,
    )
    for card in (watch_a, watch_b):
        card["selection_bucket"] = "watch"
        card["idea_status"] = "watch"
    selected_event_ids = [pr._ensure_news_card_event_id(watch_a), pr._ensure_news_card_event_id(watch_b)]
    payload = pr._build_structured_news_summary_payload(
        today_kst="2026-03-10",
        final_cards=[watch_a, watch_b],
        covered_categories=["경제", "정치"],
        covered_themes=["외교안보"],
        missing_categories=["사회", "문화/예술", "과학/기술", "국제"],
        selection_contract={
            "semantic_core_cards": 0,
            "semantic_watch_cards": 2,
            "selected_event_ids": selected_event_ids,
            "enforce_binding": True,
        },
    )
    qm = payload.get("quality_metrics") if isinstance(payload.get("quality_metrics"), dict) else {}
    assert str(qm.get("output_mode") or "") == "watch_only"
    reasons = qm.get("binding_fail_reasons") if isinstance(qm.get("binding_fail_reasons"), list) else []
    assert "slot_reference_low" not in reasons
    assert "contract_chain_valid_low" not in reasons
    assert "contract_typed_sentence_low" not in reasons


def test_watch_only_text_blocks_generic_jargon_phrases():
    watch_a = _mk_card(
        headline="이 대통령, 가나 대통령과 11일 정상회담",
        category="정치",
        topic="정책/지정학",
        evidence_count=1,
        trusted_outlet_count=0,
        final_score=82,
        impact_score=72,
    )
    watch_b = _mk_card(
        headline="오늘 이란 전쟁 끝나도… 롤러코스터 증시 경고",
        category="경제",
        topic="정책/지정학",
        evidence_count=1,
        trusted_outlet_count=0,
        final_score=81,
        impact_score=71,
    )
    for card in (watch_a, watch_b):
        card["selection_bucket"] = "watch"
        card["idea_status"] = "watch"
        card["why_important"] = (
            "원인: 정책·정치 이슈의 실제 실행 강도와 일정이 핵심. "
            "경로: 발언/회의 → 후속 공식 문서·시행 일정 확인 → 정책 체감도 반영. "
            "영향: 정책 수위와 시장 연결 축이 확대될 수 있습니다."
        )
        card["fact"] = "정책·지정학 수위 변화와 시장 연결 축이 동시에 부각됐습니다."
    payload = pr._build_structured_news_summary_payload(
        today_kst="2026-03-10",
        final_cards=[watch_a, watch_b],
        covered_categories=["정치", "경제"],
        covered_themes=["외교안보"],
        missing_categories=["사회", "문화/예술", "과학/기술", "국제"],
        selection_contract={"semantic_core_cards": 0, "semantic_watch_cards": 2},
    )
    text = str(payload.get("text") or "")
    assert "시장 연결 축" not in text
    assert "정책 수위" not in text
    assert "체감도 반영" not in text
    assert "거시 민감 업종 심리" not in text
    assert "자금 흐름 차별화" not in text
    assert "방향 신뢰도" not in text


def test_news_selection_bucket_drops_consumer_video_headline():
    card = _mk_card(
        headline="오늘 기름값 300원 내리나 보자 운전자들 으름장, 왜? 영상",
        category="국제",
        topic="에너지",
        evidence_count=2,
        trusted_outlet_count=1,
        final_score=88,
        impact_score=82,
    )
    scores = pr._news_selection_scores(card)
    bucket, reasons = pr._news_selection_bucket(card, scores)
    assert float(scores.get("consumer_reaction_penalty", 0.0) or 0.0) >= 0.3
    assert float(scores.get("video_lifestyle_penalty", 0.0) or 0.0) >= 0.2
    assert bucket == "drop"
    assert "consumer_video_lifestyle_penalty" in reasons


def test_strict_summary_keeps_quality_floor_with_relaxed_display_fill():
    cards = [
        _mk_card(
            headline="미국 오늘 밤 대이란 최대규모 폭격 작전",
            category="국제",
            topic="정책/지정학",
            evidence_count=2,
            trusted_outlet_count=1,
            final_score=90,
            impact_score=84,
        ),
        _mk_card(
            headline="정부 중장기 산업전환 로드맵 발표",
            category="정치",
            topic="일반",
            evidence_count=2,
            trusted_outlet_count=1,
            final_score=78,
            impact_score=58,
            general_relevance=3,
        ),
        _mk_card(
            headline="국회 상임위 지역산업 지원방안 논의",
            category="사회",
            topic="일반",
            evidence_count=2,
            trusted_outlet_count=1,
            final_score=77,
            impact_score=56,
            general_relevance=3,
        ),
        _mk_card(
            headline="지자체 공급망 점검회의 후속 계획 공개",
            category="경제",
            topic="일반",
            evidence_count=2,
            trusted_outlet_count=1,
            final_score=76,
            impact_score=55,
            general_relevance=3,
        ),
    ]
    payload = pr._build_structured_news_summary_payload(
        today_kst="2026-03-07",
        final_cards=cards,
        covered_categories=["국제", "정치", "사회", "경제"],
        covered_themes=["외교안보", "정책"],
        missing_categories=["문화/예술", "과학/기술"],
    )
    text = str(payload.get("text") or "")
    row_count = len(re.findall(r"(?:^|\n)[1-4]\) \[[^\]]+\] ", text))
    assert row_count >= 2


def test_strict_summary_cleans_noise_tokens_and_awkward_phrases():
    card = _mk_card(
        headline="환율 안정 대응 점검",
        category="경제",
        topic="환율",
        evidence_count=2,
        trusted_outlet_count=1,
        final_score=85,
        impact_score=75,
    )
    card["summary"] = "바탕화면 캡처파일 screenshot 자료사진"
    card["what_happened"] = "바탕화면 캡처파일 screenshot 자료사진"
    card["why_important"] = "지정학 리스크이 확대 수 있음. 지정학 리스크이 확대 수 있음."
    card["result"] = "결국 결국 변동성 확대 가능."
    card["conclusion"] = "결국 결국 변동성 확대 가능."
    card["what_to_check_next"] = ["screen shot", "캡처파일"]
    card["next_checks"] = [{"indicator": "capture file"}]

    payload = pr._build_structured_news_summary_payload(
        today_kst="2026-03-06",
        final_cards=[card],
        covered_categories=["경제"],
        covered_themes=["환율"],
        missing_categories=["국제", "정치", "사회", "문화/예술", "과학/기술"],
    )
    text = str(payload.get("text") or "")
    assert "캡처파일" not in text
    assert "자료사진" not in text
    assert "리스크이" not in text
    assert "수 있음." not in text
    assert "확대 수 있습니다." not in text
    assert "결국 결국" not in text


def test_strict_summary_fact_line_avoids_operator_phrase_leak():
    cards = [
        _mk_card(
            headline="해상 운송 차질 우려로 에너지 가격 급등",
            category="국제",
            topic="에너지",
            evidence_count=2,
            trusted_outlet_count=1,
            final_score=86,
            impact_score=78,
        ),
        _mk_card(
            headline="통화당국 시장안정 발언으로 외환 변동성 완화 기대",
            category="경제",
            topic="환율",
            evidence_count=2,
            trusted_outlet_count=1,
            final_score=84,
            impact_score=76,
        ),
    ]
    for card in cards:
        card["facts"] = []
        card["what_happened"] = ""
        card["summary"] = ""

    payload = pr._build_structured_news_summary_payload(
        today_kst="2026-03-09",
        final_cards=cards,
        covered_categories=["국제", "경제"],
        covered_themes=["에너지", "환율"],
        missing_categories=["정치", "사회", "문화/예술", "과학/기술"],
    )
    text = str(payload.get("text") or "")
    fact_lines = re.findall(r"- 핵심 사실:\s*(.+)", text)
    assert fact_lines
    assert all("확인이 필요" not in line for line in fact_lines)
    assert all("확인해야" not in line for line in fact_lines)


def test_strict_summary_replaces_generic_top_checkpoint_with_variable_anchor():
    cards = [
        _mk_card(
            headline="한은 금리·환율, 펀더멘털과 괴리…필요시 시장안정 조치",
            category="경제",
            topic="환율",
            evidence_count=3,
            trusted_outlet_count=1,
            final_score=88,
            impact_score=80,
        ),
        _mk_card(
            headline="정부, 치솟는 유가에 정유업계 소환… 가격상한제 예고",
            category="정치",
            topic="정책/지정학",
            evidence_count=3,
            trusted_outlet_count=1,
            final_score=84,
            impact_score=76,
        ),
    ]
    cards[0]["checkpoint"] = "후속 공식 발표와 가격 반응을 함께 확인해 주세요."

    payload = pr._build_structured_news_summary_payload(
        today_kst="2026-03-09",
        final_cards=cards,
        covered_categories=["경제", "정치"],
        covered_themes=["금리", "환율", "에너지"],
        missing_categories=["국제", "사회", "문화/예술", "과학/기술"],
    )
    text = str(payload.get("text") or "")
    assert "오늘은 후속 공식 발표와 가격 반응을 함께 확인해 주세요." not in text
    assert ("원/달러" in text) or ("국채 2Y·10Y" in text)


def test_strict_summary_replaces_generic_conclusion_with_event_specific_take():
    card = _mk_card(
        headline="정부, 치솟는 유가에 정유업계 소환… 가격상한제 예고",
        category="정치",
        topic="정책/지정학",
        evidence_count=3,
        trusted_outlet_count=1,
        final_score=84,
        impact_score=75,
    )
    card["conclusion"] = "단정적인 해석보다 후속 확인이 더 중요한 뉴스예요."

    payload = pr._build_structured_news_summary_payload(
        today_kst="2026-03-09",
        final_cards=[card],
        covered_categories=["정치"],
        covered_themes=["에너지"],
        missing_categories=["경제", "국제", "사회", "문화/예술", "과학/기술"],
    )
    text = str(payload.get("text") or "")
    assert "단정적인 해석보다 후속 확인이 더 중요한 뉴스예요" not in text
    assert ("정책 예고보다 실행 강도" in text) or ("규제 문구보다 시행 일정" in text)


def test_strict_summary_compacts_why_focus_label_for_macro_policy():
    card = _mk_card(
        headline="한은 금리·환율, 펀더멘털과 괴리…필요시 시장안정 조치",
        category="경제",
        topic="환율",
        evidence_count=3,
        trusted_outlet_count=1,
        final_score=88,
        impact_score=80,
    )
    card["why_important"] = (
        "원인: 중앙은행·통화당국의 시장안정 시그널이 환율·금리 기대를 재조정. "
        "경로: 정책 커뮤니케이션 → 단기 변동성 완화 기대와 경계 심리 병행 → 외환·채권 가격 재탐색. "
        "영향: 원/달러와 국채금리의 동행 강도가 약해지면 불안 신호가 완화될 수 있습니다."
    )

    payload = pr._build_structured_news_summary_payload(
        today_kst="2026-03-09",
        final_cards=[card],
        covered_categories=["경제"],
        covered_themes=["금리", "환율"],
        missing_categories=["국제", "정치", "사회", "문화/예술", "과학/기술"],
    )
    text = str(payload.get("text") or "")
    assert "핵심 축: 원/달러·국채금리 안정 여부" in text
    assert "screenshot" not in text.lower()
    assert "screen shot" not in text.lower()
    assert "capture file" not in text.lower()


def test_strict_summary_normalizes_category_alias_to_science_tech():
    cards = [
        _mk_card(
            headline="HBM 수요 추정 상향",
            category="과학기술",
            topic="기술/반도체",
            evidence_count=2,
            trusted_outlet_count=1,
            final_score=84,
            impact_score=74,
        )
    ]
    payload = pr._build_structured_news_summary_payload(
        today_kst="2026-03-06",
        final_cards=cards,
        covered_categories=["과학기술"],
        covered_themes=["반도체AI"],
        missing_categories=["경제", "국제", "정치", "사회", "문화/예술"],
    )
    text = str(payload.get("text") or "")
    assert "[과학/기술]" in text


def test_english_dominant_headline_is_detected():
    assert pr._is_english_dominant_headline("What is the game plan? The Iran war is unsettling China and its ambitions")
    assert not pr._is_english_dominant_headline("중동 불안에 코스피 1%대 약세")


def test_strict_summary_excludes_english_dominant_rows():
    cards = [
        _mk_card(
            headline="What is the game plan? The Iran war is unsettling China and its ambitions",
            category="국제",
            topic="정책/지정학",
            evidence_count=2,
            trusted_outlet_count=1,
            final_score=86,
            impact_score=76,
        ),
        _mk_card(
            headline="중동 긴장과 유가 변동",
            category="국제",
            topic="에너지",
            evidence_count=2,
            trusted_outlet_count=1,
            final_score=84,
            impact_score=74,
        ),
    ]
    payload = pr._build_structured_news_summary_payload(
        today_kst="2026-03-06",
        final_cards=cards,
        covered_categories=["국제"],
        covered_themes=["에너지", "외교안보"],
        missing_categories=["경제", "정치", "사회", "문화/예술", "과학/기술"],
    )
    text = str(payload.get("text") or "")
    assert "What is the game plan?" not in text


def test_strict_summary_drops_placeholder_headline_row():
    cards = [
        _mk_card(
            headline="바탕화면 캡처파일 screenshot 자료사진",
            category="국제",
            topic="정책/지정학",
            evidence_count=2,
            trusted_outlet_count=1,
            final_score=86,
            impact_score=76,
        ),
        _mk_card(
            headline="중동 긴장과 유가 변동",
            category="국제",
            topic="에너지",
            evidence_count=2,
            trusted_outlet_count=1,
            final_score=85,
            impact_score=75,
        ),
        _mk_card(
            headline="속보 외교부 내일 UAE서 290석 전세기 출발추진",
            category="정치",
            topic="정책/지정학",
            evidence_count=2,
            trusted_outlet_count=1,
            final_score=84,
            impact_score=74,
        ),
        _mk_card(
            headline="미 러시아 원유 제재 추가 완화 가능",
            category="국제",
            topic="에너지",
            evidence_count=2,
            trusted_outlet_count=1,
            final_score=83,
            impact_score=73,
        ),
    ]
    payload = pr._build_structured_news_summary_payload(
        today_kst="2026-03-06",
        final_cards=cards,
        covered_categories=["국제", "정치"],
        covered_themes=["에너지", "외교안보"],
        missing_categories=["경제", "사회", "문화/예술", "과학/기술"],
    )
    text = str(payload.get("text") or "")
    assert "추가 근거 확인 필요" not in text
    row_count = len(re.findall(r"(?:^|\n)[1-4]\) \[[^\]]+\] ", text))
    assert 2 <= row_count <= 3


def test_ai_watch_sentence_particle_is_natural():
    card = _mk_card(
        headline="오픈AI 국방부 계약 기준 재정비",
        category="과학/기술",
        topic="반도체AI",
        evidence_count=2,
        trusted_outlet_count=1,
        final_score=85,
        impact_score=75,
    )
    card["what_happened"] = "오픈AI와 국방부가 계약 기준 재정비를 검토 중입니다."
    payload = pr._build_structured_news_summary_payload(
        today_kst="2026-03-06",
        final_cards=[card],
        covered_categories=["과학/기술"],
        covered_themes=["반도체AI"],
        missing_categories=["경제", "국제", "정치", "사회", "문화/예술"],
    )
    text = str(payload.get("text") or "")
    assert "가이드라인가" not in text


def test_strict_summary_rejects_numeric_meta_line_in_why_slot():
    card = _mk_card(
        headline="서울 휘발유 가격 상승",
        category="국제",
        topic="에너지",
        evidence_count=1,
        trusted_outlet_count=0,
        final_score=80,
        impact_score=70,
    )
    card["why_important"] = "핵심수치: 1,900원, 1,925원."
    payload = pr._build_structured_news_summary_payload(
        today_kst="2026-03-06",
        final_cards=[card],
        covered_categories=["국제"],
        covered_themes=["에너지"],
        missing_categories=["경제", "정치", "사회", "문화/예술", "과학/기술"],
    )
    text = str(payload.get("text") or "")
    assert "핵심수치:" not in text


def test_semi_without_metric_signal_avoids_guidance_inventory_phrase():
    card = _mk_card(
        headline="한화자산운용 국내 데이터센터 투자 기회 증가 가능성",
        category="경제",
        topic="반도체AI",
        evidence_count=2,
        trusted_outlet_count=1,
        final_score=86,
        impact_score=76,
    )
    card["theme_tags"] = ["반도체AI"]
    card["what_happened"] = "자산운용사가 국내 데이터센터 투자 기회 확대 가능성을 언급했습니다."
    card["why_important"] = "데이터센터 투자 계획이 실제 계약과 집행으로 이어지는지 확인이 필요합니다."
    payload = pr._build_structured_news_summary_payload(
        today_kst="2026-03-06",
        final_cards=[card],
        covered_categories=["경제"],
        covered_themes=["반도체AI"],
        missing_categories=["국제", "정치", "사회", "문화/예술", "과학/기술"],
    )
    text = str(payload.get("text") or "")
    assert "가이던스 상향" not in text
    assert "재고 흐름" not in text
    assert "계약·집행" in text


def test_strict_three_line_summary_is_contextual_not_fixed_middle_east():
    card = _mk_card(
        headline="데이터센터 전력 인프라 투자 확대",
        category="경제",
        topic="반도체AI",
        evidence_count=2,
        trusted_outlet_count=1,
        final_score=84,
        impact_score=74,
    )
    payload = pr._build_structured_news_summary_payload(
        today_kst="2026-03-06",
        final_cards=[card],
        covered_categories=["경제"],
        covered_themes=["반도체AI"],
        missing_categories=["국제", "정치", "사회", "문화/예술", "과학/기술"],
    )
    text = str(payload.get("text") or "")
    assert "중동 이슈로 에너지 가격 불확실성이 커졌습니다." not in text
    assert "반도체·AI는 투자 발표가 실제 계약·집행 데이터로 이어지는지가 핵심입니다." in text
    assert "유가·원달러 방향만 먼저 확인하고 추격매수는 보류합니다." not in text


def test_strict_summary_filters_local_infra_noise_story():
    cards = [
        _mk_card(
            headline="김동연 5호선 김포·검단 연장 예타 통과 절실",
            category="국제",
            topic="일반",
            evidence_count=1,
            trusted_outlet_count=0,
            final_score=82,
            impact_score=72,
        ),
        _mk_card(
            headline="미국 장기금리 상승과 달러 강세",
            category="국제",
            topic="금리/채권",
            evidence_count=2,
            trusted_outlet_count=1,
            final_score=84,
            impact_score=74,
        ),
    ]
    payload = pr._build_structured_news_summary_payload(
        today_kst="2026-03-06",
        final_cards=cards,
        covered_categories=["국제"],
        covered_themes=["금리"],
        missing_categories=["경제", "정치", "사회", "문화/예술", "과학/기술"],
    )
    text = str(payload.get("text") or "")
    assert "김동연 5호선 김포·검단 연장 예타 통과 절실" not in text


def test_strict_summary_strips_key_value_headline_artifact():
    card = _mk_card(
        headline="key : UAE, 대이란 제재 만지작, value : UAE, 대이란 제재 만지작",
        category="정치",
        topic="정책/지정학",
        evidence_count=2,
        trusted_outlet_count=1,
        final_score=86,
        impact_score=76,
    )
    payload = pr._build_structured_news_summary_payload(
        today_kst="2026-03-06",
        final_cards=[card],
        covered_categories=["정치"],
        covered_themes=["외교안보"],
        missing_categories=["경제", "국제", "사회", "문화/예술", "과학/기술"],
    )
    text = str(payload.get("text") or "")
    assert "key :" not in text.lower()
    assert "value :" not in text.lower()


def test_strict_summary_strips_broken_uppercase_tail_in_headline():
    card = _mk_card(
        headline="UAE 체류자 태우러 간 프랑스 전세기, 미사일에 빈손 회TERM",
        category="국제",
        topic="정책/지정학",
        evidence_count=1,
        trusted_outlet_count=0,
        final_score=82,
        impact_score=72,
    )
    payload = pr._build_structured_news_summary_payload(
        today_kst="2026-03-06",
        final_cards=[card],
        covered_categories=["국제"],
        covered_themes=["외교안보"],
        missing_categories=["경제", "정치", "사회", "문화/예술", "과학/기술"],
    )
    text = str(payload.get("text") or "")
    assert "회TERM" not in text


def test_strict_summary_replaces_placeholder_fact_with_contextual_line():
    card = _mk_card(
        headline="중동 제재 수위 추가 검토",
        category="정치",
        topic="정책/지정학",
        evidence_count=1,
        trusted_outlet_count=0,
        final_score=81,
        impact_score=71,
    )
    card["what_happened"] = ""
    card["summary"] = ""
    card["facts"] = []
    payload = pr._build_structured_news_summary_payload(
        today_kst="2026-03-06",
        final_cards=[card],
        covered_categories=["정치"],
        covered_themes=["외교안보"],
        missing_categories=["경제", "국제", "사회", "문화/예술", "과학/기술"],
    )
    text = str(payload.get("text") or "")
    assert "핵심 사실 확인 중입니다." not in text
    assert (
        ("공식 발표문" in text)
        or ("후속 공식 자료" in text)
        or ("후속 조치 범위" in text)
        or ("시행 일정" in text)
    )


def test_strict_summary_replaces_in_progress_fact_sentence():
    card = _mk_card(
        headline="한화자산운용 국내 데이터센터 투자 기회 증가 가능성",
        category="경제",
        topic="기술/반도체",
        evidence_count=1,
        trusted_outlet_count=0,
        final_score=82,
        impact_score=72,
    )
    card["what_happened"] = "핵심 사실 확인 중입니다."
    card["summary"] = "핵심 사실 확인 중입니다."
    card["facts"] = ["핵심 사실 확인 중입니다."]
    payload = pr._build_structured_news_summary_payload(
        today_kst="2026-03-06",
        final_cards=[card],
        covered_categories=["경제"],
        covered_themes=["반도체AI"],
        missing_categories=["국제", "정치", "사회", "문화/예술", "과학/기술"],
    )
    text = str(payload.get("text") or "")
    assert "핵심 사실 확인 중입니다." not in text
    assert ("실제 계약·집행 데이터" in text) or ("후속 공식 자료" in text)


def test_strict_fact_filter_drops_unrelated_column_style_sentence():
    card = _mk_card(
        headline="구윤철 오늘 오후 원유 가격 점검",
        category="경제",
        topic="에너지",
        evidence_count=2,
        trusted_outlet_count=1,
        final_score=85,
        impact_score=75,
    )
    noisy_fact = "유가 정점 찍으면 기술주부터 뛴다 …빅테크, SW 폭등 김현석의 월스트리트나우."
    card["what_happened"] = noisy_fact
    card["summary"] = noisy_fact
    card["facts"] = [noisy_fact]
    payload = pr._build_structured_news_summary_payload(
        today_kst="2026-03-06",
        final_cards=[card],
        covered_categories=["경제"],
        covered_themes=["에너지"],
        missing_categories=["국제", "정치", "사회", "문화/예술", "과학/기술"],
    )
    text = str(payload.get("text") or "")
    assert "월스트리트나우" not in text


def test_noise_story_filters_crime_fine_without_market_context():
    assert pr._is_general_news_noise_story(
        title="학교 용지에 농작물 무단 경작…70대 벌금형",
        summary="법원은 벌금형을 선고했다.",
        topic="일반",
        category="국제",
        outlet="local",
        theme_tags=[],
    )


def test_strict_healthcare_geo_fallback_avoids_oil_dollar_wording():
    card = _mk_card(
        headline="정부, 보건의료산업 피해지원센터 운영…중동 정세 악화 대응",
        category="정치",
        topic="정책/지정학",
        evidence_count=1,
        trusted_outlet_count=0,
        final_score=80,
        impact_score=70,
    )
    card["what_happened"] = ""
    card["summary"] = ""
    card["facts"] = []
    payload = pr._build_structured_news_summary_payload(
        today_kst="2026-03-06",
        final_cards=[card],
        covered_categories=["정치"],
        covered_themes=["외교안보"],
        missing_categories=["경제", "국제", "사회", "문화/예술", "과학/기술"],
    )
    text = str(payload.get("text") or "")
    assert "유가·달러" not in text
    assert ("의약품" in text) or ("지원 대상" in text) or ("의료 지원" in text)


def test_healthcare_geo_meaning_does_not_use_generic_oil_dollar_path():
    card = _mk_card(
        headline="정부, 보건의료산업 피해지원센터 운영…중동 정세 악화 대응",
        category="정치",
        topic="정책/지정학",
        evidence_count=2,
        trusted_outlet_count=1,
        final_score=84,
        impact_score=74,
    )
    card["what_happened"] = "정부가 보건의료산업 피해지원센터를 운영하고 지원 대상을 공지했다."
    card["summary"] = card["what_happened"]
    card["facts"] = ["의약품·원자재 조달과 의료 물류 지원 방안을 점검한다."]
    payload = pr._build_structured_news_summary_payload(
        today_kst="2026-03-06",
        final_cards=[card],
        covered_categories=["정치"],
        covered_themes=["외교안보"],
        missing_categories=["경제", "국제", "사회", "문화/예술", "과학/기술"],
    )
    text = str(payload.get("text") or "")
    assert "유가·달러" not in text
    assert ("의약품" in text) or ("의료" in text) or ("지원 대상" in text)


def test_trade_conclusion_sentence_avoids_broken_particle():
    card = _mk_card(
        headline="미 국방부, 앤트로픽 공급망 위험 공식 통보",
        category="국제",
        topic="정책/지정학",
        evidence_count=1,
        trusted_outlet_count=0,
        final_score=83,
        impact_score=73,
    )
    payload = pr._build_structured_news_summary_payload(
        today_kst="2026-03-06",
        final_cards=[card],
        covered_categories=["국제"],
        covered_themes=["외교안보"],
        missing_categories=["경제", "정치", "사회", "문화/예술", "과학/기술"],
    )
    text = str(payload.get("text") or "")
    assert "비용가" not in text


def test_three_line_summary_avoids_generic_core_axis_label():
    cards = [
        _mk_card(
            headline="이탈리아, 테헤란 주재 대사관 일시 폐쇄… 외교 단절 아냐",
            category="정치",
            topic="정책/지정학",
            evidence_count=1,
            trusted_outlet_count=0,
            final_score=83,
            impact_score=73,
        ),
        _mk_card(
            headline="구윤철 오늘 오후 원유 가격 점검…최고가액 지정 검토",
            category="경제",
            topic="에너지",
            evidence_count=1,
            trusted_outlet_count=0,
            final_score=82,
            impact_score=72,
        ),
    ]
    payload = pr._build_structured_news_summary_payload(
        today_kst="2026-03-06",
        final_cards=cards,
        covered_categories=["정치", "경제"],
        covered_themes=["외교안보", "에너지"],
        missing_categories=["국제", "사회", "문화/예술", "과학/기술"],
    )
    text = str(payload.get("text") or "")
    assert "오늘은 핵심과" not in text


def test_geo_card_rejects_housing_context_leak_in_meaning_slots():
    card = _mk_card(
        headline="UAE 체류자 태우러 간 프랑스 전세기, 미사일에 빈손 회TERM",
        category="국제",
        topic="정책/지정학",
        evidence_count=1,
        trusted_outlet_count=0,
        final_score=83,
        impact_score=73,
    )
    card["why_important"] = "주택시장 뉴스는 가격 숫자보다 매도자와 매수자 심리가 먼저 흔들릴 수 있다는 점입니다."
    card["checkpoint"] = "지금은 주택 거래량와 매물 증가 흐름 확인이 우선입니다."
    payload = pr._build_structured_news_summary_payload(
        today_kst="2026-03-06",
        final_cards=[card],
        covered_categories=["국제"],
        covered_themes=["외교안보"],
        missing_categories=["경제", "정치", "사회", "문화/예술", "과학/기술"],
    )
    text = str(payload.get("text") or "")
    assert "주택시장 뉴스" not in text
    assert "주택 거래량와 매물 증가 흐름" not in text


def test_strict_semi_metric_checkpoint_mentions_direction():
    card = _mk_card(
        headline="반도체 업체, 분기 가이던스 재검토와 재고 조정",
        category="과학/기술",
        topic="기술/반도체",
        evidence_count=1,
        trusted_outlet_count=0,
        final_score=83,
        impact_score=73,
    )
    card["what_happened"] = ""
    card["summary"] = ""
    card["facts"] = ["분기 가이던스와 재고 일수 지표를 재검토한다."]
    payload = pr._build_structured_news_summary_payload(
        today_kst="2026-03-06",
        final_cards=[card],
        covered_categories=["과학/기술"],
        covered_themes=["반도체AI"],
        missing_categories=["경제", "국제", "정치", "사회", "문화/예술"],
    )
    text = str(payload.get("text") or "")
    assert (
        ("가이던스가 상향 또는 유지" in text)
        or ("가이던스(상향/유지)" in text)
        or ("가이던스 상향/유지" in text)
    )
    assert ("재고일수" in text) and ("감소" in text)


def test_noise_story_filters_cash_found_story_without_market_context():
    assert pr._is_general_news_noise_story(
        title="쓰레기봉투에 현금 2,500만 원이… 주인을 찾습니다",
        summary="봉투에서 현금이 발견돼 주인을 찾고 있다.",
        topic="일반",
        category="국제",
        outlet="local",
        theme_tags=[],
    )


def test_noise_story_filters_prison_sentence_without_market_context():
    assert pr._is_general_news_noise_story(
        title="징역 20년형 홍콩 반중인사 지미 라이, 항소포기",
        summary="법원 판결 이후 항소를 포기했다.",
        topic="일반",
        category="국제",
        outlet="local",
        theme_tags=[],
    )


def test_passes_strict_min_fill_quality_uses_raised_cutoffs():
    card = _mk_card(
        headline="원달러 변동성 확대 경계",
        category="경제",
        topic="환율",
        evidence_count=2,
        trusted_outlet_count=1,
        final_score=84,
        impact_score=74,
    )
    card["selection_debug"] = {
        "final_semantic_score": 0.69,
        "noise_prior": 0.22,
    }
    card["next_check_line"] = "원/달러와 외국인 수급 지표 동행 여부를 확인해 주세요."
    assert pr._passes_strict_min_fill_quality(card) is True


def test_passes_strict_min_fill_quality_rejects_borderline_cards():
    card = _mk_card(
        headline="지역 정책 점검 회의",
        category="정치",
        topic="정책/지정학",
        evidence_count=2,
        trusted_outlet_count=1,
        final_score=78,
        impact_score=60,
    )
    card["selection_debug"] = {
        "final_semantic_score": 0.67,
        "noise_prior": 0.20,
    }
    assert pr._passes_strict_min_fill_quality(card) is False


def test_policy_execution_watch_checkpoint_is_more_specific():
    card = _mk_card(
        headline="정부, 지역 산업전환 지원 후속 협의체 가동",
        category="정치",
        topic="정책/지정학",
        evidence_count=1,
        trusted_outlet_count=0,
        final_score=79,
        impact_score=67,
    )
    card["what_happened"] = "정부가 산업전환 지원 협의체 가동과 후속 문서 일정을 공지했다."
    card["summary"] = card["what_happened"]
    card["facts"] = ["정책 문서 원문 공개와 시행 일정 공지가 동시에 나왔다."]
    payload = pr._build_structured_news_summary_payload(
        today_kst="2026-03-10",
        final_cards=[card],
        covered_categories=["정치"],
        covered_themes=["정책"],
        missing_categories=["경제", "국제", "사회", "문화/예술", "과학/기술"],
    )
    items = payload.get("items") if isinstance(payload.get("items"), list) else []
    assert items
    checkpoint = str(items[0].get("checkpoint") or "")
    assert "후속 조치 범위" in checkpoint
    assert "관련 지표" not in checkpoint


def test_macro_transmission_checkpoint_mentions_lead_and_flow():
    card = _mk_card(
        headline="원달러 변동성 재확대 경계",
        category="경제",
        topic="환율",
        evidence_count=1,
        trusted_outlet_count=0,
        final_score=80,
        impact_score=70,
    )
    card["what_happened"] = "원/달러와 외국인 수급 지표의 동행 여부를 점검해야 한다는 관측이 나왔다."
    card["summary"] = card["what_happened"]
    card["facts"] = ["원/달러·달러인덱스·외국인 수급 변동성이 동시에 확대됐다."]
    payload = pr._build_structured_news_summary_payload(
        today_kst="2026-03-10",
        final_cards=[card],
        covered_categories=["경제"],
        covered_themes=["환율"],
        missing_categories=["국제", "정치", "사회", "문화/예술", "과학/기술"],
    )
    items = payload.get("items") if isinstance(payload.get("items"), list) else []
    assert items
    checkpoint = str(items[0].get("checkpoint") or "")
    assert "선행 반응" in checkpoint
    assert "업종 원가·수급 지표" in checkpoint


def test_strict_summary_replaces_generic_checkpoint_decision_template():
    card = _mk_card(
        headline="한은 금리·환율 변동성 대응 점검",
        category="경제",
        topic="환율",
        evidence_count=3,
        trusted_outlet_count=1,
        final_score=88,
        impact_score=80,
    )
    card["checkpoint"] = "지금은 체크포인트 확인 후 판단하는 방식이 안전합니다."
    payload = pr._build_structured_news_summary_payload(
        today_kst="2026-03-10",
        final_cards=[card],
        covered_categories=["경제"],
        covered_themes=["환율", "금리"],
        missing_categories=["국제", "정치", "사회", "문화/예술", "과학/기술"],
    )
    text = str(payload.get("text") or "")
    m = re.search(r"## 오늘 3줄 요약\s*(.*?)\n## 핵심 뉴스", text, flags=re.S)
    assert m
    summary_block = m.group(1)
    compressed = re.sub(r"\s+", "", summary_block.lower())
    assert "체크포인트확인후판단하는방식이안전" not in compressed
    assert ("원/달러" in summary_block) or ("국채 2Y·10Y" in summary_block)
