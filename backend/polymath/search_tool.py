# -*- coding: utf-8 -*-
"""
SearchTool - 웹 검색 도구 (v4.1 - Response Quality)

우선순위:
1. Brave Search API (월 2,000건 무료)
2. DuckDuckGo Fallback (무제한, 무료)
"""

import os
import requests
from typing import List, Dict, Optional, Any


class SearchTool:
    """
    웹 검색 도구 (Brave + DuckDuckGo Fallback)
    
    v4.1 변경사항:
    - Brave Search API 추가 (1순위)
    - DuckDuckGo를 Fallback으로 전환
    - 검색 소스 표시 추가
    """

    def __init__(self):
        # Brave Search API 설정
        self.brave_api_key = os.getenv("BRAVE_API_KEY")
        self.brave_url = "https://api.search.brave.com/res/v1/web/search"
        
        # DuckDuckGo 설정 (Fallback)
        self.ddg_url = "https://html.duckduckgo.com/html/"
        
        self.headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
        }

        # Content/throughput tunables (local PC capability aware)
        self.max_content_chars = int(os.getenv("POLYMATH_NEWS_CONTENT_CHARS", "9000"))
        self.search_fulltext_top = int(os.getenv("POLYMATH_NEWS_SEARCH_FULLTEXT_TOP", "15"))
        self.broad_query_max = int(os.getenv("POLYMATH_NEWS_BROAD_QUERY_MAX", "10"))
        self.broad_per_query_max = int(os.getenv("POLYMATH_NEWS_BROAD_PER_QUERY", "15"))
        self.broad_fulltext_top = int(os.getenv("POLYMATH_NEWS_BROAD_FULLTEXT_TOP", "30"))
        self.fetch_timeout_sec = float(os.getenv("POLYMATH_NEWS_FETCH_TIMEOUT_SEC", "8"))
        
        # 상태 로그
        if self.brave_api_key:
            print("[OK] Brave Search API 활성화")
        else:
            print("[WARN] BRAVE_API_KEY 없음 → DuckDuckGo 사용")

    def search(self, query: str, k: int = 5) -> str:
        """
        웹 검색 수행 (Brave → DuckDuckGo Fallback)

        Args:
            query: 검색 쿼리
            k: 최대 결과 수

        Returns:
            검색 결과 텍스트
        """
        # 1순위: Brave Search API
        if self.brave_api_key:
            result = self._brave_search(query, k)
            if result and "검색 결과가 없습니다" not in result and "오류" not in result:
                return result
            print("[Fallback] Brave 실패 → DuckDuckGo 전환")
        
        # 2순위: DuckDuckGo Fallback
        return self._duckduckgo_search(query, k)

    def _brave_search(self, query: str, k: int = 5) -> Optional[str]:
        """Brave Search API 검색"""
        try:
            headers = {
                'Accept': 'application/json',
                'Accept-Encoding': 'gzip',
                'X-Subscription-Token': self.brave_api_key
            }
            
            params = {
                'q': query,
                'count': k,
                'text_decorations': False,
                'search_lang': 'ko'
            }
            
            response = requests.get(
                self.brave_url,
                headers=headers,
                params=params,
                timeout=10
            )
            
            if response.status_code != 200:
                print(f"[Brave] HTTP {response.status_code}")
                return None
            
            data = response.json()
            web_results = data.get('web', {}).get('results', [])
            
            if not web_results:
                return "검색 결과가 없습니다."
            
            # 포맷팅
            formatted = [f"🔍 **Brave 검색** ({len(web_results)}건) - 쿼리: {query}\n"]
            for i, r in enumerate(web_results[:k], 1):
                title = r.get('title', '제목 없음')
                url = r.get('url', '')
                description = r.get('description', '')[:200]
                
                formatted.append(f"{i}. **{title}**")
                if description:
                    formatted.append(f"   {description}")
                formatted.append(f"   🔗 {url}\n")
            
            return "\n".join(formatted)
            
        except requests.Timeout:
            print("[Brave] 시간 초과")
            return None
        except Exception as e:
            print(f"[Brave] 오류: {e}")
            return None

    def _duckduckgo_search(self, query: str, k: int = 5) -> str:
        """DuckDuckGo 검색 (ddgs 라이브러리 사용)"""
        try:
            from ddgs import DDGS
            import datetime

            # [NEW] '오늘' 관련 쿼리 시 날짜 자동 추가
            is_today_query = "오늘" in query or "today" in query.lower()
            today_str = datetime.date.today().strftime("%Y-%m-%d")
            
            if is_today_query:
                if today_str not in query:
                    query = f"{query} {today_str}"
            
            is_news = "뉴스" in query or "news" in query.lower()
            results = []

            with DDGS() as ddgs:
                if is_news:
                    if is_today_query:
                        # [NEW] 1차 시도: 오늘(d) - 넉넉히 30개 요청
                        ddg_gen = ddgs.news(query, region='kr-kr', safesearch='off', timelimit='d', max_results=30)
                        results_list = list(ddg_gen) if ddg_gen else []
                        
                        # [Fallback] 결과가 3개 미만이면, '지난주(w)'로 넓혀서 다시 검색
                        if len(results_list) < 3:
                            print(f"[Search] '오늘' 결과 부족({len(results_list)}개) -> '지난주'로 확장")
                            ddg_gen_retry = ddgs.news(query, region='kr-kr', safesearch='off', timelimit='w', max_results=30)
                            if ddg_gen_retry:
                                results_list.extend(list(ddg_gen_retry))
                                
                        # 제너레이터 대신 리스트 사용
                        ddg_gen = results_list
                    else:
                        ddg_gen = ddgs.news(query, max_results=k+10)
                else:
                    # 일반 검색
                    ddg_gen = ddgs.text(query, max_results=k)
                    
                if ddg_gen:
                    count = 0
                    for r in ddg_gen:
                        if count >= k:
                            break
                        
                        # [NEW] 일반 포털 메인 페이지 필터링 (정보가 없음)
                        title = r.get('title', '제목 없음')
                        snippet = r.get('body', r.get('snippet', ''))
                        url = r.get('href', r.get('url', ''))
                        
                        # [Filter 1] 제목에 "뉴스 홈", "메인" 등이 포함되면 제외 (Substring Match)
                        # Portal Homepages (Garbage)
                        bad_titles = [
                            "네이버 뉴스", "Daum 뉴스", "다음뉴스", "Google 뉴스", "Google News", "연합뉴스", 
                            "KBS 뉴스", "KBS", "MBC 뉴스", "MBC", "SBS 뉴스", "SBS", "YTN", "JTBC",
                            "MBN", "채널A", "Channel A", "TV조선", "TV Chosun", "한경", "한국경제",
                            "뉴스 홈", "통합검색", "메인", "Top Stories", "실시간 뉴스", "속보",
                            "줌 뉴스", "ZUM", "MSN", "Nate", "네이트"
                        ]
                        if any(bt in title for bt in bad_titles):
                            # [Exception] 제목이 길면(기사일 확률 높음) 살려줌 (단, '뉴스' 같은 짧은 단어 제외)
                            if len(title) < 20: 
                                 continue
                            if "Google 뉴스" in title or "네이버 뉴스" in title: # 이건 무조건 필터
                                 continue

                        # [Filter 1.5] URL이 메인 페이지면 제외
                        # 예: https://m.yna.co.kr, https://news.google.com
                        path_segments = url.split('://')[-1].split('/')
                        # path가 없거나, 길이가 짧은 루트 도메인인 경우 필터링
                        if len(path_segments) <= 1 or (len(path_segments) == 2 and path_segments[1] == ''):
                            continue

                        # [Filter 2] 스니펫이 너무 짧거나 제네릭한 설명이면 제외
                        if len(snippet) < 20: 
                            continue
                        
                        # Generic Descriptions (포털 설명글)
                        generic_phrases = [
                            "전세계 매체로부터", "종합한 최신 뉴스", "뉴스 방송채널", "실시간 속보", "제공합니다",
                            "주요 뉴스와", "방송 프로그램 정보", "Media", "Copyright"
                        ]
                        if any(gp in snippet for gp in generic_phrases):
                            continue
                            
                        if "제공합니다" in snippet and len(snippet) < 50:
                            continue

                        # [Filter 3] 날짜 기반 필터링 (최신 뉴스만 허용)
                        item_date = r.get('date', '')
                        if item_date:
                            # 2025/2026년 데이터 및 상대 시간(ago, Today 등) 허용
                            valid_keywords = ["2026", "2025", "ago", "Just now", "seconds", "minutes", "hours", "Today", "Yesterday"]
                            # 키워드가 하나라도 있으면 통과
                            if not any(k in item_date for k in valid_keywords):
                                continue

                        # [NEW] 상위 N개 결과는 실제 본문 스크랩 시도 (Quality Boost)
                        # 이미 filtering 등을 거친 양질의 결과라고 가정
                        content = snippet
                        if len(results) < self.search_fulltext_top:
                            fetched_text = self._fetch_page_content(url)
                            if fetched_text and len(fetched_text) > 200:
                                content = f"[본문 발췌] {fetched_text[:self.max_content_chars]}\n(..더 길지만 생략됨..)"

                        results.append({
                            'title': title,
                            'url': url,
                            'snippet': content,
                            'date': item_date
                        })
                        count += 1
            
            if not results:
                return "검색 결과가 없습니다."

            # 포맷팅
            mode_str = "뉴스" if is_news else "일반"
            formatted = [f"🔍 **DuckDuckGo {mode_str} 검색** ({len(results)}건) - 쿼리: {query}\n"]
            for i, r in enumerate(results, 1):
                date_str = f" ({r['date']})" if r.get('date') else ""
                formatted.append(f"{i}. **{r['title']}**{date_str}")
                formatted.append(f"   {r['snippet']}")
                formatted.append(f"   🔗 {r['url']}\n")
            
            return "\n".join(formatted)

        except ImportError:
            return "❌ duckduckgo_search 패키지가 필요합니다: pip install duckduckgo_search"
        except Exception as e:
            return f"❌ 검색 실패: {str(e)}"
            
    def _fetch_page_content(self, url: str) -> Optional[str]:
        """URL의 본문 내용을 스크래핑 (BeautifulSoup 이용)"""
        try:
            from bs4 import BeautifulSoup
            
            resp = requests.get(url, headers=self.headers, timeout=self.fetch_timeout_sec)
            if resp.status_code != 200:
                return None
            
            # [Fix] 인코딩 자동 감지 및 강제 설정 (한글 깨짐 방지)
            if resp.encoding is None or resp.encoding == 'ISO-8859-1':
                resp.encoding = 'utf-8'
                
            soup = BeautifulSoup(resp.text, 'html.parser')
            
            # 불필요한 태그 제거
            for tag in soup(['script', 'style', 'nav', 'footer', 'header', 'aside']):
                tag.decompose()
                
            # 본문 추정 (p 태그 위주)
            paragraphs = [p.get_text().strip() for p in soup.find_all('p')]
            full_text = ' '.join([p for p in paragraphs if len(p) > 20]) # 짧은 문장 제외
            
            # [Fallback] P태그로 내용이 부족하면, 전체 텍스트 추출 시도 (nav/footer는 이미 제거됨)
            if len(full_text) < 300:
                full_text = soup.get_text(separator=' ', strip=True)
            
            return full_text if full_text else None
            
        except Exception:
            return None
    
    def fetch_today_news_broad(self) -> List[Dict[str, Any]]:
        """
        [NEW] 투자 파이프라인 전용: 광역 뉴스 수집 (80개+ 목표)
        다양한 섹터(거시/증시/상품/기술/지정학)를 강제로 쿼리하여
        '요약'이 아닌 '창발'이 가능한 데이터 풀을 확보함.
        """
        import datetime

        today_str = datetime.date.today().strftime("%Y-%m-%d")
        
        # 1. 쿼리 다양화 (User Request)
        queries = [
            f"오늘 한국 증시 주요 뉴스 {today_str}",
            f"오늘 미국 증시 마감 뉴스 {today_str}",
            f"미국 국채 금리 10년 오늘 {today_str}",
            f"원달러 환율 오늘 {today_str}",
            f"금 가격 오늘 {today_str}",
            f"은 가격 오늘 {today_str}",
            f"구리 가격 오늘 {today_str}",
            f"반도체 AI 정책 오늘 {today_str}",
            f"지정학 리스크 오늘 {today_str}",
            f"유가 오늘 {today_str}"
        ]
        
        all_results = []
        seen_urls = set()
        
        print(f"[SearchTool] Starting Broad Fetch ({len(queries)} queries)...")

        try:
            from ddgs import DDGS
        except Exception:
            print("[SearchTool] ddgs unavailable. Falling back to RSS/public feeds for broad news.")
            try:
                from tools.news_harvester import NewsHarvester
                harvester = NewsHarvester(
                    queries=queries,
                    per_query=max(8, min(self.broad_per_query_max, 20)),
                    use_search_boost=False,
                    use_broad_boost=False,
                    use_public_rss=True,
                )
                harvester.harvest(keywords=None)
                for n in (harvester.news or [])[: max(self.broad_per_query_max * 4, 24)]:
                    title = str(n.get("title") or "").strip()
                    if not title:
                        continue
                    url = str(n.get("url") or "").strip()
                    if url and url in seen_urls:
                        continue
                    if "네이버 뉴스" in title or "Google 뉴스" in title:
                        continue
                    if url:
                        seen_urls.add(url)
                    snippet = str(n.get("summary") or n.get("content") or "").strip()
                    all_results.append(
                        {
                            "source": str(n.get("source") or n.get("publisher") or "rss"),
                            "title": title,
                            "url": url,
                            "published_at": str(n.get("published") or n.get("published_at") or today_str),
                            "summary": snippet,
                            "content": snippet[: self.max_content_chars],
                        }
                    )
            except Exception as e:
                print(f"[SearchTool] RSS fallback failed: {e}")
            print(f"[SearchTool] Broad Fetch Complete. Total items: {len(all_results)}")
            return all_results

        with DDGS() as ddgs:
            for q in queries[:self.broad_query_max]:
                try:
                    # 쿼리당 N개씩 수집
                    gen = ddgs.news(q, region='kr-kr', safesearch='off', timelimit='d', max_results=self.broad_per_query_max)
                    if not gen:
                        continue

                    count = 0
                    for r in gen:
                        url = r.get('href', r.get('url', ''))
                        if url in seen_urls:
                            continue

                        # 필터링 (기존 로직 재사용)
                        title = r.get('title', '')
                        if "네이버 뉴스" in title or "Google 뉴스" in title:
                            continue

                        seen_urls.add(url)

                        # 본문 스니펫 확보 + 일부는 실제 본문 확장
                        snippet = r.get('body', r.get('snippet', ''))
                        content = snippet
                        if len(all_results) < self.broad_fulltext_top and url:
                            fetched_text = self._fetch_page_content(url)
                            if fetched_text and len(fetched_text) > 200:
                                content = fetched_text[:self.max_content_chars]

                        all_results.append({
                            "source": r.get('source', 'Web'),
                            "title": title,
                            "url": url,
                            "published_at": r.get('date', today_str),
                            "summary": snippet,
                            "content": content
                        })
                        count += 1
                        if count >= self.broad_per_query_max:
                            break

                except Exception as e:
                    print(f"[SearchTool] Query failed '{q}': {e}")

        print(f"[SearchTool] Broad Fetch Complete. Total items: {len(all_results)}")
        return all_results

    def is_brave_available(self) -> bool:
        """Brave API 사용 가능 여부"""
        return bool(self.brave_api_key)


# 테스트
if __name__ == "__main__":
    from dotenv import load_dotenv
    load_dotenv()
    
    tool = SearchTool()
    print("=" * 50)
    print("SearchTool 테스트")
    print("=" * 50)
    
    result = tool.search("Python 2026 news", k=3)
    print(result)


def search_news_digest(query: str = None, regions: List[str] = None) -> str:
    """Return a grounded global news digest (RSS-based). No API keys required."""
    try:
        from polymath.news.news_pipeline import build_global_digest
        digest, _meta = build_global_digest(query=query, regions=regions)
        return digest
    except Exception as e:
        return f"뉴스 digest 생성 실패: {e}"
