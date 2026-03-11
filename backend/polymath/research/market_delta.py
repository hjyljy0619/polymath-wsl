from __future__ import annotations

"""market_delta.py

v36 enhancements (on top of v35):
- "Effective time" for delta staleness: confidence decay uses *trading-session hours* (market open/close) instead of raw wall-clock hours.
  This avoids over-penalizing gaps that are mostly weekends/overnight.
- Weekend handling is built-in. Holiday handling is optional via env var POLYMATH_MARKET_HOLIDAYS (comma-separated YYYY-MM-DD),
  applied to both US and KR session calculations as a conservative approximation.

Notes:
- This module stays defensive and schema-agnostic. It tries multiple fields for quotes/timestamps.
- If timezones are unavailable (older Python), we fall back to raw wall-clock age.
"""

from pathlib import Path
from typing import Any, Dict, Optional, Tuple, Set
import math
import json
import os
import time
from datetime import datetime, timezone, timedelta, date

try:
    # Python 3.9+
    from zoneinfo import ZoneInfo  # type: ignore
except Exception:  # pragma: no cover
    ZoneInfo = None  # type: ignore


LATEST_SNAPSHOT_FILE = "market_snapshot_latest.json"
HISTORY_DIR = "market_snapshot_history"

# Defaults can be overridden by callers.
DEFAULT_MAX_PREV_AGE_HOURS = 12.0
DEFAULT_DECAY_TAU_HOURS = 18.0  # soft decay time constant after max age (effective hours)
DEFAULT_DECAY_MIN_CONF = 0.05  # floor confidence before hard cutoff
DEFAULT_DECAY_HARD_CUTOFF_HOURS = 72.0  # beyond this, confidence becomes 0 (effective hours)
DEFAULT_MINI_CACHE_TTL_SECONDS = 300  # 5 minutes

# Session definitions (approximate; avoids external calendars)
_US_TZ = "America/New_York"
_KR_TZ = "Asia/Seoul"
_US_OPEN = (9, 30)
_US_CLOSE = (16, 0)
_KR_OPEN = (9, 0)
_KR_CLOSE = (15, 30)

# EU session (approximate, London)
_EU_TZ = "Europe/London"
_EU_OPEN = (8, 0)
_EU_CLOSE = (16, 30)

# Effective sessions: CSV list in POLYMATH_EFFECTIVE_SESSIONS (default: US,KR,EU)
_DEFAULT_EFFECTIVE_SESSIONS = ("US","KR","EU")

# -----------------------------
# Lightweight in-process caches
# -----------------------------

# Cache for file reads (performance).
_MEM_LATEST_SNAPSHOT: Optional[Dict[str, Any]] = None
_MEM_LATEST_MTIME: Optional[float] = None
_MEM_LATEST_LOADED_AT: Optional[float] = None
_MEM_TTL_SECONDS = 30.0  # keep small; avoids hammering disk

# Session "previous" snapshot: captured once per backend process/request cycle.
_SESSION_PREV_SNAPSHOT: Optional[Dict[str, Any]] = None
_SESSION_PREV_CAPTURED: bool = False


def _as_float(x: Any) -> Optional[float]:
    try:
        if x is None:
            return None
        return float(x)
    except Exception:
        return None


def _now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime())


def _parse_timestamp_any(val: Any) -> Optional[float]:
    """Parse a variety of timestamp formats to epoch seconds."""
    if val is None:
        return None

    # Epoch seconds/ms
    if isinstance(val, (int, float)):
        v = float(val)
        # Heuristic: if it's too big, treat as ms.
        if v > 1e12:
            v = v / 1000.0
        if v > 1e9:
            return v

    s = str(val).strip()
    if not s:
        return None

    # Normalize common ISO forms
    if s.endswith("Z"):
        s2 = s[:-1] + "+00:00"
    else:
        s2 = s

    try:
        dt = datetime.fromisoformat(s2)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.timestamp()
    except Exception:
        pass

    for fmt in (
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%dT%H:%M:%S",
        "%Y/%m/%d %H:%M:%S",
        "%Y-%m-%d",
    ):
        try:
            dt = datetime.strptime(s, fmt).replace(tzinfo=timezone.utc)
            return dt.timestamp()
        except Exception:
            continue

    return None


def _extract_snapshot_epoch(snapshot: Dict[str, Any]) -> Optional[float]:
    """Try to find a reliable timestamp inside a snapshot."""
    for k in (
        "asof",
        "timestamp",
        "time",
        "date",
        "generated_at",
        "created_at",
        "saved_at",
        "_saved_at",
    ):
        if k in snapshot:
            ts = _parse_timestamp_any(snapshot.get(k))
            if ts is not None:
                return ts
    return None


def _parse_holidays() -> Set[date]:
    """Optional holidays set via POLYMATH_MARKET_HOLIDAYS=YYYY-MM-DD,YYYY-MM-DD..."""
    raw = (os.getenv("POLYMATH_MARKET_HOLIDAYS") or "").strip()
    out: Set[date] = set()
    if not raw:
        return out
    for part in raw.split(","):
        s = part.strip()
        if not s:
            continue
        try:
            out.add(datetime.strptime(s, "%Y-%m-%d").date())
        except Exception:
            continue
    return out


_HOLIDAYS = _parse_holidays()


def _is_weekend(d: date) -> bool:
    return d.weekday() >= 5


def _trading_hours_between(prev_ts: float, curr_ts: float, tz_name: str,
                           open_hm: Tuple[int, int], close_hm: Tuple[int, int],
                           holidays: Set[date]) -> Optional[float]:
    """Count overlap hours between [prev_ts, curr_ts] and each day's trading session in tz."""
    if ZoneInfo is None:
        return None
    try:
        tz = ZoneInfo(tz_name)
    except Exception:
        return None

    if curr_ts <= prev_ts:
        return 0.0

    prev_dt = datetime.fromtimestamp(prev_ts, tz=timezone.utc).astimezone(tz)
    curr_dt = datetime.fromtimestamp(curr_ts, tz=timezone.utc).astimezone(tz)

    start_date = prev_dt.date()
    end_date = curr_dt.date()

    total = 0.0
    d = start_date
    one_day = timedelta(days=1)

    while d <= end_date:
        if _is_weekend(d) or (d in holidays):
            d = d + one_day
            continue

        session_start = datetime(d.year, d.month, d.day, open_hm[0], open_hm[1], tzinfo=tz)
        session_end = datetime(d.year, d.month, d.day, close_hm[0], close_hm[1], tzinfo=tz)

        a = max(prev_dt, session_start)
        b = min(curr_dt, session_end)
        if b > a:
            total += (b - a).total_seconds() / 3600.0

        d = d + one_day

    return float(total)


def _snapshot_age_hours_pair(prev_snapshot: Optional[Dict[str, Any]], prev_mtime: Optional[float], curr_snapshot: Dict[str, Any]) -> Tuple[Optional[float], Optional[float]]:
    """Return (raw_age_hours, effective_age_hours) of prev relative to curr."""
    if not prev_snapshot:
        return (None, None)

    curr_ts = _extract_snapshot_epoch(curr_snapshot)
    if curr_ts is None:
        curr_ts = time.time()

    prev_ts = _extract_snapshot_epoch(prev_snapshot)
    if prev_ts is None:
        if prev_mtime is not None:
            prev_ts = float(prev_mtime)
        else:
            return (None, None)

    raw = max(0.0, (float(curr_ts) - float(prev_ts)) / 3600.0)

    # Effective trading-session hours (max across selected sessions)
    sess_env = (os.getenv("POLYMATH_EFFECTIVE_SESSIONS") or "").strip()
    if sess_env:
        sessions = [s.strip().upper() for s in sess_env.split(",") if s.strip()]
    else:
        sessions = list(_DEFAULT_EFFECTIVE_SESSIONS)

    effs_list = []
    if "US" in sessions:
        effs_list.append(_trading_hours_between(float(prev_ts), float(curr_ts), _US_TZ, _US_OPEN, _US_CLOSE, _HOLIDAYS))
    if "KR" in sessions:
        effs_list.append(_trading_hours_between(float(prev_ts), float(curr_ts), _KR_TZ, _KR_OPEN, _KR_CLOSE, _HOLIDAYS))
    if "EU" in sessions:
        effs_list.append(_trading_hours_between(float(prev_ts), float(curr_ts), _EU_TZ, _EU_OPEN, _EU_CLOSE, _HOLIDAYS))

    effs = [e for e in effs_list if e is not None]
    if not effs:
        return (raw, raw)

    eff = max(0.0, float(max(effs)))
    eff = min(eff, raw)
    return (raw, eff)



def delta_confidence(age_hours: Optional[float], max_prev_age_hours: float = DEFAULT_MAX_PREV_AGE_HOURS,
                     tau_hours: float = DEFAULT_DECAY_TAU_HOURS,
                     min_conf: float = DEFAULT_DECAY_MIN_CONF,
                     hard_cutoff_hours: float = DEFAULT_DECAY_HARD_CUTOFF_HOURS) -> float:
    """Soft-decay confidence for delta-based moves, using *effective* age (trading-session hours)."""
    if age_hours is None:
        return 0.0
    try:
        age = float(age_hours)
    except Exception:
        return 0.0
    if age <= float(max_prev_age_hours):
        return 1.0
    if age >= float(hard_cutoff_hours):
        return 0.0
    over = max(0.0, age - float(max_prev_age_hours))
    tau = max(1e-6, float(tau_hours))
    conf = math.exp(-over / tau)
    return float(conf) if conf > float(min_conf) else float(min_conf)



def load_latest_snapshot(vault_dir: Path) -> Optional[Dict[str, Any]]:
    """Load the latest snapshot from disk with a short in-process TTL."""
    global _MEM_LATEST_SNAPSHOT, _MEM_LATEST_MTIME, _MEM_LATEST_LOADED_AT

    p = vault_dir / LATEST_SNAPSHOT_FILE
    if not p.exists():
        return None

    now = time.time()
    if (
        _MEM_LATEST_SNAPSHOT is not None
        and _MEM_LATEST_LOADED_AT is not None
        and (now - _MEM_LATEST_LOADED_AT) <= _MEM_TTL_SECONDS
    ):
        try:
            mtime = p.stat().st_mtime
            if _MEM_LATEST_MTIME is not None and float(mtime) == float(_MEM_LATEST_MTIME):
                return dict(_MEM_LATEST_SNAPSHOT)
        except Exception:
            pass

    try:
        txt = p.read_text(encoding="utf-8")
        snap = json.loads(txt)
        try:
            mtime = p.stat().st_mtime
        except Exception:
            mtime = None

        _MEM_LATEST_SNAPSHOT = dict(snap) if isinstance(snap, dict) else {"raw": snap}
        _MEM_LATEST_MTIME = float(mtime) if mtime is not None else None
        _MEM_LATEST_LOADED_AT = now
        return dict(_MEM_LATEST_SNAPSHOT)
    except Exception:
        return None


def get_session_prev_snapshot(vault_dir: Path) -> Tuple[Optional[Dict[str, Any]], Optional[float]]:
    global _SESSION_PREV_SNAPSHOT, _SESSION_PREV_CAPTURED, _MEM_LATEST_MTIME

    if not _SESSION_PREV_CAPTURED:
        _SESSION_PREV_SNAPSHOT = load_latest_snapshot(vault_dir)
        _SESSION_PREV_CAPTURED = True
    return _SESSION_PREV_SNAPSHOT, _MEM_LATEST_MTIME


def save_latest_snapshot(
    vault_dir: Path,
    snapshot: Dict[str, Any],
    keep_history: bool = True,
    mini_cache_ttl_seconds: float = DEFAULT_MINI_CACHE_TTL_SECONDS,
) -> None:
    """Save latest snapshot and optionally write a history copy (with mini-cache)."""
    vault_dir.mkdir(parents=True, exist_ok=True)

    p = vault_dir / LATEST_SNAPSHOT_FILE

    prev_mtime = None
    try:
        if p.exists():
            prev_mtime = p.stat().st_mtime
    except Exception:
        prev_mtime = None

    snap2 = dict(snapshot) if isinstance(snapshot, dict) else {"raw": snapshot}
    snap2.setdefault("_saved_at", _now_iso())

    p.write_text(json.dumps(snap2, ensure_ascii=False, indent=2), encoding="utf-8")

    if not keep_history:
        return

    write_hist = True
    try:
        if prev_mtime is not None and mini_cache_ttl_seconds and mini_cache_ttl_seconds > 0:
            if (time.time() - float(prev_mtime)) <= float(mini_cache_ttl_seconds):
                write_hist = False
    except Exception:
        write_hist = True

    if not write_hist:
        return

    try:
        hdir = vault_dir / HISTORY_DIR
        hdir.mkdir(parents=True, exist_ok=True)
        stamp = snap2.get("asof") or snap2.get("timestamp") or snap2.get("_saved_at") or _now_iso()
        safe = "".join(c if c.isalnum() or c in "-_\." else "_" for c in str(stamp))
        (hdir / f"snapshot_{safe}.json").write_text(
            json.dumps(snap2, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    except Exception:
        return


def extract_last_prices(snapshot: Dict[str, Any]) -> Dict[str, float]:
    quotes = snapshot.get("quotes") or snapshot.get("data") or snapshot.get("items") or []
    out: Dict[str, float] = {}

    if isinstance(quotes, dict):
        for sym, q in quotes.items():
            if isinstance(q, dict):
                for k in ("price", "last", "regularMarketPrice", "close"):
                    v = _as_float(q.get(k))
                    if v is not None:
                        out[str(sym)] = v
                        break
            else:
                v = _as_float(q)
                if v is not None:
                    out[str(sym)] = v

    elif isinstance(quotes, list):
        for q in quotes:
            if not isinstance(q, dict):
                continue
            sym = q.get("symbol") or q.get("ticker") or q.get("code")
            if not sym:
                continue
            price = None
            for k in ("price", "last", "regularMarketPrice", "close"):
                v = _as_float(q.get(k))
                if v is not None:
                    price = v
                    break
            if price is not None:
                out[str(sym)] = price

    return out


def compute_market_moves(
    prev_snapshot: Optional[Dict[str, Any]],
    curr_snapshot: Dict[str, Any],
    max_prev_age_hours: float = DEFAULT_MAX_PREV_AGE_HOURS,
    prev_mtime: Optional[float] = None,
) -> Dict[str, Dict[str, float]]:
    """Compute per-symbol last/prev/pct with soft-decay confidence (effective time)."""
    curr_prices = extract_last_prices(curr_snapshot)

    raw_age = None
    eff_age = None
    conf = 0.0
    if prev_snapshot is not None and max_prev_age_hours is not None:
        try:
            raw_age, eff_age = _snapshot_age_hours_pair(prev_snapshot, prev_mtime, curr_snapshot)
        except Exception:
            raw_age, eff_age = (None, None)
        age_for_conf = eff_age if eff_age is not None else raw_age
        conf = delta_confidence(age_for_conf, max_prev_age_hours=float(max_prev_age_hours))
    else:
        conf = 0.0

    prev_prices = extract_last_prices(prev_snapshot) if prev_snapshot else {}

    moves: Dict[str, Dict[str, float]] = {}
    for sym, last in curr_prices.items():
        row: Dict[str, float] = {"last": float(last)}
        prev = prev_prices.get(sym)
        if prev is not None and prev != 0:
            row["prev"] = float(prev)
            pct_raw = (float(last) - float(prev)) / float(prev) * 100.0
            row["pct_raw"] = float(pct_raw)
            row["conf"] = float(conf)
            row["pct"] = float(pct_raw) * float(conf)
        else:
            row["conf"] = 0.0
        moves[sym] = row

    age_eff = eff_age if eff_age is not None else (raw_age if raw_age is not None else -1.0)
    moves["__meta__"] = {
        "age_hours": float(age_eff) if age_eff is not None else -1.0,
        "age_hours_raw": float(raw_age) if raw_age is not None else -1.0,
        "age_hours_effective": float(eff_age) if eff_age is not None else -1.0,
        "confidence": float(conf),
        "max_prev_age_hours": float(max_prev_age_hours),
        "effective_time_mode": str(meta_mode),
        "holidays_count": float(len(_HOLIDAYS)),
    }

    return moves


def infer_regime(moves: Dict[str, Dict[str, float]]) -> str:
    def pct(sym: str) -> Optional[float]:
        v = moves.get(sym, {}).get("pct")
        return float(v) if v is not None else None

    vix = pct("^VIX")
    spx = pct("^GSPC")
    ndx = pct("^IXIC")

    if vix is not None and (spx is not None or ndx is not None):
        mkt = spx if spx is not None else ndx
        if vix >= 2.0 and mkt <= -0.3:
            return "RISK_OFF"
        if vix <= -2.0 and mkt >= 0.3:
            return "RISK_ON"

    return "NEUTRAL"


def format_market_moves(moves: Dict[str, Dict[str, float]], symbols: Tuple[str, ...]) -> str:
    parts = []
    for sym in symbols:
        row = moves.get(sym)
        if not row:
            continue
        last = row.get("last")
        pct = row.get("pct")
        if last is None:
            continue
        if pct is None:
            parts.append(f"{sym} {last:g}")
        else:
            parts.append(f"{sym} {last:g} ({pct:+.2f}%)")
    return " / ".join(parts)
