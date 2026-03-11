"""
V36 Adaptive Filters Module
============================
Contains 4 adaptive improvements for production screener:
1. Adaptive Vol Cap (VIX-based)
2. Momentum Decay Exit (20d momentum check)
3. Dynamic Satellite Allocation (regime-based)
4. Sector Leadership Tracking
"""

import pandas as pd
import numpy as np
import yfinance as yf
from datetime import datetime, timedelta

class V36AdaptiveFilters:
    """
    Encapsulates V36 adaptive logic for use in super_screener_v34_pro.py
    """
    
    def __init__(self, config):
        """
        Initialize with v36_adaptive section from deployment_config.json
        
        Args:
            config: Dictionary containing v36_adaptive settings
        """
        self.config = config.get('v36_adaptive', {})
        self.vol_cap_cfg = self.config.get('adaptive_vol_cap', {})
        self.mom_decay_cfg = self.config.get('momentum_decay_exit', {})
        self.satellite_cfg = self.config.get('dynamic_satellite', {})
        self.sector_cfg = self.config.get('sector_leadership', {})
        
        # State tracking
        self._cached_vix = None
        self._cached_regime = None
        self._cached_leading_sector = None
        self._cache_date = None
        
    def refresh_market_state(self, data_loader=None):
        """
        Refresh VIX, regime, and leading sector from market data.
        Should be called once per screening run.
        
        Args:
            data_loader: MarketDataLoader instance (optional)
        """
        today = datetime.now().date()
        
        # Only refresh once per day
        if self._cache_date == today:
            return
        
        # 1. Get VIX
        try:
            vix_data = yf.download('^VIX', period='5d', progress=False, auto_adjust=True)
            if len(vix_data) > 0:
                self._cached_vix = float(vix_data['Close'].iloc[-1])
            else:
                self._cached_vix = 20.0
        except:
            self._cached_vix = 20.0
        
        # 2. Determine Regime
        try:
            spy_data = yf.download('SPY', period='1y', progress=False, auto_adjust=True)
            if len(spy_data) > 200:
                price = spy_data['Close'].iloc[-1]
                ma50 = spy_data['Close'].rolling(50).mean().iloc[-1]
                ma200 = spy_data['Close'].rolling(200).mean().iloc[-1]
                
                if price > ma50 and ma50 > ma200:
                    self._cached_regime = 'bull'
                elif price < ma200:
                    self._cached_regime = 'bear'
                else:
                    self._cached_regime = 'neutral'
            else:
                self._cached_regime = 'neutral'
        except:
            self._cached_regime = 'neutral'
        
        # 3. Find Leading Sector
        self._cached_leading_sector = self._calculate_leading_sector()
        
        self._cache_date = today
        
        print(f"[V36] Market State: VIX={self._cached_vix:.1f}, Regime={self._cached_regime}, LeadingSector={self._cached_leading_sector}")
    
    def _calculate_leading_sector(self):
        """Determine which sector is leading by ETF performance"""
        sector_etfs = {
            'Tech': 'XLK',
            'Health': 'XLV', 
            'Finance': 'XLF',
            'Energy': 'XLE',
            'Staples': 'XLP',
            'Industrial': 'XLI',
            'Utility': 'XLU',
            'Materials': 'XLB'
        }
        
        try:
            tickers = list(sector_etfs.values())
            data = yf.download(tickers, period='3mo', progress=False, auto_adjust=True)
            
            if isinstance(data.columns, pd.MultiIndex):
                closes = data['Close']
            else:
                closes = data
            
            # Calculate 60d returns for each sector
            sector_returns = {}
            for sector, etf in sector_etfs.items():
                if etf in closes.columns:
                    series = closes[etf].dropna()
                    if len(series) >= 60:
                        ret = (series.iloc[-1] / series.iloc[-60]) - 1
                        sector_returns[sector] = ret
            
            if sector_returns:
                return max(sector_returns, key=sector_returns.get)
            return 'Tech'  # Default
        except:
            return 'Tech'  # Default
    
    # ============================================
    # 1. Adaptive Vol Cap
    # ============================================
    def get_vol_cap(self):
        """
        Returns current volatility cap based on VIX level.
        Low VIX (<18) = relaxed cap (55%)
        High VIX (>=18) = strict cap (40%)
        """
        if not self.vol_cap_cfg.get('enabled', False):
            return 1.0  # No cap
        
        vix = self._cached_vix or 20.0
        threshold = self.vol_cap_cfg.get('vix_threshold', 18)
        
        if vix < threshold:
            return self.vol_cap_cfg.get('relaxed_cap', 0.55)
        else:
            return self.vol_cap_cfg.get('base_cap', 0.40)
    
    def check_vol_cap(self, ticker_vol):
        """
        Check if stock passes volatility cap.
        
        Args:
            ticker_vol: Annualized volatility of the stock (float, e.g., 0.45)
            
        Returns:
            tuple: (passes: bool, message: str)
        """
        cap = self.get_vol_cap()
        
        if ticker_vol > cap:
            return False, f"[V36] Vol={ticker_vol*100:.0f}% > Cap={cap*100:.0f}%"
        return True, ""
    
    # ============================================
    # 2. Momentum Decay Exit
    # ============================================
    def get_momentum_decay_multiplier(self, mom_20d):
        """
        Returns weight multiplier based on 20d momentum.
        If 20d momentum is negative, reduce weight.
        
        Args:
            mom_20d: 20-day momentum (float, e.g., -0.05)
            
        Returns:
            float: Multiplier (0.5 to 1.0)
        """
        if not self.mom_decay_cfg.get('enabled', False):
            return 1.0
        
        threshold = self.mom_decay_cfg.get('mom_20d_threshold', -0.02)
        reduction = self.mom_decay_cfg.get('weight_reduction', 0.5)
        
        if mom_20d < threshold:
            return reduction  # e.g., 0.5 = reduce weight by 50%
        return 1.0
    
    # ============================================
    # 3. Dynamic Satellite Allocation
    # ============================================
    def get_satellite_allocation(self):
        """
        Returns satellite portfolio allocation based on market regime.
        
        Returns:
            float: Satellite allocation percentage (0.0 to 0.35)
        """
        if not self.satellite_cfg.get('enabled', False):
            return self.satellite_cfg.get('normal_pct', 0.20)
        
        vix = self._cached_vix or 20.0
        regime = self._cached_regime or 'neutral'
        
        # Exit if VIX too high
        if vix > 30:
            return self.satellite_cfg.get('min_pct', 0.0)
        
        if regime == 'bull':
            return self.satellite_cfg.get('max_pct', 0.35)
        elif regime == 'bear':
            return self.satellite_cfg.get('min_pct', 0.0)
        else:
            return self.satellite_cfg.get('normal_pct', 0.20)
    
    def is_leader_candidate(self, ticker_vol, mom_60d):
        """
        Check if stock qualifies as a leader for satellite portfolio.
        
        Args:
            ticker_vol: Annualized volatility
            mom_60d: 60-day momentum
            
        Returns:
            bool: True if qualifies as leader
        """
        # Leaders = High momentum (>15%) + High volatility (>35%)
        return mom_60d > 0.15 and ticker_vol >= 0.35
    
    # ============================================
    # 4. Sector Leadership
    # ============================================
    def get_sector_limit(self, sector):
        """
        Returns sector weight limit, higher for leading sector.
        
        Args:
            sector: Sector name (e.g., 'Tech', 'Finance')
            
        Returns:
            float: Sector limit (0.40 or 0.55)
        """
        if not self.sector_cfg.get('enabled', False):
            return 1.0  # No limit
        
        leading = self._cached_leading_sector or 'Tech'
        
        if sector == leading:
            return self.sector_cfg.get('leader_limit', 0.55)
        else:
            return self.sector_cfg.get('base_limit', 0.40)
    
    def get_leading_sector(self):
        """Returns the current leading sector"""
        return self._cached_leading_sector or 'Tech'
    
    # ============================================
    # Combined Filter
    # ============================================
    def apply_v36_filters(self, ticker, ticker_vol, mom_20d, mom_60d, sector=None):
        """
        Apply all V36 filters to a stock.
        
        Args:
            ticker: Stock symbol
            ticker_vol: Annualized volatility
            mom_20d: 20-day momentum
            mom_60d: 60-day momentum
            sector: Sector name (optional)
            
        Returns:
            dict: {
                'passes_vol': bool,
                'weight_multiplier': float,
                'is_leader': bool,
                'sector_limit': float,
                'reason': str
            }
        """
        result = {
            'passes_vol': True,
            'weight_multiplier': 1.0,
            'is_leader': False,
            'sector_limit': 0.40,
            'reason': ''
        }
        
        # 1. Vol Cap
        passes_vol, vol_msg = self.check_vol_cap(ticker_vol)
        result['passes_vol'] = passes_vol
        if not passes_vol:
            result['reason'] = vol_msg
        
        # 2. Momentum Decay
        result['weight_multiplier'] = self.get_momentum_decay_multiplier(mom_20d)
        
        # 3. Leader Detection
        result['is_leader'] = self.is_leader_candidate(ticker_vol, mom_60d)
        
        # 4. Sector Limit
        if sector:
            result['sector_limit'] = self.get_sector_limit(sector)
        
        return result
    
    # ============================================
    # Status
    # ============================================
    def get_status_summary(self):
        """Returns current V36 adaptive state summary"""
        return {
            'vix': self._cached_vix or 'N/A',
            'regime': self._cached_regime or 'N/A',
            'leading_sector': self._cached_leading_sector or 'N/A',
            'vol_cap': self.get_vol_cap(),
            'satellite_pct': self.get_satellite_allocation()
        }


# Standalone test
if __name__ == "__main__":
    # Test with mock config
    test_config = {
        'v36_adaptive': {
            'adaptive_vol_cap': {'base_cap': 0.40, 'relaxed_cap': 0.55, 'vix_threshold': 18, 'enabled': True},
            'momentum_decay_exit': {'mom_20d_threshold': -0.02, 'weight_reduction': 0.5, 'enabled': True},
            'dynamic_satellite': {'min_pct': 0.0, 'normal_pct': 0.20, 'max_pct': 0.35, 'enabled': True},
            'sector_leadership': {'base_limit': 0.40, 'leader_limit': 0.55, 'enabled': True}
        }
    }
    
    filters = V36AdaptiveFilters(test_config)
    filters.refresh_market_state()
    
    print("\n=== V36 Adaptive Status ===")
    status = filters.get_status_summary()
    for k, v in status.items():
        print(f"  {k}: {v}")
    
    print("\n=== Test Stock Filter ===")
    result = filters.apply_v36_filters('NVDA', 0.50, -0.03, 0.20, 'Tech')
    for k, v in result.items():
        print(f"  {k}: {v}")
