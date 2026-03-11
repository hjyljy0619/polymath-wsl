from __future__ import annotations
import time
from dataclasses import dataclass
from datetime import datetime
from typing import Dict, List, Optional
import xml.etree.ElementTree as ET

import requests

# Google News RSS is a robust fallback; works without API keys in most environments.
_GOOGLE_NEWS = "https://news.google.com/rss/search?q={query}&hl={hl}&gl={gl}&ceid={gl}:{lang}"

REGION_QUERIES: Dict[str, List[str]] = {
    "KR": [
        "KOSPI OR 코스피 시장", "원달러 환율", "반도체 HBM", "부동산 금리",
    ],
    "US": [
        "S&P 500 market", "US Treasury yield", "AI semiconductor", "Federal Reserve rates",
    ],
    "JP": [
        "Nikkei 225", "Bank of Japan", "yen JPY", "Japan semiconductor",
    ],
    "CN": [
        "China economy", "CNY yuan", "China property", "US China chip restrictions",
    ],
    "EU": [
        "ECB rates", "Europe inflation", "Euro STOXX", "Germany economy",
    ],
}

REGION_LOCALE = {
    "KR": ("ko", "KR", "KR", "ko"),
    "US": ("en", "US", "US", "en"),
    "JP": ("ja", "JP", "JP", "ja"),
    "CN": ("zh-CN", "CN", "CN", "zh-CN"),
    "EU": ("en", "EU", "IE", "en"),  # EU not supported as gl; use IE/GB as proxy
}


@dataclass
class NewsItem:
    region: str
    title: str
    url: str
    source: str
    published_at: str


class GlobalNewsFetcher:
    def __init__(self, timeout_s: int = 8):
        self.timeout_s = timeout_s

    def fetch_global(self, top_n_each: int = 10) -> List[NewsItem]:
        items: List[NewsItem] = []
        for region in ["KR", "US", "JP", "CN", "EU"]:
            qs = REGION_QUERIES.get(region, [])
            for q in qs[:4]:
                items.extend(self._fetch_google_news(region, q, limit=top_n_each // 2))
                time.sleep(0.2)
        # de-dup by url
        seen = set()
        out: List[NewsItem] = []
        for it in items:
            if it.url in seen:
                continue
            seen.add(it.url)
            out.append(it)
        # most recent first (rough)
        return out[: max(30, top_n_each * 5)]

    def _fetch_google_news(self, region: str, query: str, limit: int = 5) -> List[NewsItem]:
        hl, gl, ceid_gl, lang = REGION_LOCALE.get(region, ("en", "US", "US", "en"))
        # Google News RSS requires gl to be a country code; for EU use IE proxy.
        gl_for_url = gl if gl in {"KR","US","JP","CN","IE","GB"} else "US"
        url = _GOOGLE_NEWS.format(query=requests.utils.quote(query), hl=hl, gl=gl_for_url, lang=lang)
        try:
            r = requests.get(url, timeout=self.timeout_s, headers={"User-Agent": "Mozilla/5.0"})
            r.raise_for_status()
            return self._parse_rss(region, r.text, limit)
        except Exception:
            return []

    def _parse_rss(self, region: str, xml_text: str, limit: int) -> List[NewsItem]:
        out: List[NewsItem] = []
        try:
            root = ET.fromstring(xml_text)
        except Exception:
            return out
        channel = root.find("channel")
        if channel is None:
            return out
        for item in channel.findall("item")[:limit]:
            title = (item.findtext("title") or "").strip()
            link = (item.findtext("link") or "").strip()
            pubDate = (item.findtext("pubDate") or "").strip()
            source = "GoogleNewsRSS"
            out.append(NewsItem(region=region, title=title, url=link, source=source, published_at=pubDate))
        return out
