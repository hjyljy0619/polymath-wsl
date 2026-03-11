
from ddgs import DDGS
import json

def debug_search_filters():
    query = "오늘의 주요뉴스 2026-02-06"
    print(f"Querying: {query}")
    
    with DDGS() as ddgs:
        # Mimic the Fallback Logic
        results = list(ddgs.news(query, region='kr-kr', safesearch='off', timelimit='d', max_results=30))
        
        print(f"\nTotal Raw Results: {len(results)}\n")
        
        bad_titles = ["네이버 뉴스", "Daum 뉴스", "Google 뉴스", "연합뉴스", "KBS 뉴스", "뉴스 홈", "통합검색", "메인"]
        
        for i, r in enumerate(results):
            title = r.get('title', '')
            snippet = r.get('body', r.get('snippet', ''))
            url = r.get('href', r.get('url', ''))
            
            print(f"[{i}] Title: '{title}'")
            print(f"    Snippet: '{snippet}'")
            print(f"    URL: '{url}'")
            
            # Simulated Filter Checks
            is_bad_title = any(bt in title for bt in bad_titles)
            print(f"    [Check] bad_titles hit? {is_bad_title}")
            
            is_short = len(snippet) < 20
            is_generic = "제공합니다" in snippet and len(snippet) < 50
            print(f"    [Check] short/generic? {is_short} / {is_generic}")
            print("-" * 40)

if __name__ == "__main__":
    debug_search_filters()
