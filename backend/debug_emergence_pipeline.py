import sys
import os
import json
import time

# Add backend to path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))
sys.stdout.reconfigure(encoding='utf-8')

print("=== Emergence Pipeline Debugger ===")

# 1. Test SearchTool
try:
    print("\n[Step 1] Initializing SearchTool...")
    from polymath.search_tool import SearchTool
    tool = SearchTool()
    
    print("[Step 2] Running fetch_today_news_broad (DuckDuckGo)...")
    start = time.time()
    news = tool.fetch_today_news_broad()
    dur = time.time() - start
    print(f"[Step 2] Done. Fetched {len(news)} items in {dur:.2f}s")
    
    if len(news) > 0:
        print(f"Sample: {news[0]['title']}")
    else:
        print("[WARN] No news items fetched!")

except Exception as e:
    print(f"[FAIL] SearchTool Error: {e}")
    import traceback
    traceback.print_exc()

# 2. Test Builder (LM Studio)
try:
    print("\n[Step 3] Testing Builder (LM Studio) Connection...")
    from polymath.lmstudio_oracle import create_builder_oracle
    
    builder = create_builder_oracle()
    print(f"[Step 3] Builder initialized: {builder.model}")
    
    print("[Step 4] Sending test prompt to Builder...")
    start = time.time()
    res = builder.generate_response("You are a test assistant.", "Say 'Builder OK'")
    dur = time.time() - start
    print(f"[Step 4] Response: {res} (in {dur:.2f}s)")
    
except Exception as e:
    print(f"[FAIL] Builder Error: {e}")
    import traceback
    traceback.print_exc()

# 3. Test Auditor (Ollama)
try:
    print("\n[Step 5] Testing Auditor (Ollama) Connection...")
    from polymath.lmstudio_oracle import create_auditor_oracle
    
    auditor = create_auditor_oracle()
    print(f"[Step 5] Auditor initialized: {auditor.model}")
    
    print("[Step 6] Sending test prompt to Auditor...")
    start = time.time()
    res = auditor.generate_response("You are a test assistant.", "Say 'Auditor OK'")
    dur = time.time() - start
    print(f"[Step 6] Response: {res} (in {dur:.2f}s)")
    
except Exception as e:
    print(f"[FAIL] Auditor Error: {e}")
    import traceback
    traceback.print_exc()

print("\n=== Debug Complete ===")
