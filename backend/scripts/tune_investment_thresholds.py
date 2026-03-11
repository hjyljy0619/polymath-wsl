#!/usr/bin/env python3
from __future__ import annotations

import argparse
import glob
import json
import random
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple


PROJECT_ROOT = Path(__file__).resolve().parents[2]
BACKEND_ROOT = PROJECT_ROOT / "backend"
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from polymath.emergence.investment_pipeline import (  # noqa: E402
    DEFAULT_INVESTMENT_THRESHOLDS,
    EmergenceInvestPipeline,
)


def _read_json(path: Path) -> Dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _fixture_paths(values: Iterable[str]) -> List[Path]:
    paths: List[Path] = []
    for raw in values:
        if any(ch in raw for ch in "*?[]"):
            paths.extend(Path(p) for p in sorted(glob.glob(raw)))
        else:
            paths.append(Path(raw))
    out: List[Path] = []
    seen = set()
    for p in paths:
        rp = p.resolve()
        if rp in seen:
            continue
        seen.add(rp)
        out.append(p)
    return out


class _NoopLLM:
    def generate(self, *_args: Any, **_kwargs: Any) -> str:
        return "{}"


class _NoopSearch:
    def fetch_today_news(self) -> List[Dict[str, Any]]:
        return []


class _NoopVault:
    pass


def _make_pipeline(thresholds: Dict[str, Any]) -> EmergenceInvestPipeline:
    return EmergenceInvestPipeline(_NoopLLM(), _NoopLLM(), _NoopSearch(), _NoopVault(), threshold_overrides=thresholds)


def _normalize_record(row: Dict[str, Any], pipeline: EmergenceInvestPipeline) -> Dict[str, Any] | None:
    if not isinstance(row, dict):
        return None
    if "ticker" in row and "score" in row and "abstain" in row and "liquidity_flag" in row:
        return {
            "ticker": str(row.get("ticker", "")).upper(),
            "score": row.get("score"),
            "abstain": bool(row.get("abstain")),
            "liquidity_flag": str(row.get("liquidity_flag") or "unknown"),
            "weak_signal": bool(row.get("weak_signal", False)),
            "signal_text": str(row.get("signal_text") or ""),
        }
    return pipeline._extract_ticker_record(row)


def _build_pool_ctx(pool_raw: Dict[str, Any], pipeline: EmergenceInvestPipeline, limit: int = 20) -> Dict[str, Any]:
    rows = pool_raw.get("records")
    if not isinstance(rows, list):
        rows = []

    source_default = str(pool_raw.get("source") or "fixture_pool")
    source_rank_default = int(pool_raw.get("source_rank", 0))

    ranked: List[Dict[str, Any]] = []
    for idx, row in enumerate(rows, 1):
        rec = _normalize_record(row, pipeline)
        if not rec:
            continue
        ranked.append(
            {
                **rec,
                "order": int(row.get("order", idx)) if isinstance(row, dict) else idx,
                "source_rank": int(row.get("source_rank", source_rank_default)) if isinstance(row, dict) else source_rank_default,
                "source": str(row.get("source", source_default)) if isinstance(row, dict) else source_default,
            }
        )

    ranked.sort(
        key=lambda x: (
            1 if x.get("abstain") else 0,
            int(x.get("source_rank", 9)),
            1 if isinstance(x.get("score"), (int, float)) and float(x.get("score")) <= 0 else 0,
            -(x.get("score") if isinstance(x.get("score"), (int, float)) else 0),
            int(x.get("order", 9999)),
        )
    )

    seen = set()
    tickers: List[str] = []
    input_tickers = pool_raw.get("tickers")
    if isinstance(input_tickers, list):
        for tk in input_tickers:
            t = str(tk or "").strip().upper()
            if not t or t in seen:
                continue
            seen.add(t)
            tickers.append(t)
            if len(tickers) >= limit:
                break

    if len(tickers) < limit:
        for row in ranked:
            t = str(row.get("ticker") or "").strip().upper()
            if not t or t in seen:
                continue
            seen.add(t)
            tickers.append(t)
            if len(tickers) >= limit:
                break

    src = pool_raw.get("sources")
    if isinstance(src, list) and src:
        sources = [str(x) for x in src if str(x).strip()]
    else:
        source_names = [str(x.get("source")) for x in ranked if str(x.get("source", "")).strip()]
        sources = list(dict.fromkeys(source_names))

    return {"tickers": tickers[:limit], "sources": sources, "records": ranked}


def _count_status(items: List[Dict[str, Any]]) -> Dict[str, int]:
    out = {"BUY": 0, "WATCH": 0, "HEDGE": 0}
    for row in items:
        status = str(row.get("status") or "").upper()
        if status in out:
            out[status] += 1
    return out


def _extract_tickers(items: List[Dict[str, Any]], status: str, asset_type: Optional[str] = None) -> List[str]:
    out: List[str] = []
    for row in items:
        if str(row.get("status") or "").upper() != status:
            continue
        if asset_type and str(row.get("asset_type") or "").lower() != asset_type.lower():
            continue
        tk = str(row.get("ticker") or "").strip().upper()
        if tk:
            out.append(tk)
    return out


def _build_summary(plan: Dict[str, Any]) -> Dict[str, Any]:
    kr_items = plan.get("items_kr") if isinstance(plan.get("items_kr"), list) else []
    us_items = plan.get("items_us") if isinstance(plan.get("items_us"), list) else []
    gate = plan.get("market_gate") if isinstance(plan.get("market_gate"), dict) else {}

    return {
        "market_gate": {
            "regime": gate.get("regime"),
            "regime_label": gate.get("regime_label"),
            "risk_score": gate.get("risk_score"),
            "top_pick_enabled": gate.get("top_pick_enabled"),
            "new_buy_allowed": gate.get("new_buy_allowed"),
        },
        "top_picks": {
            "kr": plan.get("top_pick_kr"),
            "us": plan.get("top_pick_us"),
            "overall": plan.get("top_pick_overall"),
        },
        "kr7": plan.get("kr7", []),
        "us7": plan.get("us7", []),
        "selection_formula": plan.get("selection_formula"),
        "status_counts": {
            "kr": _count_status(kr_items),
            "us": _count_status(us_items),
            "all": _count_status(kr_items + us_items),
        },
        "equity_buy_tickers": {
            "kr": _extract_tickers(kr_items, status="BUY", asset_type="equity"),
            "us": _extract_tickers(us_items, status="BUY", asset_type="equity"),
        },
        "defensive_hedge_tickers": {
            "kr": _extract_tickers(kr_items, status="HEDGE", asset_type="defensive"),
            "us": _extract_tickers(us_items, status="HEDGE", asset_type="defensive"),
        },
    }


def _count_diff(left: Any, right: Any) -> int:
    if type(left) != type(right):
        return 1
    if isinstance(left, dict):
        left_keys = set(left.keys())
        right_keys = set(right.keys())
        cnt = len(left_keys ^ right_keys)
        for k in left_keys & right_keys:
            cnt += _count_diff(left[k], right[k])
        return cnt
    if isinstance(left, list):
        cnt = abs(len(left) - len(right))
        for lv, rv in zip(left, right):
            cnt += _count_diff(lv, rv)
        return cnt
    return 0 if left == right else 1


def _guardrail_penalty(actual: Dict[str, Any]) -> int:
    penalty = 0
    gate = actual.get("market_gate") if isinstance(actual.get("market_gate"), dict) else {}
    regime = str(gate.get("regime") or "")
    top_enabled = bool(gate.get("top_pick_enabled", True))
    top = actual.get("top_picks") if isinstance(actual.get("top_picks"), dict) else {}
    eq = actual.get("equity_buy_tickers") if isinstance(actual.get("equity_buy_tickers"), dict) else {}

    kr_buy = eq.get("kr") if isinstance(eq.get("kr"), list) else []
    us_buy = eq.get("us") if isinstance(eq.get("us"), list) else []
    if regime == "risk_off" and (kr_buy or us_buy):
        penalty += 100
    if not top_enabled and any(top.get(k) for k in ("kr", "us", "overall")):
        penalty += 100
    return penalty


def _load_fixtures(paths: List[Path]) -> List[Dict[str, Any]]:
    fixtures: List[Dict[str, Any]] = []
    for path in paths:
        payload = _read_json(path)
        if not isinstance(payload.get("expected_summary"), dict):
            raise ValueError(f"fixture missing expected_summary: {path}")
        if not isinstance(payload.get("news_items"), list):
            raise ValueError(f"fixture news_items must be list: {path}")
        if not isinstance(payload.get("pool"), dict):
            raise ValueError(f"fixture pool must be object: {path}")
        payload["_path"] = str(path)
        payload["_name"] = str(payload.get("name") or path.stem)
        fixtures.append(payload)
    if not fixtures:
        raise ValueError("no fixtures loaded")
    return fixtures


def _evaluate_thresholds(thresholds: Dict[str, Any], fixtures: List[Dict[str, Any]]) -> Tuple[float, Dict[str, Any]]:
    total_loss = 0.0
    rows: List[Dict[str, Any]] = []

    for fx in fixtures:
        p = _make_pipeline(thresholds)
        pool_ctx = _build_pool_ctx(fx["pool"], p)
        p._collect_fallback_ticker_pool = lambda limit=20, pc=pool_ctx: pc  # type: ignore[method-assign]

        plan = p._build_fallback_ticker_plan(news_items=fx["news_items"])
        actual_summary = _build_summary(plan)
        diff = _count_diff(fx["expected_summary"], actual_summary)
        penalty = _guardrail_penalty(actual_summary)
        loss = float(diff + penalty)
        total_loss += loss
        rows.append(
            {
                "name": fx["_name"],
                "diff_count": int(diff),
                "guardrail_penalty": int(penalty),
                "loss": loss,
                "actual_regime": actual_summary.get("market_gate", {}).get("regime"),
                "expected_regime": fx["expected_summary"].get("market_gate", {}).get("regime"),
            }
        )

    return float(total_loss), {"fixtures": rows}


def _sample_thresholds_with_random(rng: random.Random) -> Dict[str, Any]:
    t = dict(DEFAULT_INVESTMENT_THRESHOLDS)
    t["risk_off_score_min"] = rng.randint(4, 10)
    t["risk_off_strong_hits_min"] = rng.randint(2, 5)
    t["risk_on_score_max"] = rng.randint(-1, 3)
    t["risk_on_relief_hits_min"] = rng.randint(1, 3)
    t["buy_score_unit_min"] = round(rng.uniform(0.20, 0.45), 4)
    t["buy_liquidity_min"] = round(rng.uniform(0.40, 0.70), 4)
    t["actionable_score_unit_min"] = round(rng.uniform(0.20, 0.45), 4)
    t["actionable_accel_min"] = round(rng.uniform(0.35, 0.60), 4)
    t["risk_on_accel_min"] = round(rng.uniform(0.40, 0.65), 4)
    t["neutral_accel_min"] = round(rng.uniform(max(t["risk_on_accel_min"], 0.48), 0.75), 4)
    t["risk_on_composite_min"] = round(rng.uniform(0.40, 0.60), 4)
    t["neutral_composite_min"] = round(rng.uniform(max(t["risk_on_composite_min"], 0.48), 0.75), 4)
    t["risk_off_keep_count"] = rng.randint(3, 5)
    t["defensive_target_count"] = rng.randint(2, 4)
    return EmergenceInvestPipeline._sanitize_thresholds(t)


def _tune_with_optuna(fixtures: List[Dict[str, Any]], trials: int, seed: int) -> Tuple[Dict[str, Any], float, Dict[str, Any]]:
    import optuna  # type: ignore

    best_meta: Dict[str, Any] = {}

    def objective(trial: Any) -> float:
        t = dict(DEFAULT_INVESTMENT_THRESHOLDS)
        t["risk_off_score_min"] = trial.suggest_int("risk_off_score_min", 4, 10)
        t["risk_off_strong_hits_min"] = trial.suggest_int("risk_off_strong_hits_min", 2, 5)
        t["risk_on_score_max"] = trial.suggest_int("risk_on_score_max", -1, 3)
        t["risk_on_relief_hits_min"] = trial.suggest_int("risk_on_relief_hits_min", 1, 3)
        t["buy_score_unit_min"] = trial.suggest_float("buy_score_unit_min", 0.20, 0.45)
        t["buy_liquidity_min"] = trial.suggest_float("buy_liquidity_min", 0.40, 0.70)
        t["actionable_score_unit_min"] = trial.suggest_float("actionable_score_unit_min", 0.20, 0.45)
        t["actionable_accel_min"] = trial.suggest_float("actionable_accel_min", 0.35, 0.60)
        t["risk_on_accel_min"] = trial.suggest_float("risk_on_accel_min", 0.40, 0.65)
        t["neutral_accel_min"] = trial.suggest_float("neutral_accel_min", t["risk_on_accel_min"], 0.75)
        t["risk_on_composite_min"] = trial.suggest_float("risk_on_composite_min", 0.40, 0.60)
        t["neutral_composite_min"] = trial.suggest_float("neutral_composite_min", t["risk_on_composite_min"], 0.75)
        t["risk_off_keep_count"] = trial.suggest_int("risk_off_keep_count", 3, 5)
        t["defensive_target_count"] = trial.suggest_int("defensive_target_count", 2, 4)
        t = EmergenceInvestPipeline._sanitize_thresholds(t)
        loss, meta = _evaluate_thresholds(t, fixtures)
        trial.set_user_attr("eval", meta)
        return loss

    sampler = optuna.samplers.TPESampler(seed=seed)
    study = optuna.create_study(direction="minimize", sampler=sampler)
    study.optimize(objective, n_trials=trials)
    best = EmergenceInvestPipeline._sanitize_thresholds(study.best_params)
    best_loss, best_meta = _evaluate_thresholds(best, fixtures)
    return best, best_loss, best_meta


def _tune_with_random(fixtures: List[Dict[str, Any]], trials: int, seed: int) -> Tuple[Dict[str, Any], float, Dict[str, Any]]:
    rng = random.Random(seed)
    best = EmergenceInvestPipeline._sanitize_thresholds(dict(DEFAULT_INVESTMENT_THRESHOLDS))
    best_loss, best_meta = _evaluate_thresholds(best, fixtures)
    for _ in range(max(1, trials)):
        cand = _sample_thresholds_with_random(rng)
        loss, meta = _evaluate_thresholds(cand, fixtures)
        if loss < best_loss:
            best, best_loss, best_meta = cand, loss, meta
    return best, best_loss, best_meta


def main() -> int:
    parser = argparse.ArgumentParser(description="Tune investment fallback thresholds with Optuna (or random fallback).")
    parser.add_argument("--fixtures", action="append", default=[], help="Fixture path/glob.")
    parser.add_argument("--trials", type=int, default=80)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--out", default=str(BACKEND_ROOT / "data" / "investment_thresholds.json"))
    parser.add_argument(
        "--report-out",
        default=str(PROJECT_ROOT / "skills" / "polymath-investment-ops" / "tmp" / "threshold_tuning_report.json"),
    )
    args = parser.parse_args()

    fixture_globs = args.fixtures or [str(PROJECT_ROOT / "skills" / "polymath-investment-ops" / "fixtures" / "replay_*.json")]
    fixture_paths = _fixture_paths(fixture_globs)
    fixtures = _load_fixtures(fixture_paths)

    engine = "random_search"
    try:
        best, best_loss, best_meta = _tune_with_optuna(fixtures, trials=args.trials, seed=args.seed)
        engine = "optuna_tpe"
    except Exception:
        best, best_loss, best_meta = _tune_with_random(fixtures, trials=args.trials, seed=args.seed)

    baseline = EmergenceInvestPipeline._sanitize_thresholds(dict(DEFAULT_INVESTMENT_THRESHOLDS))
    baseline_loss, baseline_meta = _evaluate_thresholds(baseline, fixtures)
    if baseline_loss <= best_loss:
        best, best_loss, best_meta = baseline, baseline_loss, baseline_meta
        engine = engine + "+baseline_guard"

    threshold_payload = {
        "schema_version": "investment_thresholds.v1",
        "updated_at": datetime.now().isoformat(timespec="seconds"),
        "engine": engine,
        "trials": int(args.trials),
        "best_loss": float(best_loss),
        "baseline_loss": float(baseline_loss),
        "thresholds": best,
        "notes": "Loaded by EmergenceInvestPipeline from POLYMATH_INVESTMENT_THRESHOLDS_PATH or backend/data/investment_thresholds.json",
    }
    report_payload = {
        "summary": threshold_payload,
        "fixture_eval": best_meta,
        "fixtures": [str(p) for p in fixture_paths],
    }

    _write_json(Path(args.out), threshold_payload)
    _write_json(Path(args.report_out), report_payload)
    print(f"[OK] thresholds saved: {args.out}")
    print(f"[OK] tuning report saved: {args.report_out}")
    print(f"[INFO] engine={engine} best_loss={best_loss}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
