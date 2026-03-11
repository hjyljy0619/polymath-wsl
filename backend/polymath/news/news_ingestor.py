import logging
import random
import time
from typing import Dict, Optional, Tuple, Any, List
from urllib.parse import urlparse

import requests

try:
    import trafilatura
except ImportError:
    trafilatura = None

# Fallback
try:
    from bs4 import BeautifulSoup
except ImportError:
    BeautifulSoup = None

logger = logging.getLogger(__name__)

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.2 Safari/605.1.15",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
]

BLOCKING_INDICATORS = [
    "enable javascript",
    "please enable javascript",
    "access denied",
    "security check",
    "captcha",
    "subscribe to read",
    "paywall",
    "로그인",
    "구독",
    "회원",
    "권한이 없습니다",
    "자바스크립트",
    "쿠키",
]

class NewsIngestor:
    def __init__(self):
        if not trafilatura:
            logger.warning("Trafilatura not installed. Falling back to basic requests+bs4.")

    def fetch_article(self, url: str) -> Dict[str, Optional[str]]:
        """
        Attempts to fetch and extract content from the URL.
        Returns: {
            "full_text": str (cleaned text),
            "raw_content": str (raw html),
            "status": str (ok, error, blocked, empty, low_quality, invalid_url)
        }
        """
        # 1. Resolve Final URL (Google News Support)
        resolved_url = self.resolve_final_url(url)
        
        # 2. Strict URL Pattern Check
        if not self.is_likely_article_url(resolved_url):
            logger.info(f"Skipping non-article URL: {resolved_url}")
            return {
                "full_text": None,
                "raw_content": None,
                "status": "invalid_url"
            }

        # 3. Fetch via Requests (Strict Timeout Controlled)
        # We avoid trafilatura.fetch_url() because it can hang without timeout control.
        res = self._fetch_via_requests(resolved_url)
        
        # If Requests worked, we are good.
        # Note: _fetch_via_requests already prioritizes trafilatura.extract() on the HTML it downloads.
        if res["status"] == "ok":
            return res
            
        # 4. Fallback: Playwright (if installed)
        # Only try this if enabled and requests failed/blocked
        if res["status"] in ["blocked", "low_quality", "http_403", "http_429"]:
             pw_res = self._fetch_via_playwright(resolved_url)
             if pw_res["status"] == "ok":
                 return pw_res
        
        return res

    def resolve_final_url(self, url: str) -> str:
        """Follow redirects to get final URL (essential for Google News)."""
        if "news.google.com" not in url:
            return url
            
        try:
            headers = {"User-Agent": random.choice(USER_AGENTS)}
            resp = requests.head(url, headers=headers, allow_redirects=True, timeout=5)
            # If head fails or doesn't follow, try get(stream=True)
            if resp.status_code == 200:
                return resp.url
            
            # Use fetch to follow (some sites block HEAD)
            resp = requests.get(url, headers=headers, stream=True, timeout=5)
            return resp.url
        except Exception:
            return url

    def is_likely_article_url(self, url: str) -> bool:
        """
        Check if URL looks like an article based on domain patterns.
        Rejects homepages, section lists, and rankings.
        """
        try:
            from urllib.parse import urlparse
            u = urlparse(url)
            host = u.hostname or ""
            path = u.path

            # Naver: n.news.naver.com/mnews/article/{oid}/{aid}
            if "naver.com" in host:
                import re
                if re.search(r"/(mnews/)?article/\d+/\d+", path):
                    return True
                return False

            # Daum: v/{numeric}
            if "daum.net" in host:
                import re
                if re.match(r"^/v/\d+", path):
                    return True
                return False
                
            # Google News (if not resolved, allow -> will be resolved later)
            if "news.google.com" in host:
                return True

            # General: Reject root or very short paths
            if path == "/" or len(path) < 2:
                return False

            return True
        except Exception:
            return False

    def _fetch_via_playwright(self, url: str) -> Dict[str, Optional[str]]:
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            return {"status": "playwright_not_installed", "full_text": None, "raw_content": None}

        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(headless=True)
                context = browser.new_context(
                    user_agent=random.choice(USER_AGENTS)
                )
                page = context.new_page()
                page.goto(url, wait_until="domcontentloaded", timeout=15000)
                page.wait_for_timeout(3000)
                html = page.content()
                browser.close()
                
                text = None
                if trafilatura:
                    text = trafilatura.extract(html)
                
                if not text and BeautifulSoup:
                    soup = BeautifulSoup(html, "html.parser")
                    for s in soup(["script", "style"]): s.extract()
                    text = soup.get_text(separator="\n").strip()

                if self._quality_check(text):
                    return {"status": "ok", "full_text": text, "raw_content": html}
                else:
                    return {"status": "low_quality", "full_text": text, "raw_content": html}

        except Exception as e:
            logger.error(f"Playwright fetch failed: {e}")
            return {"status": "playwright_error", "full_text": None, "raw_content": None}

    def _fetch_via_requests(self, url: str) -> Dict[str, Optional[str]]:
        headers = {
            "User-Agent": random.choice(USER_AGENTS),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.5",
        }
        
        try:
            resp = requests.get(url, headers=headers, timeout=10)
            if resp.status_code != 200:
                return {
                    "full_text": None,
                    "raw_content": None,
                    "status": f"http_{resp.status_code}"
                }
            
            # Limit download size to 10MB to prevent Memory Overflow
            # Use stream=True to check size before downloading full content
            MAX_SIZE = 10 * 1024 * 1024  # 10MB
            
            content_list = []
            downloaded = 0
            
            for chunk in resp.iter_content(chunk_size=8192):
                downloaded += len(chunk)
                content_list.append(chunk)
                if downloaded > MAX_SIZE:
                    logger.warning(f"Download aborted: {url} exceeds 10MB limit.")
                    return {
                        "full_text": None,
                        "raw_content": None,
                        "status": "blocked" # Treat as blocked/skipped
                    }
            
            html = b"".join(content_list).decode("utf-8", errors="replace")
            
            if self._is_blocked(html):
                return {
                    "full_text": None,
                    "raw_content": html,
                    "status": "blocked"
                }

            text = None
            if trafilatura:
                text = trafilatura.extract(html)
            
            if not text and BeautifulSoup:
                soup = BeautifulSoup(html, "html.parser")
                for script in soup(["script", "style", "nav", "footer", "header"]):
                    script.extract()
                text = soup.get_text(separator="\n").strip()
                lines = [line.strip() for line in text.splitlines() if line.strip()]
                text = "\n".join(lines)

            if self._quality_check(text):
                return {
                    "full_text": text,
                    "raw_content": html,
                    "status": "ok"
                }
            else:
                 return {
                    "full_text": text,
                    "raw_content": html,
                    "status": "low_quality"
                }

        except Exception as e:
            logger.error(f"Requests fetch failed for {url}: {e}")
            return {
                "full_text": None,
                "raw_content": None,
                "status": "error"
            }

    def _analyze_quality(self, text: str) -> Dict[str, Any]:
        """
        Detailed quality analysis.
        Strictly rejects Index/Category pages using user-defined thresholds.
        """
        raw = (text or "").strip()
        length = len(raw)
        
        if not raw:
            return {"ok": False, "reason": "empty"}

        lines = [l.strip() for l in raw.splitlines() if l.strip()]
        total_lines = len(lines)
        
        # 1. Short Line Ratio
        short_lines = len([l for l in lines if len(l) < 20])
        short_ratio = short_lines / total_lines if total_lines > 0 else 1.0
        
        # 2. Sentence-like patterns
        sentence_like = 0
        for l in lines:
            if l.endswith((".", "?", "!", "다", "요")): 
                sentence_like += 1
                
        # 3. 'Looks Like Index' Heuristic (User Provided List)
        # (경제정책|음식이야기|오비추어리|마주앉아|여론조사|섹션|카테고리|랭킹|많이 본|이용약관)
        index_keywords = [
            "경제정책", "음식이야기", "오비추어리", "마주앉아", "여론조사",
            "섹션", "카테고리", "랭킹", "많이 본", "이용약관", "전체기사",
            "구독", "로그인", "서비스"
        ]
        keyword_hits = sum(1 for k in index_keywords if k in raw)
        
        # If it has many short lines AND some index keywords => Index Page
        looks_like_index = (short_ratio > 0.25) and (keyword_hits >= 1)
        
        # 4. Blocking / JS Required
        is_blocked = self._is_blocked(raw)

        # RELAXED Criteria (v2.0 Wide Net)
        # len >= 200 (was 500), shortRatio < 0.6 (was 0.45) to allow breaking news listicles
        ok = (
            length >= 200 and
            short_ratio < 0.6 and 
            sentence_like >= 3 and
            not looks_like_index and
            not is_blocked
        )
        
        return {
            "ok": ok,
            "len": length,
            "short_ratio": round(short_ratio, 2),
            "sentence_like": sentence_like,
            "looks_like_index": looks_like_index,
            "blocked": is_blocked
        }

    def _quality_check(self, text: Optional[str]) -> bool:
        if not text:
            return False
        analysis = self._analyze_quality(text)
        if not analysis["ok"]:
            logger.debug(f"Quality Check Failed: {analysis}")
        return analysis["ok"]

    def _is_blocked(self, content: str) -> bool:
        if not content:
            return False
        content_lower = content.lower()
        for indicator in BLOCKING_INDICATORS:
            if indicator in content_lower:
                return True
        return False
