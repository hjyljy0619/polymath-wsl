#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List


DEFAULT_BASE_URL = "http://127.0.0.1:8000"


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _load_json(path: Path) -> Dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _fetch_json(base_url: str, endpoint: str, timeout: float) -> Dict[str, Any]:
    url = base_url.rstrip("/") + endpoint
    req = urllib.request.Request(url=url, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8")
            return json.loads(body)
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"{url} -> HTTP {e.code}: {detail}") from e
    except urllib.error.URLError as e:
        raise RuntimeError(f"{url} -> connect error: {e}") from e
    except json.JSONDecodeError as e:
        raise RuntimeError(f"{url} -> invalid json: {e}") from e


def _normalize_latest_results(payload: Dict[str, Any]) -> Dict[str, Any]:
    latest = payload.get("latest")
    if not isinstance(latest, dict):
        return {"ok": bool(payload.get("ok")), "error": "latest_not_dict"}

    names: Dict[str, Any] = {}
    available: List[str] = []
    for kind in sorted(latest.keys()):
        obj = latest.get(kind)
        if isinstance(obj, dict):
            names[kind] = obj.get("name")
            available.append(kind)
        else:
            names[kind] = None

    return {
        "ok": bool(payload.get("ok")),
        "available_kinds": available,
        "names": names,
    }


def _normalize_job_results(latest_results: Any) -> List[str]:
    if not isinstance(latest_results, dict):
        return []
    return sorted([k for k, v in latest_results.items() if isinstance(v, dict)])


def _normalize_v34_run_latest(payload: Dict[str, Any]) -> Dict[str, Any]:
    jobs = payload.get("jobs")
    rows = jobs if isinstance(jobs, list) else []

    status_counts: Dict[str, int] = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        status = str(row.get("status") or "unknown").lower()
        status_counts[status] = status_counts.get(status, 0) + 1

    latest = payload.get("latest")
    latest_norm: Dict[str, Any] | None = None
    if isinstance(latest, dict):
        latest_norm = {
            "status": latest.get("status"),
            "slot": latest.get("slot"),
            "run_ok": latest.get("run_ok"),
            "interrupted": bool(latest.get("interrupted")),
            "has_error": bool(latest.get("error")),
            "has_ingest": isinstance(latest.get("ingest"), dict),
            "latest_results_kinds": _normalize_job_results(latest.get("latest_results")),
        }

    return {
        "ok": bool(payload.get("ok")),
        "job_count": len(rows),
        "status_counts": dict(sorted(status_counts.items())),
        "latest": latest_norm,
    }


def capture_snapshot(base_url: str, timeout: float) -> Dict[str, Any]:
    health = _fetch_json(base_url, "/health", timeout)
    results_latest = _fetch_json(base_url, "/results/latest", timeout)
    run_latest = _fetch_json(base_url, "/v34/run/latest", timeout)

    return {
        "schema_version": "api_snapshot_regression.v1",
        "captured_at_utc": _utc_now(),
        "base_url": base_url,
        "health": {"ok": bool(health.get("ok")), "v35_enabled": health.get("v35_enabled")},
        "results_latest": _normalize_latest_results(results_latest),
        "v34_run_latest": _normalize_v34_run_latest(run_latest),
    }


def _compare_values(path: str, left: Any, right: Any, out: List[str]) -> None:
    if type(left) != type(right):
        out.append(f"{path}: type {type(left).__name__} != {type(right).__name__}")
        return

    if isinstance(left, dict):
        left_keys = set(left.keys())
        right_keys = set(right.keys())
        for k in sorted(left_keys - right_keys):
            out.append(f"{path}.{k}: missing_in_candidate")
        for k in sorted(right_keys - left_keys):
            out.append(f"{path}.{k}: extra_in_candidate")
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


def _run_compare(golden_path: Path, candidate_path: Path) -> int:
    golden = _load_json(golden_path)
    candidate = _load_json(candidate_path)
    if isinstance(golden, dict):
        golden.pop("captured_at_utc", None)
    if isinstance(candidate, dict):
        candidate.pop("captured_at_utc", None)
    diffs: List[str] = []
    _compare_values("root", golden, candidate, diffs)
    if diffs:
        print("[FAIL] api snapshot mismatch")
        for line in diffs:
            print(f" - {line}")
        return 1
    print("[OK] api snapshot matched golden")
    return 0


def _capture_cmd(args: argparse.Namespace) -> int:
    payload = capture_snapshot(base_url=args.base_url, timeout=args.timeout)
    _write_json(Path(args.output), payload)
    print(f"[OK] snapshot captured: {args.output}")
    return 0


def _compare_cmd(args: argparse.Namespace) -> int:
    return _run_compare(Path(args.golden), Path(args.candidate))


def _capture_compare_cmd(args: argparse.Namespace) -> int:
    candidate = capture_snapshot(base_url=args.base_url, timeout=args.timeout)
    candidate_path = Path(args.candidate)
    _write_json(candidate_path, candidate)
    print(f"[OK] snapshot captured: {candidate_path}")

    golden_path = Path(args.golden)
    if not golden_path.exists():
        if args.bootstrap_golden:
            _write_json(golden_path, candidate)
            print(f"[OK] golden bootstrapped: {golden_path}")
            return 0
        print(f"[FAIL] golden not found: {golden_path}")
        print("       rerun with --bootstrap-golden to initialize.")
        return 1

    return _run_compare(golden_path, candidate_path)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Capture/compare v34 runtime API snapshots.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_capture = sub.add_parser("capture", help="Capture normalized API snapshot.")
    p_capture.add_argument("--base-url", default=DEFAULT_BASE_URL)
    p_capture.add_argument("--timeout", type=float, default=5.0)
    p_capture.add_argument("--output", required=True)
    p_capture.set_defaults(func=_capture_cmd)

    p_compare = sub.add_parser("compare", help="Compare candidate snapshot against golden.")
    p_compare.add_argument("--golden", required=True)
    p_compare.add_argument("--candidate", required=True)
    p_compare.set_defaults(func=_compare_cmd)

    p_capcmp = sub.add_parser("capture-compare", help="Capture current snapshot and compare with golden.")
    p_capcmp.add_argument("--base-url", default=DEFAULT_BASE_URL)
    p_capcmp.add_argument("--timeout", type=float, default=5.0)
    p_capcmp.add_argument("--golden", required=True)
    p_capcmp.add_argument("--candidate", required=True)
    p_capcmp.add_argument("--bootstrap-golden", action="store_true")
    p_capcmp.set_defaults(func=_capture_compare_cmd)

    return parser


def main(argv: List[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except RuntimeError as e:
        print(f"[FAIL] {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
