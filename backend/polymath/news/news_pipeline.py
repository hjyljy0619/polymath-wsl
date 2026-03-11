# -*- coding: utf-8 -*-
"""Global news pipeline: fetch -> cluster -> rank -> format digest.

Output is *grounded*: titles + URLs (no hallucinated sources).
"""

from __future__ import annotations

from typing import Dict, List, Optional, Tuple

from .rss_news import fetch_region_news, NewsItem
from .cluster_rank import cluster_and_rank, ThemeCluster


def build_global_digest(
    query: Optional[str] = None,
    per_region_fetch: int = 30,
    top_themes: int = 3,
    topic: str = "BUSINESS",
    regions: Optional[List[str]] = None,
) -> Tuple[str, Dict]:
    regions = regions or ["KR", "US", "JP", "CN", "EU"]
    all_items: List[NewsItem] = []
    by_region: Dict[str, List[NewsItem]] = {}

    for r in regions:
        items = fetch_region_news(r, topic=topic, query=query, limit=per_region_fetch)
        by_region[r] = items
        all_items.extend(items)

    clusters_by_region: Dict[str, List[ThemeCluster]] = {}
    for r in regions:
        clusters_by_region[r] = cluster_and_rank(by_region.get(r, []))[:max(1, top_themes)]

    # Format digest
    lines: List[str] = []
    lines.append("## 🌍 Global News Digest (RSS, grounded links)")
    if query:
        lines.append(f"- query: `{query}`")
    lines.append("")

    meta = {"regions": {}, "query": query, "topic": topic}

    for r in regions:
        clusters = clusters_by_region.get(r, [])
        lines.append(f"### {r} Top Themes")
        if not clusters:
            lines.append("- (no items fetched)")
            lines.append("")
            meta["regions"][r] = {"themes": []}
            continue

        themes_meta = []
        for idx, c in enumerate(clusters, 1):
            # choose 3 representative links
            reps = c.items[:3]
            lines.append(f"{idx}) **{c.theme}**  _(impact={c.impact:.1f})_")
            for it in reps:
                src = f"{it.source}" if it.source else "source"
                lines.append(f"   - [{it.title}]({it.link}) — {src}")
            lines.append("")
            themes_meta.append({
                "theme": c.theme,
                "impact": c.impact,
                "items": [i.to_dict() for i in reps],
            })
        meta["regions"][r] = {"themes": themes_meta}

    return "\n".join(lines).strip() + "\n", meta
