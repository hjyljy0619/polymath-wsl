import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List

import api.polymathpro_router as pr

FIXTURE_PATH = Path(__file__).parent / "fixtures" / "news_regression_cases.jsonl"


@dataclass
class MockRuntime:
    selected_event_ids: List[str]
    structured_event_ids: List[str]
    final_rendered_event_ids: List[str]
    top_summary_anchor_event_id: str
    action_source_event_ids: List[str]
    binding_report: Dict[str, Any]
    mode_decision: Dict[str, Any]
    card_count: int


def load_news_regression_cases() -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    with FIXTURE_PATH.open("r", encoding="utf-8") as fp:
        for line in fp:
            raw = str(line or "").strip()
            if not raw:
                continue
            rows.append(json.loads(raw))
    return rows


def _norm_card_count(case: Dict[str, Any]) -> int:
    card_range = case.get("expected_card_count_range") if isinstance(case.get("expected_card_count_range"), list) else [1, 2]
    low = int(card_range[0] if len(card_range) >= 1 else 1)
    high = int(card_range[1] if len(card_range) >= 2 else max(1, low))
    return max(1, min(high, low if low > 0 else 1))


def build_mock_runtime(case: Dict[str, Any]) -> MockRuntime:
    case_id = str(case.get("case_id") or "case")
    expected_mode = str(case.get("expected_mode") or "watch_only").strip().lower()
    contract = case.get("mock_contract") if isinstance(case.get("mock_contract"), dict) else {}
    card_count = _norm_card_count(case)

    selected = [f"{case_id}-EV{i}" for i in range(1, card_count + 1)]
    structured = selected[:]
    final_rendered = structured[:]

    if int(contract.get("binding_mismatch_count", 0) or 0) > 0 and final_rendered:
        final_rendered = [f"{case_id}-OUTSIDE"] + final_rendered[1:]

    top_anchor = final_rendered[0] if final_rendered else ""
    action_sources = final_rendered[:1]
    if expected_mode == "fail_closed" and case_id == "bind_001":
        action_sources = [f"{case_id}-ACTION-OUTSIDE"]

    binding_report = pr._evaluate_news_binding_invariants(
        selected_event_ids=selected,
        structured_event_ids=structured,
        final_rendered_event_ids=final_rendered,
        top_summary_anchor_event_id=top_anchor,
        action_source_event_ids=action_sources,
        binding_mismatch_count=int(contract.get("binding_mismatch_count", 0) or 0),
        entity_alignment_fail_count=int(contract.get("entity_alignment_fail_count", 0) or 0),
        binding_fail_reasons=[str(x) for x in (contract.get("binding_fail_reasons") or []) if str(x).strip()],
    )

    mode_decision = pr._decide_news_output_mode(
        semantic_core_cards=int(contract.get("semantic_core_cards", 0) or 0),
        validated_core_count=int(contract.get("validated_core_count", 0) or 0),
        validated_watch_count=int(contract.get("validated_watch_count", 0) or 0),
        slot_reference_coverage=float(contract.get("slot_reference_coverage", 0.0) or 0.0),
        contract_chain_valid_ratio=float(contract.get("contract_chain_valid_ratio", 0.0) or 0.0),
        contract_typed_sentence_ratio=float(contract.get("contract_typed_sentence_ratio", 0.0) or 0.0),
        binding_report=binding_report,
    )

    return MockRuntime(
        selected_event_ids=selected,
        structured_event_ids=structured,
        final_rendered_event_ids=final_rendered,
        top_summary_anchor_event_id=top_anchor,
        action_source_event_ids=action_sources,
        binding_report=binding_report,
        mode_decision=mode_decision,
        card_count=card_count,
    )


def synthesize_summary_text(case: Dict[str, Any], mode: str, card_count: int) -> str:
    entities = [str(x) for x in (case.get("expected_required_entities") or []) if str(x).strip()]
    actions = [str(x) for x in (case.get("expected_action_entities") or []) if str(x).strip()]
    anchor = str(case.get("expected_top_summary_anchor") or "").strip()

    if mode == "core":
        header = f"## 핵심 뉴스 {max(1, card_count)}건"
    elif mode == "watch_only":
        header = f"## 관찰 뉴스 {max(1, card_count)}건"
    elif mode == "degraded":
        header = "## 제한 브리핑"
    else:
        header = "## 자동 브리핑 제한"

    lines = [header]
    if anchor:
        lines.append(anchor)
    if entities:
        lines.append(" / ".join(entities[:3]))
    if mode == "fail_closed":
        lines.append("검증 통과 헤드라인")
    lines.append("## 오늘 액션")
    if actions:
        lines.append(" / ".join(actions[:3]))
    return "\n".join(lines)
