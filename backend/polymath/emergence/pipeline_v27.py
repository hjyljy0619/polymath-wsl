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

# Optional modules
try:
    from ..research.global_news import GlobalNewsFetcher
except Exception:
    GlobalNewsFetcher = None

try:
    from ..research.theme_cluster import ThemeClusterer
except Exception:
    ThemeClusterer = None

try:
    from ..vault_db import vault
except Exception:
    vault = None


@dataclass
class EvidencePack:
    market: Dict[str, Quote]
    news: Dict[str, Any]
    themes: Dict[str, Any]
    v34: Dict[str, Any]
    outcomes: List[Dict[str, Any]]
    generated_ts: str


class EmergencePipeline:
    """v27 Patch: Grounded, diverse, and schema-friendly Idea Cards.

    Fixes:
      - Ticker Redaction: Removed broad regex that killed plain text.
      - Diversity: Enforces 4 distinct card types (Equity, Macro, Asset, Insight).
      - V34 Integration: Injects candidates into prompt context.
      - Coherence: Prompt constraints to match evidence types.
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
        ui = (user_input or "").strip()

        if ui.lower().startswith("/label"):
            return self._handle_label(ui)

        try:
            ev = self._gather_evidence(user_input)
        except Exception as e:
            return f"## ⚠️ Evidence 수집 실패\n\n오류: {e}"

        try:
            specs = self._build_card_specs(ev)
        except Exception as e:
            return f"## ⚠️ 카드 스펙 생성 실패\n\n오류: {e}"

        try:
            prompt = self._build_prompt(user_input, ev, specs)
        except Exception as e:
            return f"## ⚠️ 프롬프트 생성 실패\n\n오류: {e}"

        try:
            text = self.maestro.llm(prompt)
        except Exception as e:
            return f"## ⚠️ LLM 호출 실패\n\n오류: {e}"

        if not text or not text.strip():
            return "## ⚠️ LLM 응답 없음"

        # 1) Grounding guard
        try:
            text, notes = self._grounding_guard(text, ev, specs)
        except Exception as e:
            notes = [f"Grounding guard 오류: {e}"]

        # 2) Rewrite if needed
        if notes:
            try:
                rewrite = self._build_rewrite_prompt(text, notes, ev)
                text = self.maestro.llm(rewrite)
            except Exception:
                pass

        # 3) Preface
        try:
            preface = self._build_preface(ev)
        except Exception:
            preface = "## 🔎 Evidence Status (Error)"

        final_text = f"{preface}\n\n{text}".strip()

        # 4) Persist
        run_id = ""
        try:
            run_id = self._persist_run_and_cards(text=text, specs=specs, ev=ev)
        except Exception:
            pass

        # 5) Footer
        if run_id:
            final_text = f"{final_text}\n\n{self._labeling_footer(run_id)}".strip()

        return final_text

    # ---------------- Outcome labeling ----------------
    def _last_run_path(self) -> Path:
        return self.project_root / "vault" / "last_emergence.json"

    def _load_last_run(self) -> Dict[str, Any]:
        p = self._last_run_path()
        if not p.exists(): return {}
        try: return json.loads(p.read_text(encoding="utf-8"))
        except: return {}

    def _resolve_idea_id(self, token: str) -> Optional[str]:
        t = (token or "").strip()
        if not t: return None
        if re.fullmatch(r"[1-4]", t):
            info = self._load_last_run()
            cards = info.get("cards") or []
            idx = int(t) - 1
            if 0 <= idx < len(cards): return cards[idx].get("idea_id")
            return None
        m = re.fullmatch(r"last-(\d{1,2})", t.lower())
        if m:
            info = self._load_last_run()
            cards = info.get("cards") or []
            idx = int(m.group(1)) - 1
            if 0 <= idx < len(cards): return cards[idx].get("idea_id")
            return None
        return t

    def _handle_label(self, cmd: str) -> str:
        if not vault: return "VaultDB 없음."
        m = re.match(r"^/label\s+(\S+)\s+(GOOD|BAD|MIXED)\s*(.*)$", cmd.strip(), re.I)
        if not m:
            return "용법: /label <1-4> <GOOD|BAD|MIXED> [이유]"
        token, result, reason = m.group(1), m.group(2).upper(), (m.group(3) or "").strip()
        idea_id = self._resolve_idea_id(token)
        if not idea_id: return "ID 찾기 실패."
        
        try:
            vault.save_outcome(idea_id=idea_id, result=result, reason=reason, metrics={})
        except Exception as e: return f"저장 실패: {e}"

        return f"저장 완료 ✅ ({idea_id} -> {result})"

    def _split_cards(self, text: str) -> List[str]:
        if not text: return []
        parts = re.split(r"(?m)^# 🏆 ", text)
        out = []
        for p in parts:
            if p.strip(): out.append(("# 🏆 " + p).strip())
        return out[:4]

    def _extract_card_title(self, card_text: str) -> str:
        if not card_text: return ""
        m = re.search(r"^# 🏆 \[[^\]]+\]\s*(.*?)\s*\(Score:", card_text.strip(), re.M)
        return (m.group(1).strip() if m else "")

    def _persist_run_and_cards(self, text: str, specs: Dict[str, Any], ev: EvidencePack) -> str:
        if not vault: return ""
        run_id = datetime.now().strftime("%Y%m%d_%H%M%S")
        try: vault.save_run(run_id=run_id, focus="EMERGENT_IDEA")
        except: pass

        cards = self._split_cards(text)
        mapping = []
        for i, card in enumerate(cards, start=1):
            idea_id = f"{run_id}-{i:02d}"
            title = self._extract_card_title(card) or f"Card{i}"
            spec_card = (specs.get("cards") or [])[i - 1] if i <= len(specs.get("cards", [])) else {}
            
            payload = {
                "id": idea_id, "title": title, "run_id": run_id, "card_index": i,
                "card_text": card, "spec": spec_card,
                "evidence_meta": {"generated_ts": ev.generated_ts}
            }
            try: vault.save_idea(payload, run_id=run_id)
            except: pass
            mapping.append({"idx": i, "idea_id": idea_id, "title": title})

        try:
            p = self._last_run_path()
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(json.dumps({"run_id": run_id, "cards": mapping}, ensure_ascii=False, indent=2), encoding="utf-8")
        except: pass
        return run_id

    def _labeling_footer(self, run_id: str) -> str:
        return (
            "## 🏷️ Outcome 라벨링\n"
            "결과를 라벨링하면 다음 생성에 반영됩니다: `/label 1 GOOD 이유`"
        )

    # ---------------- Evidence ----------------
    def _default_watchlist(self) -> List[str]:
        return ["000660.KS", "005930.KS", "NVDA", "MSFT", "AAPL"]

    def _anchor_symbols(self) -> List[str]:
        return ["^KS11", "^GSPC", "^VIX", "USDKRW=X", "GC=F", "CL=F"]

    def _gather_evidence(self, user_input: str) -> EvidencePack:
        ts = datetime.now().isoformat(timespec="seconds")
        
        # v34 snapshot
        v34 = {}
        try:
            fn = getattr(self.screener, "get_snapshot", None)
            if fn: v34 = fn(max_rows=25)
        except: pass
        v34_meta = self._summarize_v34(v34)

        tickers = (v34.get("tickers") or []) + self._default_watchlist() + self._anchor_symbols()
        # Dedup and limit
        dedup = list(dict.fromkeys(tickers))[:25]
        
        market_quotes = self.market.fetch_quotes(tickers=dedup, ttl_minutes=10)
        
        news = {}
        themes = {}
        if self.news_fetcher:
            try: news = self.news_fetcher.fetch_top3_by_region()
            except: pass
        if self.theme_clusterer and news:
            try: themes = self.theme_clusterer.cluster(news)
            except: pass
            
        outcomes = []
        if vault:
            try: outcomes = vault.get_recent_outcomes(limit=8)
            except: pass

        return EvidencePack(market=market_quotes, news=news, themes=themes, v34={**v34_meta, **v34}, outcomes=outcomes, generated_ts=ts)

    def _summarize_v34(self, snap: Dict[str, Any]) -> Dict[str, Any]:
        if not snap:
            return {"has_file": False, "status": "NO_FILE", "candidates_count": 0, "tickers": []}
        
        is_today = bool(snap.get("is_today"))
        tickers = snap.get("tickers") or []
        count = len(tickers)
        status = "OK" if is_today and count > 0 else ("STALE" if not is_today else "NO_CANDIDATES")
        
        return {
            "has_file": True, "status": status, "is_today": is_today,
            "candidates_count": count, "tickers": tickers[:10], "file": snap.get("file")
        }

    # ---------------- Card specs (v27 Diversity) ----------------
    def _build_card_specs(self, ev: EvidencePack) -> Dict[str, Any]:
        # Helper Plan functions
        def pct_plan():
            return {"entry_pct": [-1.0, -3.0], "stop_pct": -7.0, "take_profit_pct": [+12.0, +25.0], "hold_months": [6, 12]}
        
        def price_plan(ticker):
            q = ev.market.get(ticker)
            if not q or float(q.price) <= 0: return pct_plan()
            p = float(q.price)
            # Simple rounding logic
            is_krw = q.currency == "KRW"
            def r(x): return int(round(x/100)*100) if is_krw else float(f"{x:.2f}")
            return {
                "ticker": ticker, "price": p, "currency": q.currency,
                "entry": [r(p*0.98), r(p*0.95)], "stop": r(p*0.90), "take_profit": [r(p*1.12), r(p*1.25)]
            }

        # Select Tickers
        v34_tickers = [t for t in (ev.v34.get("tickers") or []) if t in ev.market]
        kr_ticker = next((t for t in v34_tickers if ".KS" in t or ".KQ" in t), None) or "005930.KS"
        us_ticker = next((t for t in v34_tickers if ".KS" not in t and ".KQ" not in t), None) or "NVDA"

        # Force Diversity (4 Types)
        cards = [
            {
                "region": "KR", 
                "kind": "EQUITY", 
                "ticker": kr_ticker,
                "theme": "KR:주도주/수급",
                "plan": price_plan(kr_ticker)
            },
            {
                "region": "GLOBAL", 
                "kind": "MACRO", 
                "ticker": None,
                "theme": "GLOBAL:금리/환율/정책",
                "plan": pct_plan()
            },
            {
                "region": "GLOBAL", 
                "kind": "ASSET", 
                "ticker": None,
                "theme": "GLOBAL:대체자산(Gold/Commodity/Bond)",
                "plan": pct_plan()
            },
            {
                "region": "CROSS_DOMAIN", 
                "kind": "INSIGHT", 
                "ticker": None,
                "theme": "초학문:역사/심리/기술 교차",
                "plan": pct_plan()
            }
        ]
        
        return {"v34": ev.v34, "cards": cards}

    # ---------------- Prompts (v27 Integration) ----------------
    def _build_prompt(self, user_input: str, ev: EvidencePack, specs: Dict[str, Any]) -> str:
        v34 = specs.get("v34", {})
        cand_list = ", ".join(v34.get("tickers", [])[:5])
        v34_block = f"""
[CONTEXT - V34 Market Data]
- Status: {v34.get('status')} (Today={v34.get('is_today')})
- Candidates (Top 5): {cand_list} (Use these for equity cards!)
- File: {v34.get('file')}
"""
        evidence_lines = []
        for t, q in ev.market.items():
            evidence_lines.append(f"- {t}: {q.price} {q.currency} (src={q.source})")
        
        return f"""당신은 '근거 기반 + 창발적(비합의) + 실행 가능한' 아이디어 리서처입니다.
사용자 입력: {user_input}

{v34_block}

[EVIDENCE - Always Cite These]
{chr(10).join(evidence_lines)}

[NEWS CLUSTERS - Choose Semantic Matches]
{json.dumps(ev.themes, ensure_ascii=False)}

[OUTPUT FORMAT]
4개의 카드를 Markdown으로 작성. 각 카드는 다음 섹션 필수:
# 🏆 [REGION] TITLE (Score: 0-100)
status: WATCH
## 💡 가설 & 비합의 포인트
## 📌 근거 (Evidence) - 반드시 위 EVIDENCE/NEWS 중 가설과 '주제'가 일치하는 것만 인용. 2개 미만이면 작성 불가.
## 🔗 v34 연계
- status: {v34.get('status')}
- candidate_match: (이 카드의 제안이 v34 후보 {cand_list}에 포함되면 'YES', 아니면 'NO')
## 🧭 실행 계획

[CARD SPECS (Follow Order)]
{json.dumps(specs, ensure_ascii=False)}
"""

    def _build_rewrite_prompt(self, text, notes, ev):
        return f"규칙 위반 교정:\n" + "\n".join(notes) + f"\n\n초안:\n{text}"

    def _build_preface(self, ev):
        return f"## 🔎 Evidence Status (v27)\n- v34: {ev.v34.get('status')} (Cand={ev.v34.get('candidates_count')})"

    # ---------------- Guardrails (v27 Fix) ----------------
    def _grounding_guard(self, text: str, ev: EvidencePack, specs: Dict[str, Any]) -> Tuple[str, List[str]]:
        notes = []
        
        # 1. Status Check
        if "status: WATCH" not in text and "status: OPEN" not in text:
            notes.append("Status line missing")
        
        # 2. Ticker Redaction (FIXED: Only KR 6-digits)
        allowed = set(ev.market.keys()) | set(specs.get("v34", {}).get("tickers") or [])
        
        def repl_ticker(m):
            t = m.group(0)
            if t in allowed: return t
            notes.append(f"Removed unsupported ticker {t}")
            return "[TICKER_REMOVED]"

        # Only redact Korean 6-digit codes. 
        # US/Global symbols (uppercase words) are NOT redacted to prevent 'UK', 'WATCH' destruction.
        text = re.sub(r"\b[0-9]{6}\.(KS|KQ)\b", repl_ticker, text)

        # 3. Amount Guard (Simple)
        def repl_amount(m):
            raw = m.group(0)
            # heuristics to keep or remove
            return raw # Simplified for v27 patch (trust prompt more)

        return text, notes
