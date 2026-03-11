# emergence/invest_pipeline.py
import glob
import json
import os
from datetime import datetime
from pathlib import Path
from typing import Optional, Dict, List, Any

from .investment_prompts import (
    SYSTEM_EMERGENCE_INVEST, PROMPT_CLUSTER, PROMPT_IDEAS,
    SYSTEM_AUDITOR, PROMPT_AUDIT
)
from .invest_validator import validate
from polymath.data_quality_gate import (
    dqg_enabled as _dqg_enabled,
    check_news_items as _dqg_check_news_items,
    check_fallback_stock_pack as _dqg_check_fallback_stock_pack,
    summarize_reports as _dqg_summarize_reports,
)

KR_DEFAULT_7 = [
    "005930.KS",  # Samsung Electronics
    "000660.KS",  # SK hynix
    "373220.KS",  # LG Energy Solution
    "005380.KS",  # Hyundai Motor
    "035420.KS",  # NAVER
    "012450.KS",  # Hanwha Aerospace
    "068270.KS",  # Celltrion
]

US_DEFAULT_7 = [
    "MSFT",
    "NVDA",
    "AAPL",
    "AMZN",
    "GOOGL",
    "META",
    "AVGO",
]

AI_HINTS = {
    "NVDA", "AMD", "AVGO", "TSM", "MU", "WDC", "AAPL", "MSFT", "AMZN",
    "GOOGL", "META", "ASML", "SMCI", "QCOM", "INTC", "MRVL", "ARM", "TER",
    "SOXX", "SMH", "QQQ",
}

QUALITY_HINTS = {"BRK.B", "BRK-A", "UNH", "JNJ", "PG", "KO", "PEP", "COST", "NVO", "ODFL", "TGT", "STX"}

DEFAULT_INVESTMENT_THRESHOLDS: Dict[str, Any] = {
    "risk_off_score_min": 6,
    "risk_off_strong_hits_min": 3,
    "risk_on_score_max": 1,
    "risk_on_relief_hits_min": 1,
    "buy_score_unit_min": 0.30,
    "buy_liquidity_min": 0.50,
    "actionable_score_unit_min": 0.30,
    "actionable_accel_min": 0.48,
    "neutral_accel_min": 0.55,
    "risk_on_accel_min": 0.50,
    "neutral_composite_min": 0.55,
    "risk_on_composite_min": 0.48,
    "risk_off_keep_count": 4,
    "defensive_target_count": 3,
}

_THRESHOLD_BOUNDS: Dict[str, tuple[float, float]] = {
    "risk_off_score_min": (2, 20),
    "risk_off_strong_hits_min": (1, 10),
    "risk_on_score_max": (-5, 10),
    "risk_on_relief_hits_min": (0, 10),
    "buy_score_unit_min": (0.0, 1.0),
    "buy_liquidity_min": (0.0, 1.0),
    "actionable_score_unit_min": (0.0, 1.0),
    "actionable_accel_min": (0.0, 1.0),
    "neutral_accel_min": (0.0, 1.0),
    "risk_on_accel_min": (0.0, 1.0),
    "neutral_composite_min": (0.0, 1.0),
    "risk_on_composite_min": (0.0, 1.0),
    "risk_off_keep_count": (1, 7),
    "defensive_target_count": (0, 7),
}

def _safe_json_load(s: str) -> Optional[Dict]:
    try:
        # Try direct load
        return json.loads(s)
    except Exception:
        # Try extracting from markdown
        if "```json" in s:
            try:
                code = s.split("```json")[1].split("```")[0].strip()
                return json.loads(code)
            except:
                pass
        # Try finding first { and last }
        try:
            start = s.find("{")
            end = s.rfind("}")
            if start != -1 and end != -1 and end > start:
                return json.loads(s[start:end+1])
        except:
            pass
        return None

class EmergenceInvestPipeline:
    """
    요구사항:
    - llm.generate(system, user) -> str
    - search_tool.fetch_today_news() -> list[dict]  (title,url,source,time,snippet,content?)
    - vault.search(query, top_k) -> list[dict] (past facts)
    """

    def __init__(
        self,
        builder_llm,
        auditor_llm,
        search_tool,
        vault,
        max_repairs=2,
        threshold_overrides: Optional[Dict[str, Any]] = None,
    ):
        self.builder = builder_llm
        self.auditor = auditor_llm
        self.search = search_tool
        self.vault = vault
        self.max_repairs = max_repairs
        self.thresholds = self._resolve_thresholds(threshold_overrides=threshold_overrides)

    @staticmethod
    def _to_float(value: Any, default: float) -> float:
        try:
            return float(value)
        except Exception:
            return float(default)

    @staticmethod
    def _to_int(value: Any, default: int) -> int:
        try:
            return int(value)
        except Exception:
            return int(default)

    @classmethod
    def _sanitize_thresholds(cls, raw: Dict[str, Any]) -> Dict[str, Any]:
        out: Dict[str, Any] = {}
        for key, default in DEFAULT_INVESTMENT_THRESHOLDS.items():
            lo, hi = _THRESHOLD_BOUNDS[key]
            v = raw.get(key, default)
            if isinstance(default, int):
                vv = cls._to_int(v, int(default))
                vv = max(int(lo), min(int(hi), vv))
                out[key] = vv
            else:
                vv = cls._to_float(v, float(default))
                vv = max(float(lo), min(float(hi), vv))
                out[key] = round(vv, 4)

        # Guardrails: keep neutral stricter than risk-on unless explicitly inverted by bounds.
        if out["neutral_accel_min"] < out["risk_on_accel_min"]:
            out["neutral_accel_min"] = out["risk_on_accel_min"]
        if out["neutral_composite_min"] < out["risk_on_composite_min"]:
            out["neutral_composite_min"] = out["risk_on_composite_min"]
        return out

    @classmethod
    def _load_thresholds_from_file(cls) -> Dict[str, Any]:
        env_path = str(os.getenv("POLYMATH_INVESTMENT_THRESHOLDS_PATH", "")).strip()
        if env_path:
            path = Path(env_path)
        else:
            path = Path(__file__).resolve().parents[2] / "data" / "investment_thresholds.json"

        if not path.exists():
            return {}
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(payload, dict):
                return {}
            if isinstance(payload.get("thresholds"), dict):
                return dict(payload["thresholds"])
            return payload
        except Exception:
            return {}

    @classmethod
    def _resolve_thresholds(cls, threshold_overrides: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        merged = dict(DEFAULT_INVESTMENT_THRESHOLDS)
        file_overrides = cls._load_thresholds_from_file()
        if isinstance(file_overrides, dict):
            merged.update(file_overrides)
        if isinstance(threshold_overrides, dict):
            merged.update(threshold_overrides)
        return cls._sanitize_thresholds(merged)

    def _normalize_cluster(self, obj: Dict[str, Any], idx: int) -> Dict[str, Any]:
        cid = str(obj.get("id") or obj.get("cluster_id") or f"C{idx}").strip() or f"C{idx}"
        theme = str(obj.get("theme") or f"시장 이슈 {idx}").strip()
        why = str(obj.get("why_it_matters") or "해당 이슈는 위험자산 선호/회피에 영향을 줄 수 있습니다.").strip()
        keywords = obj.get("keywords", [])
        if not isinstance(keywords, list) or not keywords:
            keywords = ["정책", "금리", "실적", "환율", "변동성"]
        items = obj.get("items", [])
        if not isinstance(items, list):
            items = []
        return {
            "id": cid,
            "cluster_id": cid,
            "theme": theme,
            "why_it_matters": why,
            "keywords": keywords[:10],
            "items": items[:8],
        }

    def _normalize_clusters(self, clusters: Any) -> List[Dict[str, Any]]:
        out: List[Dict[str, Any]] = []
        seen = set()
        if not isinstance(clusters, list):
            return out
        for i, obj in enumerate(clusters, 1):
            if not isinstance(obj, dict):
                continue
            c = self._normalize_cluster(obj, i)
            cid = c["id"]
            if cid in seen:
                continue
            seen.add(cid)
            out.append(c)
        return out

    @staticmethod
    def _news_text(item: Dict[str, Any]) -> str:
        title = str(item.get("title") or "")
        snippet = str(item.get("snippet") or "")
        body = str(item.get("content") or "")
        return f"{title} {snippet} {body}".lower()

    def _build_fallback_clusters(self, news_items: List[Dict[str, Any]], target: int = 6) -> List[Dict[str, Any]]:
        buckets = [
            {
                "id": "C1",
                "theme": "금리/통화정책",
                "why": "정책금리와 중앙은행 톤은 할인율과 밸류에이션을 동시에 바꿔 중기 수익률에 영향이 큽니다.",
                "keys": ["금리", "fed", "fomc", "boj", "ecb", "yield", "cpi", "inflation", "기준금리"],
            },
            {
                "id": "C2",
                "theme": "환율/달러 유동성",
                "why": "달러 강약은 수입물가와 외국인 수급, 수출주 채산성 경로를 통해 지수 변동성을 키울 수 있습니다.",
                "keys": ["환율", "달러", "usd", "dxy", "원달러", "fx", "외환"],
            },
            {
                "id": "C3",
                "theme": "주식지수/실적",
                "why": "지수와 실적 가이던스 변화는 스타일(성장/가치) 회전을 유발해 섹터 상대강도를 바꿉니다.",
                "keys": ["nasdaq", "s&p", "kospi", "실적", "가이던스", "earnings", "valuation", "주가"],
            },
            {
                "id": "C4",
                "theme": "AI/반도체 공급망",
                "why": "AI 투자 사이클과 반도체 재고/수요는 CAPEX와 멀티플 재평가에 직결됩니다.",
                "keys": ["ai", "반도체", "semiconductor", "chip", "gpu", "cloud", "데이터센터"],
            },
            {
                "id": "C5",
                "theme": "원자재/에너지",
                "why": "유가·금속 가격은 인플레이션 기대와 제조원가를 통해 업종별 마진에 차등 영향을 줍니다.",
                "keys": ["유가", "oil", "원자재", "gold", "silver", "copper", "천연가스", "commodit"],
            },
            {
                "id": "C6",
                "theme": "정책/지정학 리스크",
                "why": "정책·외교 이벤트는 리스크 프리미엄을 빠르게 확대/축소시켜 자금 이동의 방향을 바꿉니다.",
                "keys": ["관세", "제재", "전쟁", "나토", "지정학", "협상", "정책", "tariff", "sanction"],
            },
        ]

        cleaned_news: List[Dict[str, Any]] = []
        for n in news_items:
            if not isinstance(n, dict):
                continue
            cleaned_news.append(
                {
                    "title": str(n.get("title") or "제목 없음"),
                    "url": str(n.get("url") or n.get("href") or ""),
                    "source": str(n.get("source") or "unknown"),
                    "time": str(n.get("time") or n.get("date") or ""),
                    "snippet": str(n.get("snippet") or n.get("body") or ""),
                }
            )

        clusters: List[Dict[str, Any]] = []
        for b in buckets[:target]:
            matched: List[Dict[str, Any]] = []
            for item in cleaned_news:
                t = self._news_text(item)
                if any(k in t for k in b["keys"]):
                    matched.append(item)
                if len(matched) >= 8:
                    break

            # Deterministic fill: keep at least one representative news item per cluster.
            if not matched and cleaned_news:
                idx = (len(clusters)) % len(cleaned_news)
                matched = [cleaned_news[idx]]

            clusters.append(
                {
                    "id": b["id"],
                    "cluster_id": b["id"],
                    "theme": b["theme"],
                    "why_it_matters": b["why"],
                    "keywords": b["keys"][:8],
                    "items": matched,
                }
            )

        return clusters

    @staticmethod
    def _pick_past_anchor(vault_facts: Any) -> str:
        if isinstance(vault_facts, list):
            for x in vault_facts:
                if not isinstance(x, dict):
                    continue
                cand = str(
                    x.get("title")
                    or x.get("fact")
                    or x.get("content")
                    or x.get("text")
                    or ""
                ).strip()
                if cand:
                    return cand[:200]
        return "과거 유사 국면에서 금리/정책 변화 시 주식-채권 분산이 변동성 완화에 기여한 패턴이 관찰되었습니다."

    @staticmethod
    def _is_kr_ticker(ticker: str) -> bool:
        tk = str(ticker or "").upper().strip()
        return tk.endswith(".KS") or tk.endswith(".KQ")

    @staticmethod
    def _extract_ticker_record(row: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        if not isinstance(row, dict):
            return None
        ticker = str(
            row.get("ticker")
            or row.get("Ticker")
            or row.get("symbol")
            or row.get("Symbol")
            or ""
        ).strip().upper()
        if not ticker:
            return None
        if ticker.startswith("[") or "현금" in ticker:
            return None

        score = None
        for k in ("score", "Score", "screener_score", "Total_Score", "Weight"):
            v = row.get(k)
            if isinstance(v, (int, float)):
                score = float(v)
                break
            if isinstance(v, str):
                try:
                    score = float(v)
                    break
                except ValueError:
                    pass

        reason_text = str(
            row.get("abstain_reason")
            or row.get("Reason")
            or row.get("reason")
            or ""
        ).lower()
        invest_point = str(row.get("Investment_Point") or row.get("investment_point") or "").lower()
        catalysts = row.get("catalysts")
        thesis = row.get("thesis") or row.get("thesis_detail") or ""
        timing = row.get("timing") or row.get("timing_reason") or ""
        full_report = row.get("full_report") or row.get("Full_Report") or ""

        def _to_text(v: Any) -> str:
            if isinstance(v, list):
                return " ".join(str(x) for x in v)
            if isinstance(v, dict):
                return " ".join(str(x) for x in v.values())
            return str(v or "")

        signal_text = " ".join(
            [
                reason_text,
                invest_point,
                _to_text(catalysts).lower(),
                _to_text(thesis).lower(),
                _to_text(timing).lower(),
                _to_text(full_report).lower(),
            ]
        )

        weak_signal = any(k in reason_text for k in ("low volume", "watchlist", "abstain", "no-trade")) or "watchlist" in invest_point
        liquidity_flag = "weak" if weak_signal else "unknown"
        if any(k in reason_text for k in ("high volume", "liquid", "거래량 충분")):
            liquidity_flag = "good"

        abstain = bool(row.get("abstain", False)) or str(row.get("status", "")).upper() == "ABSTAIN" or weak_signal
        return {
            "ticker": ticker,
            "score": score,
            "abstain": abstain,
            "liquidity_flag": liquidity_flag,
            "weak_signal": weak_signal,
            "signal_text": signal_text,
        }

    @staticmethod
    def _score_to_unit(score: Optional[float]) -> float:
        if not isinstance(score, (int, float)):
            return 0.45
        s = float(score)
        if s <= 0:
            return 0.05
        if s <= 1.0:
            return min(1.0, s)
        if s <= 10.0:
            return min(1.0, s / 10.0)
        if s <= 100.0:
            return min(1.0, s / 100.0)
        return 1.0

    def _infer_sector(self, ticker: str) -> str:
        tk = str(ticker or "").upper().strip()
        base = tk.split(".")[0]
        if base in AI_HINTS:
            return "AI_TECH"
        if base in QUALITY_HINTS:
            return "QUALITY_DEFENSIVE"
        if base in {"XOM", "CVX", "COP"}:
            return "ENERGY"
        if base in {"JPM", "BAC", "WFC", "GS", "MS"}:
            return "FINANCIALS"
        if base in {"NEM", "GOLD", "GLD"}:
            return "METALS"
        if tk.endswith(".KS") or tk.endswith(".KQ"):
            if base in {"005930", "000660"}:
                return "KR_SEMI"
            if base in {"005380"}:
                return "KR_AUTO"
            return "KR_GENERAL"
        return "GENERAL"

    def _estimate_acceleration(self, ticker: str, rec: Dict[str, Any]) -> Dict[str, Any]:
        tk = str(ticker or "").upper().strip()
        sector = self._infer_sector(tk)
        txt = str((rec or {}).get("signal_text", "")).lower()
        has_record = bool(rec)

        base = 0.35
        if sector == "AI_TECH":
            base = 0.60
        elif sector in {"KR_SEMI", "KR_AUTO"}:
            base = 0.55
        elif sector == "QUALITY_DEFENSIVE":
            base = 0.45
        elif sector.startswith("KR_"):
            base = 0.42

        positive_keys = (
            "momentum", "breakout", "상향", "가이던스 상향", "수주", "upgrade",
            "beat", "outperform", "accel", "rebound", "신고가", "추세 상향",
            "capex", "확대", "실적 개선", "turnaround",
        )
        negative_keys = (
            "sideways", "range", "박스권", "stagnant", "둔화", "cut", "downgrade",
            "miss", "하향", "약세", "weak demand", "관망", "low volume",
            "watchlist", "no-trade",
        )

        pos_hits = sum(1 for k in positive_keys if k in txt)
        neg_hits = sum(1 for k in negative_keys if k in txt)

        if not has_record:
            # No fresh signal -> keep conservative to avoid buying slow movers by default.
            score = 0.30
            label = "low"
            reason = "최근 가속 신호 데이터 부족"
            return {"score": score, "label": label, "reason": reason}

        score = base + 0.08 * pos_hits - 0.10 * neg_hits
        score = max(0.0, min(1.0, round(score, 4)))

        if score >= 0.62:
            label = "high"
            reason = "모멘텀/이벤트 가속 신호 우위"
        elif score >= 0.48:
            label = "mid"
            reason = "가속 신호 보통 (추가 확인 필요)"
        else:
            label = "low"
            reason = "가속 신호 부족 또는 둔화 신호 우위"
        return {"score": score, "label": label, "reason": reason}

    @staticmethod
    def _is_defensive_asset(ticker: str) -> bool:
        tk = str(ticker or "").upper().strip()
        return tk in {"BIL", "IEF", "GLD", "SHY", "TLT", "EWY", "KRW_CASH"}

    def _build_record_map(self, records: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
        by_ticker: Dict[str, Dict[str, Any]] = {}
        for rec in records:
            if not isinstance(rec, dict):
                continue
            tk = str(rec.get("ticker") or "").upper().strip()
            if not tk:
                continue
            cur = by_ticker.get(tk)
            key_new = (
                1 if rec.get("abstain") else 0,
                1 if rec.get("liquidity_flag") == "weak" else 0,
                -(rec.get("score") if isinstance(rec.get("score"), (int, float)) else -1e9),
            )
            if not cur:
                by_ticker[tk] = rec
                continue
            key_cur = (
                1 if cur.get("abstain") else 0,
                1 if cur.get("liquidity_flag") == "weak" else 0,
                -(cur.get("score") if isinstance(cur.get("score"), (int, float)) else -1e9),
            )
            if key_new < key_cur:
                by_ticker[tk] = rec
        return by_ticker

    def _assess_market_gate(self, news_items: List[Dict[str, Any]]) -> Dict[str, Any]:
        strong_risk = ("war", "conflict", "attack", "sanction", "tariff", "관세", "전쟁", "충돌", "제재", "긴장")
        macro_risk = ("급등", "매파", "hawkish", "inflation", "cpi", "환율 급등", "유가 급등", "downgrade", "default")
        relief = ("협상", "ceasefire", "완화", "동결", "합의", "de-escalation")

        strong_hits = 0
        macro_hits = 0
        relief_hits = 0
        for item in news_items or []:
            text = self._news_text(item)
            strong_hits += sum(1 for k in strong_risk if k in text)
            macro_hits += sum(1 for k in macro_risk if k in text)
            relief_hits += sum(1 for k in relief if k in text)

        risk_score = strong_hits * 2 + macro_hits - relief_hits
        th = self.thresholds
        if risk_score >= th["risk_off_score_min"] or strong_hits >= th["risk_off_strong_hits_min"]:
            regime = "risk_off"
            label = "Risk-Off"
            top_pick_enabled = False
            guide = "정책/지정학 충격 가능성이 높아 신규 매수는 보류하고 헤지 비중을 우선합니다."
        elif risk_score <= th["risk_on_score_max"] and relief_hits >= th["risk_on_relief_hits_min"]:
            regime = "risk_on"
            label = "Risk-On"
            top_pick_enabled = True
            guide = "분할 진입 허용 구간입니다. 다만 무효화 조건은 반드시 사전 고정합니다."
        else:
            regime = "neutral"
            label = "Neutral"
            top_pick_enabled = True
            guide = "선별 진입 구간입니다. 점수/유동성/이벤트 확인된 종목만 제한적으로 접근합니다."

        return {
            "regime": regime,
            "regime_label": label,
            "risk_score": risk_score,
            "top_pick_enabled": top_pick_enabled,
            "new_buy_allowed": regime != "risk_off",
            "guide": guide,
            "checks": ["유동성(거래량)", "점수(품질)", "가속 신호(모멘텀/이벤트)", "공식 발표문 수위", "환율/금리 변동성"],
        }

    def _collect_fallback_ticker_pool(self, limit: int = 20) -> Dict[str, Any]:
        ranked: List[Dict[str, Any]] = []
        source_tags: List[str] = []
        order = 0

        # 1) Vault latest v34 snapshot (if available)
        try:
            if self.vault and hasattr(self.vault, "get_latest_v34_snapshot"):
                snap = self.vault.get_latest_v34_snapshot() or {}
                rows = snap.get("top_picks", []) if isinstance(snap, dict) else []
                if isinstance(rows, list):
                    for row in rows:
                        rec = self._extract_ticker_record(row)
                        if not rec:
                            continue
                        order += 1
                        ranked.append(
                            {
                                **rec,
                                "order": order,
                                "source_rank": 0,
                                "source": "v34_snapshot",
                            }
                        )
                if rows:
                    source_tags.append("v34_snapshot")
        except Exception:
            pass

        # 2) AI deep-dive JSON outputs (latest first)
        try:
            screen_output_dir = Path(__file__).resolve().parent.parent / "screen_output"
            pattern = str(screen_output_dir / "AI_DeepDive_*.json")
            deep_dive_files = sorted(glob.glob(pattern), reverse=True)[:5]
            for fp in deep_dive_files:
                try:
                    with open(fp, "r", encoding="utf-8") as f:
                        payload = json.load(f)
                    rows = payload.get("results") or payload.get("top_picks") or []
                    if not isinstance(rows, list):
                        continue
                    for row in rows:
                        rec = self._extract_ticker_record(row)
                        if not rec:
                            continue
                        order += 1
                        ranked.append(
                            {
                                **rec,
                                "order": order,
                                "source_rank": 1,
                                "source": "ai_deepdive",
                            }
                        )
                    source_tags.append("ai_deepdive")
                except Exception:
                    continue
        except Exception:
            pass

        # deterministic sort: primary source -> abstain -> score desc -> seen order
        ranked.sort(
            key=lambda x: (
                1 if x.get("abstain") else 0,
                x.get("source_rank", 9),
                1 if isinstance(x.get("score"), (int, float)) and float(x.get("score")) <= 0 else 0,
                -(x.get("score") if isinstance(x.get("score"), (int, float)) else 0),
                x.get("order", 9999),
            )
        )

        dedup: List[str] = []
        seen = set()
        for rec in ranked:
            tk = rec["ticker"]
            if tk in seen:
                continue
            seen.add(tk)
            dedup.append(tk)
            if len(dedup) >= limit:
                break

        return {
            "tickers": dedup,
            "sources": list(dict.fromkeys(source_tags)),
            "records": ranked,
        }

    @staticmethod
    def _pick_fixed7(candidates: List[str], defaults: List[str]) -> List[str]:
        out: List[str] = []
        for tk in list(candidates) + list(defaults):
            t = str(tk or "").strip().upper()
            if not t or t in out:
                continue
            out.append(t)
            if len(out) == 7:
                break
        return out[:7]

    @staticmethod
    def _ticker_profile(ticker: str) -> Dict[str, str]:
        tk = str(ticker or "").upper().strip()
        base = tk.split(".")[0]
        if base in AI_HINTS:
            return {
                "reason": "AI/반도체 투자 사이클과 CAPEX 변화에 민감해 모멘텀 추종 효율이 높습니다.",
                "action": "실적 시즌 전후 2~3회 분할 진입, 가이던스 둔화 시 비중 축소.",
            }
        if base in QUALITY_HINTS:
            return {
                "reason": "현금흐름 가시성과 이익 안정성이 높아 중기 방어/복원력이 상대적으로 유리합니다.",
                "action": "금리 하향 안정 구간에서 우선 편입, 장기금리 급등 시 비중 조절.",
            }
        if tk.endswith(".KS") or tk.endswith(".KQ"):
            return {
                "reason": "원/달러와 수출 사이클 변화가 실적 기대에 직접 연결되는 국내 민감 구간입니다.",
                "action": "원/달러 급등락 완화 확인 후 분할 진입, 주문/수출 지표 꺾이면 축소.",
            }
        return {
            "reason": "경기/정책 변화에 따른 실적 재평가 여지가 있는 종목군입니다.",
            "action": "핵심 지표 확인 뒤 분할 진입, 무효화 조건 발생 시 기계적 감축.",
        }

    def _score_item(
        self,
        ticker: str,
        record_map: Dict[str, Dict[str, Any]],
        sector_counts: Dict[str, int],
    ) -> Dict[str, Any]:
        rec = record_map.get(ticker, {})
        score_unit = self._score_to_unit(rec.get("score"))
        if rec.get("liquidity_flag") == "weak":
            liq = 0.25
        elif rec.get("liquidity_flag") == "good":
            liq = 0.95
        elif rec:
            liq = 0.65
        else:
            liq = 0.50
        sector = self._infer_sector(ticker)
        accel = self._estimate_acceleration(ticker, rec)
        div = 1.0 / max(1, int(sector_counts.get(sector, 1)))
        composite = round(0.45 * score_unit + 0.20 * liq + 0.15 * div + 0.20 * accel["score"], 4)
        return {
            "score_unit": round(score_unit, 4),
            "liquidity_score": round(liq, 4),
            "diversification_score": round(div, 4),
            "acceleration_score": accel["score"],
            "acceleration_label": accel["label"],
            "acceleration_reason": accel["reason"],
            "composite_score": composite,
            "sector": sector,
            "abstain": bool(rec.get("abstain", False)),
            "raw_score": rec.get("score"),
        }

    def _select_fixed7_with_defensive(
        self,
        base_candidates: List[str],
        defaults: List[str],
        defensive_fill: List[str],
        record_map: Dict[str, Dict[str, Any]],
        market_gate: Dict[str, Any],
    ) -> List[str]:
        selected = self._pick_fixed7(base_candidates, defaults)

        def actionable(tk: str) -> bool:
            if self._is_defensive_asset(tk):
                return False
            rec = record_map.get(tk)
            if not rec:
                return False
            if rec.get("abstain") or rec.get("liquidity_flag") == "weak":
                return False
            acc = self._estimate_acceleration(tk, rec)
            return (
                self._score_to_unit(rec.get("score")) >= self.thresholds["actionable_score_unit_min"]
                and acc["score"] >= self.thresholds["actionable_accel_min"]
            )

        if market_gate.get("regime") == "risk_off":
            keep_n = min(int(self.thresholds["risk_off_keep_count"]), len(selected))
            out = selected[:keep_n]
            for tk in defensive_fill:
                if tk in out:
                    continue
                out.append(tk)
                if len(out) == 7:
                    break
            return out[:7]

        qualified = sum(1 for tk in selected if actionable(tk))
        needed_defensive = max(0, int(self.thresholds["defensive_target_count"]) - qualified)
        if needed_defensive <= 0:
            return selected[:7]

        out = list(selected)
        repl_iter = iter([x for x in defensive_fill if x not in out])
        for i in range(len(out) - 1, -1, -1):
            if needed_defensive <= 0:
                break
            if actionable(out[i]):
                continue
            nxt = next(repl_iter, None)
            if not nxt:
                break
            out[i] = nxt
            needed_defensive -= 1
        return out[:7]

    def _build_market_items(
        self,
        tickers: List[str],
        record_map: Dict[str, Dict[str, Any]],
        market_gate: Dict[str, Any],
        source_pool: List[str],
    ) -> List[Dict[str, Any]]:
        sector_counts: Dict[str, int] = {}
        for tk in tickers:
            sec = self._infer_sector(tk)
            sector_counts[sec] = sector_counts.get(sec, 0) + 1

        items: List[Dict[str, Any]] = []
        source_set = {str(x).upper() for x in source_pool}
        for tk in tickers:
            metrics = self._score_item(tk, record_map, sector_counts)
            prof = self._ticker_profile(tk)
            defensive = self._is_defensive_asset(tk)
            is_neutral = market_gate.get("regime") == "neutral"
            accel_min = self.thresholds["neutral_accel_min"] if is_neutral else self.thresholds["risk_on_accel_min"]
            composite_min = self.thresholds["neutral_composite_min"] if is_neutral else self.thresholds["risk_on_composite_min"]
            can_buy = (
                (not defensive)
                and (not metrics["abstain"])
                and metrics["score_unit"] >= self.thresholds["buy_score_unit_min"]
                and metrics["liquidity_score"] >= self.thresholds["buy_liquidity_min"]
                and metrics["acceleration_score"] >= accel_min
            )

            if defensive:
                status = "HEDGE"
                action = "방어자산 비중으로 유지. 위험자산 변동성 확대 시 완충 역할."
            elif market_gate.get("regime") == "risk_off":
                status = "WATCH"
                action = "신규 매수 보류. 공식 발표문/환율/금리 안정 확인 뒤 재평가."
            elif can_buy and metrics["composite_score"] >= composite_min:
                status = "BUY"
                action = prof["action"]
            else:
                status = "WATCH"
                if metrics["acceleration_score"] < accel_min:
                    action = "가속 신호 부족(질질 상승 가능성). 모멘텀/거래량 확장 확인 전까지 관망."
                else:
                    action = "조건 미충족. 점수·거래량·이벤트 확인 전까지 관망."

            items.append(
                {
                    "ticker": tk,
                    "status": status,
                    "asset_type": "defensive" if defensive else "equity",
                    "reason": prof["reason"],
                    "action": action,
                    "sector": metrics["sector"],
                    "composite_score": metrics["composite_score"],
                    "score_unit": metrics["score_unit"],
                    "liquidity_score": metrics["liquidity_score"],
                    "diversification_score": metrics["diversification_score"],
                    "acceleration_score": metrics["acceleration_score"],
                    "acceleration_label": metrics["acceleration_label"],
                    "acceleration_reason": metrics["acceleration_reason"],
                    "raw_score": metrics["raw_score"],
                    "is_replacement": tk not in source_set,
                    "entry_checks": market_gate.get("checks", []),
                }
            )
        return items

    @staticmethod
    def _pick_top_from_items(items: List[Dict[str, Any]], market_gate: Dict[str, Any]) -> Optional[str]:
        if not market_gate.get("top_pick_enabled", True):
            return None
        candidates = [
            x for x in items
            if isinstance(x, dict) and x.get("status") == "BUY" and x.get("asset_type") == "equity"
        ]
        if not candidates:
            return None
        candidates.sort(key=lambda x: (-(x.get("composite_score", 0.0)), x.get("ticker", "")))
        return str(candidates[0].get("ticker"))

    def _build_fallback_ticker_plan(self, news_items: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
        pool_ctx = self._collect_fallback_ticker_pool(limit=20)
        tickers = pool_ctx.get("tickers", [])
        sources = pool_ctx.get("sources", [])
        records = pool_ctx.get("records", [])
        record_map = self._build_record_map(records)
        market_gate = self._assess_market_gate(news_items or [])

        kr = [t for t in tickers if self._is_kr_ticker(t)]
        non_kr = [t for t in tickers if not self._is_kr_ticker(t)]
        kr7 = self._select_fixed7_with_defensive(
            kr,
            KR_DEFAULT_7,
            defensive_fill=["EWY", "BIL", "IEF", "GLD", "KRW_CASH"],
            record_map=record_map,
            market_gate=market_gate,
        )
        us7 = self._select_fixed7_with_defensive(
            non_kr,
            US_DEFAULT_7,
            defensive_fill=["BIL", "IEF", "GLD", "SHY", "TLT"],
            record_map=record_map,
            market_gate=market_gate,
        )

        kr_items = self._build_market_items(kr7, record_map, market_gate, source_pool=kr)
        us_items = self._build_market_items(us7, record_map, market_gate, source_pool=non_kr)

        top_pick_kr = self._pick_top_from_items(kr_items, market_gate)
        top_pick_us = self._pick_top_from_items(us_items, market_gate)

        top_pick_overall = None
        all_top_candidates = [x for x in kr_items + us_items if x.get("ticker") in {top_pick_kr, top_pick_us}]
        if all_top_candidates and market_gate.get("top_pick_enabled", True):
            all_top_candidates.sort(key=lambda x: (-(x.get("composite_score", 0.0)), x.get("ticker", "")))
            top_pick_overall = all_top_candidates[0].get("ticker")

        us_buy = [x.get("ticker") for x in us_items if x.get("status") == "BUY" and x.get("asset_type") == "equity"]
        us_ai = [x.get("ticker") for x in us_items if x.get("sector") == "AI_TECH" and x.get("asset_type") == "equity"]
        kr_buy = [x.get("ticker") for x in kr_items if x.get("status") == "BUY" and x.get("asset_type") == "equity"]

        if market_gate.get("regime") == "risk_off":
            us_quality = "BIL"
            ai_infra = "GLD"
            kr_basket = "EWY, BIL, IEF"
        else:
            us_quality = (top_pick_us or (us_buy[0] if us_buy else "SPY"))
            ai_infra = us_ai[0] if us_ai else "SOXX"
            kr_basket = ", ".join(kr_buy[:3]) if kr_buy else ", ".join([x for x in kr7[:2]] + ["EWY"])

        return {
            "us_quality": us_quality,
            "ai_infra": ai_infra,
            "kr_export_basket": kr_basket,
            "source": ",".join(sources) if sources else "defaults",
            "ticker_pool": tickers[:10],
            "kr7": kr7,
            "us7": us7,
            "top_pick_kr": top_pick_kr,
            "top_pick_us": top_pick_us,
            "top_pick_overall": top_pick_overall,
            "items_kr": kr_items,
            "items_us": us_items,
            "market_gate": market_gate,
            "selection_formula": "composite = 0.45*score + 0.20*liquidity + 0.15*sector_diversification + 0.20*acceleration",
        }

    def _build_fallback_ideas(
        self,
        clusters: List[Dict[str, Any]],
        vault_facts: Any,
        ticker_plan: Optional[Dict[str, Any]] = None,
        target: int = 3,
    ) -> List[Dict[str, Any]]:
        cids = [str(c.get("id") or c.get("cluster_id")) for c in clusters if isinstance(c, dict)]
        if len(cids) < 2:
            cids = ["C1", "C2"]

        def pair(i: int) -> List[str]:
            a = cids[i % len(cids)]
            b = cids[(i + 1) % len(cids)]
            if a == b:
                b = cids[(i + 2) % len(cids)]
            return [a, b]

        anchor = self._pick_past_anchor(vault_facts)
        ticker_plan = ticker_plan or self._build_fallback_ticker_plan()
        ideas: List[Dict[str, Any]] = []

        ideas.append(
            {
                "thesis_one_liner": "금리 안정 구간에서 품질주 + 중기채 바벨 전략",
                "thesis": "금리/정책 불확실성이 완만해질 때 고품질 주식의 이익가시성과 중기채 듀레이션 방어를 함께 가져가는 전략입니다.",
                "news_cluster_ids": pair(0),
                "economic_channels": ["rates", "growth", "risk"],
                "asset_mapping": [
                    {
                        "asset_class": "equity",
                        "ticker": ticker_plan["us_quality"],
                        "logic": "이익 안정성과 현금흐름 가시성이 높은 품질주를 핵심축으로 편입합니다.",
                        "entry_triggers": ["미 10년물 금리 하향 안정", "실적 가이던스 하향 폭 축소"],
                        "invalidators": ["인플레이션 재가속", "중앙은행 매파 전환"],
                        "execution": "총 위험예산 내 분할 진입(3회)",
                    },
                    {
                        "asset_class": "bonds",
                        "ticker": "UST_7_10Y_ETF",
                        "logic": "리스크 오프 시 완충 역할을 기대할 수 있는 중기 국채를 병행합니다.",
                        "entry_triggers": ["성장지표 둔화 확인", "정책금리 동결 시그널"],
                        "invalidators": ["장기금리 급등", "재정리스크 확대로 기간프리미엄 급등"],
                        "execution": "주식 대비 변동성 기준 1/2 비중으로 병행",
                    },
                ],
                "past_anchor": anchor,
                "horizon": "3-12M",
                "confidence": 3,
                "risk_score": 3,
                "dedupe_key": "quality_bonds_barbell",
                "citations": [],
                "generation_source": "deterministic_fallback",
                "screener_link": {
                    "source": ticker_plan["source"],
                    "tickers_used": ticker_plan["ticker_pool"],
                },
            }
        )

        ideas.append(
            {
                "thesis_one_liner": "AI 인프라 모멘텀 점검 + 금 헤지",
                "thesis": "AI/반도체 모멘텀이 유지되면 관련 밸류체인에 선택적 상방이 남아 있으나, 정책/지정학 변동성에 대비한 금 헤지가 필요합니다.",
                "news_cluster_ids": pair(2),
                "economic_channels": ["growth", "supply_chain", "policy", "risk"],
                "asset_mapping": [
                    {
                        "asset_class": "equity",
                        "ticker": ticker_plan["ai_infra"],
                        "logic": "CAPEX/수주 모멘텀이 확인되는 AI 인프라 중심으로 선별 편입합니다.",
                        "entry_triggers": ["데이터센터 투자 가이던스 상향", "핵심 공급망 리드타임 개선"],
                        "invalidators": ["CAPEX 축소 가이던스", "재고 누적 신호 재확대"],
                        "execution": "실적 시즌 전후 이벤트 분할 진입",
                    },
                    {
                        "asset_class": "gold",
                        "ticker": "XAUUSD",
                        "logic": "정책/지정학 충격 국면에서 포트폴리오 하방을 완충합니다.",
                        "entry_triggers": ["달러 실질금리 하락", "지정학 긴장지수 상승"],
                        "invalidators": ["실질금리 급반등", "긴장 완화로 안전자산 수요 급감"],
                        "execution": "핵심 주식 포지션의 20~30% 헤지",
                    },
                ],
                "past_anchor": anchor,
                "horizon": "3-9M",
                "confidence": 3,
                "risk_score": 4,
                "dedupe_key": "ai_infra_gold_hedge",
                "citations": [],
                "generation_source": "deterministic_fallback",
                "screener_link": {
                    "source": ticker_plan["source"],
                    "tickers_used": ticker_plan["ticker_pool"],
                },
            }
        )

        ideas.append(
            {
                "thesis_one_liner": "달러/환율 변동성 구간의 수출주 + 구리 확인 전략",
                "thesis": "환율과 경기 민감 원자재 신호를 함께 보며 수출주 비중을 조절하고, 경기회복 신호 확인 전에는 보수적으로 접근합니다.",
                "news_cluster_ids": pair(4),
                "economic_channels": ["fx", "growth", "liquidity", "risk"],
                "asset_mapping": [
                    {
                        "asset_class": "equity",
                        "ticker": ticker_plan["kr_export_basket"],
                        "logic": "원화 약세/글로벌 수요 회복 시 수출주 상대강도 개선을 노립니다.",
                        "entry_triggers": ["원/달러 상승 추세 안정", "수출/주문 지표 개선"],
                        "invalidators": ["원화 급반등", "수요 둔화로 마진 압박 재확대"],
                        "execution": "환율 변동성 축소 확인 후 단계적 진입",
                    },
                    {
                        "asset_class": "copper",
                        "ticker": "HG1",
                        "logic": "구리는 경기 민감 선행지표로 활용하여 경기회복 강도를 점검합니다.",
                        "entry_triggers": ["구리 가격 추세 상향 전환", "제조업 PMI 반등"],
                        "invalidators": ["구리 가격 재하락", "중국/글로벌 제조지표 재둔화"],
                        "execution": "확인신호 이후 소규모 탐색 포지션",
                    },
                ],
                "past_anchor": anchor,
                "horizon": "3-12M",
                "confidence": 2,
                "risk_score": 3,
                "dedupe_key": "fx_export_copper_confirmation",
                "citations": [],
                "generation_source": "deterministic_fallback",
                "screener_link": {
                    "source": ticker_plan["source"],
                    "tickers_used": ticker_plan["ticker_pool"],
                },
            }
        )

        return ideas[:target]

    def _adaptive_reduce(self, news_items: list) -> list | str:
        """
        Input: list of news items
        Output: list (if small) OR str (consolidated summary if large)
        """
        CHUNK_SIZE = 30
        if len(news_items) <= CHUNK_SIZE:
             return news_items
             
        # Map-Reduce
        print(f"[Pipeline] News too large ({len(news_items)}). Triggering Adaptive Reduce...")
        chunks = [news_items[i:i + CHUNK_SIZE] for i in range(0, len(news_items), CHUNK_SIZE)]
        summaries = []
        
        for idx, chunk in enumerate(chunks):
            # Mini-summary
            chunk_text = "\n".join([f"- {n.get('title','')} ({n.get('summary','')[:100]}...)" for n in chunk])
            prompt = (
                f"Analyze these {len(chunk)} news items. "
                "Summarize key market signals and investment opportunities in 5 sentences.\n"
                f"{chunk_text}\nSummary:"
            )
            try:
                # Use generating method directly. Assuming generate returns string.
                summ = self.builder.generate("You are a smart summarizer.", prompt)
                summaries.append(f"[Group {idx+1}]\n{summ}")
            except Exception as e:
                print(f"[Pipeline] Chunk {idx+1} summary failed: {e}")
                
        consolidated = "\n".join(summaries)
        
        # Phase 2: Compression if still too large
        if len(consolidated) > 12000:
             print(f"[Pipeline] Summary still large ({len(consolidated)}). Compressing...")
             p2_prompt = (
                 f"Summarize this context into a 4000-char Executive Brief focusing on investment signals:\n{consolidated}"
             )
             try:
                 consolidated = self.builder.generate("You are a smart editor.", p2_prompt)
             except:
                 consolidated = consolidated[:5000]
                 
        return consolidated

    def run(self, date: str | None = None) -> dict:
        date = date or datetime.now().strftime("%Y-%m-%d")
        dqg_reports: List[Dict[str, Any]] = []

        # 1) News Fetching (Wide Net)
        if hasattr(self.search, 'fetch_today_news_broad'):
            news_items = self.search.fetch_today_news_broad()
        elif hasattr(self.search, 'fetch_today_news'):
            news_items = self.search.fetch_today_news()
        else:
            print("[WARN] SearchTool missing 'fetch_today_news_broad', using fallback.")
            news_items = [] 

        if _dqg_enabled():
            try:
                dqg_reports.append(_dqg_check_news_items(news_items, scope="investment_pipeline.news_items"))
            except Exception as e:
                print(f"[DQG] investment_pipeline news check failed: {e}")

        if not news_items or len(news_items) < 5:
            out = {"error":"insufficient_news_items", "count": len(news_items) if news_items else 0}
            if dqg_reports:
                out["data_quality_gate"] = _dqg_summarize_reports(dqg_reports)
            return out

        # 1.5) Adaptive Reduce
        context_payload = self._adaptive_reduce(news_items)

        # 2) 클러스터 생성
        if isinstance(context_payload, list):
             # Safe composition: avoid .format() on JSON template text with braces.
             c_user = (
                f"{PROMPT_CLUSTER}\n\n"
                f"[DATE]\n{date}\n\n"
                f"[INPUT_NEWS_ITEMS_JSON]\n{json.dumps(context_payload, ensure_ascii=False)}\n"
             )
        else:
             # Modified logic for Text Summary
             # We inject the text but keep the prompt structure asking for clusters
             c_user = f"""
{PROMPT_CLUSTER.split('출력 JSON 형식')[1]} 

[INPUT NEWS SUMMARY]
{context_payload}

Based on the above summary, identifying 6~8 key market themes/clusters.
Return JSON as defined above.
"""

        c_raw = self.builder.generate(SYSTEM_EMERGENCE_INVEST, c_user)
        c_json = _safe_json_load(c_raw) or {}
        clusters = self._normalize_clusters(c_json.get("clusters", []))

        # 3) Vault 과거 패턴
        vault_facts = []
        if self.vault and hasattr(self.vault, 'search'):
            try:
                vault_facts = self.vault.search("today news macro risk policy tech commodity bonds", top_k=12)
            except: pass

        # 4) 아이디어 생성
        i_user = (
            f"{PROMPT_IDEAS}\n\n"
            f"[DATE]\n{date}\n\n"
            f"[CLUSTERS_JSON]\n{json.dumps(clusters, ensure_ascii=False)}\n\n"
            f"[VAULT_FACTS_JSON]\n{json.dumps(vault_facts, ensure_ascii=False)}\n"
        )
        i_raw = self.builder.generate(SYSTEM_EMERGENCE_INVEST, i_user)
        i_json = _safe_json_load(i_raw) or {}
        ideas = i_json.get("ideas", [])

        result = {"date": date, "clusters": clusters, "ideas": ideas}

        # 5) 1차 로컬 검증
        failures = validate(result)

        # 6) Auditor 검증(형식 + 누락)
        a_user = (
            f"{PROMPT_AUDIT}\n\n"
            f"[RESULT_JSON]\n{json.dumps(result, ensure_ascii=False)}\n"
            "위 JSON을 감사 기준에 맞춰 PASS/FAIL로 평가하라."
        )
        a_raw = self.auditor.generate(SYSTEM_AUDITOR, a_user)
        a_json = _safe_json_load(a_raw) or {"pass": False, "failures": [{"path": "auditor", "reason": "invalid json"}]}
        result["audit"] = a_json

        # 7) 실패면 자동 “수리 리프롬프트”
        repair_round = 0
        while (failures or not self._is_audit_pass(a_json)) and repair_round < self.max_repairs:
            repair_round += 1
            print(f"[Repair] Round {repair_round} triggered.")
            repair_prompt = {
                "task":"repair_json_to_pass_validator",
                "validator_failures": failures,
                "auditor_failures": a_json.get("failures", a_json.get("fatal", [])),
                "constraints":"clusters>=6, ideas>=3, each idea combines>=2 clusters, each idea includes bonds/gold/silver/copper, triggers>=2, invalidators>=2, JSON only"
            }
            r_user = f"""\
[INPUT JSON]
{json.dumps(result, ensure_ascii=False)}

[REPAIR INSTRUCTIONS]
{json.dumps(repair_prompt, ensure_ascii=False)}

Return FULL corrected JSON with keys: date, clusters, ideas
JSON only.
"""
            r_raw = self.builder.generate(SYSTEM_EMERGENCE_INVEST, r_user)
            r_json = _safe_json_load(r_raw)
            if not r_json:
                break
            result = {"date": date, "clusters": r_json.get("clusters", []), "ideas": r_json.get("ideas", [])}
            # Re-validate
            failures = validate(result)

            a_user = (
                f"{PROMPT_AUDIT}\n\n"
                f"[RESULT_JSON]\n{json.dumps(result, ensure_ascii=False)}\n"
                "위 JSON을 감사 기준에 맞춰 PASS/FAIL로 평가하라."
            )
            a_raw = self.auditor.generate(SYSTEM_AUDITOR, a_user)
            a_json = _safe_json_load(a_raw) or {"pass": False, "failures": [{"path": "auditor", "reason": "invalid json"}]}
            result["audit"] = a_json

        # 8) 최종 (LLM 실패 시 결정론적 백업으로 최소 카드 수 보장)
        if failures or not self._is_audit_pass(result.get("audit", {})):
            fallback_clusters = self._build_fallback_clusters(news_items, target=6)
            fallback_ticker_plan = self._build_fallback_ticker_plan(news_items=news_items)
            fallback_ideas = self._build_fallback_ideas(
                fallback_clusters,
                vault_facts=vault_facts,
                ticker_plan=fallback_ticker_plan,
                target=3,
            )
            fallback_result = {
                "date": date,
                "clusters": fallback_clusters,
                "ideas": fallback_ideas,
                "fallback_stock_pack": {
                    "source": fallback_ticker_plan.get("source"),
                    "selection_formula": fallback_ticker_plan.get("selection_formula"),
                    "market_gate": fallback_ticker_plan.get("market_gate", {}),
                    "kr7": fallback_ticker_plan.get("kr7", []),
                    "us7": fallback_ticker_plan.get("us7", []),
                    "top_pick_kr": fallback_ticker_plan.get("top_pick_kr"),
                    "top_pick_us": fallback_ticker_plan.get("top_pick_us"),
                    "top_pick_overall": fallback_ticker_plan.get("top_pick_overall"),
                    "items_kr": fallback_ticker_plan.get("items_kr", []),
                    "items_us": fallback_ticker_plan.get("items_us", []),
                },
            }
            fallback_failures = validate(fallback_result)

            if not fallback_failures:
                result = fallback_result
                result["audit"] = {
                    "pass": True,
                    "warnings": ["LLM output schema shortfall; deterministic fallback applied."],
                }
                result["status"] = "pass"
                result["fallback_used"] = True
                result["generation_mode"] = "deterministic_fallback"
                result["fallback_reason"] = {
                    "validator_failures": failures,
                    "audit_failures": a_json.get("failures", a_json.get("fatal", [])) if isinstance(a_json, dict) else [],
                }
                if _dqg_enabled():
                    try:
                        dqg_reports.append(_dqg_check_fallback_stock_pack(result.get("fallback_stock_pack", {})))
                    except Exception as e:
                        print(f"[DQG] fallback_stock_pack check failed: {e}")
            else:
                result["audit_local_failures"] = failures
                result["fallback_failures"] = fallback_failures
                result["status"] = "fail"
        else:
            result["status"] = "pass"
            result["fallback_used"] = False
            result["generation_mode"] = "llm"

        if dqg_reports:
            result["data_quality_gate"] = _dqg_summarize_reports(dqg_reports)

        return result

    @staticmethod
    def _is_audit_pass(audit: Optional[Dict]) -> bool:
        if not isinstance(audit, dict):
            return False
        status = str(audit.get("status", "")).strip().lower()
        if status in {"pass", "ok", "true"}:
            return True
        if "pass" in audit:
            try:
                return bool(audit.get("pass"))
            except Exception:
                return False
        return False

class PipelineConfig:
    def __init__(self, budget: int = 2000):
        self.budget = budget
