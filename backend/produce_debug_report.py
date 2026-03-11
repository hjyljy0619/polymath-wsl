import sys
import os
import json
import logging
from urllib.parse import urlparse

# Setup Logger to capture details
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("debug_pipeline")

from polymath.news.rss_collector import _google_news_rss, _fetch, _parse
from polymath.news.news_ingestor import NewsIngestor
import api.rag as rag_module

# Reconfigure stdout for utf-8
import io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

def run_debug_pipeline():
    print("[NEWS_PIPELINE_DEBUG]")
    
    # 1. Fetch Raw RSS Items
    # limit to small number for debug
    queries = ["반도체 수출", "경제정책"] 
    query = " OR ".join(queries)
    url = _google_news_rss(query, "ko", "KR", "KR:ko")
    
    xml = _fetch(url)
    raw_items = _parse(xml or "")
    
    print(f"raw_items={len(raw_items)}")
    
    # 2. Process Items
    ingestor = NewsIngestor()
    
    cnt_after_url_gate = 0
    cnt_after_extract = 0
    cnt_after_quality_gate = 0
    
    processed_items = []
    
    print("\n[Processing Details]")
    for i, item in enumerate(raw_items[:5]): # Only check first 5 for detailed log
        link = item['link']
        title = item['title']
        
        # A) URL Gate
        resolved = ingestor.resolve_final_url(link)
        is_article_url = ingestor.is_likely_article_url(resolved)
        
        if not is_article_url:
            print(f"X [URL_FAIL] {resolved}")
            continue
        
        cnt_after_url_gate += 1
        
        # B) Extract
        # We use fetch_article which calls quality check internally, 
        # but to debug steps we might want to peek. 
        # But fetch_article is the integrated pipeline. Let's use it.
        
        res = ingestor.fetch_article(link) # This resolves again, but that's fine.
        
        extracted_len = 0
        quality_ok = False
        
        if res["full_text"]:
            extracted_len = len(res["full_text"])
            cnt_after_extract += 1
            # If status is "ok", it passed quality.
            if res["status"] == "ok":
                quality_ok = True
                cnt_after_quality_gate += 1
                processed_items.append({
                    "title": title,
                    "url": resolved,
                    "text": res["full_text"],
                    "quality": ingestor._analyze_quality(res["full_text"]) # Re-run to show stats
                })
        
        status_icon = "O" if quality_ok else "X"
        fail_reason = res["status"] if not quality_ok else "PASS"
        print(f"{status_icon} [{fail_reason}] {title[:30]}... (len={extracted_len})")

    # Estimate totals for the whole batch (extrapolate or just report what we processed)
    # Since we only looped 5, the counts are for 5. 
    # To be useful, let's process ALL raw items (limit 15)
    
    # Reset counts and do real loop
    pass

def run_real_stats():
    # Real run on top 10 items
    queries = ["반도체", "인공지능"] 
    query = " OR ".join(queries)
    url = _google_news_rss(query, "ko", "KR", "KR:ko")
    xml = _fetch(url)
    raw_items = _parse(xml or "")[:10] # Process top 10
    
    ingestor = NewsIngestor()
    
    after_url_gate = 0
    after_extract = 0
    after_quality_gate = 0
    
    valid_articles = []
    
    print(f"[NEWS_PIPELINE_DEBUG]")
    print(f"raw_items={len(raw_items)}")
    
    for item in raw_items:
        link = item['link']
        
        # 1. URL Gate
        resolved = ingestor.resolve_final_url(link)
        if ingestor.is_likely_article_url(resolved):
            after_url_gate += 1
            
            # 2. Extract & Quality (via fetch_article)
            res = ingestor.fetch_article(link)
            
            if res["full_text"] and len(res["full_text"]) > 0:
                after_extract += 1
            
            if res["status"] == "ok":
                after_quality_gate += 1
                valid_articles.append({
                    "title": item["title"],
                    "final_url": resolved,
                    "text": res["full_text"],
                    "stats": ingestor._analyze_quality(res["full_text"])
                })
    
    print(f"after_url_gate={after_url_gate}")
    print(f"after_extract={after_extract}")
    print(f"after_quality_gate={after_quality_gate}")
    
    print("\nUSED ARTICLES (top 3):")
    for i, art in enumerate(valid_articles[:3]):
        stats = art["stats"]
        print(f"{i+1}) title={art['title']}")
        print(f"   final_url={art['final_url']}")
        print(f"   len={stats['len']}")
        print(f"   shortRatio={stats['short_ratio']}")
        print(f"   sentenceLike={stats['sentence_like']}")
        print(f"   head={art['text'][:200].replace(chr(10), ' ')}...")
        print("")
        
    # Simulate LLM Prompt Input
    # Construct strictly valid text block
    articles_passed_to_llm = len(valid_articles)
    total_chars_passed_to_llm = sum(len(a["text"]) for a in valid_articles)
    
    print("-" * 60)
    print("PROMPT_INPUT_SUMMARY (New Protocol):")
    print(f"- articles_passed_to_llm = {articles_passed_to_llm}")
    print(f"- total_chars_passed_to_llm = {total_chars_passed_to_llm}")
    
    print("<NEWS_ARTICLES>")
    for i, art in enumerate(valid_articles):
        print(f"[{i+1}] {art['title']}")
        print(f"URL: {art['final_url']}")
        print(f"TEXT:\n{art['text'][:200].replace(chr(10), ' ')} ... (truncated)")
        print("")
    print("</NEWS_ARTICLES>")

if __name__ == "__main__":
    run_real_stats()
