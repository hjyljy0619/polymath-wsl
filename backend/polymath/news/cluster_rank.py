# -*- coding: utf-8 -*-
"""Theme clustering + impact ranking.

- Lightweight: pure python (no sklearn)
- Dedup: Jaccard similarity on token sets
- Impact: heuristic scoring (market-moving keywords + recency proxy)
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, List, Tuple

from .rss_news import NewsItem


_STOP = set([
    "the","a","an","and","or","to","of","in","on","for","with","from","by","at","as","is","are",
    "이","그","저","것","수","등","및","또는","대한","관련","에서","으로","합니다","했다","하는",
    "日","米","中","EU","韓","日","米国","中国","日本",
])


KEYWORD_WEIGHTS: Dict[str, int] = {
    # Macro
    "rate": 4, "rates": 4, "inflation": 4, "cpi": 4, "ppi": 3, "jobs": 3, "payroll": 3, "fed": 4,
    "ecb": 4, "boj": 4, "pbo": 4, "yield": 3, "treasury": 3, "fx": 2, "currency": 2,
    "금리": 4, "물가": 4, "cpi": 4, "ppi": 3, "고용": 3, "연준": 4, "ecb": 4, "boj": 4, "채권": 3, "환율": 2,

    # Corporate / markets
    "earnings": 4, "guidance": 4, "profit": 3, "loss": 3, "upgrade": 2, "downgrade": 2,
    "ipo": 2, "buyback": 3, "dividend": 2, "merger": 3, "acquisition": 3,
    "실적": 4, "가이던스": 4, "영업이익": 3, "자사주": 3, "배당": 2, "인수": 3, "합병": 3,

    # Geopolitics / risk
    "sanction": 4, "war": 4, "taiwan": 3, "middle east": 3, "shipping": 2,
    "제재": 4, "전쟁": 4, "대만": 3, "중동": 3, "해운": 2,

    # Tech / AI
    "ai": 3, "semiconductor": 3, "chip": 3, "hbm": 3, "data center": 2,
    "인공지능": 3, "반도체": 3, "칩": 3, "hbm": 3, "데이터센터": 2,
}


@dataclass
class ThemeCluster:
    region: str
    theme: str
    items: List[NewsItem] = field(default_factory=list)
    impact: float = 0.0


def _tokens(text: str) -> set:
    text = (text or "").lower()
    text = re.sub(r"[^0-9a-zA-Z가-힣\s]", " ", text)
    parts = [p for p in text.split() if len(p) >= 2 and p not in _STOP]
    return set(parts)


def _jaccard(a: set, b: set) -> float:
    if not a or not b:
        return 0.0
    inter = len(a & b)
    union = len(a | b)
    return inter / union if union else 0.0


def _impact_score(title: str) -> float:
    t = (title or "").lower()
    score = 0.0
    for k, w in KEYWORD_WEIGHTS.items():
        if k in t:
            score += float(w)
    # small bump for numbers (often macro prints, earnings, etc.)
    if re.search(r"\b\d+(?:\.\d+)?%\b", t) or re.search(r"\b\d{2,}\b", t):
        score += 1.0
    return score


def cluster_and_rank(items: List[NewsItem], sim_threshold: float = 0.28) -> List[ThemeCluster]:
    """Cluster items by similarity and compute impact score."""
    clusters: List[Tuple[set, ThemeCluster]] = []

    for it in items:
        tok = _tokens(it.title + " " + (it.summary or ""))
        placed = False
        for c_tok, c in clusters:
            if _jaccard(tok, c_tok) >= sim_threshold:
                c.items.append(it)
                c_tok |= tok
                placed = True
                break
        if not placed:
            theme = it.title
            clusters.append((tok, ThemeCluster(region=it.region, theme=theme, items=[it], impact=0.0)))

    # impact: sum of item impacts + small bonus for cluster size
    for _, c in clusters:
        c.impact = sum(_impact_score(i.title) for i in c.items) + 0.4 * max(0, len(c.items) - 1)

    clusters_sorted = sorted([c for _, c in clusters], key=lambda x: x.impact, reverse=True)
    return clusters_sorted
