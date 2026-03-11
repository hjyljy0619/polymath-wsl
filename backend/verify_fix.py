
import sys
import os

# Set up paths
sys.path.append(os.getcwd())

try:
    from polymath.search_tool import SearchTool
    print("Initializing SearchTool...")
    tool = SearchTool()
    print("Fetching news...")
    results = tool.fetch_today_news_broad()
    print(f"Success! Found {len(results)} news items.")
    if len(results) > 0:
        print(f"Sample: {results[0]['title']} ({results[0].get('date', 'No Date')})")
except Exception as e:
    print(f"Error: {e}")
