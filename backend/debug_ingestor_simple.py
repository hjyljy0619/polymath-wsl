
import sys
import os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from polymath.news.news_ingestor import NewsIngestor

def test_ingestor():
    ingestor = NewsIngestor()
    # Use a known stable URL (English to avoid encoding confusion for now, or a major KR site)
    url = "https://www.bbc.com/news/articles/c98y0800000o" # Example article
    # Or a generic one if that 404s
    url_kr = "https://n.news.naver.com/mnews/article/001/0015159784" # Sample Naver News
    
    print(f"Testing fetch: {url_kr}")
    res = ingestor.fetch_article(url_kr)
    
    print(f"Status: {res['status']}")
    text = res.get('full_text', '')
    print(f"Text Length: {len(text) if text else 0}")
    print(f"Snippet: {text[:100] if text else 'None'}")
    
    if res['status'] != 'ok':
        print(f"Raw Content Preview: {str(res.get('raw_content'))[:200]}")

if __name__ == "__main__":
    test_ingestor()
