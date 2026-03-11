# -*- coding: utf-8 -*-
"""
Data Cache v1.0 (ADD-1)
========================
[ADD-1] 데이터 스냅샷/캐시 계층

목적:
- yfinance 재현성/속도 약점 보완
- (티커×기간) 단위 캐시 + SHA256 해시
- Gate 검증 시 캐시 일관성 체크

사용:
    cache = DataCache()
    df = cache.get_price_data('AAPL', '2020-01-01', '2020-12-31')
    
    # 해시 검증
    is_valid = cache.verify_hash('AAPL', '2020-01-01', '2020-12-31')
"""

import json
import hashlib
from datetime import datetime
from pathlib import Path
from typing import Optional, Dict, Tuple
import pandas as pd

CACHE_DIR = Path('.data_cache')


class DataCache:
    """
    [ADD-1] 데이터 캐시 관리자
    
    (티커×기간) 단위로 가격 데이터를 캐싱하고
    SHA256 해시로 데이터 무결성을 검증합니다.
    """
    
    def __init__(self, cache_dir: str = None):
        self.cache_dir = Path(cache_dir) if cache_dir else CACHE_DIR
        self.cache_dir.mkdir(exist_ok=True)
        
        # 메타데이터 (해시 저장)
        self.meta_path = self.cache_dir / 'cache_meta.json'
        self.meta = self._load_meta()
    
    def _load_meta(self) -> dict:
        """메타데이터 로드"""
        if self.meta_path.exists():
            try:
                with open(self.meta_path, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except (json.JSONDecodeError, IOError):
                pass
        return {'entries': {}, 'created_at': datetime.now().isoformat()}
    
    def _save_meta(self):
        """메타데이터 저장"""
        try:
            with open(self.meta_path, 'w', encoding='utf-8') as f:
                json.dump(self.meta, f, indent=2, ensure_ascii=False)
        except Exception as e:
            print(f"[DataCache] Meta save failed: {e}")
    
    def _cache_key(self, ticker: str, start: str, end: str) -> str:
        """캐시 키 생성"""
        return f"{ticker}_{start}_{end}".replace('-', '').replace('.', '_')
    
    def _compute_hash(self, df: pd.DataFrame) -> str:
        """DataFrame 내용의 SHA256 해시 계산"""
        # CSV 형태로 직렬화 후 해시
        csv_str = df.to_csv(index=True)
        return hashlib.sha256(csv_str.encode()).hexdigest()
    
    def get_price_data(self, ticker: str, start: str, end: str, 
                       force_refresh: bool = False) -> Optional[pd.DataFrame]:
        """
        가격 데이터 조회 (캐시 우선, 없으면 yfinance)
        
        Args:
            ticker: 종목 코드
            start: 시작 날짜 (YYYY-MM-DD)
            end: 종료 날짜 (YYYY-MM-DD)
            force_refresh: True면 캐시 무시하고 새로 조회
            
        Returns:
            pd.DataFrame: 가격 데이터 (OHLCV)
        """
        cache_key = self._cache_key(ticker, start, end)
        cache_file = self.cache_dir / f"{cache_key}.parquet"
        
        # 캐시 확인
        if not force_refresh and cache_file.exists():
            try:
                df = pd.read_parquet(cache_file)
                print(f"[DataCache] HIT: {ticker} ({start} ~ {end})")
                return df
            except Exception as e:
                print(f"[DataCache] Cache read error: {e}")
        
        # yfinance에서 조회
        try:
            import yfinance as yf
            stock = yf.Ticker(ticker)
            df = stock.history(start=start, end=end, auto_adjust=True)
            
            if df.empty:
                print(f"[DataCache] No data for {ticker}")
                return None
            
            # 캐시 저장
            df.to_parquet(cache_file)
            
            # 메타데이터 업데이트
            data_hash = self._compute_hash(df)
            self.meta['entries'][cache_key] = {
                'ticker': ticker,
                'start': start,
                'end': end,
                'hash': data_hash,
                'cached_at': datetime.now().isoformat(),
                'rows': len(df)
            }
            self._save_meta()
            
            print(f"[DataCache] MISS -> Cached: {ticker} ({len(df)} rows)")
            return df
            
        except Exception as e:
            print(f"[DataCache] Fetch failed for {ticker}: {e}")
            return None
    
    def verify_hash(self, ticker: str, start: str, end: str) -> Tuple[bool, str]:
        """
        캐시 데이터 해시 검증
        
        Returns:
            (is_valid, message): 검증 결과
        """
        cache_key = self._cache_key(ticker, start, end)
        cache_file = self.cache_dir / f"{cache_key}.parquet"
        
        if not cache_file.exists():
            return False, "Cache not found"
        
        if cache_key not in self.meta.get('entries', {}):
            return False, "Meta entry not found"
        
        try:
            df = pd.read_parquet(cache_file)
            current_hash = self._compute_hash(df)
            expected_hash = self.meta['entries'][cache_key]['hash']
            
            if current_hash == expected_hash:
                return True, f"Hash verified: {current_hash[:12]}..."
            else:
                return False, f"Hash mismatch! Expected {expected_hash[:12]}, got {current_hash[:12]}"
                
        except Exception as e:
            return False, f"Verification error: {e}"
    
    def get_cache_summary(self) -> dict:
        """캐시 현황 요약"""
        entries = self.meta.get('entries', {})
        
        return {
            'total_entries': len(entries),
            'total_rows': sum(e.get('rows', 0) for e in entries.values()),
            'tickers': len(set(e.get('ticker') for e in entries.values())),
            'cache_dir': str(self.cache_dir)
        }
    
    def clear_cache(self, older_than_days: int = None):
        """
        캐시 정리
        
        Args:
            older_than_days: 지정 시 해당 일수보다 오래된 캐시만 삭제
        """
        if older_than_days is None:
            # 전체 삭제
            for f in self.cache_dir.glob('*.parquet'):
                f.unlink()
            self.meta['entries'] = {}
            self._save_meta()
            print("[DataCache] All cache cleared")
        else:
            # 오래된 것만 삭제
            from datetime import timedelta
            cutoff = datetime.now() - timedelta(days=older_than_days)
            removed = 0
            
            for key, entry in list(self.meta['entries'].items()):
                cached_at = datetime.fromisoformat(entry['cached_at'])
                if cached_at < cutoff:
                    cache_file = self.cache_dir / f"{key}.parquet"
                    if cache_file.exists():
                        cache_file.unlink()
                    del self.meta['entries'][key]
                    removed += 1
            
            self._save_meta()
            print(f"[DataCache] Removed {removed} stale entries (older than {older_than_days} days)")


# === Test ===
if __name__ == "__main__":
    print("=" * 60)
    print("Data Cache v1.0 - Test")
    print("=" * 60)
    
    cache = DataCache()
    
    # 1. 캐시 조회
    print("\n[1] Fetching AAPL data...")
    df = cache.get_price_data('AAPL', '2024-01-01', '2024-06-30')
    if df is not None:
        print(f"   Rows: {len(df)}")
    
    # 2. 해시 검증
    print("\n[2] Verifying hash...")
    valid, msg = cache.verify_hash('AAPL', '2024-01-01', '2024-06-30')
    print(f"   Valid: {valid}, {msg}")
    
    # 3. 캐시 요약
    print("\n[3] Cache summary:")
    summary = cache.get_cache_summary()
    for k, v in summary.items():
        print(f"   {k}: {v}")
    
    print("\n[OK] Data Cache Ready")
