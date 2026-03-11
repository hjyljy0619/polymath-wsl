from __future__ import annotations
import os
import re
import time, urllib.parse, traceback
from html import unescape
from datetime import datetime
from typing import List, Dict, Any, Optional
import feedparser

try:
    import yfinance as yf
except Exception:
    yf = None

def _google_news_rss(query: str, hl="ko", gl="KR", ceid="KR:ko") -> str:
    q = urllib.parse.quote(query)
    return f"https://news.google.com/rss/search?q={q}&hl={hl}&gl={gl}&ceid={ceid}"

DEFAULT_QUERIES = [
    "한국 증시 오늘", "미국 증시 마감", "반도체 수출", "AI 정책", "전력망 데이터센터",
    "미국 국채금리 10년", "연준 금리", "인플레이션 CPI", "원달러 환율", "달러 인덱스",
    "금 가격", "은 가격", "구리 가격", "유가 WTI",
    "지정학 리스크", "중동 유가", "중국 경기", "부동산 정책", "가계부채",
]


def _env_true(name: str, default: str = "0") -> bool:
    return os.getenv(name, default).strip().lower() in {"1", "true", "yes", "on"}


def _strip_html_text(txt: str) -> str:
    s = unescape(str(txt or ""))
    s = re.sub(r"<[^>]+>", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s

# Public RSS feeds that can be used without API keys.
# Note: some feeds may occasionally fail; collectors are fail-open.
PUBLIC_RSS_FEEDS = {
    "KR": [
        "https://www.yonhapnewstv.co.kr/browse/feed/",
        "https://rss.khan.co.kr/rss/rssdata/kh_world.xml",
    ],
    "GLOBAL": [
        "https://feeds.bbci.co.uk/news/world/rss.xml",
        "https://feeds.bbci.co.uk/news/business/rss.xml",
        "https://rss.nytimes.com/services/xml/rss/nyt/World.xml",
        "https://rss.nytimes.com/services/xml/rss/nyt/Business.xml",
        "https://www.aljazeera.com/xml/rss/all.xml",
        "https://www.theguardian.com/world/rss",
        "https://www.theguardian.com/world/international-business/rss",
    ],
}

YF_TICKERS = {
    "us10y": "^TNX",
    "dxy": "DX-Y.NYB",
    "usdkrw": "KRW=X",
    "gold": "GC=F",
    "silver": "SI=F",
    "copper": "HG=F",
    "oil_wti": "CL=F",
    "spx": "^GSPC",
    "nasdaq": "^IXIC",
    "kospi": "^KS11",
}

class NewsHarvester:
    def __init__(
        self,
        queries: Optional[List[str]] = None,
        per_query: int = 20,
        use_search_boost: Optional[bool] = None,
        use_broad_boost: Optional[bool] = None,
        use_public_rss: Optional[bool] = None,
        target_item_count: Optional[int] = None,
    ):
        # Copy to avoid mutating global/default query lists across runs.
        self.queries = list(queries) if queries else list(DEFAULT_QUERIES)
        self.per_query = int(os.getenv("POLYMATH_NEWS_PER_QUERY", str(per_query)))
        self.boost_k = int(os.getenv("POLYMATH_NEWS_BOOST_K", "6"))
        self.boost_summary_chars = int(os.getenv("POLYMATH_NEWS_BOOST_SUMMARY_CHARS", "12000"))
        self.max_boost_queries = int(os.getenv("POLYMATH_NEWS_MAX_BOOST_QUERIES", "6"))
        if use_search_boost is None:
            self.use_search_boost = os.getenv("POLYMATH_NEWS_USE_SEARCH_BOOST", "1") == "1"
        else:
            self.use_search_boost = bool(use_search_boost)
        if use_broad_boost is None:
            self.use_broad_boost = os.getenv("POLYMATH_NEWS_USE_BROAD_BOOST", "1") == "1"
        else:
            self.use_broad_boost = bool(use_broad_boost)
        if use_public_rss is None:
            self.use_public_rss = os.getenv("POLYMATH_NEWS_USE_PUBLIC_RSS", "1") == "1"
        else:
            self.use_public_rss = bool(use_public_rss)
        self.broad_boost_limit = int(os.getenv("POLYMATH_NEWS_BROAD_BOOST_LIMIT", "80"))
        self.public_rss_per_feed = int(os.getenv("POLYMATH_NEWS_PUBLIC_RSS_PER_FEED", "12"))
        self.use_naver_api = _env_true("POLYMATH_NEWS_USE_NAVER_API", "1")
        self.use_guardian_api = _env_true("POLYMATH_NEWS_USE_GUARDIAN_API", "1")
        self.use_gdelt_api = _env_true("POLYMATH_NEWS_USE_GDELT_API", "0")
        self.naver_display = int(os.getenv("POLYMATH_NEWS_NAVER_DISPLAY", "20"))
        self.guardian_page_size = int(os.getenv("POLYMATH_NEWS_GUARDIAN_PAGE_SIZE", "20"))
        self.gdelt_max_records = int(os.getenv("POLYMATH_NEWS_GDELT_MAX_RECORDS", "20"))
        self.naver_client_id = (os.getenv("NAVER_CLIENT_ID", "") or "").strip()
        self.naver_client_secret = (os.getenv("NAVER_CLIENT_SECRET", "") or "").strip()
        self.guardian_api_key = (os.getenv("GUARDIAN_API_KEY", "") or "").strip()
        self.gdelt_mode = (os.getenv("POLYMATH_NEWS_GDELT_MODE", "ArtList") or "ArtList").strip()
        self.target_item_count = max(1, int(target_item_count)) if target_item_count else None
        self.news: List[Dict[str, Any]] = []

    def harvest(self, keywords: List[str] = None) -> Dict[str, Any]:
        """
        Router-compatible method to harvest news with specific focus keywords.
        Updates self.news and returns a report.
        """
        if keywords:
            # Prepend keywords to queries for priority
            for kw in reversed(keywords):
                if kw and kw not in self.queries:
                    self.queries.insert(0, kw)
        
        print(f"[NewsHarvester] Harvesting with queries: {self.queries[:5]}...")
        
        # internal hybrid fetch
        bundle = self.fetch_today_bundle()
        self.news = bundle.get("news_items", [])
        
        return {
            "ok": True,
            "count": len(self.news),
            "sources": "mixed",
            "market_snapshot": bundle.get("market_snapshot"),
            "source_counts": bundle.get("source_counts", {}),
            "source_timings_ms": bundle.get("source_timings_ms", {}),
            "source_status": bundle.get("source_status", {}),
            "harvest_ms": bundle.get("harvest_ms"),
            "target_item_count": bundle.get("target_item_count"),
        }

    def fetch_google_news(self) -> List[Dict[str, Any]]:
        import requests
        items: List[Dict[str, Any]] = []
        seen = set()
        now = datetime.now().isoformat(timespec="seconds")
        
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        }

        for q in self.queries:
            try:
                url = _google_news_rss(q)
                # Strict timeout to prevent hang
                resp = requests.get(url, headers=headers, timeout=5)
                if resp.status_code != 200:
                    print(f"[NewsHarvester] Failed to fetch {q}: {resp.status_code}")
                    continue
                
                feed = feedparser.parse(resp.text)
                for e in feed.entries[: self.per_query]:
                    title = getattr(e, "title", "") or ""
                    link = getattr(e, "link", "") or ""
                    published = getattr(e, "published", "") or ""
                    summary = getattr(e, "summary", "") or ""
                    publisher = ""
                    try:
                        src = getattr(e, "source", None)
                        if src:
                            publisher = (getattr(src, "title", "") or src.get("title", "") or "").strip()
                    except Exception:
                        publisher = ""
                    
                    # Deduplicate
                    key = (title, link)
                    if key in seen:
                        continue
                    seen.add(key)
                    
                    items.append({
                        "source": "google_news_rss",
                        "query": q,
                        "title": title,
                        "url": link,
                        "published": published,
                        "summary": summary[:800],
                        "publisher": publisher,
                        "fetched_at": now,
                    })
            except Exception as e:
                print(f"[NewsHarvester] Error fetching {q}: {e}")
                
            time.sleep(0.12)
            
        print(f"[NewsHarvester] Fetched {len(items)} items total.")
        return items

    def fetch_public_rss_news(self) -> List[Dict[str, Any]]:
        import requests

        if not self.use_public_rss:
            return []

        items: List[Dict[str, Any]] = []
        seen = set()
        now = datetime.now().isoformat(timespec="seconds")
        feeds: List[str] = []
        for v in PUBLIC_RSS_FEEDS.values():
            feeds.extend(v)

        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        }

        for feed_url in feeds:
            host = ""
            try:
                host = urllib.parse.urlparse(feed_url).netloc.replace("www.", "").strip()
            except Exception:
                host = ""
            try:
                resp = requests.get(feed_url, headers=headers, timeout=6)
                if resp.status_code != 200:
                    continue
                feed = feedparser.parse(resp.text)
                for e in feed.entries[: self.public_rss_per_feed]:
                    title = getattr(e, "title", "") or ""
                    link = getattr(e, "link", "") or ""
                    published = getattr(e, "published", "") or ""
                    summary = getattr(e, "summary", "") or ""
                    key = (title, link)
                    if key in seen:
                        continue
                    seen.add(key)
                    items.append(
                        {
                            "source": "public_rss",
                            "query": f"public_feed:{host}" if host else "public_feed",
                            "title": title,
                            "url": link,
                            "published": published,
                            "summary": summary[:800],
                            "publisher": host,
                            "fetched_at": now,
                        }
                    )
            except Exception:
                continue
            time.sleep(0.08)
        print(f"[NewsHarvester] Public RSS fetched: {len(items)} items")
        return items

    def fetch_naver_news(self) -> List[Dict[str, Any]]:
        import requests

        if not self.use_naver_api:
            return []
        if not self.naver_client_id or not self.naver_client_secret:
            print("[NewsHarvester] NAVER_CLIENT_ID/SECRET not set; skipping Naver API.")
            return []

        items: List[Dict[str, Any]] = []
        seen = set()
        now = datetime.now().isoformat(timespec="seconds")
        url = "https://openapi.naver.com/v1/search/news.json"
        headers = {
            "X-Naver-Client-Id": self.naver_client_id,
            "X-Naver-Client-Secret": self.naver_client_secret,
        }

        for q in self.queries:
            try:
                params = {"query": q, "display": min(self.naver_display, 100), "sort": "date"}
                resp = requests.get(url, headers=headers, params=params, timeout=7)
                if resp.status_code != 200:
                    continue
                data = resp.json() if resp.text else {}
                for e in (data.get("items") or [])[: self.per_query]:
                    title = _strip_html_text(e.get("title", ""))
                    link = (e.get("originallink") or e.get("link") or "").strip()
                    summary = _strip_html_text(e.get("description", ""))
                    published = (e.get("pubDate") or "").strip()
                    if not title:
                        continue
                    key = (title, link)
                    if key in seen:
                        continue
                    seen.add(key)
                    host = ""
                    try:
                        host = urllib.parse.urlparse(link).netloc.replace("www.", "").strip()
                    except Exception:
                        host = ""
                    items.append(
                        {
                            "source": "naver_api",
                            "query": q,
                            "title": title,
                            "url": link,
                            "published": published,
                            "summary": summary[:800],
                            "publisher": host,
                            "fetched_at": now,
                        }
                    )
            except Exception:
                continue
            time.sleep(0.08)
        print(f"[NewsHarvester] Naver API fetched: {len(items)} items")
        return items

    def fetch_guardian_news(self) -> List[Dict[str, Any]]:
        import requests

        if not self.use_guardian_api:
            return []
        if not self.guardian_api_key:
            print("[NewsHarvester] GUARDIAN_API_KEY not set; skipping Guardian API.")
            return []

        items: List[Dict[str, Any]] = []
        seen = set()
        now = datetime.now().isoformat(timespec="seconds")
        url = "https://content.guardianapis.com/search"

        for q in self.queries[: max(6, min(len(self.queries), 10))]:
            try:
                params = {
                    "q": q,
                    "api-key": self.guardian_api_key,
                    "order-by": "newest",
                    "page-size": min(self.guardian_page_size, 50),
                    "show-fields": "trailText,headline",
                }
                resp = requests.get(url, params=params, timeout=7)
                if resp.status_code != 200:
                    continue
                data = resp.json() if resp.text else {}
                results = ((data.get("response") or {}).get("results") or [])
                for e in results[: self.per_query]:
                    title = _strip_html_text(e.get("webTitle", ""))
                    link = (e.get("webUrl") or "").strip()
                    published = (e.get("webPublicationDate") or "").strip()
                    fields = e.get("fields") or {}
                    summary = _strip_html_text(fields.get("trailText") or fields.get("headline") or "")
                    if not title:
                        continue
                    key = (title, link)
                    if key in seen:
                        continue
                    seen.add(key)
                    items.append(
                        {
                            "source": "guardian_api",
                            "query": q,
                            "title": title,
                            "url": link,
                            "published": published,
                            "summary": summary[:800],
                            "publisher": "theguardian.com",
                            "fetched_at": now,
                        }
                    )
            except Exception:
                continue
            time.sleep(0.12)
        print(f"[NewsHarvester] Guardian API fetched: {len(items)} items")
        return items

    def fetch_gdelt_news(self) -> List[Dict[str, Any]]:
        import requests

        if not self.use_gdelt_api:
            return []

        items: List[Dict[str, Any]] = []
        seen = set()
        now = datetime.now().isoformat(timespec="seconds")
        base_url = "https://api.gdeltproject.org/api/v2/doc/doc"

        for q in self.queries[: max(4, min(len(self.queries), 8))]:
            try:
                params = {
                    "query": q,
                    "mode": self.gdelt_mode,
                    "format": "json",
                    "sort": "datedesc",
                    "maxrecords": min(self.gdelt_max_records, 50),
                    "timespan": "1day",
                }
                resp = requests.get(base_url, params=params, timeout=7)
                if resp.status_code != 200:
                    continue
                data = resp.json() if resp.text else {}
                articles = data.get("articles") or []
                for e in articles[: self.per_query]:
                    title = _strip_html_text(e.get("title", ""))
                    link = (e.get("url") or "").strip()
                    summary = _strip_html_text(e.get("seendate", ""))
                    published = str(e.get("seendate") or "").strip()
                    if not title:
                        continue
                    key = (title, link)
                    if key in seen:
                        continue
                    seen.add(key)
                    host = str(e.get("domain") or "").strip()
                    items.append(
                        {
                            "source": "gdelt_api",
                            "query": q,
                            "title": title,
                            "url": link,
                            "published": published,
                            "summary": summary[:800],
                            "publisher": host,
                            "fetched_at": now,
                        }
                    )
            except Exception:
                continue
            time.sleep(0.1)

        print(f"[NewsHarvester] GDELT fetched: {len(items)} items")
        return items

    def fetch_market_snapshot(self) -> Dict[str, Any]:
        if yf is None:
            return {"error": "yfinance_not_installed"}
        out = {"fetched_at": datetime.now().isoformat(timespec="seconds"), "series": {}}
        for k, tkr in YF_TICKERS.items():
            try:
                hist = yf.Ticker(tkr).history(period="7d", interval="1d")
                if hist is None or hist.empty:
                    continue
                last = hist.iloc[-1]
                prev = hist.iloc[-2] if len(hist) >= 2 else last
                prev_close = float(prev["Close"]) if float(prev["Close"]) != 0 else float(last["Close"])
                out["series"][k] = {
                    "ticker": tkr,
                    "close": float(last["Close"]),
                    "prev_close": prev_close,
                    "pct_change": float((float(last["Close"]) / prev_close - 1.0) * 100.0),
                }
            except Exception as ex:
                out["series"][k] = {"ticker": tkr, "error": str(ex)}
        return out

    
    def fetch_today_bundle(self) -> Dict[str, Any]:
        """
        Hybrid Fetch: RSS Baseline + Search Booster (Budget Controlled)
        """
        started = time.perf_counter()
        target = self.target_item_count
        rss_items: List[Dict[str, Any]] = []
        source_counts: Dict[str, int] = {}
        source_timings_ms: Dict[str, int] = {}
        source_status: Dict[str, str] = {}

        collectors = [
            ("google_news_rss", self.fetch_google_news),
            ("public_rss", self.fetch_public_rss_news),
            ("naver_api", self.fetch_naver_news),
            ("guardian_api", self.fetch_guardian_news),
            ("gdelt_api", self.fetch_gdelt_news),
        ]

        for name, fn in collectors:
            if target and len(rss_items) >= target:
                source_counts[name] = 0
                source_timings_ms[name] = 0
                source_status[name] = "skipped_target_reached"
                continue

            t0 = time.perf_counter()
            try:
                pulled = fn() or []
                source_status[name] = "ok"
            except Exception as e:
                pulled = []
                source_status[name] = f"error:{type(e).__name__}"
                print(f"[Hybrid] {name} failed: {e}")
            source_timings_ms[name] = int((time.perf_counter() - t0) * 1000)

            if target and pulled and len(rss_items) + len(pulled) > target:
                remain = max(0, target - len(rss_items))
                pulled = pulled[:remain]
                source_status[name] = "ok_capped"

            source_counts[name] = len(pulled)
            rss_items.extend(pulled)

        print(
            f"[Hybrid] RSS Baseline: {len(rss_items)} items"
            + (f" (target={target})" if target else "")
        )

        # 2. Check Budget & Strategy
        budget_mgr = BudgetManager()
        search_needed = False
        
        # Strategy: If RSS is weak (too few items), boost with Search
        if len(rss_items) < 10 and self.use_search_boost:
            print("[Hybrid] RSS weak (<10), boosting with Search...")
            search_needed = True
        
        # Strategy: Topic Coverage Check (Simple)
        # Check if we have core topics: "반도체", "금리", "환율"
        joined_titles = " ".join([x["title"] for x in rss_items])
        missing_topics = []
        for topic in ["반도체", "금리", "환율", "AI"]:
            if topic not in joined_titles:
                missing_topics.append(topic)
        
        if missing_topics and self.use_search_boost:
            print(f"[Hybrid] Missing topics: {missing_topics}. Boosting...")
            search_needed = True

        search_items = []
        if self.use_search_boost and search_needed and budget_mgr.can_spend(cost=1):
            try:
                # Import SearchTool lazily to avoid circular imports
                from polymath.search_tool import SearchTool
                st = SearchTool()
                
                # Boost Queries
                boost_queries = [f"오늘 {t} 뉴스" for t in missing_topics]
                if not boost_queries:
                    boost_queries = ["오늘 한국 증시 핵심 이슈", "미국 국채 금리 전망"]
                
                print(f"[Hybrid] Boosting with SearchTool (Queries: {len(boost_queries)})")
                
                if self.use_broad_boost and hasattr(st, "fetch_today_news_broad"):
                    try:
                        broad_items = st.fetch_today_news_broad()[: self.broad_boost_limit]
                        search_items.extend(broad_items)
                    except Exception as e:
                        print(f"[Hybrid] Broad Boost Failed: {e}")

                for q in boost_queries[: self.max_boost_queries]:
                    if not budget_mgr.can_spend(cost=1):
                        break
                        
                    # Use SearchTool's search method
                    # Note: return type is string (markdown), we might need to parse or use a different method if available.
                    # SearchTool v4.1 has _duckduckgo_search returning structured-like string.
                    # Ideally we want structured data. Let's use DDGS directly if we want dicts, OR parse the string.
                    # Wait, SearchTool has fetch_today_news_broad returning List[Dict]. Let's use that if appropriate,
                    # but it fetches 80+ items. Too heavy. 
                    # Let's use a new helper in SearchTool or just use the text result and wrap it as an 'item'.
                    # For compatibility with 'news_items' (List[Dict]), we should structure it.
                    
                    # SearchTool.search returns formatted text; keep larger payload for richer context
                    res_txt = st.search(q, k=self.boost_k)
                    budget_mgr.spend(cost=1)
                    
                    search_items.append({
                        "source": "search_tool_boost",
                        "query": q,
                        "title": f"Search Boost: {q}",
                        "url": "", # No single URL
                        "published": datetime.now().isoformat(),
                        "summary": res_txt[: self.boost_summary_chars],
                        "content": res_txt[: self.boost_summary_chars],
                        "fetched_at": datetime.now().isoformat()
                    })
                    
            except Exception as e:
                print(f"[Hybrid] Search Boost Failed: {e}")

        # 3. Merge & Deduplicate
        final_items_raw = rss_items + search_items
        final_items = []
        final_seen = set()
        for it in final_items_raw:
            k = (it.get("title", "").strip().lower(), it.get("url", "").strip())
            if k in final_seen:
                continue
            final_seen.add(k)
            final_items.append(it)
        
        # 4. Market Snapshot
        snapshot = self.fetch_market_snapshot()
        
        return {
            "news_items": final_items,
            "market_snapshot": snapshot,
            "source_counts": source_counts,
            "source_timings_ms": source_timings_ms,
            "source_status": source_status,
            "harvest_ms": int((time.perf_counter() - started) * 1000),
            "target_item_count": target,
        }

class BudgetManager:
    """
    Simple Daily Budget Manager for Search API
    """
    def __init__(self, limit: int = 50):
        self.limit = limit
        self.file_path = "data/search_budget.json"
        
    def _load(self) -> Dict:
        import os, json
        if not os.path.exists(self.file_path):
            return {"date": "", "count": 0}
        try:
            with open(self.file_path, "r") as f:
                return json.load(f)
        except:
            return {"date": "", "count": 0}
            
    def _save(self, data: Dict):
        import os, json
        os.makedirs(os.path.dirname(self.file_path), exist_ok=True)
        with open(self.file_path, "w") as f:
            json.dump(data, f)
            
    def can_spend(self, cost: int = 1) -> bool:
        data = self._load()
        today = datetime.now().strftime("%Y-%m-%d")
        
        if data["date"] != today:
            data = {"date": today, "count": 0}
            self._save(data)
            
        return (data["count"] + cost) <= self.limit
        
    def spend(self, cost: int = 1):
        data = self._load()
        today = datetime.now().strftime("%Y-%m-%d")
        
        if data["date"] != today:
            data = {"date": today, "count": 0}
            
        data["count"] += cost
        self._save(data)
        print(f"[Budget] Spent {cost}. Total today: {data['count']}/{self.limit}")

# ----------------------------------------------------
# [Observability] Harvest Report Wrapper
# ----------------------------------------------------
def run_collector(name, fn):
    t0 = time.time()
    report = {'attempted': True, 'ok': False, 'items': 0, 'ms': None, 'error': None}
    try:
        items = fn()  # Expecting list
        report['ok'] = True
        report['items'] = len(items) if items else 0
        return items or [], {name: report}
    except Exception as e:
        report['error'] = f'{type(e).__name__}: {str(e)}'
        return [], {name: report}
    finally:
        report['ms'] = int((time.time() - t0) * 1000)

def harvest_news(rss_fn, search_fn, use_rss=True, use_search=True, min_rss_items=10):
    reports = {}
    rss_items = []
    search_items = []

    if use_rss:
        rss_items, r = run_collector('rss', rss_fn)
        reports.update(r)
    else:
        reports['rss'] = {'attempted': False, 'ok': None, 'items': 0, 'error': None}

    rss_ok = reports.get('rss', {}).get('ok', False)
    rss_count = reports.get('rss', {}).get('items', 0)
    
    should_search = use_search and (not use_rss or (rss_ok and rss_count < min_rss_items) or (use_rss and not rss_ok))

    if should_search:
        print(f'[Harvest] Boosting with Search (RSS count: {rss_count})')
        search_items, r = run_collector('search', search_fn)
        reports.update(r)
    else:
        reports['search'] = {'attempted': False, 'ok': None, 'items': 0, 'ms': 0, 'error': None}

    raw = rss_items + search_items
    seen = set()
    deduped = []
    for it in raw:
        key = it.get('url') or it.get('link') or it.get('title')
        if key in seen:
            continue
        seen.add(key)
        deduped.append(it)

    reports['final'] = {
        'total_raw': len(raw), 
        'deduped': len(deduped),
        'sources': {
            'rss': len(rss_items),
            'search': len(search_items)
        }
    }
    return deduped, reports
