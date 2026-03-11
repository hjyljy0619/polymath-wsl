#!/usr/bin/env python3
from __future__ import annotations

import argparse
import glob
import json
import sys
from pathlib import Path
from typing import Any, Dict, Iterable, List, Tuple


ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "backend"))

from polymath.emergence.investment_pipeline import EmergenceInvestPipeline  # noqa: E402


class _NoopLLM:
    def generate(self, *_args: Any, **_kwargs: Any) -> str:
        return "{}"


class _NoopSearch:
    def fetch_today_news(self) -> List[Dict[str, Any]]:
        return []


class _NoopVault:
    pass


def _read_json(path: Path) -> Dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _make_pipeline() -> EmergenceInvestPipeline:
    return EmergenceInvestPipeline(_NoopLLM(), _NoopLLM(), _NoopSearch(), _NoopVault())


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


def _extract_tickers(items: List[Dict[str, Any]], status: str, asset_type: str | None = None) -> List[str]:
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


def _compare_values(path: str, left: Any, right: Any, out: List[str]) -> None:
    if type(left) != type(right):
        out.append(f"{path}: type {type(left).__name__} != {type(right).__name__}")
        return
    if isinstance(left, dict):
        left_keys = set(left.keys())
        right_keys = set(right.keys())
        for k in sorted(left_keys - right_keys):
            out.append(f"{path}.{k}: missing_in_actual")
        for k in sorted(right_keys - left_keys):
            out.append(f"{path}.{k}: extra_in_actual")
        for k in sorted(left_keys & right_keys):
            _compare_values(f"{path}.{k}", left[k], right[k], out)
        return
    if isinstance(left, list):
        if len(left) != len(right):
            out.append(f"{path}: len {len(left)} != {len(right)}")
            return
        for idx, (lv, rv) in enumerate(zip(left, right)):
            _compare_values(f"{path}[{idx}]", lv, rv, out)
        return
    if left != right:
        out.append(f"{path}: {left!r} != {right!r}")


def _fixture_paths(values: Iterable[str]) -> List[Path]:
    paths: List[Path] = []
    for raw in values:
        if any(ch in raw for ch in "*?[]"):
            paths.extend(Path(p) for p in sorted(glob.glob(raw)))
        else:
            paths.append(Path(raw))
    dedup: List[Path] = []
    seen = set()
    for p in paths:
        rp = p.resolve()
        if rp in seen:
            continue
        seen.add(rp)
        dedup.append(p)
    return dedup


def _run_fixture(path: Path, output_dir: Path | None, update_expected: bool) -> Tuple[bool, List[str]]:
    payload = _read_json(path)
    name = str(payload.get("name") or path.stem)
    news = payload.get("news_items")
    pool_raw = payload.get("pool")

    if not isinstance(news, list):
        return False, [f"[FAIL] {name}: news_items must be a list"]
    if not isinstance(pool_raw, dict):
        return False, [f"[FAIL] {name}: pool must be an object"]

    pipeline = _make_pipeline()
    pool_ctx = _build_pool_ctx(pool_raw, pipeline)
    pipeline._collect_fallback_ticker_pool = lambda limit=20: pool_ctx  # type: ignore[method-assign]
    plan = pipeline._build_fallback_ticker_plan(news_items=news)
    summary = _build_summary(plan)

    if output_dir:
        _write_json(output_dir / f"{name}.actual.json", summary)

    expected = payload.get("expected_summary")
    if update_expected:
        payload["expected_summary"] = summary
        _write_json(path, payload)
        return True, [f"[OK] {name}: expected_summary updated"]

    if not isinstance(expected, dict):
        return False, [f"[FAIL] {name}: expected_summary missing (run with --update-expected)"]

    diffs: List[str] = []
    _compare_values("expected_summary", expected, summary, diffs)
    if diffs:
        lines = [f"[FAIL] {name}: summary mismatch"] + [f" - {d}" for d in diffs]
        return False, lines
    return True, [f"[OK] {name}: replay matched expected_summary"]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Replay fallback_stock_pack from fixtures and compare snapshots.")
    parser.add_argument(
        "--fixture",
        action="append",
        default=[],
        help="Fixture path or glob. Default: skills/polymath-investment-ops/fixtures/replay_*.json",
    )
    parser.add_argument(
        "--output-dir",
        default="skills/polymath-investment-ops/tmp/replay_outputs",
        help="Directory for actual replay outputs.",
    )
    parser.add_argument("--update-expected", action="store_true", help="Overwrite expected_summary in fixture files.")
    return parser


def main(argv: List[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    fixture_args = args.fixture or ["skills/polymath-investment-ops/fixtures/replay_*.json"]
    fixtures = _fixture_paths(fixture_args)
    if not fixtures:
        print("[FAIL] no fixture files matched")
        return 1

    output_dir = Path(args.output_dir)
    ok_all = True
    for fx in fixtures:
        if not fx.exists():
            print(f"[FAIL] fixture not found: {fx}")
            ok_all = False
            continue
        ok, lines = _run_fixture(fx, output_dir=output_dir, update_expected=args.update_expected)
        for line in lines:
            print(line)
        ok_all = ok_all and ok

    return 0 if ok_all else 1


if __name__ == "__main__":
    sys.exit(main())
