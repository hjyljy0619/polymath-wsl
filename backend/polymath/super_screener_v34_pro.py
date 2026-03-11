# -*- coding: utf-8 -*-
"""
SUPER SCREENER v34 Pro (Modularized)
=====================================
This script is a lightweight entry point that invokes the modularized
ScreenerEngine and its associated components.

Original monolithic script (~4000 lines) has been split into:
1. polymath/screener/processor.py (Deep Processing & Filtering)
2. polymath/screener/engine.py (Orchestration & Reporting)
3. polymath/screener/data_loader.py (Data Loading)

This reduces IDE memory pressure and improves stability.
"""

import os
import sys
sys.stdout.reconfigure(encoding='utf-8')
from pathlib import Path

# [Fix] Force UTF-8 for Windows Console to prevent cp949 errors with emojis
try:
    sys.stdout.reconfigure(encoding='utf-8')
except AttributeError:
    pass # Python < 3.7 or non-standard environment

# Add backend root to path to enable package-style imports
backend_root = str(Path(__file__).parent.parent.absolute())
if backend_root not in sys.path:
    sys.path.insert(0, backend_root)

# Global variables for compatibility (optional, can be moved to config)
OUTPUT_DIR = os.path.join(backend_root, "outputs")
os.makedirs(OUTPUT_DIR, exist_ok=True)

from polymath.screener.engine import ScreenerEngine

def run():
    """Main execution wrapper."""
    try:
        engine = ScreenerEngine()
        engine.run()
    except Exception as e:
        print(f"[FATAL ERROR] Screener execution failed: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    run()
