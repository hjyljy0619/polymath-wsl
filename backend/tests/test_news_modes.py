import sys
from pathlib import Path

backend_path = Path(__file__).parent.parent
sys.path.append(str(backend_path))

import api.polymathpro_router as pr


def test_mode_watch_only_when_semantic_core_zero_and_binding_ok():
    binding_report = pr._evaluate_news_binding_invariants(
        selected_event_ids=["E1", "E2"],
        structured_event_ids=["E1", "E2"],
        final_rendered_event_ids=["E1", "E2"],
        top_summary_anchor_event_id="E1",
        action_source_event_ids=["E1"],
        binding_mismatch_count=0,
        entity_alignment_fail_count=0,
        binding_fail_reasons=[],
    )
    out = pr._decide_news_output_mode(
        semantic_core_cards=0,
        validated_core_count=0,
        validated_watch_count=2,
        slot_reference_coverage=0.9,
        contract_chain_valid_ratio=0.9,
        contract_typed_sentence_ratio=0.9,
        binding_report=binding_report,
    )
    assert out["output_mode"] in {"watch_only", "fail_closed"}
    assert out["output_mode"] == "watch_only"


def test_mode_not_core_when_slot_reference_zero():
    binding_report = pr._evaluate_news_binding_invariants(
        selected_event_ids=["E1"],
        structured_event_ids=["E1"],
        final_rendered_event_ids=["E1"],
        top_summary_anchor_event_id="E1",
        action_source_event_ids=["E1"],
        binding_mismatch_count=0,
        entity_alignment_fail_count=0,
        binding_fail_reasons=[],
    )
    out = pr._decide_news_output_mode(
        semantic_core_cards=2,
        validated_core_count=1,
        validated_watch_count=0,
        slot_reference_coverage=0.0,
        contract_chain_valid_ratio=0.9,
        contract_typed_sentence_ratio=0.9,
        binding_report=binding_report,
    )
    assert out["output_mode"] != "core"
    assert out["output_mode"] == "fail_closed"


def test_mode_normal_forbidden_when_contract_chain_zero():
    binding_report = pr._evaluate_news_binding_invariants(
        selected_event_ids=["E1"],
        structured_event_ids=["E1"],
        final_rendered_event_ids=["E1"],
        top_summary_anchor_event_id="E1",
        action_source_event_ids=["E1"],
        binding_mismatch_count=0,
        entity_alignment_fail_count=0,
        binding_fail_reasons=[],
    )
    out = pr._decide_news_output_mode(
        semantic_core_cards=2,
        validated_core_count=1,
        validated_watch_count=0,
        slot_reference_coverage=0.9,
        contract_chain_valid_ratio=0.0,
        contract_typed_sentence_ratio=0.9,
        binding_report=binding_report,
    )
    assert out["output_mode"] == "fail_closed"


def test_mode_normal_forbidden_when_contract_typed_zero():
    binding_report = pr._evaluate_news_binding_invariants(
        selected_event_ids=["E1"],
        structured_event_ids=["E1"],
        final_rendered_event_ids=["E1"],
        top_summary_anchor_event_id="E1",
        action_source_event_ids=["E1"],
        binding_mismatch_count=0,
        entity_alignment_fail_count=0,
        binding_fail_reasons=[],
    )
    out = pr._decide_news_output_mode(
        semantic_core_cards=2,
        validated_core_count=1,
        validated_watch_count=0,
        slot_reference_coverage=0.9,
        contract_chain_valid_ratio=0.9,
        contract_typed_sentence_ratio=0.0,
        binding_report=binding_report,
    )
    assert out["output_mode"] == "fail_closed"


def test_watch_only_allows_zero_contract_kpis_when_no_core_context():
    binding_report = pr._evaluate_news_binding_invariants(
        selected_event_ids=["E1", "E2"],
        structured_event_ids=["E1", "E2"],
        final_rendered_event_ids=["E1", "E2"],
        top_summary_anchor_event_id="E1",
        action_source_event_ids=["E1"],
        binding_mismatch_count=0,
        entity_alignment_fail_count=0,
        binding_fail_reasons=[],
    )
    out = pr._decide_news_output_mode(
        semantic_core_cards=0,
        validated_core_count=0,
        validated_watch_count=2,
        slot_reference_coverage=0.0,
        contract_chain_valid_ratio=0.0,
        contract_typed_sentence_ratio=0.0,
        binding_report=binding_report,
    )
    assert out["output_mode"] == "watch_only"
