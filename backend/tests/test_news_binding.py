import sys
from pathlib import Path

backend_path = Path(__file__).parent.parent
sys.path.append(str(backend_path))
sys.path.append(str(Path(__file__).parent))

from news_fixture_utils import build_mock_runtime, load_news_regression_cases


CASES = load_news_regression_cases()


def test_binding_invariants_match_for_non_fail_closed_cases():
    for case in CASES:
        if str(case.get("expected_mode") or "").strip().lower() == "fail_closed":
            continue
        runtime = build_mock_runtime(case)
        report = runtime.binding_report
        assert runtime.selected_event_ids == runtime.structured_event_ids == runtime.final_rendered_event_ids
        assert int(report.get("summary_anchor_match", 0) or 0) == 1
        assert (report.get("action_outside_rendered_event_ids") or []) == []
        assert int(report.get("binding_mismatch_count", 0) or 0) == 0
        assert int(report.get("entity_alignment_fail_count", 0) or 0) == 0


def test_binding_failures_detected_for_fail_closed_cases():
    fail_cases = [c for c in CASES if str(c.get("expected_mode") or "").strip().lower() == "fail_closed"]
    assert len(fail_cases) >= 10
    detected = 0
    for case in fail_cases:
        runtime = build_mock_runtime(case)
        report = runtime.binding_report
        reasons = report.get("fail_reasons") if isinstance(report.get("fail_reasons"), list) else []
        mismatch = int(report.get("binding_mismatch_count", 0) or 0)
        entity_fail = int(report.get("entity_alignment_fail_count", 0) or 0)
        mode = str(runtime.mode_decision.get("output_mode") or "").strip().lower()
        if mismatch > 0 or entity_fail > 0 or reasons or mode == "fail_closed":
            detected += 1
    assert detected == len(fail_cases)


def test_binding_contract_identity_requirements():
    runtime = build_mock_runtime(
        {
            "case_id": "bind_contract_smoke",
            "expected_mode": "core",
            "expected_card_count_range": [2, 2],
            "mock_contract": {
                "semantic_core_cards": 2,
                "validated_core_count": 1,
                "validated_watch_count": 1,
                "slot_reference_coverage": 0.9,
                "contract_chain_valid_ratio": 0.9,
                "contract_typed_sentence_ratio": 0.9,
                "binding_mismatch_count": 0,
                "entity_alignment_fail_count": 0,
                "binding_fail_reasons": [],
            },
        }
    )
    report = runtime.binding_report
    assert report.get("selected_event_ids") == report.get("structured_event_ids")
    assert report.get("structured_event_ids") == report.get("final_rendered_event_ids")
    assert report.get("top_summary_anchor_event_id") == report.get("final_rendered_event_ids")[0]
    action_ids = set(report.get("action_source_event_ids") or [])
    rendered_ids = set(report.get("final_rendered_event_ids") or [])
    assert action_ids.issubset(rendered_ids)
