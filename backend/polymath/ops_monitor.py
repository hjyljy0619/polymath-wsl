from __future__ import annotations

import json
import math
import os
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional


BASE_DIR = Path(__file__).resolve().parents[1]
OPS_DIR = BASE_DIR / "data" / "ops_monitor"
EVENTS_FILE = OPS_DIR / "events.jsonl"


def ops_monitor_enabled() -> bool:
    return os.getenv("POLYMATH_OPS_MONITOR_ENABLE", "1").strip().lower() in {"1", "true", "yes", "on"}


def _utcnow() -> datetime:
    return datetime.utcnow()


def _parse_dt(value: Any) -> Optional[datetime]:
    s = str(value or "").strip()
    if not s:
        return None
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00")).replace(tzinfo=None)
    except Exception:
        return None


def _append_jsonl(path: Path, row: Dict[str, Any]) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    except Exception:
        return


def _read_jsonl(path: Path, limit: int = 2000) -> List[Dict[str, Any]]:
    if not path.exists():
        return []
    rows: List[Dict[str, Any]] = []
    try:
        with path.open("r", encoding="utf-8", errors="ignore") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                except Exception:
                    continue
                if isinstance(obj, dict):
                    rows.append(obj)
    except Exception:
        return []
    return rows[-limit:]


def record_event(event_type: str, payload: Dict[str, Any]) -> None:
    if not ops_monitor_enabled():
        return
    _append_jsonl(
        EVENTS_FILE,
        {
            "ts": _utcnow().isoformat(timespec="seconds"),
            "event_type": str(event_type or "unknown"),
            "payload": payload or {},
        },
    )


def record_emergence_run(
    run_id: str,
    ok: bool,
    *,
    context_mode: str = "",
    stage_timings_ms: Optional[Dict[str, Any]] = None,
    llm_timings_ms: Optional[Dict[str, Any]] = None,
    news_count: Optional[int] = None,
    news_count_harvested: Optional[int] = None,
    news_count_selected: Optional[int] = None,
    map_reduce_strategy: str = "",
    audit_skipped: int = 0,
    error: str = "",
    data_quality_gate: Optional[Dict[str, Any]] = None,
) -> None:
    payload = {
        "run_id": run_id,
        "ok": bool(ok),
        "context_mode": context_mode or "",
        "stage_timings_ms": stage_timings_ms or {},
        "llm_timings_ms": llm_timings_ms or {},
        "news_count": news_count,
        "news_count_harvested": news_count_harvested,
        "news_count_selected": news_count_selected,
        "map_reduce_strategy": map_reduce_strategy or "",
        "audit_skipped": int(audit_skipped or 0),
        "error": (str(error or "")[:1000]),
        "timeout_like": 1 if any(k in str(error or "").lower() for k in ["timeout", "time out", "timed out", "요청 시간 초과"]) else 0,
        "dqg_warning_count": int((data_quality_gate or {}).get("warning_count") or 0) if isinstance(data_quality_gate, dict) else 0,
        "dqg_error_count": int((data_quality_gate or {}).get("error_count") or 0) if isinstance(data_quality_gate, dict) else 0,
    }
    record_event("emergence_run", payload)


def record_data_quality(scope: str, summary: Dict[str, Any], meta: Optional[Dict[str, Any]] = None) -> None:
    payload = {
        "scope": scope,
        "summary": summary if isinstance(summary, dict) else {},
        "meta": meta if isinstance(meta, dict) else {},
    }
    record_event("data_quality_gate", payload)


def _percentile(values: List[float], p: float) -> Optional[float]:
    xs = [float(v) for v in values if isinstance(v, (int, float)) and not math.isnan(float(v))]
    if not xs:
        return None
    xs.sort()
    if len(xs) == 1:
        return xs[0]
    rank = max(0.0, min(1.0, p)) * (len(xs) - 1)
    lo = int(math.floor(rank))
    hi = int(math.ceil(rank))
    if lo == hi:
        return xs[lo]
    frac = rank - lo
    return xs[lo] * (1 - frac) + xs[hi] * frac


def get_latest_metrics(window_days: int = 7, limit: int = 3000) -> Dict[str, Any]:
    now = _utcnow()
    since = now - timedelta(days=window_days)
    rows = _read_jsonl(EVENTS_FILE, limit=limit)
    recent: List[Dict[str, Any]] = []
    for row in rows:
        ts = _parse_dt(row.get("ts"))
        if ts and ts >= since:
            recent.append(row)

    emergence_payloads: List[Dict[str, Any]] = []
    dqg_payloads: List[Dict[str, Any]] = []
    for row in recent:
        et = str(row.get("event_type") or "")
        payload = row.get("payload") if isinstance(row.get("payload"), dict) else {}
        if et == "emergence_run":
            emergence_payloads.append(payload)
        elif et == "data_quality_gate":
            dqg_payloads.append(payload)

    stage_map_reduce = []
    stage_reasoner = []
    stage_total = []
    llm_buckets: Dict[str, List[float]] = {}
    news_counts = []
    audit_skipped_count = 0
    fail_count = 0
    timeout_count = 0
    dqg_warn_total = 0
    dqg_err_total = 0
    mode_counts: Dict[str, int] = {}
    strategy_counts: Dict[str, int] = {}

    for p in emergence_payloads:
        ok = bool(p.get("ok"))
        if not ok:
            fail_count += 1
        if int(p.get("timeout_like") or 0):
            timeout_count += 1
        if int(p.get("audit_skipped") or 0):
            audit_skipped_count += 1
        dqg_warn_total += int(p.get("dqg_warning_count") or 0)
        dqg_err_total += int(p.get("dqg_error_count") or 0)

        mode = str(p.get("context_mode") or "unknown")
        mode_counts[mode] = mode_counts.get(mode, 0) + 1
        strategy = str(p.get("map_reduce_strategy") or "")
        if strategy:
            strategy_counts[strategy] = strategy_counts.get(strategy, 0) + 1

        st = p.get("stage_timings_ms") if isinstance(p.get("stage_timings_ms"), dict) else {}
        for key, bucket in (("map_reduce", stage_map_reduce), ("reasoner", stage_reasoner), ("total", stage_total)):
            v = st.get(key)
            if isinstance(v, (int, float)):
                bucket.append(float(v))
        llm = p.get("llm_timings_ms") if isinstance(p.get("llm_timings_ms"), dict) else {}
        for lk, lv in llm.items():
            if not isinstance(lv, (int, float)):
                continue
            lkey = str(lk or "").strip()
            if not lkey:
                continue
            llm_buckets.setdefault(lkey, []).append(float(lv))

        nc = p.get("news_count_selected", p.get("news_count"))
        if isinstance(nc, (int, float)):
            news_counts.append(float(nc))

    news_stats = {}
    if news_counts:
        avg = sum(news_counts) / len(news_counts)
        mn = min(news_counts)
        mx = max(news_counts)
        news_stats = {
            "avg": round(avg, 2),
            "min": int(mn),
            "max": int(mx),
            "drift_span": round(mx - mn, 2),
        }
        if avg > 0:
            news_stats["drift_ratio"] = round((mx - mn) / avg, 4)

    def _p95(vals: List[float]) -> Optional[int]:
        pv = _percentile(vals, 0.95)
        return int(pv) if pv is not None else None

    latest_event = recent[-1] if recent else None
    latest_emergence = emergence_payloads[-1] if emergence_payloads else None
    llm_p95_ms: Dict[str, int] = {}
    for lk, vals in llm_buckets.items():
        pv = _p95(vals)
        if pv is not None:
            llm_p95_ms[lk] = pv
    return {
        "ok": True,
        "window_days": window_days,
        "generated_at": now.isoformat(timespec="seconds"),
        "events_total_recent": len(recent),
        "emergence": {
            "runs": len(emergence_payloads),
            "fail_rate": round(fail_count / max(1, len(emergence_payloads)), 4) if emergence_payloads else 0.0,
            "timeout_rate": round(timeout_count / max(1, len(emergence_payloads)), 4) if emergence_payloads else 0.0,
            "audit_skipped_rate": round(audit_skipped_count / max(1, len(emergence_payloads)), 4) if emergence_payloads else 0.0,
            "p95_ms": {
                "map_reduce": _p95(stage_map_reduce),
                "reasoner": _p95(stage_reasoner),
                "total": _p95(stage_total),
            },
            "llm_p95_ms": llm_p95_ms,
            "context_mode_counts": mode_counts,
            "map_reduce_strategy_counts": strategy_counts,
            "news_count_stats": news_stats,
            "dqg_warning_total": dqg_warn_total,
            "dqg_error_total": dqg_err_total,
            "latest": latest_emergence or {},
        },
        "dqg_events": {
            "count": len(dqg_payloads),
            "latest": dqg_payloads[-1] if dqg_payloads else {},
        },
        "latest_event": latest_event or {},
    }
