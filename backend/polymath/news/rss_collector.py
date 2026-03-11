# -*- coding: utf-8 -*-
"""
RSSCollector v15
- API 키 없이 Google News RSS 검색으로 글로벌 뉴스 수집
- Scopes: KR / US / JP / CN / EU
- VaultDB(news_items)에 캐시/중복 제거 저장
"""
from __future__ import annotations
import hashlib, datetime, urllib.parse, urllib.request, xml.etree.ElementTree as ET
from typing import Any, Dict, List, Optional
from ..vault_db import vault

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"

from .news_ingestor import NewsIngestor
ingestor = NewsIngestor()

def _google_news_rss(query: str, hl: str, gl: str, ceid: str) -> str:
    q = urllib.parse.quote(query)
    return f"https://news.google.com/rss/search?q={q}&hl={hl}&gl={gl}&ceid={ceid}"

DEFAULT_LOCALE = {
    "KR": ("ko", "KR", "KR:ko"),
    "US": ("en", "US", "US:en"),
    "JP": ("ja", "JP", "JP:ja"),
    "CN": ("zh-CN", "CN", "CN:zh-Hans"),
    "EU": ("en", "GB", "GB:en"),
}

DEFAULT_QUERIES = {
    "KR": [
        "주요 뉴스 OR 속보",  # [NEW] General/Breaking
        "경제 종합 OR 거시 경제", # [NEW] Economy General
        "사회 이슈 OR 재난 OR 사건사고", # [NEW] Society/Disaster
        "코스피 OR 삼성전자 OR 반도체", 
        "한국 기준금리 OR 환율", 
        "2차전지 OR 바이오 OR 방산",
        "비트코인 OR 가상자산 규제",
        "부동산 시장 OR PF 위기"
    ],
    "US": [
        "Breaking News OR Top Stories", # [NEW] General
        "US Economy OR Fed Policy", # [NEW] Economy General
        "S&P 500 OR Nasdaq 100", 
        "Treasury Yields OR Inflation Data", 
        "Tech Giants OR AI Industry",
        "Bitcoin ETF OR Crypto Market",
        "Global Geopolitics OR War" # [NEW] Geopolitics
    ],
    "JP": ["Nikkei 225", "BOJ Policy", "Japan Economy"],
    "CN": ["China Economy", "Stimulus Package", "Real Estate"],
    "EU": ["ECB Rate", "Eurozone Economy"],
}

def _fetch(url: str, timeout: int = 15) -> Optional[str]:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = resp.read()
        return data.decode("utf-8", errors="ignore")
    except Exception:
        return None

def _parse(xml_text: str) -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []
    if not xml_text:
        return items
    try:
        root = ET.fromstring(xml_text)
    except Exception:
        return items
    chan = root.find("channel")
    if chan is None:
        return items
    for it in chan.findall("item"):
        title = (it.findtext("title") or "").strip()
        link = (it.findtext("link") or "").strip()
        pub = (it.findtext("pubDate") or "").strip()
        src = ""
        s = it.find("source")
        if s is not None:
            src = (s.text or "").strip()
        desc = (it.findtext("description") or "").strip()
        if title and link:
            items.append({"title": title, "link": link, "published_at": pub, "source": src, "summary": desc})
    return items

def process_stream(scope: str, raw_items: List[Dict[str, Any]], max_fetch: int = 10):
    """
    [Memory Optimization] Generator that yields processed items one by one.
    Fetches full text only for the top `max_fetch` items.
    """
    now = datetime.datetime.now().isoformat()
    raw_cap = int(__import__("os").getenv("POLYMATH_NEWS_RAW_CONTENT_CHARS", "50000"))
    
    for i, it in enumerate(raw_items):
        try:
            title = (it.get("title") or "").strip()
            link = (it.get("link") or "").strip()
            src = (it.get("source") or "").strip()
            pub = (it.get("published_at") or "").strip()
            summ = (it.get("summary") or "").strip()
            
            # Unique Hash
            h = hashlib.sha256((scope + "|" + title + "|" + link).encode("utf-8")).hexdigest()[:32]
            
            full_text = ""
            raw_content = ""
            
            # Fetch Full Content (Limited count)
            if i < max_fetch and link:
                try:
                    # print(f"  [News] Fetching: {title[:20]}...") # Visualize progress
                    # Timeout guard implicit in ingestor or we can enforce here if needed
                    # NOTE: ingestor.fetch_article should internally handle timeouts, but we double check
                    res = ingestor.fetch_article(link)
                    if res["status"] in ["ok", "low_quality"]:
                        full_text = res["full_text"]
                        # Cap raw payload size for memory safety
                        raw_content = str(res.get("raw_content", ""))[:raw_cap]
                    elif res["status"] == "blocked":
                        full_text = "[BLOCKED] " + (summ or "")
                except Exception as e:
                    # print(f"    -> Error fetching {link}: {e}")
                    full_text = "[FETCH ERROR] " + (summ or "")
            
            yield {
                "scope": scope, 
                "title": title, 
                "link": link, 
                "source": src, 
                "published_at": pub, 
                "fetched_at": now, 
                "summary": summ, 
                "full_text": full_text,
                "raw_content": raw_content,
                "hash": h
            }
        except Exception as e:
            # Prevent single item malformation from killing the stream
            continue

def collect_news_sync(scope: str = "KR", per_query_limit: int = 12, max_fetch_fulltext: int = 30) -> int:
    """
    Synchronous news collection with batch processing to prevent OOM.
    """
    print(f"[RSSCollector] Starting sync collection for {scope}...")
    locale = DEFAULT_LOCALE.get(scope, DEFAULT_LOCALE["KR"])
    queries = DEFAULT_QUERIES.get(scope, DEFAULT_QUERIES["KR"])
    
    BATCH_SIZE = 5 # Process 5 articles -> Insert -> Clear Memory
    total_upserted = 0
    
    for q in queries:
        print(f"[RSSCollector] Querying: {q}")
        url = _google_news_rss(q, *locale)
        xml = _fetch(url)
        if not xml:
            continue
            
        raw_items = _parse(xml)[: max(1, per_query_limit)]
        if not raw_items:
            continue
            
        # Processing Stream with Batch Insert
        batch = []
        stream = process_stream(scope, raw_items, max_fetch=max_fetch_fulltext)
        
        for item in stream:
            batch.append(item)
            if len(batch) >= BATCH_SIZE:
                count = vault.upsert_news_items(scope, batch)
                total_upserted += count
                batch = [] # Free memory
        
        # Insert remaining
        if batch:
            count = vault.upsert_news_items(scope, batch)
            total_upserted += count
            
        print(f"  -> Upserted items for '{q}'")
        
    return total_upserted

class RSSCollector:
    def refresh(self, scopes: List[str], per_query_limit: int = 12) -> Dict[str, int]:
        scopes = scopes or ["KR","US","JP","CN","EU"]
        inserted: Dict[str, int] = {}
        max_fetch_fulltext = int(__import__("os").getenv("POLYMATH_NEWS_FETCH_FULLTEXT_TOP", "40"))
        
        for sc in scopes:
            total = collect_news_sync(sc, per_query_limit=per_query_limit, max_fetch_fulltext=max_fetch_fulltext)
            inserted[sc] = total
            
        return inserted

    def get_recent(self, scopes: List[str], limit: int = 60, max_age_hours: int = 48) -> List[Dict[str, Any]]:
        try:
            return vault.get_recent_news(scopes=scopes, limit=limit, max_age_hours=max_age_hours)
        except Exception:
            return []
