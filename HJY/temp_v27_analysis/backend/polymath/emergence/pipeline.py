from __future__ import annotations

import inspect
import json
import os
import re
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


class EmergencePipeline:
    """Grounded, diverse, and schema-friendly Idea Cards (v25).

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

        # Build ticker list to quote:
        tickers: List[str] = []
        tickers += (v34.get("tickers") or [])
        tickers += self._env_watchlist() or self._default_watchlist()
        tickers += self._anchor_symbols()

        # De-dupe while keeping order; then keep within 25 symbols (MarketSnapshotPlus default)
        seen = set()
        dedup: List[str] = []
        for t in tickers:
            if not t:
                continue
            if t in seen:
                continue
            seen.add(t)
            dedup.append(t)
        tickers = dedup[:25]

        # Market quotes (cache TTL)
        market_quotes = self.market.fetch_quotes(tickers=tickers, ttl_minutes=10, max_symbols=25)

        # News: best-effort
        news: Dict[str, Any] = {}
        themes: Dict[str, Any] = {}
        if self.news_fetcher:
            try:
                news = self.news_fetcher.fetch_top3_by_region()  # type: ignore
            except Exception:
                news = {}
        if self.theme_clusterer and news:
            try:
                themes = self.theme_clusterer.cluster(news)  # type: ignore
            except Exception:
                themes = {}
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

        # Prefer v34 tickers if evidence-backed
        v34_tickers = [t for t in (ev.v34.get("tickers") or []) if t]
        v34_tickers = [t for t in v34_tickers if t in ev.market]

        default_kr = ["000660.KS", "005930.KS", "000270.KS", "307950.KS"]
        default_us = ["NVDA", "ARM", "AMGN", "MSFT", "AAPL"]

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
            "MACRO": themes_unique[2] if len(themes_unique) > 2 else "GLOBAL:금리/달러/유가",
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
                    "theme": theme_by_card["KR"],
                    "plan": price_plan(kr_ticker) if kr_ticker else pct_plan(),
                },
                {
                    "region": "US",
                    "kind": "EQUITY" if us_ticker else "THEME",
                    "ticker": us_ticker,
                    "theme": theme_by_card["US"],
                    "plan": price_plan(us_ticker) if us_ticker else pct_plan(),
                },
                {
                    "region": "GLOBAL",
                    "kind": "MACRO",
                    "ticker": None,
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
5) 4번 카드(CONTRARIAN_CROSS_DOMAIN)는 3개 이상의 학문(경제/기술/사회/심리/역사 등)을 교차해,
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
각 카드는 다음 섹션을 반드시 포함:

# 🏆 [{region}] {title} (Score: 0-100)
status: WATCH

## 🎯 제안 테마(중복 금지)
- (스펙의 theme를 그대로 사용)

## 💡 한 줄 가설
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
        news = "✅" if ev.news else "❌"
        themes = "✅" if ev.themes else "❌"
        v34_status = v34.get("status")
        age = v34.get("age_hours")
        age_str = f"{age:.1f}h" if isinstance(age, (int, float)) else "n/a"
        file = v34.get("file") or "n/a"
        note = v34.get("note") or ""
        return (
            "## 🔎 Evidence Status\n"
            f"- MarketSnapshot: {ms} (symbols={len(ev.market)})\n"
            f"- GlobalNews: {news} / Themes: {themes}\n"
            f"- v34: {v34_status} (candidates={v34.get('candidates_count',0)}, age={age_str}, file={file})\n"
            f"- v34_note: {note}\n"
        )

    # ---------------- Guardrails ----------------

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
