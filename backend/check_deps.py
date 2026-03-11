
try:
    import feedparser
    print("feedparser: OK")
except ImportError:
    print("feedparser: MISSING")

try:
    import yfinance
    print("yfinance: OK")
except ImportError:
    print("yfinance: MISSING")
