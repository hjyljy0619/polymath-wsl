
import sys
import os
import requests
from collections import Counter

# Add backend to path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from polymath.vault_db import vault
from polymath.news.news_ingestor import NewsIngestor

def check_db_stats():
    print("=== (A) DB Stats by Scope ===")
    try:
        # Get all recent items (limit fairly high to see distribution)
        # using a direct query for speed/stats
        with vault._get_conn() as conn:
            rows = conn.execute("SELECT scope, full_text, raw_content, link FROM news_items ORDER BY id DESC LIMIT 200").fetchall()
        
        if not rows:
            print("No items found in 'news_items' table.")
            return

        scope_counts = Counter()
        text_lens = []
        zero_len_count = 0
        short_len_count = 0 # < 800
        
        for r in rows:
            scope = r[0]
            ft = r[1] or ""
            scope_counts[scope] += 1
            l = len(ft)
            text_lens.append(l)
            if l == 0:
                zero_len_count += 1
            if l < 800:
                short_len_count += 1
                
        for s, c in scope_counts.items():
            print(f"- {s}: {c} items")
            
        print(f"\nTotal Items Checked: {len(rows)}")
        print(f"Items with 0 text: {zero_len_count}")
        print(f"Items with < 800 chars (Failed/Short): {short_len_count}")
        
    except Exception as e:
        print(f"DB Check Failed: {e}")

def check_fetch_diagnostics():
    print("\n=== (B) & (C) Fetch Diagnostics (Live Test) ===")
    ingestor = NewsIngestor()
    
    # Test targets (mix of easy/hard)
    targets = [
        ("Naver (Direct)", "https://n.news.naver.com/mnews/article/001/0015159784"),
        ("Google RSS Redir", "https://news.google.com/rss/articles/CBMiVkFVX3lxT..."), # Broken link intentionally to check 404/fail
        ("BBC (English)", "https://www.bbc.com/news/articles/c98y0800000o"),
    ]
    
    for name, url in targets:
        print(f"\nTarget: {name}")
        try:
            head = requests.head(url, timeout=5, allow_redirects=True)
            print(f" - Status: {head.status_code}")
            print(f" - Final URL: {head.url}")
            print(f" - Content-Type: {head.headers.get('Content-Type')}")
            
            # Full Ingest Test
            res = ingestor.fetch_article(url)
            ft = res.get("full_text", "") or ""
            print(f" - Extraction Status: {res['status']}")
            print(f" - Extracted Length: {len(ft)}")
            if len(ft) < 800:
                print("   -> [FAIL] Length < 800")
            else:
                print("   -> [PASS] Length >= 800")
                
        except Exception as e:
            print(f" - Request Failed: {e}")

if __name__ == "__main__":
    check_db_stats()
    check_fetch_diagnostics()
