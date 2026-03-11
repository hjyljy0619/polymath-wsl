
import sys
import json
from pathlib import Path

# Fix import path to allow importing polymath package
sys.path.insert(0, str(Path(__file__).parent))
sys.stdout.reconfigure(encoding='utf-8')

try:
    from polymath.search_tool import SearchTool
    
    print("Initializing SearchTool...")
    tool = SearchTool()
    
    query = "오늘의 한국 주요 뉴스"
    print(f"\nSearching for: {query}")
    
    # We want to see the RAW results if possible, but the tool returns a string.
    # Let's peek at the internal method or just print the formatted output.
    result = tool.search(query, k=5)
    
    print("\n=== Search Result Output ===")
    print(result)
    print("============================")

except Exception as e:
    print(f"\n❌ Error: {e}")
    import traceback
    traceback.print_exc()
