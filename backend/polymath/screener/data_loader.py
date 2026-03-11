# -*- coding: utf-8 -*-
"""
Data Loader v34
===============
벤치마크 및 섹터 ETF를 한 번에 로드하는 전용 모듈.
API 호출을 최소화하여 성능 향상.

Usage:
    from data_loader_v34 import MarketDataLoader
    
    loader = MarketDataLoader()
    loader.load_all()
    
    spy_data = loader.get_benchmark('SPY')
    xlk_data = loader.get_sector_etf('Technology')
"""

import pandas as pd
import yfinance as yf
from datetime import datetime, timedelta


class MarketDataLoader:
    """
    시장 데이터 중앙 관리자.
    한 번 로드 후 캐싱하여 반복 API 호출 방지.
    """
    
    # 섹터 → ETF 매핑
    SECTOR_ETF_MAP = {
        'Technology': 'XLK',
        'Healthcare': 'XLV',
        'Financial Services': 'XLF',
        'Financials': 'XLF',  # yfinance 섹터명 변형 대응
        'Consumer Cyclical': 'XLY',
        'Consumer Discretionary': 'XLY',
        'Communication Services': 'XLC',
        'Industrials': 'XLI',
        'Consumer Defensive': 'XLP',
        'Consumer Staples': 'XLP',
        'Energy': 'XLE',
        'Utilities': 'XLU',
        'Real Estate': 'XLRE',
        'Basic Materials': 'XLB',
        'Materials': 'XLB'
    }
    
    # 벤치마크 티커
    BENCHMARKS = {
        'SPY': 'SPY',       # S&P 500 ETF
        'KOSPI': '^KS11',   # KOSPI Index
        'VIX': '^VIX'       # Volatility Index
    }
    
    def __init__(self):
        self.benchmarks = {}      # {name: DataFrame}
        self.sector_etfs = {}     # {sector_name: DataFrame}
        self.vix_level = 20.0     # Current VIX
        self.is_loaded = False
        self.load_timestamp = None
        
    def load_all(self, period='3mo'):
        """
        모든 벤치마크 및 섹터 ETF 로드.
        
        Args:
            period: 데이터 기간 (default: 3mo)
        """
        print("\n[DataLoader] 시장 데이터 로딩 중...")
        
        # 1. 벤치마크 로드
        for name, ticker in self.BENCHMARKS.items():
            try:
                df = yf.download(ticker, period=period, progress=False, auto_adjust=True)
                if isinstance(df.columns, pd.MultiIndex):
                    df.columns = df.columns.get_level_values(0)
                if len(df) > 0:
                    self.benchmarks[name] = df
                    print(f"  ✓ {name} ({ticker}): {len(df)} rows")
            except Exception as e:
                print(f"  ✗ {name} ({ticker}): {e}")
        
        # 2. VIX 현재 레벨 저장
        if 'VIX' in self.benchmarks and len(self.benchmarks['VIX']) > 0:
            self.vix_level = float(self.benchmarks['VIX']['Close'].iloc[-1])
            print(f"  → VIX Level: {self.vix_level:.1f}")
        
        # 3. 섹터 ETF 로드 (고유 ETF만)
        unique_etfs = set(self.SECTOR_ETF_MAP.values())
        etf_data = {}
        
        for etf in unique_etfs:
            try:
                df = yf.download(etf, period=period, progress=False, auto_adjust=True)
                if isinstance(df.columns, pd.MultiIndex):
                    df.columns = df.columns.get_level_values(0)
                if len(df) > 0:
                    etf_data[etf] = df
            except:
                pass
        
        # 4. 섹터명으로 매핑
        for sector, etf in self.SECTOR_ETF_MAP.items():
            if etf in etf_data:
                self.sector_etfs[sector] = etf_data[etf]
        
        print(f"  ✓ Sector ETFs: {len(etf_data)}/11 loaded")
        
        # 5. 1년 데이터도 로드 (장기 분석용)
        for name in ['SPY', 'KOSPI']:
            ticker = self.BENCHMARKS.get(name)
            if ticker:
                try:
                    df = yf.download(ticker, period='1y', progress=False, auto_adjust=True)
                    if isinstance(df.columns, pd.MultiIndex):
                        df.columns = df.columns.get_level_values(0)
                    if len(df) > 0:
                        self.benchmarks[f'{name}_1y'] = df
                except:
                    pass
        
        self.is_loaded = True
        self.load_timestamp = datetime.now()
        print(f"[DataLoader] 로딩 완료: {self.load_timestamp.strftime('%H:%M:%S')}")
        
    def get_benchmark(self, name):
        """
        벤치마크 데이터 반환.
        
        Args:
            name: 'SPY', 'KOSPI', 'VIX', 'SPY_1y', 'KOSPI_1y'
            
        Returns:
            DataFrame or None
        """
        return self.benchmarks.get(name)
    
    def get_sector_etf(self, sector_name):
        """
        섹터 ETF 데이터 반환.
        
        Args:
            sector_name: yfinance 섹터명 (예: 'Technology')
            
        Returns:
            DataFrame or None
        """
        return self.sector_etfs.get(sector_name)
    
    def get_sector_return(self, sector_name, days=20):
        """
        섹터 수익률 계산.
        
        Args:
            sector_name: 섹터명
            days: 기간 (default: 20)
            
        Returns:
            float: 수익률 (예: 0.05 = 5%)
        """
        df = self.get_sector_etf(sector_name)
        if df is None or len(df) < days:
            return 0.0
        
        try:
            ret = (df['Close'].iloc[-1] / df['Close'].iloc[-days]) - 1.0
            return float(ret)
        except:
            return 0.0
    
    def get_vix(self):
        """현재 VIX 레벨 반환."""
        return self.vix_level
    
    def get_context(self):
        """
        super_screener에 전달할 context 딕셔너리 생성.
        """
        return {
            'bench_us': self.get_benchmark('SPY'),
            'bench_kr': self.get_benchmark('KOSPI'),
            'bench_us_1y': self.get_benchmark('SPY_1y'),
            'bench_kr_1y': self.get_benchmark('KOSPI_1y'),
            'vix_level': self.vix_level,
            'sector_etfs': self.sector_etfs,
            'data_loader': self  # 필요시 직접 접근
        }


# 싱글톤 인스턴스 (선택적 사용)
_loader_instance = None

def get_loader():
    """싱글톤 데이터 로더 반환."""
    global _loader_instance
    if _loader_instance is None:
        _loader_instance = MarketDataLoader()
        _loader_instance.load_all()
    return _loader_instance


if __name__ == "__main__":
    # 테스트
    print("=" * 50)
    print("Data Loader v34 - Test")
    print("=" * 50)
    
    loader = MarketDataLoader()
    loader.load_all()
    
    print(f"\nVIX: {loader.get_vix():.1f}")
    
    spy = loader.get_benchmark('SPY')
    if spy is not None:
        print(f"SPY Last Close: ${spy['Close'].iloc[-1]:.2f}")
    
    tech_ret = loader.get_sector_return('Technology', 20)
    print(f"Technology 20d Return: {tech_ret*100:.1f}%")
