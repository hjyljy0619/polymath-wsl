# -*- coding: utf-8 -*-
"""
Trading Calendar Utilities v1.0
================================
[P2-1 Fix] US/KR 거래일 캘린더 및 날짜 정렬 유틸리티

문제:
- US/KR 거래일 불일치 (한국 휴장일에 미국 데이터만 있는 경우 등)
- 각 모듈이 개별적으로 날짜 처리하여 불일치 발생

해결:
- 공통 유틸로 거래일 캘린더 제공
- nearest 보정 로직 통합
"""

from datetime import datetime, timedelta
from typing import Optional, List
import json
from pathlib import Path


class TradingCalendarUtils:
    """
    US/KR 거래일 캘린더 및 정렬 유틸리티
    """
    
    # 알려진 휴장일 (수동 관리 또는 외부 소스에서 로드)
    KR_HOLIDAYS_2024 = [
        '2024-01-01', '2024-02-09', '2024-02-10', '2024-02-11', '2024-02-12',
        '2024-03-01', '2024-05-05', '2024-05-06', '2024-05-15', '2024-06-06',
        '2024-08-15', '2024-09-16', '2024-09-17', '2024-09-18', '2024-10-03',
        '2024-10-09', '2024-12-25',
    ]
    
    US_HOLIDAYS_2024 = [
        '2024-01-01', '2024-01-15', '2024-02-19', '2024-03-29', '2024-05-27',
        '2024-06-19', '2024-07-04', '2024-09-02', '2024-11-28', '2024-12-25',
    ]
    
    def __init__(self, cache_path: str = 'trading_calendar_cache.json'):
        self.cache_path = Path(cache_path)
        self._cache = self._load_cache()
    
    def _load_cache(self) -> dict:
        """캐시 로드"""
        if self.cache_path.exists():
            try:
                with open(self.cache_path, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except:
                pass
        return {'kr_holidays': self.KR_HOLIDAYS_2024, 'us_holidays': self.US_HOLIDAYS_2024}
    
    def _save_cache(self):
        """캐시 저장"""
        try:
            with open(self.cache_path, 'w', encoding='utf-8') as f:
                json.dump(self._cache, f, indent=2)
        except Exception as e:
            print(f"[TradingCalendar] Cache save failed: {e}")
    
    def is_trading_day(self, date: datetime, market: str = 'US') -> bool:
        """
        해당 날짜가 거래일인지 확인
        
        Args:
            date: 확인할 날짜
            market: 'US' 또는 'KR'
            
        Returns:
            bool: 거래일이면 True
        """
        # 주말 체크
        if date.weekday() >= 5:  # 토요일(5), 일요일(6)
            return False
        
        date_str = date.strftime('%Y-%m-%d')
        
        if market.upper() == 'KR':
            holidays = self._cache.get('kr_holidays', self.KR_HOLIDAYS_2024)
        else:
            holidays = self._cache.get('us_holidays', self.US_HOLIDAYS_2024)
        
        return date_str not in holidays
    
    def get_nearest_trading_day(self, date: datetime, market: str = 'US', 
                                direction: str = 'backward') -> datetime:
        """
        가장 가까운 거래일 반환
        
        Args:
            date: 기준 날짜
            market: 'US' 또는 'KR'
            direction: 'backward' (이전), 'forward' (이후), 'nearest' (가장 가까운)
            
        Returns:
            datetime: 가장 가까운 거래일
        """
        if self.is_trading_day(date, market):
            return date
        
        if direction == 'nearest':
            # 앞뒤로 모두 탐색
            backward = self.get_nearest_trading_day(date, market, 'backward')
            forward = self.get_nearest_trading_day(date, market, 'forward')
            
            back_diff = abs((date - backward).days)
            fwd_diff = abs((forward - date).days)
            
            return backward if back_diff <= fwd_diff else forward
        
        delta = timedelta(days=-1 if direction == 'backward' else 1)
        current = date
        max_search = 10  # 최대 10일 탐색
        
        for _ in range(max_search):
            current = current + delta
            if self.is_trading_day(current, market):
                return current
        
        # 찾지 못하면 원래 날짜 반환
        return date
    
    def align_dates_us_kr(self, us_date: datetime, kr_date: datetime) -> tuple:
        """
        US/KR 날짜를 정렬 (둘 다 거래일인 날짜로 맞춤)
        
        Returns:
            (aligned_us_date, aligned_kr_date)
        """
        aligned_us = self.get_nearest_trading_day(us_date, 'US', 'backward')
        aligned_kr = self.get_nearest_trading_day(kr_date, 'KR', 'backward')
        
        return aligned_us, aligned_kr
    
    def get_price_on_trading_day(self, ticker: str, target_date: datetime, 
                                  market: str = 'US') -> tuple:
        """
        특정 거래일의 종가 조회 (정렬된 날짜 기준)
        
        Returns:
            (price, actual_date, is_aligned)
        """
        aligned_date = self.get_nearest_trading_day(target_date, market, 'nearest')
        is_aligned = aligned_date != target_date
        
        try:
            import yfinance as yf
            stock = yf.Ticker(ticker)
            
            start = (aligned_date - timedelta(days=3)).strftime('%Y-%m-%d')
            end = (aligned_date + timedelta(days=1)).strftime('%Y-%m-%d')
            hist = stock.history(start=start, end=end)
            
            if hist.empty:
                return 0.0, aligned_date, is_aligned
            
            # 인덱스 정렬
            hist.index = hist.index.tz_localize(None) if hist.index.tz else hist.index
            
            # 가장 가까운 날짜의 종가
            if len(hist) > 0:
                return float(hist['Close'].iloc[-1]), aligned_date, is_aligned
                
        except Exception as e:
            print(f"[TradingCalendar] Price fetch failed for {ticker}: {e}")
        
        return 0.0, aligned_date, is_aligned
    
    def get_common_trading_days(self, start_date: datetime, end_date: datetime,
                                 markets: List[str] = ['US', 'KR']) -> List[datetime]:
        """
        여러 마켓의 공통 거래일 반환
        
        Args:
            start_date: 시작 날짜
            end_date: 종료 날짜
            markets: 마켓 리스트 ['US', 'KR']
            
        Returns:
            List[datetime]: 공통 거래일 리스트
        """
        common_days = []
        current = start_date
        
        while current <= end_date:
            is_common = all(self.is_trading_day(current, m) for m in markets)
            if is_common:
                common_days.append(current)
            current += timedelta(days=1)
        
        return common_days


# === 싱글톤 인스턴스 ===
TRADING_CALENDAR = TradingCalendarUtils()


# === 편의 함수 ===
def get_aligned_price(ticker: str, date_str: str, market: str = 'US') -> tuple:
    """
    거래일 정렬된 종가 조회 편의 함수
    
    Args:
        ticker: 종목 코드
        date_str: 날짜 문자열 (YYYY-MM-DD)
        market: 'US' 또는 'KR'
        
    Returns:
        (price, actual_date_str, was_aligned)
    """
    target = datetime.strptime(date_str, '%Y-%m-%d')
    price, actual_date, is_aligned = TRADING_CALENDAR.get_price_on_trading_day(
        ticker, target, market
    )
    return price, actual_date.strftime('%Y-%m-%d'), is_aligned


# === 테스트 ===
if __name__ == "__main__":
    print("=" * 60)
    print("Trading Calendar Utilities v1.0 - Test")
    print("=" * 60)
    
    cal = TradingCalendarUtils()
    
    # 1. 거래일 확인
    test_date = datetime(2024, 12, 25)  # 크리스마스
    print(f"\n[1] {test_date.strftime('%Y-%m-%d')} 거래일?")
    print(f"   US: {cal.is_trading_day(test_date, 'US')}")
    print(f"   KR: {cal.is_trading_day(test_date, 'KR')}")
    
    # 2. 가장 가까운 거래일
    nearest = cal.get_nearest_trading_day(test_date, 'US', 'backward')
    print(f"\n[2] 가장 가까운 US 거래일: {nearest.strftime('%Y-%m-%d')}")
    
    print("\n[OK] Trading Calendar Ready")
