# -*- coding: utf-8 -*-
"""RSS-based news fetcher (Google News RSS) with region presets.

Why RSS:
- No API keys
- Works 24/7 (including late night)
- Returns real links (grounding)
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple

import requests
import xml.etree.ElementTree as ET


REGION_PRESETS: Dict[str, Dict[str, str]] = {
    "KR": {"hl": "ko", "gl": "KR", "ceid": "KR:ko"},
    "US": {"hl": "en-US", "gl": "US", "ceid": "US:en"},
    "JP": {"hl": "ja", "gl": "JP", "ceid": "JP:ja"},
    "CN": {"hl": "zh-CN", "gl": "CN", "ceid": "CN:zh-Hans"},
    # EU: pick GB English as a practical proxy (stable RSS).
    "EU": {"hl": "en-GB", "gl": "GB", "ceid": "GB:en"},
}

TOPIC_PRESETS: Dict[str, str] = {
    "BUSINESS": "BUSINESS",
    "WORLD": "WORLD",
    "TECH": "TECHNOLOGY",
}


@dataclass
class NewsItem:
    region: str
    title: str
    link: str
    source: str
    published_at: Optional[str] = None
    summary: Optional[str] = None

    def to_dict(self) -> Dict:
        return {
            "region": self.region,
            "title": self.title,
            "link": self.link,
            "source": self.source,
            "published_at": self.published_at,
            "summary": self.summary,
        }


def _google_news_rss_url(region: str, topic: str = "BUSINESS", q: Optional[str] = None) -> str:
    preset = REGION_PRESETS.get(region.upper())
    if not preset:
        preset = REGION_PRESETS["US"]
    hl, gl, ceid = preset["hl"], preset["gl"], preset["ceid"]
    base = f"https://news.google.com/rss?hl={hl}&gl={gl}&ceid={ceid}"
    if q:
        # Query RSS
        # note: Google News expects q param; spaces should be + or encoded by requests.
        return base + f"&q={q}"
    # Topic RSS
    topic_key = TOPIC_PRESETS.get(topic.upper(), "BUSINESS")
    return f"https://news.google.com/rss/headlines/section/topic/{topic_key}?hl={hl}&gl={gl}&ceid={ceid}"


def _clean_text(s: str) -> str:
    s = re.sub(r"\s+", " ", s or "").strip()
    return s


def fetch_region_news(
    region: str,
    topic: str = "BUSINESS",
    query: Optional[str] = None,
    limit: int = 30,
    timeout_sec: int = 12,
) -> List[NewsItem]:
    """Fetch news items for a region via Google News RSS."""
    url = _google_news_rss_url(region, topic=topic, q=query)
    headers = {"User-Agent": "PolymathPro/1.0 (+RSS)"}
    try:
        resp = requests.get(url, headers=headers, timeout=timeout_sec)
        resp.raise_for_status()
    except Exception:
        return []

    try:
        root = ET.fromstring(resp.text)
    except Exception:
        return []

    # RSS structure: <rss><channel><item>...
    items: List[NewsItem] = []
    channel = root.find("channel")
    if channel is None:
        return items

    for it in channel.findall("item"):
        title = _clean_text((it.findtext("title") or ""))
        link = _clean_text((it.findtext("link") or ""))
        source = _clean_text((it.findtext("{http://search.yahoo.com/mrss/}source") or ""))
        if not source:
            # Google News often embeds source at end of title: "Title - Source"
            if " - " in title:
                parts = title.rsplit(" - ", 1)
                if len(parts) == 2:
                    title, source = parts[0].strip(), parts[1].strip()

        pub = _clean_text(it.findtext("pubDate") or "")
        desc = _clean_text(it.findtext("description") or "")
        # description is HTML; keep it short but still useful
        if desc:
            desc = re.sub(r"<[^>]+>", "", desc).strip()
            desc = re.sub(r"\s+", " ", desc)
            desc = desc[:240] if len(desc) > 240 else desc

        if not title or not link:
            continue

        items.append(NewsItem(region=region.upper(), title=title, link=link, source=source or "GoogleNews", published_at=pub or None, summary=desc or None))
        if len(items) >= max(1, limit):
            break

    return items
