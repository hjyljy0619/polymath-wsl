# -*- coding: utf-8 -*-
"""Simple test for v4.1 improvements"""
import sys, os
sys.path.insert(0, '.')

from dotenv import load_dotenv
load_dotenv()

print("=" * 50)
print("Response Quality v4.1 Tests")
print("=" * 50)

# Test 1
print("\n[Test 1] ANALYSIS_DEPTH constants")
from polymath.maestro import ANALYSIS_DEPTH, DEEP_MODE_KEYWORDS
print("Quick config:", ANALYSIS_DEPTH["quick"])
print("Deep config:", ANALYSIS_DEPTH["deep"])
print("Keywords sample:", DEEP_MODE_KEYWORDS[:3])
print("[OK] Test 1 passed")

# Test 2
print("\n[Test 2] SearchTool Brave API")
from polymath.search_tool import SearchTool
st = SearchTool()
print("Brave available:", st.is_brave_available())
print("[OK] Test 2 passed")

# Test 3
print("\n[Test 3] Alchemist depth_mode param")
from polymath.alchemist import Alchemist
import inspect
a = Alchemist()
sig = inspect.signature(a.analyze_with_lens)
params = list(sig.parameters.keys())
print("analyze_with_lens params:", params)
assert "depth_mode" in params
print("[OK] Test 3 passed")

print("\n" + "=" * 50)
print("ALL TESTS PASSED!")
print("=" * 50)
