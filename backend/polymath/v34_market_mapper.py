# -*- coding: utf-8 -*-
"""
Polymath v34 Market Mapper (V7)
===============================
Logic to identify if a ticker belongs to KR or US market based on pattern.
"""
import re

def map_ticker_to_market(ticker: str) -> str:
    """
    Infers market from ticker string.
    - Numeric (6 digits) -> KR
    - Ends with .KS, .KQ -> KR
    - Alphabetic only -> US
    - Others -> Default US
    """
    if not ticker:
        return "US"
        
    ticker = ticker.upper().strip()
    
    # Check for Korean patterns
    if re.fullmatch(r"\d{6}", ticker):
        return "KR"
    
    if ticker.endswith(".KS") or ticker.endswith(".KQ"):
        return "KR"
        
    # Check for US patterns (Standard alpha)
    if re.fullmatch(r"[A-Z\.]{1,5}", ticker):
        return "US"
        
    # Default fallback
    return "US"

def map_v34_sheet_to_market(sheet_name: str) -> str:
    """Infers market from Screener sheet name."""
    sheet_name = sheet_name.upper()
    if "US" in sheet_name or "미국" in sheet_name:
        return "US"
    if "KR" in sheet_name or "한국" in sheet_name or "코스피" in sheet_name:
        return "KR"
    return "KR" # Default for v34 is often KR in legacy
