from __future__ import annotations

import os
import re
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from typing import Any, Dict, List, Optional


def dqg_enabled() -> bool:
    return os.getenv("POLYMATH_DQG_ENABLE", "1").strip().lower() in {"1", "true", "yes", "on"}


def _new_report(scope: str) -> Dict[str, Any]:
    return {
        "scope": scope,
        "ok": True,
        "warnings": [],
        "errors": [],
        "metrics": {},
    }


def _warn(rep: Dict[str, Any], msg: str) -> None:
    rep.setdefault("warnings", []).append(msg)


def _error(rep: Dict[str, Any], msg: str) -> None:
    rep.setdefault("errors", []).append(msg)
    rep["ok"] = False


def _parse_dt_any(s: str) -> Optional[datetime]:
    raw = str(s or "").strip()
    if not raw:
        return None
    try:
        dt = parsedate_to_datetime(raw)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).replace(tzinfo=None)
    except Exception:
        pass
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        if dt.tzinfo is not None:
            dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
        return dt
    except Exception:
        return None


def check_news_items(news_items: List[Dict[str, Any]], scope: str = "news_items") -> Dict[str, Any]:
    rep = _new_report(scope)
    rows = [r for r in (news_items or []) if isinstance(r, dict)]
    count = len(rows)
    rep["metrics"]["count"] = count
    if count == 0:
        _error(rep, "news_items_empty")
        return rep

    missing_title = 0
    empty_summary = 0
    published_missing = 0
    published_parse_fail = 0
    dup_titles = 0
    seen_titles = set()
    parsed_dates: List[datetime] = []

    for r in rows:
        title = re.sub(r"\s+", " ", str(r.get("title") or "")).strip()
        if not title:
            missing_title += 1
        else:
            tkey = title.lower()
            if tkey in seen_titles:
                dup_titles += 1
            seen_titles.add(tkey)

        summary = re.sub(r"\s+", " ", str(r.get("summary") or r.get("snippet") or r.get("content") or "")).strip()
        if not summary:
            empty_summary += 1

        published = str(r.get("published") or "").strip()
        if not published:
            published_missing += 1
        else:
            dt = _parse_dt_any(published)
            if dt is None:
                published_parse_fail += 1
            else:
                parsed_dates.append(dt)

    rep["metrics"].update(
        {
            "missing_title_count": missing_title,
            "duplicate_title_count": dup_titles,
            "empty_summary_count": empty_summary,
            "published_missing_count": published_missing,
            "published_parse_fail_count": published_parse_fail,
            "empty_summary_ratio": round(empty_summary / max(1, count), 4),
            "published_parse_fail_ratio": round(published_parse_fail / max(1, count - published_missing), 4) if count > published_missing else 0.0,
        }
    )

    if missing_title > 0:
        _warn(rep, f"missing_title_count={missing_title}")
    if rep["metrics"]["empty_summary_ratio"] > 0.35:
        _warn(rep, f"empty_summary_ratio_high={rep['metrics']['empty_summary_ratio']}")
    if rep["metrics"]["published_parse_fail_ratio"] > 0.40:
        _warn(rep, f"published_parse_fail_ratio_high={rep['metrics']['published_parse_fail_ratio']}")
    if dup_titles > max(5, int(count * 0.25)):
        _warn(rep, f"duplicate_title_count_high={dup_titles}")

    if parsed_dates:
        newest = max(parsed_dates)
        oldest = min(parsed_dates)
        rep["metrics"]["published_oldest_utc"] = oldest.isoformat(timespec="seconds")
        rep["metrics"]["published_newest_utc"] = newest.isoformat(timespec="seconds")
        rep["metrics"]["published_span_days"] = round((newest - oldest).total_seconds() / 86400.0, 2)
        if newest < (datetime.utcnow() - timedelta(days=3)):
            _warn(rep, "news_items_may_be_stale_newest_older_than_3d")

    if missing_title >= count:
        _error(rep, "all_news_titles_missing")
    return rep


def check_v34_context(v34_ctx: Dict[str, Any]) -> Dict[str, Any]:
    rep = _new_report("v34_context")
    rows = [r for r in (v34_ctx or {}).get("records", []) if isinstance(r, dict)]
    tickers = [str(r.get("ticker") or "").strip().upper() for r in rows]
    nonempty_tickers = [t for t in tickers if t]
    dup_tickers = len(nonempty_tickers) - len(set(nonempty_tickers))
    missing_ticker_count = len([t for t in tickers if not t])
    missing_score_count = len([r for r in rows if r.get("score") is None])
    rep["metrics"].update(
        {
            "records_count": len(rows),
            "tickers_count": len(nonempty_tickers),
            "duplicate_ticker_count": max(0, dup_tickers),
            "missing_ticker_count": missing_ticker_count,
            "missing_score_count": missing_score_count,
            "source_file": str((v34_ctx or {}).get("source_file") or ""),
            "candidates_count": int((v34_ctx or {}).get("candidates_count") or 0),
        }
    )
    if not rows:
        _warn(rep, "v34_records_empty")
    if missing_ticker_count:
        _warn(rep, f"v34_missing_ticker_count={missing_ticker_count}")
    if dup_tickers:
        _warn(rep, f"v34_duplicate_ticker_count={dup_tickers}")
    if missing_score_count > max(2, len(rows) // 2):
        _warn(rep, f"v34_missing_score_count_high={missing_score_count}")
    return rep


def check_text_context(text: str, scope: str = "context_text") -> Dict[str, Any]:
    rep = _new_report(scope)
    s = str(text or "")
    chars = len(s)
    lines = len([ln for ln in s.splitlines() if ln.strip()])
    rep["metrics"].update({"chars": chars, "lines": lines})
    if chars == 0:
        _error(rep, "context_empty")
    elif chars < 200:
        _warn(rep, "context_too_short_may_reduce_quality")
    elif chars > 20000:
        _warn(rep, "context_too_long_latency_risk")
    return rep


def check_fallback_stock_pack(pack: Dict[str, Any]) -> Dict[str, Any]:
    rep = _new_report("fallback_stock_pack")
    p = pack or {}
    kr7 = [str(x) for x in (p.get("kr7") or []) if x]
    us7 = [str(x) for x in (p.get("us7") or []) if x]
    items_kr = [x for x in (p.get("items_kr") or []) if isinstance(x, dict)]
    items_us = [x for x in (p.get("items_us") or []) if isinstance(x, dict)]
    gate = p.get("market_gate") if isinstance(p.get("market_gate"), dict) else {}
    regime = str(gate.get("regime") or "")
    top_overall = p.get("top_pick_overall")
    rep["metrics"].update(
        {
            "kr7_count": len(kr7),
            "us7_count": len(us7),
            "items_kr_count": len(items_kr),
            "items_us_count": len(items_us),
            "regime": regime,
            "top_pick_overall_exists": 1 if top_overall else 0,
        }
    )
    if len(kr7) != 7:
        _warn(rep, f"kr7_count_expected_7_actual_{len(kr7)}")
    if len(us7) != 7:
        _warn(rep, f"us7_count_expected_7_actual_{len(us7)}")
    if len(set(kr7)) != len(kr7):
        _warn(rep, "kr7_duplicates_detected")
    if len(set(us7)) != len(us7):
        _warn(rep, "us7_duplicates_detected")
    if regime == "risk_off" and top_overall:
        _warn(rep, "top_pick_present_in_risk_off")
    return rep


def summarize_reports(reports: List[Dict[str, Any]]) -> Dict[str, Any]:
    out = {
        "ok": True,
        "reports": [],
        "warnings": [],
        "errors": [],
    }
    for rep in reports or []:
        if not isinstance(rep, dict):
            continue
        out["reports"].append(rep)
        for w in rep.get("warnings", []) or []:
            out["warnings"].append(f"{rep.get('scope')}: {w}")
        for e in rep.get("errors", []) or []:
            out["errors"].append(f"{rep.get('scope')}: {e}")
    out["ok"] = len(out["errors"]) == 0
    out["warning_count"] = len(out["warnings"])
    out["error_count"] = len(out["errors"])
    return out
