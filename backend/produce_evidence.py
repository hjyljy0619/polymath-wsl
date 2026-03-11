import sys
import os
import io
import json
import sqlite3
from polymath.vault_db import vault
from polymath.news.rss_collector import RSSCollector

# Reconfigure stdout for utf-8
sys.stdout.reconfigure(encoding='utf-8')

def run_verification():
    print("=== Filter Verification Started ===")
    
    # 1. Clear DB
    print("[Action] Clearing News DB...")
    with vault._get_conn() as conn:
        conn.execute("DELETE FROM news_items")
        conn.commit()

    # 2. Run Collection with Log Capture
    print("[Action] Running RSS Collection (Live)...")
    
    # Redirect stdout to capture logs from Ingestor/Collector
    capture = io.StringIO()
    original_stdout = sys.stdout
    sys.stdout = capture
    
    try:
        collector = RSSCollector()
        # Fetch enough to trigger filters (3 queries * 5 fetch limit = 15 max)
        collector.refresh(["KR"], per_query_limit=10) 
    except Exception as e:
        sys.stdout = original_stdout
        print(f"[Error] Collection failed: {e}")
        return
    finally:
        sys.stdout = original_stdout
        
    logs = capture.getvalue()
    
    # 3. Analyze Logs
    fetched = logs.count("[Ingest] Fetching")
    url_invalid = logs.count("Failed: invalid_url")
    quality_fail = logs.count("Failed: low_quality")
    blocked = logs.count("Failed: blocked") # In case we changed collector, or if it logs blocked
    
    # RSSCollector currently logic:
    # if status == blocked -> saves [BLOCKED]...
    # if status == low_quality -> prints Failed: low_quality
    # if status == invalid_url -> prints Failed: invalid_url
    
    # 4. Get DB Items
    items = vault.get_recent_news(scopes=["KR"], limit=50) # Get more to find valid ones
    db_count = len(items)
    
    valid_items = [i for i in items if len(i.get("full_text", "") or "") > 500]
    stored_blocked_or_empty = db_count - len(valid_items)
    
    print("\n[NEWS REPORT]")
    print(f"fetched_attempts={fetched}  url_ok={fetched - url_invalid}")
    print(f"kiosk_stored={db_count} (Total in DB)")
    print(f"valid_full_text={len(valid_items)} (Ready for RAG)")
    print(f"skipped/empty_text={stored_blocked_or_empty} (Filtered by Quality Gate)")
    
    print("\n[Top VALID Articles (RAG Ready)]")
    if not valid_items:
        print("   (No valid articles found! Check network or thresholds)")
        
    for i, item in enumerate(valid_items[:5]):
        ft = item.get("full_text", "")
        title = item['title'][:30].replace("\n", "")
        print(f"{i+1}) title={title}... len={len(ft)}")
        
        lines = [l.strip() for l in ft.splitlines() if l.strip()]
        short = len([l for l in lines if len(l) < 20])
        total = len(lines) or 1
        ratio = short/total
        
        print(f"   url={item['link'][:60]}...")
        print(f"   stats: shortRatio={ratio:.2f} lines={total} sentenceLike={sum(1 for l in lines if l.endswith(('다.', '요.', '.', '?', '!')))}")

    print("\n=== End Report ===")

if __name__ == "__main__":
    run_verification()
