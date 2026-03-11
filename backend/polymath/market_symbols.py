# -*- coding: utf-8 -*-
"""
Polymath Market Symbols (V7)
============================
Defines the mapping of tickers for KR and US markets across asset classes.
"""

MARKET_SYMBOLS = {
    "KR": {
        "INDICES": {
            "KOSPI": "^KS11",
            "KOSDAQ": "^KQ11"
        },
        "EXCHANGE_RATES": {
            "USD/KRW": "USDKRW=X"
        }
    },
    "US": {
        "INDICES": {
            "S&P 500": "^GSPC",
            "NASDAQ": "^IXIC",
            "DOW": "^DJI",
            "RUSSELL 2000": "^RUT",
            "VIX": "^VIX"
        },
        "ETFS": {
            "SPY": "SPY",      # S&P 500
            "QQQ": "QQQ",      # NASDAQ 100
            "IWM": "IWM",      # Russell 2000
            "SOXX": "SOXX",    # Semi-conductors
            "ARKK": "ARKK"     # Innovation
        },
        "BONDS": {
            "TLT": "TLT",      # 20Y+ Treasury
            "IEF": "IEF",      # 7-10Y Treasury
            "HYG": "HYG",      # High Yield Corporate
            "LQD": "LQD"       # Investment Grade Corp
        },
        "COMMODITIES": {
            "GOLD": "GC=F",
            "SILVER": "SI=F",
            "OIL": "CL=F"
        },
        "FX": {
            "DXY": "DX-Y.NYB"  # US Dollar Index
        }
    }
}
