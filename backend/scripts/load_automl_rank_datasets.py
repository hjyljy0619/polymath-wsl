from __future__ import annotations

import argparse
import json
import re
import sqlite3
from html import unescape
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple


BACKEND_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DB_PATH = BACKEND_ROOT / "vault" / "polymath.db"
DEFAULT_NEWS_OUT = BACKEND_ROOT / "data" / "datasets" / "news_rank_train.jsonl"
DEFAULT_IDEA_OUT = BACKEND_ROOT / "data" / "datasets" / "idea_rank_train.jsonl"

TRUSTED_OUTLETS = {
    "reuters",
    "bloomberg",
    "wsj",
    "ft",
    "cnbc",
    "연합뉴스",
    "한국경제",
    "매일경제",
    "mbc",
    "sbs",
    "kbs",
    "뉴스1",
    "yna",
}

MARKET_KWS = (
    "코스피",
    "코스닥",
    "증시",
    "주식",
    "금리",
    "채권",
    "인플레",
    "cpi",
    "연준",
    "환율",
    "달러",
    "반도체",
    "hbm",
    "ai",
    "실적",
    "유가",
    "원유",
    "관세",
)

LOCAL_KWS = (
    "관광",
    "출산",
    "사건",
    "사고",
    "지역",
    "지방",
    "연휴",
    "신문 톱뉴스",
    "주요뉴스",
)

POSITIVE_RESULTS = {"good", "hit", "success", "win", "positive", "pass"}


def _clamp(x: float, lo: float = 0.0, hi: float = 100.0) -> float:
    return max(lo, min(hi, x))


def _norm_space(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def _strip_html(text: str) -> str:
    if not text:
        return ""
    text = re.sub(r"<[^>]+>", " ", text)
    return _norm_space(unescape(text))


def _first_sentence(text: str, max_len: int = 180) -> str:
    text = _norm_space(text)
    if not text:
        return ""
    parts = re.split(r"(?<=[\.\!\?])\s+", text)
    out = parts[0] if parts else text
    return out[:max_len].strip()


def _infer_topic_and_category(text: str) -> Tuple[str, str]:
    t = (text or "").lower()
    if any(k in t for k in ["금리", "채권", "cpi", "연준", "인플레"]):
        return "금리/채권", "경제"
    if any(k in t for k in ["환율", "달러", "원화"]):
        return "환율", "경제"
    if any(k in t for k in ["반도체", "hbm", "엔비디아", "ai", "데이터센터"]):
        return "기술/반도체", "과학/기술"
    if any(k in t for k in ["유가", "원유", "에너지", "opec"]):
        return "에너지", "경제"
    if any(k in t for k in ["정책", "대통령", "관세", "외교", "규제", "특검"]):
        return "정책/지정학", "정치"
    if any(k in t for k in ["코스피", "증시", "주가", "실적", "은행"]):
        return "증시", "경제"
    return "일반", "사회"


def _infer_region(scope: str) -> str:
    s = (scope or "").upper().strip()
    if s in {"KR", "US", "JP", "CN", "EU", "GLOBAL"}:
        return s
    return "GLOBAL"


def _is_trusted_source(source: str) -> bool:
    s = (source or "").lower()
    return any(t in s for t in TRUSTED_OUTLETS)


def _label_news(final_score: float, trusted_count: int, has_market_kw: int) -> int:
    if trusted_count >= 1 and final_score >= 48.0:
        return 1
    if has_market_kw >= 1 and final_score >= 52.0:
        return 1
    return 0


def _safe_json_load(x: Any) -> Dict[str, Any]:
    if not isinstance(x, str) or not x.strip():
        return {}
    try:
        d = json.loads(x)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _as_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        vals = [str(v).strip() for v in value.values() if str(v).strip()]
        return " ".join(vals).strip()
    if isinstance(value, list):
        vals = [str(v).strip() for v in value if str(v).strip()]
        return " ".join(vals).strip()
    return str(value)


def _extract_list(value: Any) -> List[str]:
    if isinstance(value, list):
        out = [str(v).strip() for v in value if str(v).strip()]
        return out[:8]
    text = _as_text(value)
    if not text:
        return []
    lines = []
    for line in text.splitlines():
        line = line.strip().lstrip("-").strip()
        if line:
            lines.append(line)
    if lines:
        return lines[:8]
    return [text[:80]]


def _extract_tickers(text: str) -> List[str]:
    if not text:
        return []
    pats = re.findall(r"\b(?:[A-Z]{2,5}(?:\.[A-Z]{1,3})?|[0-9]{6}\.[A-Z]{2})\b", text.upper())
    out: List[str] = []
    skip = {"AI", "KR", "US", "HBM", "KOSPI", "ETF", "USD", "ALPHA", "N/A", "TBD", "N", "A"}
    for p in pats:
        if p in skip:
            continue
        if p not in out:
            out.append(p)
    return out[:6]


def _guess_asset_class(text: str, tickers: List[str]) -> str:
    t = text.lower()
    if "etf" in t:
        return "ETF"
    if any(k in t for k in ["채권", "bond"]):
        return "bond"
    if any(k in t for k in ["원자재", "commodity"]):
        return "commodity"
    if any(k in t for k in ["코인", "crypto", "btc", "eth"]):
        return "crypto"
    if tickers:
        return "equity"
    return "unknown"


def _infer_horizon(text: str) -> str:
    if not text:
        return "3~9개월"
    m = re.search(r"(\d{1,2})\s*[~\-]\s*(\d{1,2})\s*(?:개월|month)", text, flags=re.I)
    if m:
        return f"{m.group(1)}~{m.group(2)}개월"
    m = re.search(r"(\d{1,2})\s*(?:개월|month)", text, flags=re.I)
    if m:
        d = int(m.group(1))
        lo, hi = max(1, d - 2), d + 2
        return f"{lo}~{hi}개월"
    return "3~9개월"


def _load_outcome_stats(conn: sqlite3.Connection) -> Dict[str, Dict[str, float]]:
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()
    rows = cur.execute("SELECT idea_id, result, metrics_json FROM outcomes").fetchall()
    out: Dict[str, Dict[str, float]] = {}
    for r in rows:
        iid = str(r["idea_id"] or "").strip()
        if not iid:
            continue
        st = out.setdefault(
            iid,
            {"outcome_count": 0.0, "sample_count": 0.0, "positive_count": 0.0, "sum_return": 0.0, "return_count": 0.0},
        )
        st["outcome_count"] += 1.0
        result = str(r["result"] or "").strip().lower()
        if result:
            st["sample_count"] += 1.0
            if result in POSITIVE_RESULTS:
                st["positive_count"] += 1.0

        mj = _safe_json_load(r["metrics_json"])
        ret = mj.get("return")
        if ret is None:
            ret = mj.get("pnl")
        if ret is not None:
            try:
                st["sum_return"] += float(ret)
                st["return_count"] += 1.0
            except Exception:
                pass

    for iid, st in out.items():
        if st["sample_count"] > 0:
            st["hit_rate"] = st["positive_count"] / st["sample_count"]
        else:
            st["hit_rate"] = 0.0
        if st["return_count"] > 0:
            st["avg_return"] = st["sum_return"] / st["return_count"]
        else:
            st["avg_return"] = 0.0
    return out


def _load_gate_scores(conn: sqlite3.Connection) -> Dict[str, int]:
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()
    rows = cur.execute("SELECT idea_id, score FROM gates").fetchall()
    out: Dict[str, int] = {}
    for r in rows:
        iid = str(r["idea_id"] or "").strip()
        if not iid:
            continue
        try:
            out[iid] = int(r["score"])
        except Exception:
            continue
    return out


def build_news_rows(conn: sqlite3.Connection, limit: Optional[int] = None) -> List[Dict[str, Any]]:
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()
    q = "SELECT * FROM news_items ORDER BY fetched_at DESC, id DESC"
    if limit:
        q += f" LIMIT {int(limit)}"
    rows = cur.execute(q).fetchall()
    out: List[Dict[str, Any]] = []

    for r in rows:
        title = _norm_space(str(r["title"] or ""))
        source = _norm_space(str(r["source"] or "unknown"))
        link = _norm_space(str(r["link"] or ""))
        full_text = _norm_space(str(r["full_text"] or ""))
        summary = _strip_html(str(r["summary"] or ""))
        content = full_text if full_text and full_text.lower() != "google news" else summary
        if not content:
            content = title

        topic, category = _infer_topic_and_category(f"{title} {content}")
        region = _infer_region(str(r["scope"] or "GLOBAL"))
        trusted = 1 if _is_trusted_source(source) else 0
        has_market_kw = 1 if any(k in (title + " " + content).lower() for k in MARKET_KWS) else 0
        local_noise = 1 if any(k in (title + " " + content).lower() for k in LOCAL_KWS) else 0

        evidence_count = min(5, 1 + int(len(content) > 220) + int(len(content) > 600) + int(bool(link)))
        impact_score = _clamp(35 + has_market_kw * 25 + trusted * 15 + (0 if local_noise else 5))
        density_score = _clamp(30 + min(25, len(content) / 25.0))
        cause_confidence_score = _clamp(35 + trusted * 25 + (10 if has_market_kw else 0) + (5 if full_text else -5))
        impact_reliability_score = _clamp(30 + trusted * 30 + (10 if full_text and full_text.lower() != "google news" else -8))
        final_score = round(
            0.35 * impact_score + 0.25 * density_score + 0.20 * cause_confidence_score + 0.20 * impact_reliability_score,
            2,
        )
        priority_story = bool(final_score >= 72.0 and has_market_kw == 1)

        if topic == "금리/채권":
            why = "원인: 거시지표/정책 변화 / 경로: 금리·할인율 변동 / 결과: 멀티플·자금흐름 재조정 가능"
        elif topic == "환율":
            why = "원인: 통화 강약 변화 / 경로: 수입·수출 채산성 변동 / 결과: 업종별 실적 민감도 확대"
        elif topic == "기술/반도체":
            why = "원인: AI·반도체 수급 변화 / 경로: 밸류체인 주문·CAPEX 조정 / 결과: 이익 추정치 재평가"
        elif topic == "정책/지정학":
            why = "원인: 정책/외교 이벤트 / 경로: 규제·무역 비용 변화 / 결과: 리스크 프리미엄 재산정"
        elif topic == "증시":
            why = "원인: 실적·수급·심리 변화 / 경로: 밸류에이션 조정 / 결과: 섹터 로테이션 가능"
        else:
            why = "원인: 주요 이벤트 발생 / 경로: 시장 심리 및 기대치 변화 / 결과: 단기 변동성 영향 점검"

        row = {
            "headline": title or "untitled",
            "what_happened": _first_sentence(content, max_len=200),
            "why_important": why,
            "source_links": [{"outlet": source or "unknown", "url": link}],
            "topic": topic,
            "category": category,
            "region": region,
            "evidence_count": int(evidence_count),
            "trusted_outlet_count": int(trusted),
            "impact_score": round(float(impact_score), 2),
            "density_score": round(float(density_score), 2),
            "final_score": float(final_score),
            "cause_confidence_score": round(float(cause_confidence_score), 2),
            "impact_reliability_score": round(float(impact_reliability_score), 2),
            "priority_story": bool(priority_story),
            "label": _label_news(final_score, trusted, has_market_kw),
            "label_source": "heuristic_v1",
            "source_item_id": int(r["id"]),
            "data_origin": "vault.polymath.db.news_items",
        }
        out.append(row)

    out.reverse()
    return out


def build_idea_rows(conn: sqlite3.Connection, limit: Optional[int] = None) -> List[Dict[str, Any]]:
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()
    q = "SELECT id, title, json_content, created_at FROM ideas ORDER BY created_at DESC"
    if limit:
        q += f" LIMIT {int(limit)}"
    rows = cur.execute(q).fetchall()

    gate_scores = _load_gate_scores(conn)
    outcome_stats = _load_outcome_stats(conn)
    out: List[Dict[str, Any]] = []

    for r in rows:
        idea_id = str(r["id"] or "").strip()
        obj = _safe_json_load(r["json_content"])
        title = _norm_space(str(obj.get("title") or r["title"] or f"idea_{idea_id}"))

        thesis = _as_text(obj.get("thesis"))
        if not thesis:
            thesis = _as_text(obj.get("investment_thesis"))
        card_text = _as_text(obj.get("card_text"))
        if not thesis:
            thesis = _first_sentence(card_text, max_len=360)

        risk_plan_text = _as_text(obj.get("risk_plan"))
        action_plan_text = _as_text(obj.get("action_plan"))
        combined_text = _norm_space(" ".join([title, thesis, risk_plan_text, action_plan_text, card_text]))

        asset = obj.get("asset") if isinstance(obj.get("asset"), dict) else {}
        tickers: List[str] = []
        t0 = _norm_space(str(asset.get("ticker") or ""))
        if t0:
            tickers.append(t0.upper())
        for t in _extract_tickers(combined_text):
            if t not in tickers:
                tickers.append(t)
        tickers = tickers[:6]

        asset_class = _norm_space(str(asset.get("asset_class") or "")) or _guess_asset_class(combined_text, tickers)
        horizon = _infer_horizon(action_plan_text or card_text or thesis)

        triggers = _extract_list(obj.get("signals"))
        if not triggers:
            if any(k in combined_text.lower() for k in ["금리", "인하", "cpi", "연준"]):
                triggers = ["거시지표(금리/물가) 확인"]
            elif any(k in combined_text.lower() for k in ["반도체", "hbm", "ai"]):
                triggers = ["AI/반도체 수요 지표 확인"]
            else:
                triggers = ["핵심 가정 변화 여부 점검"]

        risks = _extract_list(obj.get("risk_plan"))
        if not risks:
            risks = ["가정 불일치 시 전략 무효화"]

        checklist = _extract_list(obj.get("validation_plan"))
        if not checklist:
            checklist = ["주간 데이터 점검", "손절/무효화 조건 재확인"]

        stats = outcome_stats.get(idea_id, {})
        outcome_count = int(stats.get("outcome_count", 0.0))
        sample_count = int(stats.get("sample_count", 0.0))
        hit_rate = float(stats.get("hit_rate", 0.0))
        avg_return = float(stats.get("avg_return", 0.0))

        gate_score = gate_scores.get(idea_id)
        if sample_count > 0:
            label = 1 if hit_rate >= 0.5 else 0
            label_source = "outcome_history"
        elif gate_score is not None:
            label = 1 if int(gate_score) >= 70 else 0
            label_source = "gate_score"
        else:
            label = 0
            label_source = "bootstrap_default"

        news_count = min(200, combined_text.count("뉴스") + combined_text.count("기사") + combined_text.count("출처"))
        lens_count = min(12, max(1, len(re.findall(r"(경제|정책|기술|리스크|심리|역사|시장)", combined_text))))
        memory_fact_count = min(30, max(0, len(re.findall(r"(근거|데이터|지표|evidence|source)", combined_text, flags=re.I))))

        row = {
            "title": title or f"idea_{idea_id}",
            "thesis": thesis or "근거 데이터가 제한된 아이디어. 추가 검증 필요.",
            "asset_class": asset_class or "unknown",
            "tickers": tickers or ["UNKNOWN"],
            "horizon": horizon,
            "triggers": triggers[:6],
            "risks": risks[:6],
            "sizing_hint": "총자산 1~3% 분할 진입",
            "checklist": checklist[:6],
            "focus": "투자/자산",
            "news_count": int(news_count),
            "lens_count": int(lens_count),
            "memory_fact_count": int(memory_fact_count),
            "outcome_count": int(outcome_count),
            "outcome_hit_rate": round(hit_rate, 4),
            "outcome_avg_return": round(avg_return, 4),
            "outcome_sample_count": int(sample_count),
            "label": int(label),
            "label_source": label_source,
            "gate_score": int(gate_score) if gate_score is not None else None,
            "idea_id": idea_id,
            "created_at": str(r["created_at"] or ""),
            "data_origin": "vault.polymath.db.ideas",
        }
        out.append(row)

    out.reverse()
    return out


def _write_jsonl(path: Path, rows: Iterable[Dict[str, Any]]) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with path.open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
            count += 1
    return count


def main() -> None:
    parser = argparse.ArgumentParser(description="Build first-pass AutoML ranker datasets from local vault DB.")
    parser.add_argument("--db-path", default=str(DEFAULT_DB_PATH))
    parser.add_argument("--news-out", default=str(DEFAULT_NEWS_OUT))
    parser.add_argument("--idea-out", default=str(DEFAULT_IDEA_OUT))
    parser.add_argument("--news-limit", type=int, default=0, help="0 means all rows")
    parser.add_argument("--idea-limit", type=int, default=0, help="0 means all rows")
    args = parser.parse_args()

    db_path = Path(args.db_path)
    if not db_path.exists():
        raise FileNotFoundError(f"DB not found: {db_path}")

    with sqlite3.connect(str(db_path)) as conn:
        news_rows = build_news_rows(conn, limit=args.news_limit or None)
        idea_rows = build_idea_rows(conn, limit=args.idea_limit or None)

    news_n = _write_jsonl(Path(args.news_out), news_rows)
    idea_n = _write_jsonl(Path(args.idea_out), idea_rows)

    print(f"[OK] news rows: {news_n} -> {args.news_out}")
    print(f"[OK] idea rows: {idea_n} -> {args.idea_out}")


if __name__ == "__main__":
    main()
