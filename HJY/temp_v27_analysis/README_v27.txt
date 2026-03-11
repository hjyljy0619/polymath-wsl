v27 Patch — pipeline.py guard fixes (ticker masking + index level matching)

What this fixes
1) [TICKER_REMOVED] false-positives:
   - WATCH / PASS / STALE / GOOD / BAD etc. are now treated as safe status words.
   - Common country/region acronyms (UK/CN/JP/DE/FR/...) and headlines (XI, roman numerals) no longer get masked.
   - Plain all-caps tokens are only masked when local context suggests an actual *financial ticker* usage
     (e.g., inside parentheses, near 'ticker/티커/종목/주식', NASDAQ/NYSE/KOSPI/KOSDAQ, etc.).

2) Index level guard now matches comma-form numbers:
   - 'KOSPI 5,000' / '코스피 5,000' is now caught and replaced using MarketSnapshot (when available).

How to apply
- Unzip and copy the 'backend/' folder into your Polymath Pro project root (overwrite).
- Restart backend.
