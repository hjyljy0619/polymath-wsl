from __future__ import annotations

import re
from typing import Any, Dict, List, Tuple


class ThemeClusterer:
    """Very simple, deterministic keyword-based theme clusterer.

    Input:
      news: { "KR":[{title, link, ...}, ...], "US":[...], ... }
    Output:
      { "clusters":[ {theme, score, regions, items}, ... ] }
    """

    THEME_KEYWORDS: List[Tuple[str, List[str]]] = [
        ("AI/반도체", ["ai", "gpu", "semiconductor", "hbm", "nvidia", "arm", "chip", "반도체", "엔비디아", "hbm"]),
        ("금리/채권", ["rate", "yield", "bond", "fed", "ecb", "boj", "금리", "채권", "연준", "물가", "cpi", "ppi"]),
        ("에너지/원자재", ["oil", "crude", "opec", "gas", "energy", "금", "은", "유가", "원유", "opec", "원자재"]),
        ("중국/지정학", ["china", "taiwan", "sanction", "tariff", "war", "우크라", "중국", "대만", "관세", "제재", "지정학"]),
        ("부동산/신용", ["real estate", "housing", "mortgage", "credit", "부동산", "주택", "신용", "스프레드"]),
        ("크립토", ["bitcoin", "crypto", "ethereum", "비트코인", "가상자산"]),
    ]

    def cluster(self, news: Dict[str, Any]) -> Dict[str, Any]:
        clusters: Dict[str, Dict[str, Any]] = {}
        for region, items in news.items():
            if region.startswith("_"):
                continue
            if not isinstance(items, list):
                continue
            for it in items:
                title = str(it.get("title", "")).lower()
                if not title:
                    continue
                matched = False
                for theme, kws in self.THEME_KEYWORDS:
                    if any(k in title for k in kws):
                        c = clusters.setdefault(theme, {"theme": theme, "score": 0, "regions": set(), "items": []})
                        c["score"] += 1
                        c["regions"].add(region)
                        c["items"].append(it)
                        matched = True
                        break
                if not matched:
                    c = clusters.setdefault("기타/혼합", {"theme": "기타/혼합", "score": 0, "regions": set(), "items": []})
                    c["score"] += 1
                    c["regions"].add(region)
                    c["items"].append(it)

        out_clusters: List[Dict[str, Any]] = []
        for theme, c in clusters.items():
            out_clusters.append({
                "theme": theme,
                "score": c["score"],
                "regions": sorted(list(c["regions"])),
                "items": c["items"][:6],
            })
        out_clusters.sort(key=lambda x: x["score"], reverse=True)
        return {"clusters": out_clusters[:8]}
