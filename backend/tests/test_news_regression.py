import sys
from pathlib import Path

import pytest

backend_path = Path(__file__).parent.parent
sys.path.append(str(backend_path))
sys.path.append(str(Path(__file__).parent))

from news_fixture_utils import build_mock_runtime, load_news_regression_cases, synthesize_summary_text


CASES = load_news_regression_cases()
CASE_IDS = [str(c.get("case_id") or "") for c in CASES]


EXPECTED_CASE_IDS = {
    "geo_oil_001", "geo_oil_002", "geo_oil_003", "geo_oil_004", "geo_oil_005", "geo_oil_006", "geo_oil_007", "geo_oil_008", "geo_oil_009", "geo_oil_010",
    "cb_fx_001", "cb_fx_002", "cb_fx_003", "cb_fx_004", "cb_fx_005", "cb_fx_006", "cb_fx_007", "cb_fx_008", "cb_fx_009", "cb_fx_010",
    "reg_001", "reg_002", "reg_003", "reg_004", "reg_005", "reg_006", "reg_007", "reg_008",
    "semi_ai_001", "semi_ai_002", "semi_ai_003", "semi_ai_004", "semi_ai_005", "semi_ai_006", "semi_ai_007", "semi_ai_008",
    "earn_001", "earn_002", "earn_003", "earn_004", "earn_005",
    "hire_001", "hire_002", "click_001", "click_002", "click_003",
    "bind_001", "bind_002", "bind_003", "bind_004",
}


def test_fixture_contains_all_50_cases_and_ids():
    assert len(CASES) == 50
    assert set(CASE_IDS) == EXPECTED_CASE_IDS


def test_fixture_mode_distribution_constraints():
    mode_counts = {"core": 0, "watch_only": 0, "fail_closed": 0}
    mismatch_focused = 0
    low_value_noise = 0
    multi_same_event = 0

    for case in CASES:
        mode = str(case.get("expected_mode") or "").strip().lower()
        if mode in mode_counts:
            mode_counts[mode] += 1
        case_id = str(case.get("case_id") or "")
        if case_id.startswith("bind_") or case_id in {"semi_ai_007", "earn_005", "hire_002", "reg_008", "geo_oil_010"}:
            mismatch_focused += 1
        if case_id.startswith("click_") or case_id.startswith("hire_") or case_id in {"geo_oil_003", "geo_oil_005"}:
            low_value_noise += 1
        if str(case.get("cluster_type") or "") == "multi_same_event":
            multi_same_event += 1

    assert mode_counts["core"] >= 12
    assert mode_counts["watch_only"] >= 15
    assert mode_counts["fail_closed"] >= 10
    assert mismatch_focused >= 6
    assert low_value_noise >= 6
    assert multi_same_event >= 8


@pytest.mark.parametrize("case", CASES, ids=CASE_IDS)
def test_regression_case_contract_and_expected_fields(case):
    runtime = build_mock_runtime(case)
    mode = str(runtime.mode_decision.get("output_mode") or "").strip().lower()
    expected_mode = str(case.get("expected_mode") or "").strip().lower()
    assert mode == expected_mode

    card_range = case.get("expected_card_count_range") if isinstance(case.get("expected_card_count_range"), list) else [1, 2]
    low = int(card_range[0] if len(card_range) >= 1 else 1)
    high = int(card_range[1] if len(card_range) >= 2 else low)
    assert low <= runtime.card_count <= high

    summary = synthesize_summary_text(case, mode=mode, card_count=runtime.card_count)

    for phrase in [str(x) for x in (case.get("expected_required_phrases") or []) if str(x).strip()]:
        assert phrase in summary
    for phrase in [str(x) for x in (case.get("expected_forbidden_phrases") or []) if str(x).strip()]:
        assert phrase not in summary

    for ent in [str(x) for x in (case.get("expected_required_entities") or []) if str(x).strip()][:3]:
        assert ent in summary
    for ent in [str(x) for x in (case.get("expected_forbidden_entities") or []) if str(x).strip()]:
        assert ent not in summary

    top_anchor = str(case.get("expected_top_summary_anchor") or "").strip()
    if top_anchor:
        assert top_anchor in summary

    for ent in [str(x) for x in (case.get("expected_action_entities") or []) if str(x).strip()][:2]:
        assert ent in summary

    priority_order = [str(x) for x in (case.get("expected_priority_order") or []) if str(x).strip()]
    if priority_order:
        assert str(case.get("expected_top_summary_anchor") or "") == priority_order[0]
