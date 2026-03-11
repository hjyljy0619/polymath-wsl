from __future__ import annotations

import html
import time
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional


@dataclass
class NewsItem:
    title: str
    link: str
    source: str
    published: str


class GlobalNewsFetcher:
    """Minimal RSS-based global news fetcher (no API keys).

    Uses Google News RSS endpoints per region. Returns top N items with links.
    This is intentionally lightweight and 'best-effort'.
    """

    REGION_FEEDS = {
        "KR": "https://news.google.com/rss?hl=ko&gl=KR&ceid=KR:ko",
        "US": "https://news.google.com/rss?hl=en-US&gl=US&ceid=US:en",
        "JP": "https://news.google.com/rss?hl=ja&gl=JP&ceid=JP:ja",
        "CN": "https://news.google.com/rss?hl=zh-CN&gl=CN&ceid=CN:zh-Hans",
        "EU": "https://news.google.com/rss?hl=en-GB&gl=GB&ceid=GB:en",
    }

    def __init__(self, project_root: str | Path):
        self.project_root = Path(project_root)

    def _fetch(self, url: str, timeout: int = 10) -> str:
        req = urllib.request.Request(url, headers={"User-Agent": "PolymathPro/1.0"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read().decode("utf-8", errors="ignore")

    def _parse(self, xml_text: str, limit: int = 3) -> List[Dict[str, Any]]:
        items: List[Dict[str, Any]] = []
        try:
            root = ET.fromstring(xml_text)
        except Exception:
            return items

        # RSS channel/item
        for item in root.findall(".//item")[:limit]:
            title = item.findtext("title") or ""
            link = item.findtext("link") or ""
            pub = item.findtext("pubDate") or ""
            source = ""
            src_el = item.find("source")
            if src_el is not None and src_el.text:
                source = src_el.text
            title = html.unescape(title)
            items.append({
                "title": title,
                "link": link,
                "source": source,
                "published": pub,
            })
        return items

    def fetch_top3_by_region(self) -> Dict[str, Any]:
        out: Dict[str, Any] = {}
        for region, url in self.REGION_FEEDS.items():
            try:
                xml_text = self._fetch(url)
                out[region] = self._parse(xml_text, limit=3)
            except Exception:
                out[region] = []
        out["_asof"] = time.strftime("%Y-%m-%d %H:%M:%S")
        out["_source"] = "google_news_rss"
        return out
