# -*- coding: utf-8 -*-
from __future__ import annotations

import datetime
import uuid
import re
from typing import Dict, Any, List, Optional, Tuple

from ..vault_db import VaultDB, get_default_db_path
from .market_fetch import ensure_market_snapshot, normalize_symbol
from .v34_ingest import maybe_load_v34_from_disk
from ..news.theme_cluster import top3_by_scope
from ..emergence.regime_analogs import infer_regime_analogs

# Global vault instance (simple MVP)
vault = VaultDB(get_default_db_path())

_V34_NAME_TS_RE = re.compile(r"_(\d{8})_(\d{4})")  # e.g. ..._20260126_1338

def _group_news_by_scope(news_items: List[Dict[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
    buckets: Dict[str, List[Dict[str, Any]]] = {}
    for it in (news_items or []):
        sc = (it.get("scope") or it.get("region") or it.get("country") or "GLOBAL")
        sc = str(sc).strip().upper()
        if sc in ("KOREA","KOR"): sc="KR"
        if sc in ("USA","UNITED STATES","AMERICA"): sc="US"
        if sc in ("JAPAN","JPN"): sc="JP"
        if sc in ("CHINA","CHN"): sc="CN"
        if sc in ("EUROPE","EUR","EU"): sc="EU"
        buckets.setdefault(sc or "GLOBAL", []).append(it)
    return buckets

def _parse_v34_ts_from_filename(path: str) -> Optional[datetime.datetime]:
    if not path:
        return None
    m = _V34_NAME_TS_RE.search(path)
    if not m:
        return None
    ymd, hm = m.group(1), m.group(2)
    try:
        return datetime.datetime.strptime(ymd + hm, "%Y%m%d%H%M")
    except Exception:
        return None

def _build_v34_status(v34: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    if not (v34 and isinstance(v34, dict)):
        return {"exists": False, "hint": "v34 결과 미연결"}
    src = v34.get("source_file") or v34.get("path") or v34.get("file") or "unknown"
    c = v34.get("candidates_count")
    if c is None:
        c = len(v34.get("candidates") or [])
    last_ts = _parse_v34_ts_from_filename(str(src)) or None

    hint_parts = []
    if c == 0:
        hint_parts.append("candidates=0 → 오늘 스크리너 미실행/후보없음/파싱 실패 가능")
    else:
        hint_parts.append("후보 있음 → 창발 카드에 후보를 끼워 넣어야 함")

    if last_ts:
        age_h = (datetime.datetime.now() - last_ts).total_seconds() / 3600.0
        if age_h > 20:
            hint_parts.append(f"마지막 v34 파일이 {int(age_h)}h 전(오늘 최신 아님 가능)")
        else:
            hint_parts.append("최근 v34 파일(신선)")
    else:
        hint_parts.append("파일명에서 실행시각 추정 불가")

    return {
        "exists": True,
        "source_file": src,
        "candidates_count": c,
        "last_run_ts": last_ts.isoformat() if last_ts else None,
        "hint": " / ".join(hint_parts),
    }

def build_evidence_bundle(
    run_id: str,
    news_items: Optional[List[Dict[str, Any]]] = None,
    regions: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """
    Evidence bundle combines:
    - clustered news themes (per region)
    - market snapshot (indices/fx + optional candidate tickers)
    - v34 snapshot (if any)
    - recent outcomes (learning signal)

    Fail-closed: if evidence is missing, downstream agents must avoid asserting "current" facts.
    """
    bundle_id = str(uuid.uuid4())
    regions = regions or ["KR", "US", "JP", "CN", "EU"]

    # 1) v34 snapshot
    v34 = None
    try:
        v34 = vault.get_v34_snapshot(run_id)
    except Exception:
        v34 = None

    if not v34:
        try:
            v34_disk = maybe_load_v34_from_disk(run_id)
            if v34_disk:
                v34 = v34_disk
                try:
                    vault.save_v34_snapshot(run_id=run_id, payload=v34_disk)
                except Exception:
                    pass
        except Exception:
            pass

    if not v34:
        try:
            v34 = vault.get_latest_v34_snapshot()
        except Exception:
            v34 = None

    v34_status = _build_v34_status(v34)

    # 2) News
    news_items = news_items or []
    if news_items:
        try:
            buckets = _group_news_by_scope(news_items)
            for sc, items in buckets.items():
                vault.upsert_news_items(scope=sc, items=items)
        except Exception:
            pass
    else:
        try:
            fallback = []
            for sc in regions:
                fallback.extend(vault.get_recent_news(scopes=[sc], limit=80, max_age_hours=48))
            news_items = fallback
        except Exception:
            news_items = []

    # 3) Cluster themes (Top3 per region)
    news_top3 = top3_by_scope(news_items)

    # 4) Market snapshot with candidate tickers (if any)
    extra_symbols: List[str] = []
    try:
        if isinstance(v34, dict):
            cands = v34.get("candidates") or []
            for c in cands[:20]:
                sym = c.get("ticker") or c.get("symbol") or c.get("code")
                if sym:
                    extra_symbols.append(normalize_symbol(str(sym)))
            # Dedup and cap
            seen=set(); tmp=[]
            for s in extra_symbols:
                if s and s not in seen:
                    seen.add(s); tmp.append(s)
            extra_symbols = tmp[:12]
    except Exception:
        extra_symbols = []

    mkt_latest = ensure_market_snapshot(vault=vault, run_id=run_id, regions=regions, extra_symbols=extra_symbols, max_age_hours=3)

    # 5) Outcomes
    outcomes = []
    try:
        outcomes = vault.get_recent_outcomes(limit=20)
    except Exception:
        outcomes = []

    bundle = {
        "id": bundle_id,
        "run_id": run_id,
        "generated_ts": datetime.datetime.now().isoformat(),
        "regions": regions,
        "news_top3": news_top3,
        "market_snapshot": mkt_latest,
        "v34_snapshot": v34,
        "v34_status": v34_status,
        "recent_outcomes": outcomes,
    }
    bundle["regime_analogs"] = infer_regime_analogs(bundle)

    mkt_ok = bool(isinstance(mkt_latest, dict) and mkt_latest.get("ok"))
    news_ok = any((news_top3.get(sc) or []) for sc in (regions or [])) if isinstance(news_top3, dict) else False
    v34_ok = bool(v34_status.get("exists") and (v34_status.get("candidates_count") or 0) > 0)
    bundle["evidence_flags"] = {
        "market_ok": mkt_ok,
        "news_ok": news_ok,
        "v34_ok": v34_ok,
        "can_assert_current_numbers": mkt_ok,
    }

    try:
        vault.save_evidence_bundle(bundle_id=bundle_id, payload=bundle)
    except Exception:
        pass

    return bundle


def summarize_evidence(bundle: Dict[str, Any]) -> str:
    """Footer so the user can see what was actually used."""
    lines: List[str] = []
    lines.append("## 🔎 Evidence (근거) 요약")

    # Market
    mkt = bundle.get("market_snapshot")
    if mkt and isinstance(mkt, dict) and mkt.get("ok"):
        ts = mkt.get("generated_ts") or "unknown"
        src = mkt.get("source") or "unknown"
        syms = (mkt.get("symbols") or [])
        lines.append(f"- MarketSnapshot: ✅ {ts} / source={src} / symbols={len(syms)}개")
    else:
        err = ""
        if isinstance(mkt, dict):
            e = mkt.get("error")
            if e:
                err = f" / error={str(e)[:160]}"
        lines.append("- MarketSnapshot: ❌ (현재 수치 근거 미확보 → '현재/지금' + 숫자 단정 금지)" + err)

    # News
    top3 = bundle.get("news_top3") or {}
    counts = {k: len(v or []) for k, v in (top3.items() if isinstance(top3, dict) else [])}
    if counts and sum(counts.values()) > 0:
        lines.append(f"- NewsTop3 themes: {counts}")
    else:
        lines.append("- NewsTop3 themes: (0) - 수집 실패 또는 필터링 결과 없음 (Vault fallback도 비어있음)")

    # Regime analogs
    ras = bundle.get("regime_analogs") or []
    if ras:
        lines.append(f"- Regime analogs: ✅ {len(ras)}개 (과거-현재 연결 힌트)")
    else:
        lines.append("- Regime analogs: (0) - 시그널 부족")

    # v34
    st = bundle.get("v34_status") or {}
    if isinstance(st, dict) and st.get("exists"):
        lines.append(f"- v34 status: ✅ candidates={st.get('candidates_count')} / {st.get('hint')}")
    else:
        lines.append("- v34 status: ❌ (v34 결과가 연결되지 않음)")

    # Outcomes
    outs = bundle.get("recent_outcomes") or []
    if outs:
        lines.append(f"- Outcome feedback: ✅ recent={len(outs)} (아이디어 '성과' 학습 신호)")
    else:
        lines.append("- Outcome feedback: (0) - 아직 라벨링된 성과 데이터 없음")

    return "\n".join(lines)
