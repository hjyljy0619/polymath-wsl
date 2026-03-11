from __future__ import annotations

import inspect
import json
import os
import re
from pathlib import Path

try:
    from polymath.research.market_delta import (
        get_session_prev_snapshot,
        load_latest_snapshot,
        save_latest_snapshot,
        compute_market_moves,
        infer_regime,
        format_market_moves,
        DEFAULT_MAX_PREV_AGE_HOURS,
        DEFAULT_MINI_CACHE_TTL_SECONDS,
    )
except Exception:  # pragma: no cover
    get_session_prev_snapshot = None  # type: ignore
    load_latest_snapshot = save_latest_snapshot = compute_market_moves = infer_regime = format_market_moves = None  # type: ignore
    DEFAULT_MAX_PREV_AGE_HOURS = 12.0  # type: ignore
    DEFAULT_MINI_CACHE_TTL_SECONDS = 300  # type: ignore

_VAULT_DIR = Path("vault")
_DISPLAY_SYMBOLS: Tuple[str, ...] = ("^VIX", "DX-Y.NYB", "^GSPC", "^IXIC", "^TNX", "USDKRW=X", "GC=F", "CL=F")

# Tunables (v33)
MAX_PREV_AGE_HOURS: float = float(DEFAULT_MAX_PREV_AGE_HOURS)
MINI_CACHE_TTL_SECONDS: float = float(DEFAULT_MINI_CACHE_TTL_SECONDS)

RE_ABS_NUMBER = re.compile(r"(?<![\w/])(\d{1,3}(?:,\d{3})+|\d{4,})(?:\.\d+)?\s*(원|달러|\$|포인트|pt|PTS|points)?")

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from ..screener_adapter import ScreenerAdapter
from ..research.market_snapshot_plus import MarketSnapshotPlus, Quote

# Optional modules (may not exist in all forks)
try:
    from ..research.global_news import GlobalNewsFetcher  # type: ignore
except Exception:  # pragma: no cover
    GlobalNewsFetcher = None  # type: ignore

try:
    from ..research.theme_cluster import ThemeClusterer  # type: ignore
except Exception:  # pragma: no cover
    ThemeClusterer = None  # type: ignore

# Optional vault outcomes
try:
    from ..vault_db import vault  # type: ignore
except Exception:  # pragma: no cover
    vault = None  # type: ignore


@dataclass
class EvidencePack:
    market: Dict[str, Quote]
    news: Dict[str, Any]
    themes: Dict[str, Any]
    v34: Dict[str, Any]
    outcomes: List[Dict[str, Any]]
    generated_ts: str



def _strip_bad_ticker_masks(text: str) -> str:
    return (text or "").replace("[TICKER_REMOVED]", "[MASKED]")

def _apply_fail_closed_numbers(text: str, can_assert_abs: bool) -> str:
    if can_assert_abs:
        return text
    def repl(m: re.Match) -> str:
        num = m.group(1)
        unit = m.group(2) or ""
        if unit or ("," in num) or len(num) >= 4:
            return "[스냅샷 필요]"
        return m.group(0)
    return RE_ABS_NUMBER.sub(repl, text)

def _extract_market_snapshot(ev: Any) -> Optional[Dict[str, Any]]:
    if ev is None:
        return None
    ms = None
    if isinstance(ev, dict):
        ms = ev.get("market") or ev.get("market_snapshot")
    else:
        ms = getattr(ev, "market", None) or getattr(ev, "market_snapshot", None)
    
    if not isinstance(ms, dict):
        return None

    if not ms:
        return ms

    # Adapter: if values are Quote objects (dataclass), convert to dict structure
    # market_delta expects {"quotes": {sym: {price: ...}}}
    # We check the first item to see if it's an object with .price
    try:
        first_val = next(iter(ms.values()))
        if hasattr(first_val, "price") and not isinstance(first_val, dict):
            quotes_dict = {}
            for sym, q in ms.items():
                try:
                    p = float(getattr(q, "price", 0.0))
                    quotes_dict[str(sym)] = {"price": p}
                except Exception:
                    pass
            return {"quotes": quotes_dict}
    except Exception:
        pass

    return ms

def _compute_moves_and_save(snapshot: Dict[str, Any]) -> Tuple[str, Dict[str, Dict[str, float]], str]:
    """Compute moves/regime using the true previous snapshot; then save current snapshot."""
    if get_session_prev_snapshot is None or compute_market_moves is None:
        return ("", {}, "NEUTRAL")

    prev, prev_mtime = get_session_prev_snapshot(_VAULT_DIR)  # type: ignore

    # Compute deltas with staleness guard
    try:
        moves = compute_market_moves(prev, snapshot, max_prev_age_hours=MAX_PREV_AGE_HOURS, prev_mtime=prev_mtime)  # type: ignore
    except Exception:
        moves = {}

    try:
        regime = infer_regime(moves) if infer_regime is not None else "NEUTRAL"  # type: ignore
    except Exception:
        regime = "NEUTRAL"

    line = ""
    try:
        if format_market_moves is not None:
            line = format_market_moves(moves, _DISPLAY_SYMBOLS)  # type: ignore
    except Exception:
        line = ""

    # Save snapshot AFTER computing deltas
    try:
        if save_latest_snapshot is not None:
            save_latest_snapshot(
                _VAULT_DIR,
                snapshot,
                keep_history=True,
                mini_cache_ttl_seconds=MINI_CACHE_TTL_SECONDS,
            )
    except Exception:
        pass

    return (line, moves, regime)

def v33_enrich_evidence_status(ev: Any, base_status_lines: List[str]) -> List[str]:
    ms = _extract_market_snapshot(ev)
    if not isinstance(ms, dict):
        return base_status_lines

    line, moves, regime = _compute_moves_and_save(ms)
    meta = moves.get("__meta__", {}) if isinstance(moves, dict) else {}
    try:
        conf = float(meta.get("confidence", 0.0))
    except Exception:
        conf = 0.0
    try:
        age_eff = float(meta.get("age_hours_effective", meta.get("age_hours", -1.0)))
    except Exception:
        age_eff = -1.0
    try:
        age_raw = float(meta.get("age_hours_raw", -1.0))
    except Exception:
        age_raw = -1.0
    mode = str(meta.get("effective_time_mode", "raw"))
    try:
        holidays = int(float(meta.get("holidays_count", 0)))
    except Exception:
        holidays = 0

    if line:
        eff_part = f"{age_eff:.1f}h" if age_eff >= 0 else "unknown"
        raw_part = f"{age_raw:.1f}h" if age_raw >= 0 else "unknown"
        base_status_lines.append(
            f"- MarketMoves: {line} (regime={regime}, delta_conf={conf:.2f}, prev_age={eff_part}, raw_age={raw_part}, mode={mode}, holidays={holidays}, full_conf_age={MAX_PREV_AGE_HOURS:g}h, cache={MINI_CACHE_TTL_SECONDS:g}s)"
        )
    return base_status_lines

def v33_adjust_news_scores(news_items: List[Dict[str, Any]], ev: Any) -> List[Dict[str, Any]]:
    ms = _extract_market_snapshot(ev)
    if not isinstance(ms, dict):
        return news_items

    # Compute moves WITHOUT re-loading / without being affected by earlier save calls.
    _line, moves, _regime = _compute_moves_and_save(ms)

    out: List[Dict[str, Any]] = []
    for it in news_items or []:
        if not isinstance(it, dict):
            continue
        title = it.get("title") or it.get("headline") or ""
        base = it.get("impact")
        try:
            base_f = float(base) if base is not None else 0.0
        except Exception:
            base_f = 0.0
        it2 = dict(it)
        it2["impact"] = base_f + _market_aware_boost(str(title), moves)
        out.append(it2)

    out.sort(key=lambda x: float(x.get("impact") or 0.0), reverse=True)
    return out

def v33_postprocess_answer(text: str, ev: Any) -> str:
    ms = _extract_market_snapshot(ev)
    can_assert_abs = bool(ms)
    t = _strip_bad_ticker_masks(text or "")
    t = _apply_fail_closed_numbers(t, can_assert_abs=can_assert_abs)
    return t


class EmergencePipeline:
    """Grounded, coherent, and contrarian Idea Cards (v30).

    Guarantees (best-effort hard guards):
      - Fail-closed for time-sensitive numbers: if no market evidence, use % ranges only.
      - Never mentions specific ticker/price unless that ticker is in evidence or v34 candidates.
      - Always includes `status:` line required by IdeaCardV1 schema.
      - Always prints v34 linkage status (NO_FILE/STALE/NO_CANDIDATES/OK) so the user isn't guessing.
      - Stronger currency/price/index sanitization:
          * KRW amounts like 22만원/22만 원/220,000원
          * index levels like "코스피 5000", "S&P 6000"
    """

    def __init__(self, maestro: Any):
        self.maestro = maestro
        self.project_root = Path(getattr(maestro, "project_root", "."))
        self.screener = ScreenerAdapter(self.project_root)
        self.market = MarketSnapshotPlus(self.project_root)
        self.news_fetcher = GlobalNewsFetcher(self.project_root) if GlobalNewsFetcher else None
        self.theme_clusterer = ThemeClusterer() if ThemeClusterer else None

    # ---------------- Public API ----------------
    def generate(self, user_input: str) -> str:
        """Generate grounded idea cards or record outcome labels.

        Labeling command:
          /label <idea_id|1-4> <GOOD|BAD|MIXED> [이유...]
        """
        ui = (user_input or "").strip()

        # Outcome labeling (evolution loop) — does not call LLM
        if ui.lower().startswith("/label"):
            return self._handle_label(ui)

        ev = self._gather_evidence(user_input)
        specs = self._build_card_specs(ev)
        prompt = self._build_prompt(user_input, ev, specs)

        text = self.maestro.llm(prompt)

        # 1) Grounding guard (numbers, tickers, v34 section, schema fields)
        text, notes = self._grounding_guard(text, ev, specs)

        # 2) If guard made changes or found issues, rewrite for fluency while preserving constraints

        if notes:
            rewrite = self._build_rewrite_prompt(text, notes, ev)
            text = self.maestro.llm(rewrite)

        # v33: Fail-closed number masking & ticker masking
        text = v33_postprocess_answer(text, ev)

        # 3) System preface so the user sees what evidence was actually used
        preface = self._build_preface(ev)
        final_text = f"{preface}\n\n{text}".strip()

        # 4) Persist run + cards for outcome labeling
        run_id = self._persist_run_and_cards(text=text, specs=specs, ev=ev)

        # 5) Add labeling footer
        if run_id:
            final_text = f"{final_text}\n\n{self._labeling_footer(run_id)}".strip()

        return final_text

    # ---------------- Outcome labeling & persistence ----------------

    def _last_run_path(self) -> Path:
        return self.project_root / "vault" / "last_emergence.json"

    def _load_last_run(self) -> Dict[str, Any]:
        p = self._last_run_path()
        if not p.exists():
            return {}
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def _resolve_idea_id(self, token: str) -> Optional[str]:
        t = (token or "").strip()
        if not t:
            return None

        # Allow shorthand: 1-4 refers to last run's card index
        if re.fullmatch(r"[1-4]", t):
            info = self._load_last_run()
            cards = info.get("cards") or []
            idx = int(t) - 1
            if 0 <= idx < len(cards):
                return cards[idx].get("idea_id")
            return None

        # Allow 'last-01' style
        m = re.fullmatch(r"last-(\d{1,2})", t.lower())
        if m:
            info = self._load_last_run()
            cards = info.get("cards") or []
            idx = int(m.group(1)) - 1
            if 0 <= idx < len(cards):
                return cards[idx].get("idea_id")
            return None

        # Otherwise assume it's a full idea_id
        return t

    def _handle_label(self, cmd: str) -> str:
        """Record an outcome label without calling the LLM."""
        if not vault:
            return "Outcome 라벨링을 저장할 VaultDB를 불러오지 못했어요. (vault_db.py 확인 필요)"

        # /label <idea_id|1-4> <GOOD|BAD|MIXED> [이유...]
        m = re.match(r"^/label\s+(\S+)\s+(GOOD|BAD|MIXED)\s*(.*)$", cmd.strip(), re.I)
        if not m:
            return (
                "라벨링 사용법:\n"
                "  /label 1 GOOD 이유(선택)\n"
                "  /label 2 BAD 이유(선택)\n"
                "  /label <run_id-01> MIXED 이유(선택)\n"
                "\n"
                "팁: 숫자 1~4는 '가장 최근 생성된 4카드'를 의미합니다."
            )

        token, result, reason = m.group(1), m.group(2).upper(), (m.group(3) or "").strip()
        idea_id = self._resolve_idea_id(token)
        if not idea_id:
            info = self._load_last_run()
            run_id = info.get("run_id") or "n/a"
            return f"라벨링 대상(idea_id)을 찾지 못했어요. 최근 run_id={run_id}. 먼저 창발 아이디어를 생성한 뒤 /label 1 ... 로 시도해 주세요."

        try:
            vault.save_outcome(idea_id=idea_id, result=result, reason=reason, metrics={})  # type: ignore
        except Exception as e:
            return f"라벨 저장에 실패했어요: {e}"

        # Show a tiny recent log
        try:
            recent = vault.get_recent_outcomes(limit=5)  # type: ignore
            lines = []
            for o in recent:
                lines.append(f"- {o.get('idea_id')} → {o.get('result')} ({(o.get('reason') or '')[:40]})")
            recent_txt = "\n".join(lines) if lines else "(없음)"
        except Exception:
            recent_txt = "(조회 실패)"

        return (
            f"저장 완료 ✅\n"
            f"- idea_id: {idea_id}\n"
            f"- label: {result}\n"
            + (f"- 이유: {reason}\n" if reason else "")
            + "\n최근 라벨(최대 5개):\n"
            + recent_txt
        )

    def _split_cards(self, text: str) -> List[str]:
        """Split model output into 4 card blocks by header."""
        if not text:
            return []
        parts = re.split(r"(?m)^# 🏆 ", text)
        if len(parts) <= 1:
            return [text.strip()]
        out: List[str] = []
        for p in parts[1:]:
            block = ("# 🏆 " + p).strip()
            if block:
                out.append(block)
        return out[:4]

    def _extract_card_title(self, card_text: str) -> str:
        if not card_text:
            return ""
        m = re.search(r"^# 🏆 \[[^\]]+\]\s*(.*?)\s*\(Score:", card_text.strip(), re.M)
        return (m.group(1).strip() if m else "")

    def _persist_run_and_cards(self, text: str, specs: Dict[str, Any], ev: EvidencePack) -> str:
        """Save the last run + cards into VaultDB for later /label commands."""
        if not vault:
            return ""

        run_id = datetime.now().strftime("%Y%m%d_%H%M%S")
        try:
            vault.save_run(run_id=run_id, focus="EMERGENT_IDEA")  # type: ignore
        except Exception:
            pass

        cards = self._split_cards(text)
        mapping: List[Dict[str, Any]] = []
        for i, card in enumerate(cards, start=1):
            idea_id = f"{run_id}-{i:02d}"
            title = self._extract_card_title(card) or f"Card{i}"
            spec_card = {}
            try:
                spec_card = (specs.get("cards") or [])[i - 1] or {}
            except Exception:
                spec_card = {}

            payload = {
                "id": idea_id,
                "title": title,
                "run_id": run_id,
                "card_index": i,
                "card_text": card,
                "spec": spec_card,
                "evidence_meta": {
                    "generated_ts": ev.generated_ts,
                    "v34": ev.v34,
                    "themes": ev.themes,
                    "news_present": bool(ev.news),
                    "market_symbols": list(ev.market.keys()),
                },
            }

            try:
                vault.save_idea(payload, run_id=run_id)  # type: ignore
            except Exception:
                pass

            mapping.append({"idx": i, "idea_id": idea_id, "title": title})

        # Persist last mapping so the user can /label 1~4
        try:
            p = self._last_run_path()
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(json.dumps({"run_id": run_id, "cards": mapping}, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:
            pass

        # v30: persist an "evidence bundle" so future runs can reference what was used
        try:
            bundle_path = self.project_root / "vault" / f"evidence_bundle_{run_id}.json"
            bundle_path.parent.mkdir(parents=True, exist_ok=True)
            bundle = {
                "run_id": run_id,
                "generated_ts": ev.generated_ts,
                "v34": ev.v34,
                "market_symbols": list(ev.market.keys()),
                "news_ranked": ev.news,
                "themes": ev.themes,
                "recent_outcomes": ev.outcomes,
            }
            bundle_path.write_text(json.dumps(bundle, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:
            pass

        return run_id

    def _labeling_footer(self, run_id: str) -> str:
        return (
            "## 🏷️ Outcome 라벨링(진화 학습)\n"
            "오늘 생성된 4카드에 대해 결과를 라벨링하면, 다음 생성에서 자동으로 반영됩니다.\n"
            f"- 1번 카드: /label {run_id}-01 GOOD 이유(선택)\n"
            f"- 2번 카드: /label {run_id}-02 BAD 이유(선택)\n"
            f"- 3번 카드: /label {run_id}-03 MIXED 이유(선택)\n"
            f"- 4번 카드: /label {run_id}-04 GOOD 이유(선택)\n"
            "\n"
            "간단축약: 가장 최근 생성 카드라면 /label 1 GOOD ... 처럼 1~4로도 가능합니다."
        )

    # ---------------- Evidence ----------------

    def _default_watchlist(self) -> List[str]:
        # Keep within MarketSnapshotPlus max_symbols (default 25).
        return [
            # KR core
            "000660.KS", "005930.KS", "000270.KS", "307950.KS",
            # US core
            "NVDA", "ARM", "AMGN", "MSFT", "AAPL",
        ]

    def _anchor_symbols(self) -> List[str]:
        return [
            # Indices
            "^KS11", "^KQ11", "^GSPC", "^IXIC", "^DJI", "^N225", "^HSI", "^STOXX50E", "^GDAXI", "^FTSE",
            # Vol & USD
            "^VIX", "DX-Y.NYB",
            # Rates
            "^TNX", "^IRX",
            # FX
            "USDKRW=X", "USDJPY=X", "EURUSD=X", "USDCNY=X",
            # Commodities
            "GC=F", "SI=F", "CL=F",
        ]

    def _env_watchlist(self) -> List[str]:
        raw = os.getenv("POLYMATH_WATCHLIST_TICKERS", "").strip()
        if not raw:
            return []
        out: List[str] = []
        for part in raw.split(","):
            s = part.strip()
            if s:
                out.append(s)
        return out


    # ---------------- News & Theme utilities (v30) ----------------

    def _normalize_title(self, title: str) -> str:
        t = (title or "").strip().lower()
        t = re.sub(r"https?://\S+", "", t)
        t = re.sub(r"[^a-z0-9가-힣\s]", " ", t)
        t = re.sub(r"\s+", " ", t).strip()
        return t

def _q_get(self, q: Any, *names: str, default: Any = None) -> Any:
    if q is None:
        return default
    if isinstance(q, dict):
        for n in names:
            if n in q and q[n] is not None:
                return q[n]
        return default
    for n in names:
        if hasattr(q, n):
            v = getattr(q, n)
            if v is not None:
                return v
    return default

def _as_float(self, v: Any, default: float = 0.0) -> float:
    try:
        if v is None:
            return default
        if isinstance(v, (int, float)):
            return float(v)
        s = str(v).strip().replace(",", "")
        if not s:
            return default
        return float(s)
    except Exception:
        return default

def _quote_change_pct(self, q: Any) -> float:
    """Best-effort % change (e.g., +1.2 means +1.2%)."""
    val = self._q_get(
        q,
        "change_pct",
        "pct_change",
        "changePercent",
        "regularMarketChangePercent",
        "change_percent",
        "percent_change",
        default=None,
    )
    f = self._as_float(val, default=0.0)
    # Some feeds return fractional (0.012) not percent (1.2)
    if abs(f) <= 1.5:
        f = f * 100.0
    # clamp to sane bounds
    if f > 50.0:
        f = 50.0
    if f < -50.0:
        f = -50.0
    return float(f)

def _market_context(self, market: Dict[str, Quote]) -> Dict[str, Any]:
    """Market regime & key movers, derived from snapshot deltas when available."""
    def cpct(sym: str) -> float:
        return self._quote_change_pct(market.get(sym))

    moves = {
        # vol & USD
        "vix": cpct("^VIX"),
        "dxy": cpct("DX-Y.NYB"),
        # rates (if anchored)
        "tnx": cpct("^TNX"),
        "irx": cpct("^IRX"),
        # FX
        "usdkrw": cpct("USDKRW=X"),
        "usdjpy": cpct("USDJPY=X"),
        "usdcny": cpct("USDCNY=X"),
        "eurusd": cpct("EURUSD=X"),
        # commodities
        "gold": cpct("GC=F"),
        "silver": cpct("SI=F"),
        "oil": cpct("CL=F"),
        # indices (regional volatility proxy)
        "ks11": cpct("^KS11"),
        "kq11": cpct("^KQ11"),
        "gspc": cpct("^GSPC"),
        "ixic": cpct("^IXIC"),
        "dji": cpct("^DJI"),
        "n225": cpct("^N225"),
        "hsi": cpct("^HSI"),
        "stoxx": cpct("^STOXX50E"),
        "dax": cpct("^GDAXI"),
        "ftse": cpct("^FTSE"),
    }

    # Risk score (positive => risk-off, negative => risk-on)
    risk = 0.0
    risk += max(0.0, moves["vix"]) * 0.22
    risk += max(0.0, moves["dxy"]) * 0.12
    risk += max(0.0, moves["tnx"]) * 0.08
    risk += max(0.0, moves["oil"]) * 0.05
    risk += max(0.0, moves["gold"]) * 0.05

    risk -= max(0.0, -moves["vix"]) * 0.12
    risk -= max(0.0, -moves["dxy"]) * 0.05
    risk -= max(0.0, -moves["tnx"]) * 0.05

    regime = "NEUTRAL"
    if risk >= 1.2:
        regime = "RISK_OFF"
    elif risk <= -0.8:
        regime = "RISK_ON"

    return {"moves": moves, "risk_score": float(risk), "regime": regime}

    def _impact_score(self, item: Any, region: str = "", market_ctx: Optional[Dict[str, Any]] = None) -> float:
        """Heuristic impact score for ranking news (higher = more market impact)."""
        try:
            if isinstance(item, dict):
                title = str(item.get("title") or item.get("headline") or "")
                summary = str(item.get("summary") or item.get("snippet") or "")
                published = item.get("published") or item.get("published_at") or item.get("time")
            else:
                title = str(item)
                summary = ""
                published = None

            txt = (title + " " + summary).lower()

            weights = {
                # macro / policy
                "fed": 3.0, "fomc": 3.0, "rate": 2.5, "rates": 2.5, "inflation": 2.5, "cpi": 2.3,
                "pce": 2.0, "bond": 1.8, "yield": 2.0, "treasury": 2.0, "ecb": 2.3, "boj": 2.0,
                "boe": 2.0, "pboj": 2.0, "pbo c": 2.0,
                # geopolitics
                "war": 3.0, "sanction": 2.5, "tariff": 2.5, "export": 2.0, "ban": 2.0,
                "iran": 2.0, "ukraine": 2.0, "gaza": 2.0, "china": 1.8, "taiwan": 2.2,
                # tech / semis
                "chip": 2.2, "semiconductor": 2.5, "ai": 2.0, "gpu": 2.0, "memory": 1.8,
                # earnings / company
                "earnings": 2.2, "guidance": 2.0, "forecast": 1.8, "downgrade": 1.6, "upgrade": 1.4,
                # commodities
                "oil": 2.0, "opec": 2.2, "gold": 1.6, "silver": 1.4, "gas": 1.5,
                # KR keywords
                "금리": 2.5, "인플레": 2.3, "물가": 2.2, "환율": 2.0, "수출": 2.0, "반도체": 2.4,
                "관세": 2.5, "제재": 2.4, "전쟁": 3.0, "유가": 2.0, "실적": 2.0,
            }

            score = 0.5
            for k, w in weights.items():
                if k in txt:
                    score += w

            # numeric intensity
            if re.search(r"\b\d+(?:\.\d+)?%\b", txt) or re.search(r"\b\d{1,3}(?:,\d{3})+\b", txt):
                score += 0.8

            # recency bonus (best-effort)
            if published:
                try:
                    # accept ISO strings
                    dt = datetime.fromisoformat(str(published).replace("Z", "+00:00"))
                    hours = (datetime.now(dt.tzinfo) - dt).total_seconds() / 3600.0
                    score += max(0.0, 2.0 - (hours / 12.0))
                except Exception:
                    pass

# market-move aware boost (v31): weight headlines that align with actual movers
            # market-move aware boost (v31): weight headlines that align with actual movers
            if market_ctx:
                try:
                    mv = (market_ctx.get("moves") or {})
                    risk = float(market_ctx.get("risk_score", 0.0))
                    regime = str(market_ctx.get("regime", "NEUTRAL"))

                    def g(name: str) -> float:
                        try:
                            return float(mv.get(name, 0.0) or 0.0)
                        except Exception:
                            return 0.0

                    vix = abs(g("vix"))
                    dxy = abs(g("dxy"))
                    tnx = abs(g("tnx"))
                    oil = abs(g("oil"))
                    gold = abs(g("gold"))
                    fx = max(abs(g("usdkrw")), abs(g("usdjpy")), abs(g("usdcny")))

                    # If the market is moving a lot, macro headlines are more impactful.
                    mover_mag = max(vix, dxy, tnx, oil, gold, fx)
                    if mover_mag >= 1.0:
                        score += min(1.6, mover_mag * 0.25)

                    # Domain-specific alignment boosts
                    if ("rate" in txt or "rates" in txt or "yield" in txt or "bond" in txt or "treasury" in txt or "금리" in txt or "물가" in txt or "인플레" in txt):
                        if tnx >= 0.3:
                            score += min(2.2, tnx * 0.35)
                    if ("dollar" in txt or "fx" in txt or "currency" in txt or "yen" in txt or "won" in txt or "yuan" in txt or "환율" in txt):
                        if fx >= 0.2 or dxy >= 0.2:
                            score += min(2.0, (fx + dxy) * 0.35)
                    if ("oil" in txt or "opec" in txt or "gas" in txt or "유가" in txt):
                        if oil >= 0.6:
                            score += min(2.0, oil * 0.30)
                    if ("gold" in txt or "silver" in txt):
                        if gold >= 0.6:
                            score += min(1.5, gold * 0.25)
                    if ("vix" in txt or "volatility" in txt or "변동성" in txt):
                        if vix >= 1.0:
                            score += min(2.0, vix * 0.25)

                    # Regime tilt
                    if risk >= 1.2 and ("war" in txt or "sanction" in txt or "tariff" in txt or "inflation" in txt or "cpi" in txt or "금리" in txt or "전쟁" in txt or "제재" in txt):
                        score *= 1.08
                    if risk <= -0.8 and ("ai" in txt or "chip" in txt or "earnings" in txt or "guidance" in txt or "upgrade" in txt):
                        score *= 1.05

                    # Regional volatility proxy (index moves)
                    if region == "KR":
                        score += min(0.8, abs(g("ks11")) * 0.12 + abs(g("kq11")) * 0.10)
                    if region == "US":
                        score += min(0.8, abs(g("gspc")) * 0.12 + abs(g("ixic")) * 0.10)
                    if region == "JP":
                        score += min(0.6, abs(g("n225")) * 0.10)
                    if region == "EU":
                        score += min(0.6, abs(g("stoxx")) * 0.10 + abs(g("dax")) * 0.08)

                except Exception:
                    pass

            # region emphasis
            if region in ("US", "GLOBAL"):
                if "fed" in txt or "fomc" in txt:
                    score += 0.7
            if region == "KR":
                if "반도체" in txt or "환율" in txt:
                    score += 0.5

            return float(score)
        except Exception:
            return 0.5

    def _dedupe_news(self, news: Dict[str, Any], market_ctx: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Remove duplicate headlines within and across regions."""
        if not isinstance(news, dict):
            return {}

        # First pass: per-region de-dupe
        per: Dict[str, List[Any]] = {}
        for region, items in news.items():
            if not isinstance(items, list):
                continue
            seen = set()
            out: List[Any] = []
            for it in items:
                title = it.get("title") if isinstance(it, dict) else str(it)
                key = self._normalize_title(str(title))
                if not key or key in seen:
                    continue
                seen.add(key)
                out.append(it)
            per[str(region)] = out

        # Second pass: global de-dupe keep higher impact score
        best: Dict[str, Tuple[float, str, Any]] = {}
        for region, items in per.items():
            for it in items:
                title = it.get("title") if isinstance(it, dict) else str(it)
                key = self._normalize_title(str(title))
                sc = self._impact_score(it, region=region, market_ctx=market_ctx)
                cur = best.get(key)
                if cur is None or sc > cur[0]:
                    best[key] = (sc, region, it)

        out2: Dict[str, List[Any]] = {k: [] for k in per.keys()}
        for key, (sc, region, it) in best.items():
            out2.setdefault(region, []).append(it)

        return out2

    def _rank_news_by_region(self, news: Dict[str, Any], market_ctx: Optional[Dict[str, Any]] = None, topk: int = 3) -> Dict[str, Any]:
        if not isinstance(news, dict):
            return {}
        ranked: Dict[str, Any] = {}
        for region, items in news.items():
            if not isinstance(items, list):
                continue
            scored: List[Dict[str, Any]] = []
            for it in items:
                if isinstance(it, dict):
                    row = dict(it)
                else:
                    row = {"title": str(it)}
                row["impact_score"] = round(self._impact_score(it, region=str(region), market_ctx=market_ctx), 2)
                scored.append(row)
            scored.sort(key=lambda x: float(x.get("impact_score", 0.0)), reverse=True)
            ranked[str(region)] = scored[: max(1, int(topk))]
        return ranked

    def _simple_theme_cluster(self, ranked_news: Dict[str, Any]) -> Dict[str, Any]:
        """Fallback deterministic theme clustering when ThemeClusterer is unavailable."""
        buckets: Dict[str, List[Dict[str, Any]]] = {
            "Rates_USD": [],
            "Semis_AI": [],
            "Geopolitics": [],
            "Energy_Commodities": [],
            "China": [],
            "Japan": [],
            "Europe": [],
            "Earnings": [],
            "Other": [],
        }

        def add(bucket: str, it: Dict[str, Any]):
            buckets.setdefault(bucket, []).append(it)

        for region, items in (ranked_news or {}).items():
            if not isinstance(items, list):
                continue
            for it in items:
                if not isinstance(it, dict):
                    it = {"title": str(it)}
                title = (it.get("title") or it.get("headline") or "").lower()
                if any(k in title for k in ["fed", "fomc", "rate", "cpi", "inflation", "yield", "dollar", "금리", "물가", "환율"]):
                    add("Rates_USD", it); continue
                if any(k in title for k in ["semiconductor", "chip", "ai", "gpu", "hbm", "memory", "반도체"]):
                    add("Semis_AI", it); continue
                if any(k in title for k in ["war", "sanction", "tariff", "iran", "ukraine", "gaza", "제재", "관세", "전쟁"]):
                    add("Geopolitics", it); continue
                if any(k in title for k in ["oil", "opec", "gas", "gold", "silver", "유가"]):
                    add("Energy_Commodities", it); continue
                if "china" in title or "중국" in title:
                    add("China", it); continue
                if "japan" in title or "일본" in title or "boj" in title:
                    add("Japan", it); continue
                if any(k in title for k in ["euro", "eu", "europe", "ecb", "germany", "france", "유럽"]):
                    add("Europe", it); continue
                if any(k in title for k in ["earnings", "guidance", "forecast", "실적"]):
                    add("Earnings", it); continue
                add("Other", it)

        # Return as dict: theme -> example titles
        themes: Dict[str, Any] = {}
        title_chars = int(os.getenv("POLYMATH_THEME_TITLE_CHARS", "140"))
        summary_chars = int(os.getenv("POLYMATH_THEME_SUMMARY_CHARS", "320"))
        max_items = int(os.getenv("POLYMATH_THEME_ITEMS_PER_BUCKET", "8"))
        for k, items in buckets.items():
            if not items:
                continue
            packed = []
            for it in items[:max_items]:
                summary = (it.get("summary") or it.get("snippet") or it.get("content") or "")
                packed.append(
                    {
                        "title": (it.get("title") or "")[:title_chars],
                        "summary": str(summary)[:summary_chars],
                        "url": it.get("url") or it.get("link"),
                    }
                )
            themes[k] = packed
        return themes

    def _attach_impact_summary(self, themes: Dict[str, Any], ranked_news: Dict[str, Any]) -> Dict[str, Any]:
        """Attach impact top3 by region as meta (ignored by theme hints)."""
        if not isinstance(themes, dict):
            themes = {}
        try:
            impact: Dict[str, Any] = {}
            for region, items in (ranked_news or {}).items():
                if isinstance(items, list):
                    impact[str(region)] = items[:3]
            themes = dict(themes)
            themes["__impact_rank__"] = impact
        except Exception:
            pass
        return themes
    def _gather_evidence(self, user_input: str) -> EvidencePack:
        ts = datetime.now().isoformat(timespec="seconds")

        # v34 snapshot (tolerant)
        v34 = {}
        try:
            fn = getattr(self.screener, "get_snapshot", None)
            if fn:
                try:
                    sig = inspect.signature(fn)
                    if "max_rows" in sig.parameters:
                        v34 = fn(max_rows=25)
                    else:
                        v34 = fn()
                except Exception:
                    v34 = fn()
        except Exception:
            v34 = {}

        v34_meta = self._summarize_v34(v34)

        # Build ticker list to quote (priority + anchors kept):
        v34_tickers = list(v34.get("tickers") or [])
        watch = self._env_watchlist() or self._default_watchlist()
        anchors = self._anchor_symbols()

        def _dedupe_keep_order(seq: List[str]) -> List[str]:
            seen = set()
            out: List[str] = []
            for x in seq:
                if not x:
                    continue
                if x in seen:
                    continue
                seen.add(x)
                out.append(x)
            return out

        v34_tickers = _dedupe_keep_order(v34_tickers)
        watch = _dedupe_keep_order(list(watch))
        anchors = _dedupe_keep_order(list(anchors))

        # Prioritize: v34 candidates → watchlist → anchors (keep within 25)
        tickers: List[str] = []
        tickers += v34_tickers[:10]
        for t in watch:
            if t in tickers:
                continue
            tickers.append(t)
            if len(tickers) >= 15:
                break
        for t in anchors:
            if t in tickers:
                continue
            tickers.append(t)
            if len(tickers) >= 25:
                break

        # Market quotes (cache TTL)
        market_quotes = self.market.fetch_quotes(tickers=tickers, ttl_minutes=10, max_symbols=25)

        market_ctx = self._market_context(market_quotes)

        # News: best-effort (v30: dedupe + impact ranking + theme clustering)
        news_raw: Dict[str, Any] = {}
        news: Dict[str, Any] = {}
        themes: Dict[str, Any] = {}

        if self.news_fetcher:
            try:
                news_raw = self.news_fetcher.fetch_top3_by_region()  # type: ignore
            except Exception:
                news_raw = {}

        if news_raw:
            # 1) Dedupe within/across regions (title-normalized) then rank by impact within each region.
            news = self._rank_news_by_region(self._dedupe_news(news_raw, market_ctx=market_ctx), market_ctx=market_ctx, topk=3)
            
            # v33: Adjust scores using local delta market moves
            fake_ev = {"market": market_quotes}
            for region in news:
                news[region] = v33_adjust_news_scores(news[region], fake_ev)
        else:
            news = {}

        # 2) Theme clustering: try optional clusterer; fallback to deterministic keyword clusters.
        if news:
            if self.theme_clusterer:
                try:
                    themes = self.theme_clusterer.cluster(news)  # type: ignore
                except Exception:
                    themes = {}
            if not themes:
                themes = self._simple_theme_cluster(news)
            # 3) Attach impact summary for UI/preface (doesn't affect theme hints)
            themes = self._attach_impact_summary(themes, news)
        else:
            themes = {}

        # Recent outcomes (evolution memory)
        outcomes: List[Dict[str, Any]] = []
        if vault:
            try:
                outcomes = vault.get_recent_outcomes(limit=8)  # type: ignore
            except Exception:
                outcomes = []

        return EvidencePack(
            market=market_quotes,
            news=news,
            themes=themes,
            v34={**v34_meta, **(v34 or {})},
            outcomes=outcomes,
            generated_ts=ts,
        )

    # ---------------- v34 summary ----------------

    def _summarize_v34(self, snap: Dict[str, Any]) -> Dict[str, Any]:
        if not snap:
            return {
                "has_file": False,
                "status": "NO_FILE",
                "note": "v34 결과 파일을 찾지 못했습니다. 오늘 스크리너를 실행하지 않았을 수 있습니다.",
                "file": None,
                "candidates_count": 0,
                "tickers": [],
                "is_today": False,
                "age_hours": None,
                "mtime": None,
                "sheet": None,
            }

        file_path = snap.get("file")
        mtime = snap.get("mtime")
        age_hours = snap.get("age_hours")
        is_today = bool(snap.get("is_today"))
        tickers = snap.get("tickers") or []
        candidates_count = len(tickers)

        if candidates_count == 0:
            status = "NO_CANDIDATES"
            note = "v34 결과는 있으나, 상위 후보 티커를 추출하지 못했습니다(시트/컬럼명이 달라졌거나 빈 결과)."
        elif not is_today:
            status = "STALE"
            note = "v34 결과 파일이 오늘 생성된 것이 아닙니다. 최신 후보를 위해 오늘 스크리너를 실행하는 것이 좋습니다."
        else:
            status = "OK"
            note = "v34 후보가 감지되었습니다. 후보 티커를 카드에 우선 반영합니다."

        return {
            "has_file": True,
            "status": status,
            "note": note,
            "file": file_path,
            "mtime": mtime,
            "age_hours": age_hours,
            "is_today": is_today,
            "candidates_count": candidates_count,
            "tickers": tickers[:10],
            "sheet": snap.get("sheet"),
        }

    # ---------------- Card specs ----------------

    def _build_card_specs(self, ev: EvidencePack) -> Dict[str, Any]:
        """Build a strict spec that the model must follow."""

        def pct_plan() -> Dict[str, Any]:
            return {
                "entry_pct": [-1.0, -3.0],
                "stop_pct": -7.0,
                "take_profit_pct": [+12.0, +25.0],
                "hold_months": [6, 12],
            }

        def price_plan(ticker: str) -> Dict[str, Any]:
            q = ev.market.get(ticker)
            if not q:
                return pct_plan()

            p = float(q.price)
            if p <= 0:
                return pct_plan()

            def round_price(x: float) -> int | float:
                if q.currency == "KRW":
                    return int(round(x / 100.0) * 100)
                return float(f"{x:.2f}")

            entry = [round_price(p * 0.98), round_price(p * 0.95)]
            stop = round_price(p * 0.90)
            tp1 = round_price(p * 1.12)
            tp2 = round_price(p * 1.25)

            return {
                "ticker": ticker,
                "price": p,
                "currency": q.currency,
                "asof": q.asof,
                "source": q.source,
                "entry": entry,
                "stop": stop,
                "take_profit": [tp1, tp2],
                "hold_months": [6, 12],
            }

        # Prefer v34 tickers (even if market quote is missing; price plan will fall back to %)
        v34_tickers = [t for t in (ev.v34.get("tickers") or []) if t]

        v34_status = (ev.v34 or {}).get("status")
        pick_strength = "STRONG" if v34_status == "OK" else "WEAK"  # WEAK = watchlist tone, no hard 'pick'
        confidence = "HIGH" if v34_status == "OK" else "LOW"

        default_kr = ["000660.KS", "005930.KS", "000270.KS", "307950.KS"]
        default_us = ["NVDA", "ARM", "AMGN", "MSFT", "AAPL"]

        # Hedge candidates (only those present in market snapshot will be suggested)
        hedge_pool = ["TLT", "IEF", "SHY", "BND", "GLD", "IAU", "SLV", "USO", "DBA", "UUP", "DX-Y.NYB",
                      "USDKRW=X", "EURUSD=X", "JPY=X", "GC=F", "SI=F", "CL=F", "^VIX"]
        hedge_candidates = [t for t in hedge_pool if t in ev.market][:5]

        kr_ticker = next((t for t in v34_tickers if t.endswith(".KS") or t.endswith(".KQ")), None)
        us_ticker = next((t for t in v34_tickers if (not t.startswith("^")) and ("." not in t) and t.isalpha()), None)

        if kr_ticker is None:
            kr_ticker = next((t for t in default_kr if t in ev.market), None)
        if us_ticker is None:
            us_ticker = next((t for t in default_us if t in ev.market), None)

        # Theme diversification hints (best-effort)
        themes_flat = self._flatten_themes(ev.themes)
        themes_unique: List[str] = []
        seen = set()
        for x in themes_flat:
            if x in seen:
                continue
            seen.add(x)
            themes_unique.append(x)
        # Provide different suggested themes for each card
        theme_by_card = {
            "KR": themes_unique[0] if len(themes_unique) > 0 else "KR:주도주/수급",
            "US": themes_unique[1] if len(themes_unique) > 1 else "US:AI/대형주",
            "MACRO": themes_unique[2] if len(themes_unique) > 2 else "GLOBAL:금리/달러/금/채권(헤지)",
            "CONTRARIAN": themes_unique[3] if len(themes_unique) > 3 else "GLOBAL:비합의(반대 시나리오)",
        }

        return {
            "v34": ev.v34,
            "themes": theme_by_card,
            "cards": [
                {
                    "region": "KR",
                    "kind": "EQUITY" if kr_ticker else "THEME",
                    "ticker": kr_ticker,
                    "pick_strength": pick_strength,
                    "confidence": confidence,
                    "theme": theme_by_card["KR"],
                    "plan": price_plan(kr_ticker) if kr_ticker else pct_plan(),
                },
                {
                    "region": "US",
                    "kind": "EQUITY" if us_ticker else "THEME",
                    "ticker": us_ticker,
                    "pick_strength": pick_strength,
                    "confidence": confidence,
                    "theme": theme_by_card["US"],
                    "plan": price_plan(us_ticker) if us_ticker else pct_plan(),
                },
                {
                    "region": "GLOBAL",
                    "kind": "HEDGE_MACRO",
                    "ticker": None,
                    "hedge_candidates": hedge_candidates,
                    "theme": theme_by_card["MACRO"],
                    "plan": pct_plan(),
                },
                {
                    "region": "GLOBAL",
                    "kind": "CONTRARIAN_CROSS_DOMAIN",
                    "ticker": None,
                    "theme": theme_by_card["CONTRARIAN"],
                    "plan": pct_plan(),
                },
            ],
        }

    def _flatten_themes(self, themes: Any) -> List[str]:
        """Extract theme labels from unknown structures."""
        out: List[str] = []
        if isinstance(themes, str):
            return [themes]
        if isinstance(themes, list):
            for it in themes:
                out.extend(self._flatten_themes(it))
            return out
        if isinstance(themes, dict):
            for k, v in themes.items():
                if str(k).startswith('__'):
                    continue
                if isinstance(v, (list, dict)):
                    for s in self._flatten_themes(v):
                        out.append(f"{k}:{s}" if isinstance(s, str) and ":" not in s else str(s))
                elif isinstance(v, str):
                    out.append(f"{k}:{v}")
            return out
        # unknown
        return out

    # ---------------- Prompts ----------------

    def _build_prompt(self, user_input: str, ev: EvidencePack, specs: Dict[str, Any]) -> str:
        v34 = specs.get("v34", {})
        v34_line = f"v34_status={v34.get('status')} candidates={v34.get('candidates_count')} is_today={v34.get('is_today')} file={v34.get('file')}"
        market_keys = list(ev.market.keys())

        def evidence_line_for(ticker: Optional[str]) -> str:
            if not ticker:
                return ""
            q = ev.market.get(ticker)
            if not q:
                return f"- {ticker}: (NO_EVIDENCE)"
            return f"- {ticker}: price={q.price} {q.currency} asof={q.asof} source={q.source}"

        card_evidence_lines = []
        for c in specs.get("cards", []):
            card_evidence_lines.append(evidence_line_for(c.get("ticker")))
        card_evidence = "\n".join([l for l in card_evidence_lines if l])

        theme_hint = ""
        if specs.get("themes"):
            theme_hint = "themes_hint=" + json.dumps(specs["themes"], ensure_ascii=False)

        # Outcome hints
        outcome_hint = ""
        if ev.outcomes:
            compact = []
            for o in ev.outcomes[:8]:
                compact.append({
                    "idea_id": o.get("idea_id"),
                    "result": o.get("result") or o.get("status"),
                    "reason": o.get("reason"),
                    "eval_period": o.get("eval_period"),
                })
            outcome_hint = "recent_outcomes=" + json.dumps(compact, ensure_ascii=False)

        return f"""당신은 ‘근거 기반 + 창발적(비합의/2차효과) + 실행 가능한’ 아이디어 카드를 만드는 리서처입니다.
사용자 입력: {user_input}

[필수 운영 원칙]
1) 숫자(지수/가격/환율/목표가/손절가 등) 단정 금지: 아래 EVIDENCE의 값만 사용. 없으면 %로만 제시.
2) 특정 종목/티커 언급 금지: v34 후보 또는 EVIDENCE에 있는 티커만 언급 가능. 없으면 ‘섹터/테마’로.
3) IdeaCardV1 스키마 준수: 각 카드 맨 위에 반드시 `status: WATCH|OPEN|CLOSED` 한 줄 포함.
4) 각 카드는 반드시 ‘Non-consensus Edge(비합의 포인트)’와 ‘2차/3차 효과(숨은 수혜/피해)’를 포함해야 합니다.
   - 2차/3차 효과 맵에는 반드시 '전이 경로(Transmission Path)'를 3단계로 명시하세요(예: 정책→자금흐름→실적/밸류).
5) 3번 카드(HEDGE_MACRO)는 최소 2개의 헤지/완충 수단(채권/달러/금/변동성/원자재 등)을 제시하세요. 가능한 경우 EVIDENCE의 hedge_candidates를 사용.
6) 최근 outcomes에 BAD가 있는 테마/패턴은 반복하지 말고, 반복이 불가피하면 '왜 이번엔 다른지'를 근거로 명시하세요.
7) 4번 카드(CONTRARIAN_CROSS_DOMAIN)는 3개 이상의 학문(경제/기술/사회/심리/역사 등)을 교차해,
   ‘왜 시장이 놓치는지’ + ‘반증가능한 트리거’ + ‘검증 루틴’을 제시하십시오.
6) v34 후보가 없으면, 카드 내에서 반드시 "오늘 v34 후보 없음(또는 stale)"를 명시하고, 종목 픽을 강하게 주장하지 마세요.

[CONTEXT]
- {v34_line}
- market_symbols={market_keys}
- {theme_hint}
- {outcome_hint}

[EVIDENCE - Market (only use numbers from here)]
{card_evidence}

[EVIDENCE - NewsTop3 by Region (include links if present)]
{json.dumps(ev.news, ensure_ascii=False)}

[EVIDENCE - Theme clusters]
{json.dumps(ev.themes, ensure_ascii=False)}

[OUTPUT FORMAT]
총 4개의 카드(스펙 순서대로)를 한국어 Markdown으로 출력하세요.

[중요: 근거(Evidence) 표기 규칙]
- `## 📌 근거 (Evidence)` 섹션의 각 불릿은 반드시 아래 형식으로 작성:
  - `- [KR|US|JP|CN|EU|GLOBAL|MARKET|V34] 근거 한 줄 (링크)`
- KR 카드: 근거 불릿 3개 중 최소 2개는 [KR] 또는 [MARKET]/[V34]
- US 카드: 근거 불릿 3개 중 최소 2개는 [US] 또는 [MARKET]/[V34]
- MACRO 카드: [GLOBAL]/[MARKET] 중심(필요시 지역 태그 혼용 가능)
- CONTRARIAN 카드: 최소 2개 권역 태그를 섞어 ‘교차’ 근거를 만들어야 함

각 카드는 다음 섹션을 반드시 포함:

# 🏆 [{region}] {title} (Score: 0-100)
status: WATCH

## 🎯 제안 테마(중복 금지)
- (스펙의 theme를 그대로 사용)

## 💡 한 줄 가설
- (카드4는 아래 ‘비합의 가설 A/B’로 대체 가능)

## 🌓 비합의 가설 A (카드4 필수)
- 한 줄
- 트리거(관측 가능한 신호) 2개

## 🌓 비합의 가설 B (카드4 필수)
- 한 줄
- 트리거(관측 가능한 신호) 2개

## 🌓 비합의 가설 C (카드4 필수)
- 한 줄
- 트리거(관측 가능한 신호) 2개

## 🧩 Non-consensus Edge (왜 시장이 놓치는가)
## 🕸️ 2차/3차 효과 맵 (Hidden Winners/Losers)
## 📌 근거 (Evidence) - 최소 3개 (반드시 위 EVIDENCE에서만)
## 🧪 검증 루틴 (내일/1주/1달) + 데이터/지표
## 🧯 반증 조건 (최소 3개)
## 🧭 실행 계획
- 진입(가능하면 가격, 아니면 %)
- 손절(가능하면 가격, 아니면 %)
- 익절(가능하면 가격, 아니면 %)
- 보유 기간
## ⚠️ 리스크/대응 (최소 5개)
## 🧬 레짐 아날로그 (과거 유사 국면 1개 + 이번에 다른 점 1개)
## 🔗 v34 연계 (status/note/다음 액션)

[CARDS SPEC(JSON, DO NOT ECHO, JUST FOLLOW)]
{json.dumps(specs, ensure_ascii=False)}
"""

    def _build_rewrite_prompt(self, text: str, notes: List[str], ev: EvidencePack) -> str:
        return f"""다음 텍스트는 규칙 위반을 자동 교정한 초안입니다.
아래 교정 노트를 반영해서 문장을 더 자연스럽고 설득력 있게 다시 써주세요.
단, 숫자/티커/테마 중복 금지 규칙은 절대 위반하지 마세요.

[교정 노트]
- """ + "\n- ".join(notes) + f"""

[현재 초안]
{text}
"""

    def _build_preface(self, ev: EvidencePack) -> str:
        v34 = ev.v34 or {}
        ms = "✅" if ev.market else "❌"
        news_ok = "✅" if ev.news else "❌"
        themes_ok = "✅" if ev.themes else "❌"
        v34_status = v34.get("status")
        age = v34.get("age_hours")
        age_str = f"{age:.1f}h" if isinstance(age, (int, float)) else "n/a"
        file = v34.get("file") or "n/a"
        note = v34.get("note") or ""

        def count_items(x: Any) -> int:
            if isinstance(x, list):
                return len(x)
            if isinstance(x, dict):
                return sum(count_items(v) for v in x.values())
            return 0

        def count_clusters(x: Any) -> int:
            # theme_clusterer output may be dict(theme->items) or list; best-effort
            if isinstance(x, dict):
                # ignore meta keys
                return len([k for k in x.keys() if not str(k).startswith("__")])
            if isinstance(x, list):
                return len(x)
            return 0

        news_items = count_items(ev.news)
        theme_clusters = count_clusters(ev.themes)

        # v33: MarketMoves enriched by local delta (session-aware)
        try:
            ms = _extract_market_snapshot(ev)
            if ms:
                m_line, _, m_regime = _compute_moves_and_save(ms)
                if m_line:
                    moves_line = f"- MarketMoves: {m_line} (regime={m_regime}, prev_max_age={MAX_PREV_AGE_HOURS:g}h, cache={MINI_CACHE_TTL_SECONDS:g}s)\n"
                else:
                    moves_line = ""
            else:
                moves_line = ""
        except Exception:
            moves_line = ""

        # v30: show Top3 impact headlines per region (sanity-check evidence exists)
        impact_lines = ""
        try:
            impact = {}
            if isinstance(ev.themes, dict):
                impact = ev.themes.get("__impact_rank__") or {}
            if not impact and isinstance(ev.news, dict):
                impact = ev.news

            if isinstance(impact, dict) and impact:
                lines: List[str] = []
                for region in ["KR", "US", "JP", "CN", "EU", "GLOBAL"]:
                    items = impact.get(region) or []
                    if not isinstance(items, list) or not items:
                        continue
                    titles: List[str] = []
                    for it in items[:3]:
                        if isinstance(it, dict):
                            t = (it.get("title") or it.get("headline") or "").strip()
                        else:
                            t = str(it).strip()
                        if t:
                            titles.append(t[:48])
                    if titles:
                        lines.append(f"- {region}: " + " | ".join(titles))
                if lines:
                    impact_lines = "## 🗞️ News Impact Top3\n" + "\n".join(lines) + "\n"
        except Exception:
            impact_lines = ""

        return (
            "## 🔎 Evidence Status\n"
            f"- MarketSnapshot: {ms} (symbols={len(ev.market)})\n"
            f"{moves_line}"
            f"- GlobalNews: {news_ok} (items={news_items}) / Themes: {themes_ok} (clusters={theme_clusters})\n"
            f"- v34: {v34_status} (candidates={v34.get('candidates_count',0)}, age={age_str}, file={file})\n"
            f"- note: {note}\n"
            + impact_lines
        )

    def _grounding_guard(self, text: str, ev: EvidencePack, specs: Dict[str, Any]) -> Tuple[str, List[str]]:
        notes: List[str] = []

        # 0) Ensure 4 cards exist
        card_headers = re.findall(r"^# 🏆", text, flags=re.M)
        if len(card_headers) < 4:
            notes.append(f"카드 수가 {len(card_headers)}개로 부족합니다. 4개 카드로 보완이 필요합니다.")

        # 1) Enforce status line after each title line
        lines = text.splitlines()
        out_lines: List[str] = []
        i = 0
        while i < len(lines):
            out_lines.append(lines[i])
            if lines[i].startswith("# 🏆"):
                j = i + 1
                while j < len(lines) and lines[j].strip() == "":
                    out_lines.append(lines[j])
                    j += 1
                if j >= len(lines) or not lines[j].strip().lower().startswith("status:"):
                    out_lines.append("status: WATCH")
                    notes.append("각 카드에 status: WATCH 라인을 강제 삽입했습니다(IdeaCardV1 스키마).")
                i = j
                continue
            i += 1
        text = "\n".join(out_lines)

        # 2) Disallow tickers not in evidence or v34 candidates
        #    IMPORTANT: do NOT over-mask common acronyms (e.g., WATCH/PASS/UK/CN) or people (e.g., XI).
        #    We only mask *ticker-looking* tokens when the local context suggests a financial ticker usage.
        v34_info = ev.v34 or {}
        allowed_tickers = set(ev.market.keys()) | set(v34_info.get("tickers", []))

        # Common acronyms / labels that are NOT tickers (avoid false positives).
        safe_acronyms = {
            # regions / countries
            "KR","US","EU","UK","CN","JP","DE","FR","IT","ES","AU","CA",
            # institutions / central banks
            "BOJ","ECB","BOE","PBOC","FED","FOMC","IMF","OECD","OPEC",
            # finance / metrics
            "ETF","ETN","ETP","ADR","GDP","CPI","PPI","PMI","EPS","PER","PBR","ROE","ROA","DCF","NAV","AUM","WACC",
            "CAPEX","OPEX","YOY","QOQ","MOM",
            # system/status words (these were being mistakenly masked)
            "WATCH","PASS","FAIL","STALE","GOOD","BAD","MIXED","EDGE","NON","CONSENSUS",
            # names / roman numerals often seen in headlines
            "XI","II","III","IV","V","VI","VII","VIII","IX","X",
            # misc
            "AI","ML","GPU","CPU","API",
        }

        ticker_re = re.compile(r"\b[0-9]{6}\.(?:KS|KQ)\b|\b[A-Z]{2,6}\b")

        def looks_like_ticker_context(text: str, s: int, e: int) -> bool:
            # Examine a small window around the match for finance/ticker cues.
            left = text[max(0, s - 18):s]
            right = text[e:min(len(text), e + 18)]
            window = (left + right).lower()
            return bool(re.search(r"ticker|티커|종목|주식|nasdaq|nyse|kospi|kosdaq|adr|\$|\(|\)|\[|\]", window))

        def repl_ticker(m: re.Match) -> str:
            t = m.group(0)
            if t in allowed_tickers:
                return t
            if t in safe_acronyms:
                return t
            # Only mask when context suggests a financial ticker usage.
            if looks_like_ticker_context(text, m.start(), m.end()):
                notes.append(f"TICKER_UNGROUNDED:{t}")
                return "[TICKER_REMOVED]"
            return t

        text = ticker_re.sub(repl_ticker, text)
        # 3) Strict amount guard (KRW/USD; including 만원/만 원)
        allowed_numbers = self._build_allowed_numbers(ev, specs)

        def is_allowed_int(val: int) -> bool:
            return self._format_int(val) in allowed_numbers

        def sanitize_int(val: int, raw: str) -> str:
            if is_allowed_int(val):
                return raw
            notes.append(f"근거 없는 금액({raw})을 % 기반 표현으로 치환했습니다.")
            return "X% (근거-없는 금액 제거)"

        # 3a) 220,000원 / 220000원
        def repl_won(m: re.Match) -> str:
            raw = m.group(0)
            num = m.group(1).replace(",", "")
            try:
                val = int(float(num))
            except Exception:
                return raw
            return sanitize_int(val, raw)

        text = re.sub(r"(\d{1,3}(?:,\d{3})+|\d{4,})\s*원", repl_won, text)

        # 3b) 22만원 / 22 만원 / 22만원대 / 22만 원
        def repl_manwon(m: re.Match) -> str:
            raw = m.group(0)
            num = m.group(1).replace(",", "")
            try:
                val_float = float(num)
            except Exception:
                return raw
            # 1만원 = 10,000원
            val = int(round(val_float * 10000))
            return sanitize_int(val, raw)

        text = re.sub(r"(\d{1,4}(?:\.\d+)?)\s*만\s*원(?:대|선|부근|근처)?", repl_manwon, text)
        text = re.sub(r"(\d{1,4}(?:\.\d+)?)\s*만원(?:대|선|부근|근처)?", repl_manwon, text)
        # "20만" (ambiguous) - only sanitize when followed by "원" omitted context "만" already; skip to avoid false positives

        # 3c) $123 / 123달러
        def repl_usd(m: re.Match) -> str:
            raw = m.group(0)
            num = m.group(1).replace(",", "")
            try:
                val = int(float(num))
            except Exception:
                return raw
            return sanitize_int(val, raw)

        text = re.sub(r"\$(\d{1,3}(?:,\d{3})+|\d+)", repl_usd, text)
        text = re.sub(r"(\d{1,3}(?:,\d{3})+|\d{3,})\s*달러", repl_usd, text)

        # 4) Index level guard: replace "코스피 5000" style numbers with snapshot or remove
        text = self._sanitize_index_levels(text, ev, notes)

        # 5) Ensure v34 linkage section exists per card (inject if missing)
        text = self._ensure_v34_sections(text, ev, notes)

        # 6) Coherence gate: enforce evidence tags, prevent mixed-theme evidence, and require contrarian A/B
        text = self._coherence_gate(text, ev, specs, notes)

        return text, notes

    def _ensure_v34_sections(self, text: str, ev: EvidencePack, notes: List[str]) -> str:
        v34 = ev.v34 or {}
        status = v34.get("status")
        note = v34.get("note", "")
        candidates = v34.get("candidates_count", 0)
        file = v34.get("file") or "n/a"
        inject_block = (
            "## 🔗 v34 연계\n"
            f"- status: {status}\n"
            f"- candidates: {candidates}\n"
            f"- file: {file}\n"
            f"- note: {note}\n"
            "- next: (v34를 오늘 실행하면 종목 카드의 후보/근거가 강화됩니다.)\n"
        )

        parts = re.split(r"(?m)^# 🏆", text)
        if len(parts) <= 1:
            return text

        rebuilt = [parts[0]]
        for p in parts[1:]:
            card = "# 🏆" + p
            if "## 🔗 v34 연계" not in card:
                notes.append("일부 카드에 v34 연계 섹션이 없어 자동 삽입했습니다.")
                card = card.rstrip() + "\n\n" + inject_block + "\n"
            rebuilt.append(card)
        return "".join(rebuilt)


    def _coherence_gate(self, text: str, ev: EvidencePack, specs: Dict[str, Any], notes: List[str]) -> str:
        """Best-effort coherence checks to avoid 'mixed-topic' cards and unreadable evidence.

        We do NOT try to fully rewrite here (LLM rewrite handles phrasing). We only:
          - Detect missing evidence tags (e.g., - [KR] ...).
          - Detect region mismatch for KR/US equity cards (tag-based).
          - Require CONTRARIAN card to include hypothesis A/B.
          - Detect duplicated themes across cards.
        """

        parts = re.split(r"(?m)^# 🏆", text)
        if len(parts) <= 1:
            return text

        pre = parts[0]
        cards = ["# 🏆" + p for p in parts[1:]]

        def extract_region(card: str) -> Optional[str]:
            m = re.search(r"^# 🏆\s*\[([A-Z]{2,6})\]", card, flags=re.M)
            return m.group(1) if m else None

        def extract_theme(card: str) -> Optional[str]:
            m = re.search(r"## 🎯 제안 테마\(중복 금지\)\s*\n-\s*(.+)", card)
            if not m:
                return None
            return m.group(1).strip()

        def extract_evidence_bullets(card: str) -> List[str]:
            m = re.search(r"## 📌 근거 \(Evidence\).*?\n(.*?)(?=\n## |\n# 🏆|\Z)", card, flags=re.S)
            if not m:
                return []
            block = m.group(1)
            bullets = []
            for ln in block.splitlines():
                ln = ln.strip()
                if ln.startswith("-"):
                    bullets.append(ln)
            return bullets

        # Theme duplication check
        themes = [t for t in (extract_theme(c) for c in cards) if t]
        def norm_theme(t: str) -> str:
            t = t.strip().lower()
            t = re.sub(r"^[a-z]{2,6}\s*:\s*", "", t)  # drop prefix like KR:/US:
            t = re.sub(r"\s+", " ", t)
            return t
        norms = [norm_theme(t) for t in themes]
        dup_norm = {n for n in norms if norms.count(n) > 1}
        if dup_norm:
            notes.append(f"테마 중복 감지(정규화 기준): {', '.join(sorted(dup_norm))}. 4개 카드 테마를 서로 다르게 분산하세요.")

        v34 = ev.v34 or {}
        v34_status = v34.get("status")

        for idx, card in enumerate(cards[:4]):
            region = extract_region(card) or ""
            bullets = extract_evidence_bullets(card)

            # Evidence count
            if len(bullets) < 3:
                notes.append(f"[{region or 'CARD'}] 근거 불릿이 {len(bullets)}개입니다. 최소 3개로 보강하세요.")

            # Evidence tag format
            missing_tag = [b for b in bullets if not re.match(r"^- \[[A-Z]{2,10}\] ", b)]
            if missing_tag:
                notes.append("근거 불릿 형식 위반: 각 근거는 '- [KR|US|JP|CN|EU|GLOBAL|MARKET|V34] ... (링크)' 형태로 시작해야 합니다.")

            # Evidence bullets should contain a URL if available (best-effort)
            no_link = [b for b in bullets if ("http" not in b and "www." not in b)]
            if no_link:
                notes.append("일부 근거 불릿에 링크가 없습니다. 가능한 경우 (URL)을 포함하세요.")

            # Required section headings (ensure cards are interpretable)
            required_heads = [
                "## 🧩 Non-consensus Edge",
                "## 🕸️ 2차/3차 효과 맵",
                "## 🧪 검증 루틴",
                "## 🧯 반증 조건",
                "## 🧬 레짐 아날로그",
            ]
            for h in required_heads:
                if h not in card:
                    notes.append(f"[{region or 'CARD'}] 필수 섹션 누락: {h}")

            # Transmission path check (should show a causal chain)
            if "## 🕸️ 2차/3차 효과 맵" in card and ("→" not in card and "전이" not in card and "경로" not in card):
                notes.append(f"[{region or 'CARD'}] 2차/3차 효과 맵에 전이 경로(예: A→B→C)가 부족합니다. 인과 체인을 3단계로 명시하세요.")

            # Status discipline when v34 not OK: equity cards should remain WATCH (no hard 'OPEN')
            sm = re.search(r"(?m)^status:\s*(\w+)", card)
            st = sm.group(1).upper() if sm else "WATCH"
            if region in ("KR", "US") and v34_status in ("NO_FILE", "STALE", "NO_CANDIDATES") and st != "WATCH":
                notes.append(f"[{region}] v34가 {v34_status}인데 status가 {st}입니다. 이 경우 status는 WATCH로 두고 '워치리스트' 톤으로 작성하세요.")

            # Region coherence (tag-based)
            if region in ("KR", "US"):
                ok_count = 0
                for b in bullets:
                    if f"[{region}]" in b or "[MARKET]" in b or "[V34]" in b:
                        ok_count += 1
                if ok_count < 2:
                    notes.append(f"[{region}] 카드의 근거가 {region} 태그 중심이 아닙니다(태그 기준). {region} 근거를 최소 2개 포함하세요.")

            # Contrarian card must contain A/B
            if idx == 3 or "CONTRARIAN" in card:
                if ("비합의 가설 A" not in card) or ("비합의 가설 B" not in card) or ("비합의 가설 C" not in card):
                    notes.append("카드4(CONTRARIAN)는 '비합의 가설 A/B/C'를 반드시 포함해야 합니다.")
                # Contrarian evidence must span at least 2 regions (excluding MARKET/V34)
                tags = set()
                for b in bullets:
                    mt = re.match(r"^- \[([A-Z]{2,10})\] ", b)
                    if mt:
                        tags.add(mt.group(1))
                region_tags = {t for t in tags if t in {"KR","US","JP","CN","EU"}}
                if len(region_tags) < 2:
                    notes.append("카드4(CONTRARIAN)는 근거 태그가 최소 2개 권역(KR/US/JP/CN/EU)로 분산되어야 합니다.")


            # If v34 is not OK, ensure card mentions it (human-readable)
            if v34_status in ("NO_FILE", "STALE", "NO_CANDIDATES"):
                if ("오늘 v34" not in card) and ("v34 후보" not in card):
                    notes.append("v34 후보가 없거나(stale)일 때는 카드 본문에서 '오늘 v34 후보 없음/STALE'를 명시하고, 종목 픽을 강하게 주장하지 마세요.")
                if "워치리스트" not in card:
                    notes.append("v34 후보가 없을 때는 KR/US 카드를 '워치리스트' 톤으로 작성하세요(강한 매수 주장 금지).")

        return pre + "".join(cards)
    def _sanitize_index_levels(self, text: str, ev: EvidencePack, notes: List[str]) -> str:
        # Map common phrases to index tickers used in evidence
        alias = [
            (r"(코스피|KOSPI)\s*([0-9]{1,3}(?:,[0-9]{3})+(?:\.[0-9]+)?|[0-9]{3,5}(?:\.[0-9]+)?)", "^KS11"),
            (r"(코스닥|KOSDAQ)\s*([0-9]{1,3}(?:,[0-9]{3})+(?:\.[0-9]+)?|[0-9]{3,5}(?:\.[0-9]+)?)", "^KQ11"),
            (r"(S&P\s*500|S&P|SPX)\s*([0-9]{1,3}(?:,[0-9]{3})+(?:\.[0-9]+)?|[0-9]{3,5}(?:\.[0-9]+)?)", "^GSPC"),
            (r"(나스닥|NASDAQ)\s*([0-9]{1,3}(?:,[0-9]{3})+(?:\.[0-9]+)?|[0-9]{3,5}(?:\.[0-9]+)?)", "^IXIC"),
            (r"(다우|DOW)\s*([0-9]{1,3}(?:,[0-9]{3})+(?:\.[0-9]+)?|[0-9]{3,5}(?:\.[0-9]+)?)", "^DJI"),
            (r"(니케이|NIKKEI)\s*([0-9]{1,3}(?:,[0-9]{3})+(?:\.[0-9]+)?|[0-9]{3,5}(?:\.[0-9]+)?)", "^N225"),
            (r"(항셍|HSI)\s*([0-9]{1,3}(?:,[0-9]{3})+(?:\.[0-9]+)?|[0-9]{3,5}(?:\.[0-9]+)?)", "^HSI"),
            (r"(STOXX|EUROSTOXX)\s*([0-9]{1,3}(?:,[0-9]{3})+(?:\.[0-9]+)?|[0-9]{3,5}(?:\.[0-9]+)?)", "^STOXX50E"),
            (r"(DAX)\s*([0-9]{1,3}(?:,[0-9]{3})+(?:\.[0-9]+)?|[0-9]{3,5}(?:\.[0-9]+)?)", "^GDAXI"),
            (r"(FTSE)\s*([0-9]{1,3}(?:,[0-9]{3})+(?:\.[0-9]+)?|[0-9]{3,5}(?:\.[0-9]+)?)", "^FTSE"),
        ]

        def replace(m: re.Match, idx_ticker: str) -> str:
            label = m.group(1)
            raw_num = m.group(2)
            q = ev.market.get(idx_ticker)
            if q:
                val = int(round(float(q.price)))
                return f"{label} {val}"
            notes.append(f"지수 레벨({label} {raw_num})이 스냅샷에 없어 치환했습니다.")
            return f"{label} [스냅샷 필요]"

        for pattern, idx in alias:
            text = re.sub(pattern, lambda m, idx=idx: replace(m, idx), text, flags=re.I)

        return text

    def _build_allowed_numbers(self, ev: EvidencePack, specs: Dict[str, Any]) -> set:
        allowed = set()
        # Market evidence
        for q in ev.market.values():
            try:
                allowed.add(self._format_int(int(round(float(q.price)))))
            except Exception:
                pass
        # Spec plans (entry/stop/take_profit)
        for c in specs.get("cards", []):
            plan = c.get("plan") or {}
            for k in ["entry", "stop", "take_profit"]:
                v = plan.get(k)
                if isinstance(v, list):
                    for x in v:
                        try:
                            allowed.add(self._format_int(int(round(float(x)))))
                        except Exception:
                            pass
                else:
                    try:
                        allowed.add(self._format_int(int(round(float(v)))))
                    except Exception:
                        pass
        return allowed

    def _format_int(self, n: int) -> str:
        return f"{n:,d}"
