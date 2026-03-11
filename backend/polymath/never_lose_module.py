# -*- coding: utf-8 -*-
"""
Never-Lose Module V23
=====================
Comprehensive loss control and leader capture for self-learning trading system.

Core Philosophy: "잃지 않는 것이 최우선"

Features:
- A. Core-Satellite Portfolio Structure
- B. Leader Identification Module
- E. Risk Budget System
- 21. Position-Level Trailing Stop
- 22. Volatility-Scaled Position Sizing
- 23. Drawdown Recovery Mode
- 24. Regime-Specific Max Loss
- 25. Small-Cap Specific Guardrails
- 26. Time-Based Exit
- 27. Investment Horizon Analysis with Comments

Reference: V23 Never-Lose Enhancement Phase
"""

import json
import numpy as np
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Tuple, Optional, Any
from dataclasses import dataclass, field
from enum import Enum

# =============================================================================
# Investment Horizon Types
# =============================================================================

class InvestmentHorizon(str, Enum):
    """투자 기간 분류"""
    SHORT_TERM = "단기"      # 1-4 weeks
    MID_TERM = "중기"        # 1-3 months
    LONG_TERM = "장기"       # 3+ months
    SPECULATIVE = "관망"     # Uncertain


@dataclass
class HorizonAnalysis:
    """종목별 투자 기간 분석 결과"""
    ticker: str
    horizon: InvestmentHorizon
    confidence: float            # 0-1
    expected_days: int           # Expected holding period
    comment: str                 # 투자 코멘트
    momentum_quality: str        # "찌질찌질" vs "건강한 상승"
    patience_required: bool      # 인내심 필요 여부
    catalyst: Optional[str]      # 예상 상승 촉매


# =============================================================================
# A. Core-Satellite Portfolio Structure
# =============================================================================

class CoreSatellitePortfolio:
    """
    [V23 A] 코어-위성 포트폴리오 구조
    
    Core (70-85%): MDD/변동성/퀄리티 중심 (안정 수익)
    Satellite (15-30%): 리더 추종 전용 (모멘텀/신고가)
    """
    
    def __init__(self, 
                 core_ratio: float = 0.75,
                 satellite_ratio: float = 0.25,
                 regime: str = 'RISK_ON'):
        self.core_ratio = core_ratio
        self.satellite_ratio = satellite_ratio
        self.regime = regime
        
        # Regime-adjusted ratios
        self.regime_adjustments = {
            'RISK_ON': {'core': 0.70, 'satellite': 0.30},
            'CAUTION': {'core': 0.80, 'satellite': 0.20},
            'RISK_OFF': {'core': 0.90, 'satellite': 0.10},
            'CRISIS': {'core': 0.95, 'satellite': 0.05}
        }
    
    def get_allocation(self, regime: str = None) -> Dict[str, float]:
        """Get core/satellite allocation for current regime."""
        r = regime or self.regime
        adj = self.regime_adjustments.get(r, self.regime_adjustments['RISK_ON'])
        return adj
    
    def classify_stock(self, 
                      features: Dict,
                      market_cap: float = None,
                      is_sector_leader: bool = False) -> str:
        """
        Classify stock as Core or Satellite.
        
        Core: High quality, low volatility, stable earnings
        Satellite: High momentum, sector leader, breakout
        """
        # Leader characteristics
        is_leader = (
            is_sector_leader or
            (market_cap and market_cap > 10_000_000_000) or  # 100억 이상
            features.get('rs_60', 0) > 0.7  # Top 30% relative strength
        )
        
        # Momentum characteristics
        has_momentum = (
            features.get('ret_20d', 0) > 0.05 or
            features.get('ret_60d', 0) > 0.15 or
            features.get('near_52w_high', False)
        )
        
        # Quality characteristics (for Core)
        has_quality = (
            features.get('roe', 0) > 0.10 or
            features.get('operating_margin', 0) > 0.10
        )
        
        # Low volatility (for Core)
        low_vol = features.get('volatility_20d', 0.5) < 0.25
        
        if is_leader and has_momentum:
            return 'SATELLITE'
        elif has_quality and low_vol:
            return 'CORE'
        else:
            return 'CORE'  # Default to core (safer)
    
    def allocate_weights(self,
                        stocks: List[Dict],
                        base_weights: Dict[str, float],
                        regime: str = None) -> Dict[str, float]:
        """
        Allocate weights respecting Core-Satellite structure.
        """
        allocation = self.get_allocation(regime)
        
        # Classify stocks
        core_stocks = []
        satellite_stocks = []
        
        for stock in stocks:
            ticker = stock.get('ticker')
            if self.classify_stock(stock.get('features', {}),
                                  stock.get('market_cap'),
                                  stock.get('is_sector_leader', False)) == 'SATELLITE':
                satellite_stocks.append(ticker)
            else:
                core_stocks.append(ticker)
        
        # Allocate within buckets
        adjusted_weights = {}
        
        core_total = sum(base_weights.get(t, 0) for t in core_stocks)
        sat_total = sum(base_weights.get(t, 0) for t in satellite_stocks)
        
        for ticker in core_stocks:
            if core_total > 0:
                adjusted_weights[ticker] = base_weights.get(ticker, 0) / core_total * allocation['core']
        
        for ticker in satellite_stocks:
            if sat_total > 0:
                adjusted_weights[ticker] = base_weights.get(ticker, 0) / sat_total * allocation['satellite']
        
        return adjusted_weights


# =============================================================================
# B. Leader Identification Module
# =============================================================================

class LeaderIdentifier:
    """
    [V23 B] 리더 판별 모듈
    
    시총/RS/섹터리더 계산 → 효율 게이트에 주입
    """
    
    def __init__(self, 
                 market_cap_threshold_kr: float = 1_000_000_000_000,  # 1조원
                 market_cap_threshold_us: float = 10_000_000_000,      # 100억 달러
                 rs_top_pct: float = 0.30):  # Top 30%
        self.mc_threshold_kr = market_cap_threshold_kr
        self.mc_threshold_us = market_cap_threshold_us
        self.rs_top_pct = rs_top_pct
        
    def identify(self, 
                ticker: str,
                market_cap: float,
                sector: str,
                rs_rank: float,  # 0-1, lower = better
                is_kr: bool = True) -> Dict:
        """
        Identify if stock is a leader.
        
        Returns:
            {is_leader, leader_type, bonus_points, reason}
        """
        threshold = self.mc_threshold_kr if is_kr else self.mc_threshold_us
        
        is_large_cap = market_cap >= threshold
        is_rs_leader = rs_rank <= self.rs_top_pct
        is_sector_leader = rs_rank <= 0.10  # Top 10% in sector
        
        leader_type = None
        bonus = 0
        reasons = []
        
        if is_large_cap:
            leader_type = 'LARGE_CAP'
            bonus += 5
            reasons.append(f"대형주 (시총 {market_cap/1e12:.1f}조)")
        
        if is_sector_leader:
            leader_type = 'SECTOR_LEADER'
            bonus += 10
            reasons.append(f"섹터 리더 (RS 상위 {rs_rank*100:.0f}%)")
        elif is_rs_leader:
            bonus += 5
            reasons.append(f"RS 상위 {rs_rank*100:.0f}%")
        
        return {
            'ticker': ticker,
            'is_leader': is_large_cap or is_sector_leader,
            'leader_type': leader_type,
            'bonus_points': bonus,
            'reasons': reasons,
            'market_cap': market_cap,
            'rs_rank': rs_rank,
            'sector': sector
        }


# =============================================================================
# E. Risk Budget System
# =============================================================================

class RiskBudgetManager:
    """
    [V23 E] 리스크 예산제
    
    변동성↑ → 비중↓, 변동성↓ → 비중↑
    """
    
    def __init__(self, 
                 target_portfolio_vol: float = 0.15,  # 15% 연간 목표 변동성
                 max_position_vol: float = 0.40):     # 40% 개별 종목 최대 변동성
        self.target_vol = target_portfolio_vol
        self.max_vol = max_position_vol
        
    def calculate_risk_adjusted_weight(self,
                                       base_weight: float,
                                       stock_volatility: float,
                                       target_stock_vol: float = 0.20) -> float:
        """
        Calculate volatility-adjusted weight.
        
        If stock vol > target, reduce weight proportionally.
        """
        if stock_volatility <= 0:
            return base_weight
        
        # Volatility scaling factor
        vol_scale = min(1.0, target_stock_vol / stock_volatility)
        
        return base_weight * vol_scale
    
    def allocate_risk_budget(self,
                            stocks: List[Dict],
                            total_budget: float = 1.0) -> Dict[str, float]:
        """
        Allocate weights based on risk budget.
        
        Each stock gets weight inversely proportional to its volatility.
        """
        valid_stocks = [s for s in stocks if s.get('volatility', 0) > 0]
        
        if not valid_stocks:
            return {}
        
        # Inverse volatility weights
        inv_vols = [1.0 / s['volatility'] for s in valid_stocks]
        total_inv_vol = sum(inv_vols)
        
        weights = {}
        for stock, inv_vol in zip(valid_stocks, inv_vols):
            ticker = stock['ticker']
            raw_weight = inv_vol / total_inv_vol * total_budget
            
            # Apply max position constraint
            weights[ticker] = min(raw_weight, 0.15)
        
        # Renormalize
        total = sum(weights.values())
        if total > 0:
            for ticker in weights:
                weights[ticker] /= total
        
        return weights


# =============================================================================
# 21. Position-Level Trailing Stop
# =============================================================================

@dataclass
class PositionStopConfig:
    """포지션별 손절 설정"""
    large_cap_stop: float = -0.12    # 대형주 -12%
    mid_cap_stop: float = -0.10      # 중형주 -10%
    small_cap_stop: float = -0.08    # 소형주 -8%
    trailing_pct: float = 0.08       # 트레일링 스탑 8%


class PositionStopManager:
    """
    [V23 21] 개별 포지션 손절 관리
    """
    
    def __init__(self, config: PositionStopConfig = None):
        self.config = config or PositionStopConfig()
        self.position_highs = {}  # {ticker: highest_price_since_entry}
        
    def get_stop_level(self, 
                      ticker: str,
                      entry_price: float,
                      current_price: float,
                      market_cap: float) -> Dict:
        """
        Get stop level for a position.
        """
        # Determine cap size
        if market_cap >= 1_000_000_000_000:  # 1조+ = 대형
            stop_pct = self.config.large_cap_stop
            cap_type = 'LARGE'
        elif market_cap >= 100_000_000_000:  # 1000억+ = 중형
            stop_pct = self.config.mid_cap_stop
            cap_type = 'MID'
        else:
            stop_pct = self.config.small_cap_stop
            cap_type = 'SMALL'
        
        # Update high
        if ticker not in self.position_highs:
            self.position_highs[ticker] = entry_price
        self.position_highs[ticker] = max(self.position_highs[ticker], current_price)
        
        # Fixed stop
        fixed_stop = entry_price * (1 + stop_pct)
        
        # Trailing stop (only if in profit)
        high = self.position_highs[ticker]
        trailing_stop = high * (1 - self.config.trailing_pct) if high > entry_price else 0
        
        # Use higher of the two
        final_stop = max(fixed_stop, trailing_stop)
        
        # Check if triggered
        triggered = current_price <= final_stop
        
        return {
            'ticker': ticker,
            'cap_type': cap_type,
            'entry_price': entry_price,
            'current_price': current_price,
            'high_since_entry': high,
            'fixed_stop': fixed_stop,
            'trailing_stop': trailing_stop,
            'final_stop': final_stop,
            'triggered': triggered,
            'action': 'SELL' if triggered else 'HOLD'
        }


# =============================================================================
# 22. Volatility-Scaled Position Sizing
# =============================================================================

class VolatilityBasedSizer:
    """
    [V23 22] 변동성 기반 포지션 사이징
    """
    
    def __init__(self, 
                 target_vol_pct: float = 0.20,  # 20% 목표 변동성
                 max_weight: float = 0.15):
        self.target_vol = target_vol_pct
        self.max_weight = max_weight
        
    def size_position(self,
                     base_weight: float,
                     realized_vol: float) -> Dict:
        """
        Size position based on realized volatility.
        """
        if realized_vol <= 0:
            return {'weight': base_weight, 'scale': 1.0, 'reason': 'No vol data'}
        
        scale = self.target_vol / realized_vol
        scale = min(max(scale, 0.25), 1.5)  # Cap between 0.25x and 1.5x
        
        adjusted = base_weight * scale
        final = min(adjusted, self.max_weight)
        
        return {
            'original_weight': base_weight,
            'realized_vol': realized_vol,
            'target_vol': self.target_vol,
            'scale': scale,
            'adjusted_weight': adjusted,
            'final_weight': final,
            'reason': f"Vol {realized_vol:.1%} → Scale {scale:.2f}x"
        }


# =============================================================================
# 23. Drawdown Recovery Mode
# =============================================================================

class DrawdownRecoveryManager:
    """
    [V23 23] 드로다운 회복 모드
    
    포트폴리오 -5% 이상 시 자동 방어 모드
    """
    
    def __init__(self):
        self.portfolio_peak = 100.0
        self.current_value = 100.0
        self.recovery_mode = False
        
    def update(self, portfolio_value: float) -> Dict:
        """
        Update portfolio value and check recovery mode.
        """
        self.current_value = portfolio_value
        self.portfolio_peak = max(self.portfolio_peak, portfolio_value)
        
        drawdown = (self.portfolio_peak - self.current_value) / self.portfolio_peak
        
        # Enter recovery mode at -5%
        if drawdown >= 0.05:
            self.recovery_mode = True
        # Exit recovery mode when fully recovered
        elif drawdown < 0.01:
            self.recovery_mode = False
        
        actions = []
        if self.recovery_mode:
            actions = [
                "신규 매수 중단",
                "기존 포지션 50% 축소 권고",
                "현금 비중 상향"
            ]
        
        return {
            'peak': self.portfolio_peak,
            'current': self.current_value,
            'drawdown': drawdown,
            'recovery_mode': self.recovery_mode,
            'actions': actions
        }
    
    def get_position_multiplier(self) -> float:
        """Get position size multiplier in recovery mode."""
        return 0.5 if self.recovery_mode else 1.0


# =============================================================================
# 24. Regime-Specific Max Loss
# =============================================================================

REGIME_MAX_LOSS = {
    'RISK_ON': {'daily': -0.05, 'mdd': -0.15},
    'CAUTION': {'daily': -0.03, 'mdd': -0.10},
    'RISK_OFF': {'daily': -0.02, 'mdd': -0.07},
    'CRISIS': {'daily': -0.015, 'mdd': -0.05}
}


def get_regime_max_loss(regime: str) -> Dict[str, float]:
    """[V23 24] Get max loss limits for current regime."""
    return REGIME_MAX_LOSS.get(regime, REGIME_MAX_LOSS['RISK_ON'])


# =============================================================================
# 25. Small-Cap Specific Guardrails
# =============================================================================

@dataclass
class SmallCapGuardrails:
    """[V23 25] 중소형주 전용 가드레일"""
    min_adv_kr: float = 500_000_000       # 5억원 최소 ADV
    min_adv_us: float = 500_000            # 50만 달러 최소 ADV
    max_daily_vol: float = 0.03            # 3% 최대 일일 변동성
    max_weight: float = 0.05               # 5% 최대 비중
    stop_loss: float = -0.08               # -8% 손절
    
    def check(self, 
             market_cap: float,
             adv: float,
             daily_vol: float,
             is_kr: bool = True) -> Dict:
        """
        Check if small-cap passes guardrails.
        """
        threshold = 100_000_000_000 if is_kr else 1_000_000_000  # 1000억 KRW / 10억 USD
        
        is_small_cap = market_cap < threshold
        
        if not is_small_cap:
            return {'is_small_cap': False, 'passes': True}
        
        min_adv = self.min_adv_kr if is_kr else self.min_adv_us
        
        checks = {
            'liquidity': adv >= min_adv,
            'volatility': daily_vol <= self.max_daily_vol,
        }
        
        passes = all(checks.values())
        
        return {
            'is_small_cap': True,
            'passes': passes,
            'checks': checks,
            'max_weight': self.max_weight,
            'stop_loss': self.stop_loss,
            'reason': 'OK' if passes else f"Failed: {[k for k,v in checks.items() if not v]}"
        }


# =============================================================================
# 26. Time-Based Exit
# =============================================================================

class TimeBasedExitManager:
    """
    [V23 26] 시간 기반 퇴출
    
    20영업일 내 수익 없으면 비중 축소
    """
    
    def __init__(self):
        self.entry_dates = {}  # {ticker: entry_date}
        
    def record_entry(self, ticker: str, entry_date: datetime = None):
        """Record entry date for a position."""
        self.entry_dates[ticker] = entry_date or datetime.now()
    
    def check_exit(self, 
                  ticker: str,
                  current_return: float,
                  current_date: datetime = None) -> Dict:
        """
        Check if time-based exit should trigger.
        """
        current = current_date or datetime.now()
        entry = self.entry_dates.get(ticker)
        
        if not entry:
            return {'action': 'NO_DATA', 'days_held': 0}
        
        days_held = (current - entry).days
        
        # Decision logic
        if current_return > 0:
            action = 'HOLD'
            reason = f"수익 중 ({current_return:.1%})"
        elif days_held <= 5:
            action = 'HOLD'
            reason = "초기 보유 기간 (5일 이내)"
        elif days_held <= 10:
            action = 'WATCH'
            reason = "경고: 수익 미발생, 관찰 필요"
        elif days_held <= 20:
            action = 'REDUCE'
            reason = "비중 50% 축소 권고"
        else:
            action = 'EXIT'
            reason = "20일 초과, 전량 청산 고려"
        
        return {
            'ticker': ticker,
            'days_held': days_held,
            'current_return': current_return,
            'action': action,
            'reason': reason
        }


# =============================================================================
# 27. Investment Horizon Analysis with Comments
# =============================================================================

class InvestmentHorizonAnalyzer:
    """
    [V23 27] 종목별 투자 기간 분석 및 코멘트
    
    "찌질찌질 오르는 것 vs 시간을 두면 많이 오를 수 있는 것" 구분
    """
    
    def analyze(self, 
               ticker: str,
               features: Dict[str, float],
               fundamentals: Dict[str, float] = None) -> HorizonAnalysis:
        """
        Analyze investment horizon and generate comment.
        """
        fundamentals = fundamentals or {}
        
        # Extract features
        ret_5d = features.get('ret_5d', 0)
        ret_20d = features.get('ret_20d', 0)
        ret_60d = features.get('ret_60d', 0)
        volatility = features.get('volatility_20d', 0.25)
        rs_ratio = features.get('rs_60', 0.5)
        rsi = features.get('rsi', 50)
        
        # Fundamental factors
        roe = fundamentals.get('roe', 0)
        revenue_growth = fundamentals.get('revenue_growth', 0)
        
        # Momentum quality: "찌질찌질" vs "건강한 상승"
        if ret_20d > 0.10 and volatility < 0.20:
            momentum_quality = "건강한 상승 (변동성 낮게 안정적 상승)"
        elif ret_20d > 0.05 and ret_5d < 0.01:
            momentum_quality = "찌질찌질 상승 (모멘텀 둔화 중)"
        elif ret_20d < 0.02 and ret_60d > 0.15:
            momentum_quality = "조정 중이나 중장기 추세 유효"
        elif ret_5d > 0.05:
            momentum_quality = "급등 중 (과열 주의)"
        else:
            momentum_quality = "추세 불명확"
        
        # Determine horizon
        if ret_5d > 0.05 and rsi > 70:
            horizon = InvestmentHorizon.SHORT_TERM
            expected_days = 10
            comment = "단기 과열 구간, 빠른 차익실현 권고"
            patience = False
            catalyst = "단기 모멘텀"
            
        elif ret_60d > 0.20 and roe > 0.15:
            horizon = InvestmentHorizon.LONG_TERM
            expected_days = 90
            comment = "펀더멘털 + 모멘텀 모두 양호. 장기 보유 권장"
            patience = True
            catalyst = "실적 성장 지속"
            
        elif ret_20d < 0.02 and ret_60d > 0.10 and rs_ratio > 0.6:
            horizon = InvestmentHorizon.MID_TERM
            expected_days = 40
            comment = "지금은 찌질찌질 오르지만, 시간을 두면 오를 확률 높음. 인내심 필요"
            patience = True
            catalyst = "눌림목 매수 구간, 추세 재개 예상"
            
        elif revenue_growth > 0.20 and ret_20d < 0:
            horizon = InvestmentHorizon.LONG_TERM
            expected_days = 60
            comment = "실적은 좋은데 주가가 안 오르는 중. 시간이 걸리겠지만 결국 반영될 것"
            patience = True
            catalyst = "실적 어닝 서프라이즈 기대"
            
        elif volatility > 0.40:
            horizon = InvestmentHorizon.SPECULATIVE
            expected_days = 0
            comment = "변동성 과다, 투자보다는 관망 권고"
            patience = False
            catalyst = None
            
        else:
            horizon = InvestmentHorizon.MID_TERM
            expected_days = 30
            comment = "평균적인 종목. 중기 관점으로 접근"
            patience = False
            catalyst = "시장 흐름 따라감"
        
        # Confidence based on data quality
        confidence = 0.7 if roe > 0 else 0.5
        if ret_60d > 0.10:
            confidence += 0.1
        if rs_ratio > 0.7:
            confidence += 0.1
        confidence = min(confidence, 0.95)
        
        return HorizonAnalysis(
            ticker=ticker,
            horizon=horizon,
            confidence=confidence,
            expected_days=expected_days,
            comment=comment,
            momentum_quality=momentum_quality,
            patience_required=patience,
            catalyst=catalyst
        )
    
    def generate_comment(self, analysis: HorizonAnalysis) -> str:
        """
        Generate user-friendly investment comment.
        """
        lines = [
            f"📊 [{analysis.ticker}] 투자 기간 분석",
            f"",
            f"▶ 권장 기간: {analysis.horizon.value} ({analysis.expected_days}일 예상)",
            f"▶ 모멘텀 상태: {analysis.momentum_quality}",
            f"▶ 코멘트: {analysis.comment}",
        ]
        
        if analysis.patience_required:
            lines.append(f"⏳ 인내심 필요: 지금 안 올라도 기다리세요")
        
        if analysis.catalyst:
            lines.append(f"🎯 상승 촉매: {analysis.catalyst}")
        
        lines.append(f"📈 신뢰도: {analysis.confidence:.0%}")
        
        return "\n".join(lines)


# =============================================================================
# Integrated Never-Lose Controller
# =============================================================================

class NeverLoseController:
    """
    [V23] 통합 손실 통제 컨트롤러
    
    모든 손실 통제 기능을 하나로 통합하여 관리
    """
    
    def __init__(self):
        self.core_satellite = CoreSatellitePortfolio()
        self.leader_identifier = LeaderIdentifier()
        self.risk_budget = RiskBudgetManager()
        self.stop_manager = PositionStopManager()
        self.vol_sizer = VolatilityBasedSizer()
        self.drawdown_manager = DrawdownRecoveryManager()
        self.small_cap_guard = SmallCapGuardrails()
        self.time_exit = TimeBasedExitManager()
        self.horizon_analyzer = InvestmentHorizonAnalyzer()
        
    def process_stock(self,
                     ticker: str,
                     features: Dict,
                     fundamentals: Dict,
                     market_cap: float,
                     adv: float,
                     entry_price: float,
                     current_price: float,
                     entry_date: datetime,
                     regime: str,
                     base_weight: float,
                     is_kr: bool = True) -> Dict:
        """
        Process a single stock through all never-lose checks.
        
        Returns comprehensive analysis and adjusted weight.
        """
        result = {
            'ticker': ticker,
            'original_weight': base_weight,
            'passed': True,
            'veto_reasons': [],
            'adjustments': []
        }
        
        # 1. Small-cap guardrail check
        small_cap_check = self.small_cap_guard.check(
            market_cap, adv, features.get('volatility_20d', 0.02), is_kr
        )
        if small_cap_check['is_small_cap'] and not small_cap_check['passes']:
            result['passed'] = False
            result['veto_reasons'].append(f"중소형주 가드레일 실패: {small_cap_check['reason']}")
            result['final_weight'] = 0
            return result
        
        # 2. Leader identification
        leader_info = self.leader_identifier.identify(
            ticker, market_cap, features.get('sector', ''), 
            features.get('rs_rank', 0.5), is_kr
        )
        result['leader_info'] = leader_info
        
        # 3. Core-Satellite classification
        classification = self.core_satellite.classify_stock(
            features, market_cap, leader_info['is_leader']
        )
        result['portfolio_bucket'] = classification
        
        # 4. Volatility-based sizing
        vol_sizing = self.vol_sizer.size_position(
            base_weight, features.get('volatility_20d', 0.20)
        )
        adjusted_weight = vol_sizing['final_weight']
        result['vol_sizing'] = vol_sizing
        result['adjustments'].append(f"변동성 조정: {vol_sizing['reason']}")
        
        # 5. Drawdown recovery mode
        dd_multiplier = self.drawdown_manager.get_position_multiplier()
        if dd_multiplier < 1.0:
            adjusted_weight *= dd_multiplier
            result['adjustments'].append("드로다운 회복 모드: 비중 50% 축소")
        
        # 6. Small-cap weight cap
        if small_cap_check['is_small_cap']:
            max_w = small_cap_check['max_weight']
            if adjusted_weight > max_w:
                adjusted_weight = max_w
                result['adjustments'].append(f"중소형주 비중 상한: {max_w:.0%}")
        
        # 7. Position stop check
        stop_check = self.stop_manager.get_stop_level(
            ticker, entry_price, current_price, market_cap
        )
        result['stop_check'] = stop_check
        if stop_check['triggered']:
            result['passed'] = False
            result['veto_reasons'].append(f"손절 발동: {current_price:.0f} <= {stop_check['final_stop']:.0f}")
            result['final_weight'] = 0
            result['action'] = 'SELL'
            return result
        
        # 8. Time-based exit
        self.time_exit.record_entry(ticker, entry_date)
        current_return = (current_price - entry_price) / entry_price
        time_check = self.time_exit.check_exit(ticker, current_return)
        result['time_check'] = time_check
        
        if time_check['action'] == 'EXIT':
            result['passed'] = False
            result['veto_reasons'].append(f"시간 기반 퇴출: {time_check['reason']}")
            result['final_weight'] = 0
            result['action'] = 'SELL'
            return result
        elif time_check['action'] == 'REDUCE':
            adjusted_weight *= 0.5
            result['adjustments'].append(f"시간 기반 축소: {time_check['reason']}")
        
        # 9. Investment horizon analysis
        horizon_analysis = self.horizon_analyzer.analyze(ticker, features, fundamentals)
        result['horizon_analysis'] = {
            'horizon': horizon_analysis.horizon.value,
            'expected_days': horizon_analysis.expected_days,
            'comment': horizon_analysis.comment,
            'momentum_quality': horizon_analysis.momentum_quality,
            'patience_required': horizon_analysis.patience_required,
            'catalyst': horizon_analysis.catalyst,
            'confidence': horizon_analysis.confidence
        }
        result['investment_comment'] = self.horizon_analyzer.generate_comment(horizon_analysis)
        
        result['final_weight'] = adjusted_weight
        result['action'] = 'HOLD'
        
        return result


# =============================================================================
# Singleton Instances
# =============================================================================

CORE_SATELLITE = CoreSatellitePortfolio()
LEADER_IDENTIFIER = LeaderIdentifier()
RISK_BUDGET = RiskBudgetManager()
POSITION_STOP = PositionStopManager()
VOL_SIZER = VolatilityBasedSizer()
DRAWDOWN_MANAGER = DrawdownRecoveryManager()
SMALL_CAP_GUARD = SmallCapGuardrails()
TIME_EXIT = TimeBasedExitManager()
HORIZON_ANALYZER = InvestmentHorizonAnalyzer()
NEVER_LOSE = NeverLoseController()


if __name__ == "__main__":
    print("="*60)
    print("Never-Lose Module V23 - Test")
    print("="*60)
    
    # Test Horizon Analyzer
    features = {
        'ret_5d': 0.02,
        'ret_20d': 0.03,
        'ret_60d': 0.18,
        'volatility_20d': 0.22,
        'rs_60': 0.75,
        'rsi': 55
    }
    fundamentals = {'roe': 0.18, 'revenue_growth': 0.25}
    
    analysis = HORIZON_ANALYZER.analyze('TEST', features, fundamentals)
    comment = HORIZON_ANALYZER.generate_comment(analysis)
    print(comment)
    
    # Test Leader Identifier
    leader = LEADER_IDENTIFIER.identify('SAMSUNG', 500_000_000_000_000, 'Tech', 0.05, is_kr=True)
    print(f"\nLeader check: {leader}")
    
    # Test Core-Satellite
    allocation = CORE_SATELLITE.get_allocation('RISK_OFF')
    print(f"\nRISK_OFF allocation: {allocation}")
    
    print("\n[OK] Never-Lose Module Ready")
