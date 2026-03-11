# -*- coding: utf-8 -*-
from __future__ import annotations

import datetime
import uuid
from typing import Dict, Any, List, Optional

from ..vault_db import VaultDB, get_default_db_path
from .market_fetch import ensure_market_snapshot, normalize_symbol
from .v34_ingest import maybe_load_v34_from_disk
from ..news.theme_cluster import top3_by_scope
from ..emergence.regime_analogs import infer_regime_analogs

# Global vault instance (simple MVP)
vault = VaultDB(get_default_db_path())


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

    # 1) v34 snapshot (ingest from disk if run_id points to outputs)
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

    # 2) News: use fresh input, else fallback to recent vault news
    news_items = news_items or []
    if news_items:
        # persist for fallback usage
        try:
            buckets = _group_news_by_scope(news_items)
            for sc, items in buckets.items():
                vault.upsert_news_items(scope=sc, items=items)
        except Exception:
            pass
    else:
        # fallback: last 48h news in vault
        try:
            fallback = []
            for sc in regions:
                fallback.extend(vault.get_recent_news(scopes=[sc], limit=80, max_age_hours=48))
            news_items = fallback
        except Exception:
            news_items = []

    # 3) Cluster themes (Top3 per region)
    news_top3 = top3_by_scope(news_items)

    # 4) Market snapshot: indices/fx + candidate tickers from v34
    extra_symbols: List[str] = []
    try:
        if isinstance(v34, dict):
            cands = v34.get("candidates") or []
            for c in cands[:20]:
                sym = c.get("ticker") or c.get("symbol") or c.get("code")
                if not sym:
                    continue
                extra_symbols.append(normalize_symbol(str(sym)))
            # Dedup and cap
            seen=set(); tmp=[]
            for s in extra_symbols:
                if not s or s in seen:
                    continue
                seen.add(s); tmp.append(s)
            extra_symbols = tmp[:12]
    except Exception:
        extra_symbols = []

    mkt_latest = ensure_market_snapshot(vault=vault, run_id=run_id, regions=regions, extra_symbols=extra_symbols, max_age_hours=3)

    # 5) Outcomes (recent feedback loop)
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
        "recent_outcomes": outcomes,
    }
    bundle["regime_analogs"] = infer_regime_analogs(bundle)

    # flags
    mkt_ok = bool(isinstance(mkt_latest, dict) and mkt_latest.get("ok"))
    news_ok = any((news_top3.get(sc) or []) for sc in (regions or [])) if isinstance(news_top3, dict) else False
    v34_ok = bool(isinstance(v34, dict) and (v34.get("candidates") or v34.get("candidates_count")))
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
    """Small footer so the user can see what was actually used."""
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
        lines.append("- MarketSnapshot: ❌ (현재 수치 근거 미확보 → '현재/지금' + 숫자 단정 금지)")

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
    v34 = bundle.get("v34_snapshot")
    if v34 and isinstance(v34, dict):
        c = v34.get("candidates_count") or (len(v34.get('candidates') or []))
        src = v34.get("source_file") or "unknown"
        lines.append(f"- v34 snapshot: ✅ {src} / candidates={c}")
    else:
        lines.append("- v34 snapshot: ❌ (v34 결과가 연결되지 않음)")

    # Outcomes
    outs = bundle.get("recent_outcomes") or []
    if outs:
        lines.append(f"- Outcome feedback: ✅ recent={len(outs)} (아이디어 '성과' 학습 신호)")
    else:
        lines.append("- Outcome feedback: (0) - 아직 라벨링된 성과 데이터 없음")

    return "\n".join(lines)
