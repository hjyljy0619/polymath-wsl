#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Tuple


DEFAULT_FIXTURE_PATH = Path("backend/tests/fixtures/news_regression_cases.jsonl")
DEFAULT_METRICS_PATH = Path("backend/data/learning/news_release_metrics.json")
DEFAULT_LIVE_PATH = Path("backend/data/learning/news_live_guardrails.json")


@dataclass
class GateResult:
    name: str
    passed: bool
    detail: str


def _load_json(path: Path) -> Dict[str, Any]:
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _load_cases(path: Path) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    if not path.exists():
        return rows
    with path.open("r", encoding="utf-8") as fp:
        for line in fp:
            raw = str(line or "").strip()
            if not raw:
                continue
            rows.append(json.loads(raw))
    return rows


def _fixture_summary(cases: List[Dict[str, Any]]) -> Dict[str, Any]:
    mode_counts: Dict[str, int] = {"core": 0, "watch_only": 0, "degraded": 0, "fail_closed": 0}
    for case in cases:
        mode = str(case.get("expected_mode") or "").strip().lower()
        mode_counts[mode] = int(mode_counts.get(mode, 0) or 0) + 1
    return {"total_cases": len(cases), "mode_counts": mode_counts}


def evaluate_release_gates(
    *,
    fixture_cases: List[Dict[str, Any]],
    metrics: Dict[str, Any],
    live_stats: Dict[str, Any],
) -> Dict[str, Any]:
    fixture_info = _fixture_summary(fixture_cases)

    checks: List[GateResult] = []

    fixture_pass_rate = float(metrics.get("fixture_pass_rate", 0.0) or 0.0)
    checks.append(
        GateResult(
            "fixture_pass_rate>=0.90",
            fixture_pass_rate >= 0.90,
            f"fixture_pass_rate={fixture_pass_rate:.3f}",
        )
    )

    binding_pass_rate = float(metrics.get("binding_tests_pass_rate", 0.0) or 0.0)
    checks.append(
        GateResult(
            "binding_tests_pass_rate==1.0",
            binding_pass_rate >= 1.0,
            f"binding_tests_pass_rate={binding_pass_rate:.3f}",
        )
    )

    fail_closed_leak = int(metrics.get("fail_closed_expected_normal_output", 999) or 0)
    checks.append(
        GateResult(
            "fail_closed_expected_normal_output==0",
            fail_closed_leak == 0,
            f"fail_closed_expected_normal_output={fail_closed_leak}",
        )
    )

    watch_core_leak = int(metrics.get("watch_only_expected_core_output", 999) or 0)
    checks.append(
        GateResult(
            "watch_only_expected_core_output==0",
            watch_core_leak == 0,
            f"watch_only_expected_core_output={watch_core_leak}",
        )
    )

    fact_purity = float(metrics.get("fact_purity_rate", 0.0) or 0.0)
    checks.append(GateResult("fact_purity_rate>=0.90", fact_purity >= 0.90, f"fact_purity_rate={fact_purity:.3f}"))

    operator_leak = float(metrics.get("operator_leak_rate", metrics.get("operator_leak_ratio", 1.0)) or 0.0)
    checks.append(GateResult("operator_leak_rate<=0.05", operator_leak <= 0.05, f"operator_leak_rate={operator_leak:.3f}"))

    path_specificity = float(metrics.get("path_specificity_rate", 0.0) or 0.0)
    checks.append(
        GateResult(
            "path_specificity_rate>=0.80",
            path_specificity >= 0.80,
            f"path_specificity_rate={path_specificity:.3f}",
        )
    )

    summary_anchor_alignment = float(metrics.get("summary_anchor_alignment", 0.0) or 0.0)
    checks.append(
        GateResult(
            "summary_anchor_alignment>=0.95",
            summary_anchor_alignment >= 0.95,
            f"summary_anchor_alignment={summary_anchor_alignment:.3f}",
        )
    )

    shadow_binding_fail = int(live_stats.get("shadow_2d_binding_fail", 999) or 0)
    checks.append(
        GateResult(
            "shadow_2d_binding_fail==0",
            shadow_binding_fail == 0,
            f"shadow_2d_binding_fail={shadow_binding_fail}",
        )
    )

    shadow_entity_fail = int(live_stats.get("shadow_2d_entity_alignment_fail", 999) or 0)
    checks.append(
        GateResult(
            "shadow_2d_entity_alignment_fail==0",
            shadow_entity_fail == 0,
            f"shadow_2d_entity_alignment_fail={shadow_entity_fail}",
        )
    )

    spot_accept = int(live_stats.get("manual_spot_accept_count", 0) or 0)
    spot_total = int(live_stats.get("manual_spot_total", 0) or 0)
    spot_ok = spot_total >= 10 and spot_accept >= 8
    checks.append(
        GateResult(
            "manual_spot_check>=8/10",
            spot_ok,
            f"manual_spot_accept_count={spot_accept}, manual_spot_total={spot_total}",
        )
    )

    release_allowed = all(c.passed for c in checks)

    rollback_triggers: List[str] = []
    if int(live_stats.get("binding_fail_count", 0) or 0) >= 1:
        rollback_triggers.append("binding_fail>=1")
    if int(live_stats.get("entity_mismatch_count", 0) or 0) >= 1:
        rollback_triggers.append("entity_mismatch>=1")
    if int(live_stats.get("watch_only_core_generated", 0) or 0) >= 1:
        rollback_triggers.append("watch_only_day_core_generated")
    if int(live_stats.get("slot_reference_drop_alert", 0) or 0) >= 1:
        rollback_triggers.append("slot_reference_drop")
    if int(live_stats.get("obvious_live_failure", 0) or 0) >= 1:
        rollback_triggers.append("obvious_live_failure")

    return {
        "fixture_summary": fixture_info,
        "checks": [{"name": c.name, "passed": c.passed, "detail": c.detail} for c in checks],
        "release_allowed": release_allowed,
        "rollback_triggers": rollback_triggers,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="News release/rollback gate checks")
    parser.add_argument("--fixtures", type=Path, default=DEFAULT_FIXTURE_PATH)
    parser.add_argument("--metrics-json", type=Path, default=DEFAULT_METRICS_PATH)
    parser.add_argument("--live-json", type=Path, default=DEFAULT_LIVE_PATH)
    parser.add_argument("--out", type=Path, default=Path("backend/data/learning/news_release_gate_report.json"))
    args = parser.parse_args()

    fixture_cases = _load_cases(args.fixtures)
    metrics = _load_json(args.metrics_json)
    live_stats = _load_json(args.live_json)

    report = evaluate_release_gates(
        fixture_cases=fixture_cases,
        metrics=metrics,
        live_stats=live_stats,
    )

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
