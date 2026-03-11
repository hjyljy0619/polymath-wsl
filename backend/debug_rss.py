import sys
import os
from pathlib import Path

# Add backend to path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))
sys.stdout.reconfigure(encoding='utf-8')

try:
    from polymath.news.rss_collector import RSSCollector
    from polymath.vault_db import vault
    print("[INFO] Imported RSSCollector and vault")
    
    collector = RSSCollector()
    print(f"[INFO] Instantiated: {type(collector)}")
    print(f"[INFO] Attributes: {dir(collector)}")
    
    try:
        # Clear existing KR items to force fresh fetch (for verification)
        with vault._get_conn() as conn:
            conn.execute("DELETE FROM news_items WHERE scope='KR'")
            print("[INFO] Cleared existing KR news items for verification.")

        res = collector.refresh(["KR"], per_query_limit=3)
        print(f"[INFO] Refresh Status: {res}")
        
        # Verify database insertion
        news = vault.get_recent_news(["KR"], limit=5)
        print(f"[INFO] Retrieved {len(news)} items from DB.")
        for item in news:
            ft = item.get("full_text", "")
            status = "HAS_TEXT" if ft and len(ft) > 100 else "NO_TEXT/SHORT"
            if "BLOCKED" in ft: status = "BLOCKED"
            print(f" - [{status}] {item.get('title')[:30]}... ({len(ft)} chars)")
            
    except Exception as e:
        print(f"[ERROR] Refresh Failed: {e}")

except Exception as e:
    print(f"[CRITICAL] Import Failed: {e}")
