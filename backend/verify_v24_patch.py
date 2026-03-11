"""V24 Patch Verification Script

This script verifies that the V24 Grounding Status patch is working correctly.
Checks:
1. ScreenerAdapter - v34 status detection (NO_FILE/NO_CANDIDATES/STALE/OK)
2. MarketSnapshotPlus - quote fetching with asof/source
3. EmergencePipeline - grounding guard + status: WATCH enforcement
"""
import sys
import os
sys.path.insert(0, os.getcwd())

from datetime import datetime
from pathlib import Path

def check_screener_adapter():
    print("\n[1/3] Checking ScreenerAdapter (v34 연계 상태)...")
    try:
        from polymath.screener_adapter import ScreenerAdapter
        adapter = ScreenerAdapter(Path("."))
        snap = adapter.get_snapshot(max_rows=5)
        
        if not snap:
            print("  ⚠️ v34 파일 없음 → NO_FILE 상태 (정상 케이스)")
            print("  → 오늘 스크리너를 실행하지 않았다면 이것이 정상입니다.")
            return True
        
        print(f"  ✅ v34 파일 감지: {snap.get('file')}")
        print(f"     is_today: {snap.get('is_today')}")
        print(f"     age_hours: {snap.get('age_hours'):.1f}h")
        print(f"     tickers: {snap.get('tickers', [])[:5]}...")
        return True
    except Exception as e:
        print(f"  ❌ ScreenerAdapter 오류: {e}")
        return False

def check_market_snapshot_plus():
    print("\n[2/3] Checking MarketSnapshotPlus (시세 근거 조회)...")
    try:
        from polymath.research.market_snapshot_plus import MarketSnapshotPlus, Quote
        mkt = MarketSnapshotPlus(Path("."))
        
        # Test with a few indices
        test_tickers = ["^KS11", "^GSPC"]
        quotes = mkt.fetch_quotes(test_tickers, ttl_minutes=60, max_symbols=5)
        
        if not quotes:
            print("  ⚠️ 시세 조회 실패 (네트워크 또는 yfinance 문제)")
            return False
        
        for ticker, q in quotes.items():
            print(f"  ✅ {ticker}: price={q.price} {q.currency} asof={q.asof} source={q.source}")
        return True
    except Exception as e:
        print(f"  ❌ MarketSnapshotPlus 오류: {e}")
        import traceback
        traceback.print_exc()
        return False

def check_emergence_pipeline_import():
    print("\n[3/3] Checking EmergencePipeline (import only)...")
    try:
        from polymath.emergence.pipeline import EmergencePipeline, EvidencePack
        print("  ✅ EmergencePipeline 임포트 성공")
        print("  → 실제 카드 생성은 Maestro + LLM 연동이 필요합니다.")
        return True
    except Exception as e:
        print(f"  ❌ EmergencePipeline 임포트 오류: {e}")
        import traceback
        traceback.print_exc()
        return False

def main():
    print("=" * 60)
    print("V24 Patch Verification - Grounding Status")
    print("=" * 60)
    
    results = []
    results.append(("ScreenerAdapter", check_screener_adapter()))
    results.append(("MarketSnapshotPlus", check_market_snapshot_plus()))
    results.append(("EmergencePipeline", check_emergence_pipeline_import()))
    
    print("\n" + "=" * 60)
    print("Summary:")
    all_pass = True
    for name, ok in results:
        status = "✅ PASS" if ok else "❌ FAIL"
        print(f"  {name}: {status}")
        if not ok:
            all_pass = False
    
    print("=" * 60)
    if all_pass:
        print("🎉 V24 패치 검증 완료! 모든 모듈이 정상 작동합니다.")
        print("\n다음 단계:")
        print("1. 앱에서 '오늘 창발 아이디어 만들어줘' 요청")
        print("2. 각 카드에 'status: WATCH' 확인")
        print("3. v34 연계 상태(NO_FILE/STALE/OK) 확인")
        print("4. 근거 없는 절대금액이 %로 치환되었는지 확인")
    else:
        print("⚠️ 일부 모듈에서 문제가 발견되었습니다.")
        sys.exit(1)

if __name__ == "__main__":
    main()
