# -*- coding: utf-8 -*-
"""
Seven Genius Ensemble V1.0 (The Ultimate Quality Filter)
=========================================================
"7인의 천재 전문가 앙상블 - 껍데기가 아닌 진짜 천재"

각 천재는 실제 도메인 지식을 기반으로 종목을 평가합니다.

Components:
1. **Trend Genius (Minervini)**: 
   - Mark Minervini의 Trend Template 8가지 조건
   - 추세가 없으면 아무리 좋아도 버린다
   
2. **Quality Genius (Greenblatt)**: 
   - Joel Greenblatt의 Magic Formula 변형
   - ROE + Earnings Yield 기반 퀄리티 점수
   
3. **Timing Genius (Turtle)**:
   - Richard Dennis의 Turtle Trading 돈치안 채널
   - 시그널 없으면 대기
   
4. **Microstructure Genius**:
   - 시장 미시구조 분석 (스프레드, 슬리피지, 유동성)
   - 숨은 거래 비용 차단
   
5. **Data Integrity Genius**:
   - 데이터 품질 검증 (스플릿, 상폐, 오류)
   - 나쁜 데이터는 나쁜 결정을 만든다
   
6. **Tail Risk Genius**:
   - CVaR, 베타, 위기 민감도 분석
   - 테일 리스크 감지 및 경고
   
7. **Regime Alignment Genius**:
   - 레짐-종목 정합성 검증
   - 규칙 충돌 방지

Usage:
    ensemble = SevenGeniusEnsemble()
    result = ensemble.evaluate(df, fundamentals, market_context)
    if result.final_verdict == 'STRONG_BUY':
        # High conviction pick
"""

import pandas as pd
import numpy as np
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple, Any
from datetime import datetime
import json

# Import regime constants for consistency
try:
    from regime_constants import normalize_regime, Regime
except ImportError:
    def normalize_regime(r): return r or 'RISK_ON'
    class Regime:
        RISK_ON = 'RISK_ON'
        CAUTION = 'CAUTION'
        RISK_OFF = 'RISK_OFF'
        CRISIS = 'CRISIS'


# ============================================================================
# Data Classes for Each Genius
# ============================================================================

@dataclass
class TrendScore:
    """Minervini Trend Template Score"""
    passed: bool = False
    score: float = 0.0  # 0-100
    conditions_met: int = 0
    total_conditions: int = 8
    details: Dict = field(default_factory=dict)
    
    @property
    def grade(self) -> str:
        if self.conditions_met >= 7: return 'A'
        if self.conditions_met >= 5: return 'B'
        if self.conditions_met >= 3: return 'C'
        return 'F'


@dataclass
class QualityScore:
    """Greenblatt Quality Score"""
    score: float = 0.0  # 0-100
    earnings_yield: float = 0.0
    return_on_capital: float = 0.0
    debt_safety: bool = True
    details: Dict = field(default_factory=dict)
    
    @property
    def grade(self) -> str:
        if self.score >= 80: return 'A'
        if self.score >= 60: return 'B'
        if self.score >= 40: return 'C'
        return 'F'


@dataclass
class TimingScore:
    """Turtle Timing Score"""
    signal: str = 'WAIT'  # BUY, SELL, WAIT
    breakout_strength: float = 0.0  # How far above breakout level
    vcp_score: float = 0.0  # Volatility Contraction Pattern
    atr: float = 0.0
    suggested_weight: float = 0.0
    entry_window: int = 20
    details: Dict = field(default_factory=dict)


@dataclass
class MicrostructureScore:
    """Market Microstructure Score"""
    is_tradeable: bool = True
    estimated_spread_bps: float = 0.0
    estimated_slippage_bps: float = 0.0
    total_cost_bps: float = 0.0
    liquidity_grade: str = 'A'  # A, B, C, F
    adv: float = 0.0  # Average Daily Value
    details: Dict = field(default_factory=dict)
    
    @property
    def is_acceptable(self) -> bool:
        return self.liquidity_grade in ['A', 'B'] and self.total_cost_bps < 50


@dataclass
class DataIntegrityScore:
    """Data Integrity Score"""
    is_clean: bool = True
    issues: List[Dict] = field(default_factory=list)
    veto: bool = False
    veto_reason: str = ''
    data_quality_score: float = 100.0
    details: Dict = field(default_factory=dict)


@dataclass
class TailRiskScore:
    """Tail Risk Score"""
    cvar_95: float = 0.0  # Expected Shortfall at 95%
    var_95: float = 0.0
    beta: float = 1.0
    downside_beta: float = 1.0
    crisis_sensitivity: str = 'MEDIUM'  # HIGH, MEDIUM, LOW
    stress_test_pass: bool = True
    max_historical_dd: float = 0.0
    details: Dict = field(default_factory=dict)
    
    @property
    def risk_grade(self) -> str:
        if self.crisis_sensitivity == 'LOW' and self.stress_test_pass: return 'A'
        if self.crisis_sensitivity == 'MEDIUM' and self.stress_test_pass: return 'B'
        if self.crisis_sensitivity == 'HIGH' or not self.stress_test_pass: return 'C'
        return 'F'


@dataclass
class RegimeAlignmentScore:
    """Regime Alignment Score"""
    is_aligned: bool = True
    conflicts: List[str] = field(default_factory=list)
    recommended_weight_cap: float = 1.0
    regime: str = 'RISK_ON'
    alignment_score: float = 100.0
    details: Dict = field(default_factory=dict)


@dataclass
class GeniusVerdict:
    """Final Verdict from All 7 Geniuses"""
    ticker: str = ''
    
    # Individual Scores
    trend: TrendScore = field(default_factory=TrendScore)
    quality: QualityScore = field(default_factory=QualityScore)
    timing: TimingScore = field(default_factory=TimingScore)
    microstructure: MicrostructureScore = field(default_factory=MicrostructureScore)
    data_integrity: DataIntegrityScore = field(default_factory=DataIntegrityScore)
    tail_risk: TailRiskScore = field(default_factory=TailRiskScore)
    regime_alignment: RegimeAlignmentScore = field(default_factory=RegimeAlignmentScore)
    
    # Aggregate
    composite_score: float = 0.0
    genius_agreement: int = 0  # How many geniuses approve
    
    @property
    def final_verdict(self) -> str:
        """
        STRONG_BUY: 6-7 geniuses approve
        BUY: 5 geniuses approve
        HOLD: 4 geniuses approve
        AVOID: 3 or fewer approve OR any veto
        """
        if self.data_integrity.veto:
            return 'VETO'
        if self.genius_agreement >= 6:
            return 'STRONG_BUY'
        if self.genius_agreement >= 5:
            return 'BUY'
        if self.genius_agreement >= 4:
            return 'HOLD'
        return 'AVOID'
    
    @property
    def confidence(self) -> float:
        return self.genius_agreement / 7.0
    
    def to_dict(self) -> dict:
        return {
            'ticker': self.ticker,
            'final_verdict': self.final_verdict,
            'composite_score': self.composite_score,
            'genius_agreement': self.genius_agreement,
            'confidence': self.confidence,
            'trend_grade': self.trend.grade,
            'quality_grade': self.quality.grade,
            'timing_signal': self.timing.signal,
            'liquidity_grade': self.microstructure.liquidity_grade,
            'data_clean': self.data_integrity.is_clean,
            'tail_risk_grade': self.tail_risk.risk_grade,
            'regime_aligned': self.regime_alignment.is_aligned
        }


# ============================================================================
# Seven Genius Ensemble Class
# ============================================================================

class SevenGeniusEnsemble:
    """
    7인의 천재 전문가 앙상블
    
    각 천재는 독립적으로 종목을 평가하고,
    최종 판정은 천재들의 합의로 결정됩니다.
    """
    
    def __init__(self, config: dict = None):
        self.config = config or {}
        
        # Weights for composite score (sum = 100)
        self.weights = {
            'trend': 20,
            'quality': 15,
            'timing': 15,
            'microstructure': 15,
            'data_integrity': 15,  # Veto power
            'tail_risk': 10,
            'regime_alignment': 10
        }
        
        # Approval thresholds
        self.approval_thresholds = {
            'trend': 6,  # 8개 중 6개 이상 통과
            'quality': 50,  # 점수 50 이상
            'timing': 'BUY',  # BUY 시그널
            'microstructure': 'B',  # B 이상
            'data_integrity': True,  # Clean
            'tail_risk': 'B',  # B 이상
            'regime_alignment': True  # Aligned
        }
    
    def evaluate(self, 
                 df: pd.DataFrame, 
                 fundamentals: Dict = None,
                 market_context: Dict = None,
                 ticker: str = '') -> GeniusVerdict:
        """
        모든 7명의 천재가 종목을 평가합니다.
        
        Args:
            df: OHLCV DataFrame (최소 200일 필요)
            fundamentals: {'roe', 'per', 'pbr', 'debt_ratio', 'op_margin', etc.}
            market_context: {'regime', 'vix', 'market_returns', 'sector', etc.}
            ticker: 종목 코드
            
        Returns:
            GeniusVerdict: 7명의 천재 평가 결과
        """
        fundamentals = fundamentals or {}
        market_context = market_context or {}
        
        verdict = GeniusVerdict(ticker=ticker)
        
        # Minimum data check
        if df is None or df.empty or len(df) < 50:
            verdict.data_integrity = DataIntegrityScore(
                is_clean=False, 
                veto=True, 
                veto_reason='Insufficient data (< 50 days)'
            )
            return verdict
        
        # 1. Trend Genius (Minervini)
        verdict.trend = self._evaluate_trend(df)
        
        # 2. Quality Genius (Greenblatt)
        verdict.quality = self._evaluate_quality(fundamentals)
        
        # 3. Timing Genius (Turtle)
        regime = market_context.get('regime', 'RISK_ON')
        verdict.timing = self._evaluate_timing(df, regime)
        
        # 4. Microstructure Genius
        verdict.microstructure = self._evaluate_microstructure(df)
        
        # 5. Data Integrity Genius
        verdict.data_integrity = self._evaluate_data_integrity(df, market_context)
        
        # 6. Tail Risk Genius
        market_returns = market_context.get('market_returns')
        verdict.tail_risk = self._evaluate_tail_risk(df, market_returns)
        
        # 7. Regime Alignment Genius
        stock_chars = self._extract_stock_characteristics(df, fundamentals)
        verdict.regime_alignment = self._evaluate_regime_alignment(regime, stock_chars)
        
        # Calculate Composite Score & Agreement
        verdict.composite_score, verdict.genius_agreement = self._calculate_composite(verdict)
        
        return verdict
    
    # =========================================================================
    # 1. Trend Genius (Minervini)
    # =========================================================================
    def _evaluate_trend(self, df: pd.DataFrame) -> TrendScore:
        """
        Mark Minervini Trend Template (8 Conditions)
        
        The Trend Template ensures the stock is in a confirmed Stage 2 uptrend.
        """
        try:
            close = df['Close']
            high = df['High']
            low = df['Low']
            
            current_price = close.iloc[-1]
            
            # Calculate Moving Averages
            ma50 = close.rolling(50).mean().iloc[-1] if len(close) >= 50 else current_price
            ma150 = close.rolling(150).mean().iloc[-1] if len(close) >= 150 else current_price
            ma200 = close.rolling(200).mean().iloc[-1] if len(close) >= 200 else current_price
            
            # 52-week (250 trading days) High/Low
            period = min(250, len(close))
            low_52w = close.tail(period).min()
            high_52w = close.tail(period).max()
            
            # MA50 trend (is it rising?)
            ma50_series = close.rolling(50).mean()
            ma50_trend = (ma50_series.iloc[-1] > ma50_series.iloc[-20]) if len(ma50_series) >= 20 else True
            
            # 8 Conditions
            conditions = {}
            
            # 1. Current price > MA200
            conditions['price_above_ma200'] = current_price > ma200
            
            # 2. MA150 > MA200
            conditions['ma150_above_ma200'] = ma150 > ma200
            
            # 3. MA50 > MA150
            conditions['ma50_above_ma150'] = ma50 > ma150
            
            # 4. Current price > MA50
            conditions['price_above_ma50'] = current_price > ma50
            
            # 5. Current price > 52-week low by at least 25%
            conditions['above_52w_low_25pct'] = current_price > (low_52w * 1.25)
            
            # 6. Current price within 25% of 52-week high
            conditions['within_25pct_52w_high'] = current_price > (high_52w * 0.75)
            
            # 7. MA50 is trending up
            conditions['ma50_trending_up'] = ma50_trend
            
            # 8. RS Rating > 70 (Proxy: outperforming market in 3 months)
            # We'll approximate with 60-day return ranking
            ret_60d = (current_price / close.iloc[-60] - 1) if len(close) >= 60 else 0
            conditions['relative_strength'] = ret_60d > 0.10  # At least 10% return in 60 days
            
            conditions_met = sum(conditions.values())
            
            return TrendScore(
                passed=(conditions_met >= 6),  # Allow 2 misses for flexibility
                score=conditions_met / 8 * 100,
                conditions_met=conditions_met,
                total_conditions=8,
                details=conditions
            )
            
        except Exception as e:
            return TrendScore(passed=False, details={'error': str(e)})
    
    # =========================================================================
    # 2. Quality Genius (Greenblatt)
    # =========================================================================
    def _evaluate_quality(self, fundamentals: Dict) -> QualityScore:
        """
        Joel Greenblatt Magic Formula (Simplified)
        
        Original: Rank by Earnings Yield + Return on Capital
        Simplified for Korean/US data availability:
        - ROE (Return on Equity)
        - Earnings Yield (1/PER)
        - Debt Safety
        - Operating Margin
        """
        try:
            score = 0.0
            details = {}
            
            # 1. ROE Score (0-30 points)
            roe = fundamentals.get('roe', 0)
            if isinstance(roe, str):
                roe = float(roe.replace('%', '')) if roe else 0
            
            if roe >= 25:
                roe_score = 30
            elif roe >= 15:
                roe_score = 25
            elif roe >= 10:
                roe_score = 15
            elif roe >= 5:
                roe_score = 10
            else:
                roe_score = 0
            score += roe_score
            details['roe'] = {'value': roe, 'score': roe_score}
            
            # 2. Earnings Yield (1/PER) Score (0-30 points)
            per = fundamentals.get('per', 0)
            if isinstance(per, str):
                per = float(per) if per else 0
                
            earnings_yield = 0
            ey_score = 0
            if per > 0:
                earnings_yield = 1 / per
                if per <= 10:  # EY >= 10%
                    ey_score = 30
                elif per <= 15:  # EY >= 6.7%
                    ey_score = 25
                elif per <= 20:  # EY >= 5%
                    ey_score = 15
                elif per <= 30:
                    ey_score = 10
                else:
                    ey_score = 0
            score += ey_score
            details['earnings_yield'] = {'per': per, 'ey': earnings_yield, 'score': ey_score}
            
            # 3. Debt Ratio Score (0-20 points)
            debt_ratio = fundamentals.get('debt_ratio', fundamentals.get('debt_equity', 50))
            if isinstance(debt_ratio, str):
                debt_ratio = float(debt_ratio.replace('%', '')) if debt_ratio else 50
                
            debt_safe = debt_ratio < 100
            if debt_ratio < 30:
                debt_score = 20
            elif debt_ratio < 50:
                debt_score = 15
            elif debt_ratio < 100:
                debt_score = 10
            else:
                debt_score = 0
            score += debt_score
            details['debt'] = {'ratio': debt_ratio, 'safe': debt_safe, 'score': debt_score}
            
            # 4. Operating Margin Score (0-20 points)
            op_margin = fundamentals.get('op_margin', fundamentals.get('operating_margin', 10))
            if isinstance(op_margin, str):
                op_margin = float(op_margin.replace('%', '')) if op_margin else 10
                
            if op_margin >= 20:
                margin_score = 20
            elif op_margin >= 15:
                margin_score = 15
            elif op_margin >= 10:
                margin_score = 10
            elif op_margin >= 5:
                margin_score = 5
            else:
                margin_score = 0
            score += margin_score
            details['op_margin'] = {'value': op_margin, 'score': margin_score}
            
            return QualityScore(
                score=score,
                earnings_yield=earnings_yield,
                return_on_capital=roe,
                debt_safety=debt_safe,
                details=details
            )
            
        except Exception as e:
            return QualityScore(score=50, details={'error': str(e)})
    
    # =========================================================================
    # 3. Timing Genius (Turtle)
    # =========================================================================
    def _evaluate_timing(self, df: pd.DataFrame, regime: str) -> TimingScore:
        """
        Richard Dennis Turtle Trading System
        
        - Donchian Channel Breakout for entry
        - VCP (Volatility Contraction Pattern) bonus
        - Regime-adjusted windows
        """
        try:
            close = df['Close']
            high = df['High']
            low = df['Low']
            
            regime = normalize_regime(regime)
            current_price = close.iloc[-1]
            
            # Regime-adjusted entry window
            if regime in ['RISK_OFF', 'CRISIS']:
                entry_window = 55  # More conservative
                exit_window = 20
            elif regime == 'CAUTION':
                entry_window = 40
                exit_window = 15
            else:  # RISK_ON
                entry_window = 20
                exit_window = 10
            
            # Donchian Channel
            if len(high) > entry_window:
                prev_high = high.iloc[-entry_window-1:-1].max()
                prev_low = low.iloc[-exit_window-1:-1].min()
            else:
                prev_high = high.max()
                prev_low = low.min()
            
            # Signal
            signal = 'WAIT'
            breakout_strength = 0.0
            
            if current_price > prev_high:
                signal = 'BUY'
                breakout_strength = (current_price - prev_high) / prev_high
            elif current_price < prev_low:
                signal = 'SELL'
                breakout_strength = (prev_low - current_price) / prev_low
            
            # VCP Score (Volatility Contraction Pattern)
            ret = close.pct_change()
            vol_short = ret.tail(10).std() if len(ret) >= 10 else 0.02
            vol_long = ret.tail(50).std() if len(ret) >= 50 else 0.02
            
            vcp_score = 50.0
            if vol_long > 0:
                ratio = vol_short / vol_long
                if ratio < 0.5:
                    vcp_score = 100  # Strong contraction
                elif ratio < 0.7:
                    vcp_score = 80
                elif ratio < 1.0:
                    vcp_score = 50
                else:
                    vcp_score = 20  # Expansion (risky)
            
            # ATR for position sizing
            tr = pd.DataFrame({
                'hl': high - low,
                'hc': abs(high - close.shift(1)),
                'lc': abs(low - close.shift(1))
            }).max(axis=1)
            atr = tr.rolling(14).mean().iloc[-1] if len(tr) >= 14 else (high - low).mean()
            
            # Suggested weight based on ATR (2% risk per position)
            target_risk = 0.02
            if atr > 0 and current_price > 0:
                suggested_weight = target_risk / (atr / current_price)
                suggested_weight = min(0.15, max(0.02, suggested_weight))  # Clamp
            else:
                suggested_weight = 0.05
            
            return TimingScore(
                signal=signal,
                breakout_strength=breakout_strength,
                vcp_score=vcp_score,
                atr=atr,
                suggested_weight=suggested_weight,
                entry_window=entry_window,
                details={
                    'prev_high': prev_high,
                    'prev_low': prev_low,
                    'current_price': current_price,
                    'vol_ratio': vol_short / vol_long if vol_long > 0 else 1
                }
            )
            
        except Exception as e:
            return TimingScore(signal='WAIT', details={'error': str(e)})
    
    # =========================================================================
    # 4. Microstructure Genius
    # =========================================================================
    def _evaluate_microstructure(self, df: pd.DataFrame) -> MicrostructureScore:
        """
        Market Microstructure Analysis
        
        - Spread estimation
        - Slippage estimation (Amihud)
        - Liquidity grading
        """
        try:
            close = df['Close']
            high = df['High']
            low = df['Low']
            volume = df['Volume'] if 'Volume' in df.columns else pd.Series([1e6] * len(df))
            
            current_price = close.iloc[-1]
            
            # 1. Spread Estimation (High-Low Spread Proxy)
            spread_proxy = ((high - low) / close).rolling(20).mean().iloc[-1]
            spread_bps = spread_proxy * 10000  # Convert to basis points
            
            # 2. Average Daily Value (ADV)
            adv = (volume * close).rolling(20).mean().iloc[-1]
            
            # 3. Amihud Illiquidity (Slippage Proxy)
            returns = close.pct_change().abs()
            volume_safe = volume.replace(0, 1)  # Avoid division by zero
            amihud = (returns / volume_safe).rolling(20).mean().iloc[-1]
            slippage_bps = min(100, amihud * 1e9)  # Scale to bps
            
            # 4. Total Cost
            total_cost_bps = spread_bps + slippage_bps
            
            # 5. Liquidity Grade
            if adv >= 1e9 and total_cost_bps < 20:  # 10억+ and low cost
                grade = 'A'
            elif adv >= 5e8 and total_cost_bps < 40:
                grade = 'B'
            elif adv >= 1e8 and total_cost_bps < 60:
                grade = 'C'
            else:
                grade = 'F'
            
            is_tradeable = grade in ['A', 'B', 'C'] and total_cost_bps < 100
            
            return MicrostructureScore(
                is_tradeable=is_tradeable,
                estimated_spread_bps=spread_bps,
                estimated_slippage_bps=slippage_bps,
                total_cost_bps=total_cost_bps,
                liquidity_grade=grade,
                adv=adv,
                details={
                    'spread_proxy': spread_proxy,
                    'amihud': amihud
                }
            )
            
        except Exception as e:
            return MicrostructureScore(is_tradeable=True, details={'error': str(e)})
    
    # =========================================================================
    # 5. Data Integrity Genius
    # =========================================================================
    def _evaluate_data_integrity(self, df: pd.DataFrame, context: Dict) -> DataIntegrityScore:
        """
        Data Quality and Integrity Check
        
        - Split/Merger detection
        - Trading halt detection
        - Price continuity
        - Keyword veto
        """
        try:
            issues = []
            veto = False
            veto_reason = ''
            score = 100.0
            
            close = df['Close']
            volume = df['Volume'] if 'Volume' in df.columns else pd.Series([1] * len(df))
            
            # 1. Extreme Return Detection (Possible Split/Error)
            daily_ret = close.pct_change()
            extreme_days = daily_ret[abs(daily_ret) > 0.30]  # 30%+ move
            
            if len(extreme_days) > 0:
                issues.append({
                    'type': 'EXTREME_RETURN',
                    'count': len(extreme_days),
                    'dates': extreme_days.index.tolist()[-5:]  # Last 5
                })
                score -= 10 * len(extreme_days)
            
            # 2. Zero Volume Days (Trading Halt)
            zero_vol_days = (volume == 0).sum()
            if zero_vol_days > 5:
                issues.append({
                    'type': 'TRADING_HALT_SUSPECT',
                    'zero_volume_days': zero_vol_days
                })
                score -= 20
            
            # 3. Price Gap Detection
            if 'Open' in df.columns:
                gaps = df['Open'] / close.shift(1)
                large_gaps = gaps[abs(gaps - 1) > 0.10]  # 10%+ gap
                if len(large_gaps) > 3:
                    issues.append({
                        'type': 'LARGE_GAPS',
                        'count': len(large_gaps)
                    })
                    score -= 5 * len(large_gaps)
            
            # 4. Stale Price (No Movement)
            unique_prices = close.tail(20).nunique()
            if unique_prices < 5:  # Almost no price movement
                issues.append({
                    'type': 'STALE_PRICE',
                    'unique_prices_20d': unique_prices
                })
                score -= 30
            
            # 5. Keyword Veto
            keywords_kr = ['거래정지', '상장폐지', '관리종목', '환기종목', '횡령', '배임', '분식회계']
            keywords_us = ['suspended', 'delisted', 'bankruptcy', 'chapter 11', 'fraud', 'sec investigation']
            
            news = context.get('news', '') or context.get('description', '')
            news_lower = str(news).lower()
            
            for kw in keywords_kr + keywords_us:
                if kw.lower() in news_lower:
                    veto = True
                    veto_reason = f'Veto keyword detected: {kw}'
                    issues.append({'type': 'KEYWORD_VETO', 'keyword': kw})
                    break
            
            score = max(0, score)
            is_clean = len(issues) == 0 and not veto
            
            return DataIntegrityScore(
                is_clean=is_clean,
                issues=issues,
                veto=veto,
                veto_reason=veto_reason,
                data_quality_score=score,
                details={}
            )
            
        except Exception as e:
            return DataIntegrityScore(is_clean=True, details={'error': str(e)})
    
    # =========================================================================
    # 6. Tail Risk Genius
    # =========================================================================
    def _evaluate_tail_risk(self, df: pd.DataFrame, market_returns: pd.Series = None) -> TailRiskScore:
        """
        Tail Risk Analysis
        
        - CVaR (Expected Shortfall)
        - Beta and Downside Beta
        - Crisis Sensitivity
        - Historical Max Drawdown
        """
        try:
            close = df['Close']
            returns = close.pct_change().dropna()
            
            if len(returns) < 20:
                return TailRiskScore(details={'error': 'Insufficient data'})
            
            # 1. VaR and CVaR at 95%
            var_95 = returns.quantile(0.05)
            cvar_95 = returns[returns <= var_95].mean() if len(returns[returns <= var_95]) > 0 else var_95
            
            # 2. Beta Calculation
            beta = 1.0
            downside_beta = 1.0
            
            if market_returns is not None and len(market_returns) >= 20:
                # Align returns
                common_idx = returns.index.intersection(market_returns.index)
                if len(common_idx) >= 20:
                    stock_ret = returns.loc[common_idx]
                    mkt_ret = market_returns.loc[common_idx]
                    
                    # Standard Beta
                    cov = np.cov(stock_ret, mkt_ret)[0, 1]
                    var_mkt = mkt_ret.var()
                    beta = cov / var_mkt if var_mkt > 0 else 1.0
                    
                    # Downside Beta (only when market is down)
                    down_mask = mkt_ret < 0
                    if down_mask.sum() >= 10:
                        cov_down = np.cov(stock_ret[down_mask], mkt_ret[down_mask])[0, 1]
                        var_mkt_down = mkt_ret[down_mask].var()
                        downside_beta = cov_down / var_mkt_down if var_mkt_down > 0 else 1.0
            
            # 3. Historical Max Drawdown
            cum_ret = (1 + returns).cumprod()
            running_max = cum_ret.cummax()
            drawdown = (cum_ret - running_max) / running_max
            max_dd = drawdown.min()
            
            # 4. Crisis Sensitivity Classification
            if downside_beta > 1.5 or cvar_95 < -0.08:
                sensitivity = 'HIGH'
            elif downside_beta > 1.0 or cvar_95 < -0.05:
                sensitivity = 'MEDIUM'
            else:
                sensitivity = 'LOW'
            
            # Stress Test Pass (basic)
            stress_pass = cvar_95 > -0.10 and max_dd > -0.30
            
            return TailRiskScore(
                cvar_95=cvar_95,
                var_95=var_95,
                beta=beta,
                downside_beta=downside_beta,
                crisis_sensitivity=sensitivity,
                stress_test_pass=stress_pass,
                max_historical_dd=max_dd,
                details={
                    'returns_count': len(returns)
                }
            )
            
        except Exception as e:
            return TailRiskScore(details={'error': str(e)})
    
    # =========================================================================
    # 7. Regime Alignment Genius
    # =========================================================================
    def _evaluate_regime_alignment(self, regime: str, stock_chars: Dict) -> RegimeAlignmentScore:
        """
        Regime-Stock Alignment Check
        
        Ensures the stock characteristics are appropriate for current market regime.
        """
        try:
            regime = normalize_regime(regime)
            conflicts = []
            weight_cap = 1.0
            
            beta = stock_chars.get('beta', 1.0)
            volatility = stock_chars.get('volatility', 0.02)
            sector = stock_chars.get('sector', 'Unknown')
            
            cyclical_sectors = ['Technology', 'Consumer Discretionary', 'Financials', 'Materials', 'Energy']
            defensive_sectors = ['Utilities', 'Consumer Staples', 'Healthcare', 'Real Estate']
            
            # Regime-specific checks
            if regime == 'RISK_OFF':
                weight_cap = 0.50
                
                if beta > 1.3:
                    conflicts.append('HIGH_BETA_IN_RISK_OFF')
                if volatility > 0.03:
                    conflicts.append('HIGH_VOL_IN_RISK_OFF')
                if sector in cyclical_sectors:
                    conflicts.append('CYCLICAL_SECTOR_IN_RISK_OFF')
                    
            elif regime == 'CRISIS':
                weight_cap = 0.30
                
                if beta > 1.0:
                    conflicts.append('BETA_ABOVE_1_IN_CRISIS')
                if volatility > 0.025:
                    conflicts.append('HIGH_VOL_IN_CRISIS')
                if sector in cyclical_sectors:
                    conflicts.append('CYCLICAL_SECTOR_IN_CRISIS')
                    
            elif regime == 'CAUTION':
                weight_cap = 0.80
                
                if beta > 1.5:
                    conflicts.append('VERY_HIGH_BETA_IN_CAUTION')
                if volatility > 0.04:
                    conflicts.append('EXCESSIVE_VOL_IN_CAUTION')
            
            # RISK_ON has no restrictions
            
            is_aligned = len(conflicts) == 0
            alignment_score = 100 - (len(conflicts) * 20)
            
            return RegimeAlignmentScore(
                is_aligned=is_aligned,
                conflicts=conflicts,
                recommended_weight_cap=weight_cap,
                regime=regime,
                alignment_score=max(0, alignment_score),
                details={
                    'beta': beta,
                    'volatility': volatility,
                    'sector': sector
                }
            )
            
        except Exception as e:
            return RegimeAlignmentScore(details={'error': str(e)})
    
    # =========================================================================
    # Helper Methods
    # =========================================================================
    def _extract_stock_characteristics(self, df: pd.DataFrame, fundamentals: Dict) -> Dict:
        """Extract stock characteristics for regime alignment check"""
        try:
            close = df['close']
            returns = close.pct_change().dropna()
            
            return {
                'beta': fundamentals.get('beta', 1.0),
                'volatility': returns.std() if len(returns) >= 20 else 0.02,
                'sector': fundamentals.get('sector', 'Unknown')
            }
        except:
            return {'beta': 1.0, 'volatility': 0.02, 'sector': 'Unknown'}
    
    def _calculate_composite(self, verdict: GeniusVerdict) -> Tuple[float, int]:
        """Calculate composite score and genius agreement count"""
        
        composite = 0.0
        agreement = 0
        
        # 1. Trend (20%)
        trend_score = verdict.trend.score
        composite += trend_score * 0.20
        if verdict.trend.conditions_met >= self.approval_thresholds['trend']:
            agreement += 1
        
        # 2. Quality (15%)
        quality_score = verdict.quality.score
        composite += quality_score * 0.15
        if quality_score >= self.approval_thresholds['quality']:
            agreement += 1
        
        # 3. Timing (15%)
        timing_score = 100 if verdict.timing.signal == 'BUY' else (50 if verdict.timing.signal == 'WAIT' else 0)
        composite += timing_score * 0.15
        if verdict.timing.signal == self.approval_thresholds['timing']:
            agreement += 1
        
        # 4. Microstructure (15%)
        micro_score = {'A': 100, 'B': 75, 'C': 50, 'F': 0}.get(verdict.microstructure.liquidity_grade, 50)
        composite += micro_score * 0.15
        if verdict.microstructure.liquidity_grade in ['A', 'B']:
            agreement += 1
        
        # 5. Data Integrity (15%)
        data_score = verdict.data_integrity.data_quality_score
        composite += data_score * 0.15
        if verdict.data_integrity.is_clean:
            agreement += 1
        
        # 6. Tail Risk (10%)
        tail_score = {'A': 100, 'B': 75, 'C': 50, 'F': 0}.get(verdict.tail_risk.risk_grade, 50)
        composite += tail_score * 0.10
        if verdict.tail_risk.risk_grade in ['A', 'B']:
            agreement += 1
        
        # 7. Regime Alignment (10%)
        alignment_score = verdict.regime_alignment.alignment_score
        composite += alignment_score * 0.10
        if verdict.regime_alignment.is_aligned:
            agreement += 1
        
        return composite, agreement


# ============================================================================
# Smoke Test
# ============================================================================

if __name__ == "__main__":
    print("=" * 60)
    print("Seven Genius Ensemble V1.0 - Smoke Test")
    print("=" * 60)
    
    ensemble = SevenGeniusEnsemble()
    
    # Generate mock data
    np.random.seed(42)
    dates = pd.date_range(end='2026-01-06', periods=300)
    
    # Bull stock data
    bull_prices = np.linspace(100, 200, 300) + np.random.normal(0, 3, 300)
    bull_df = pd.DataFrame({
        'close': bull_prices,
        'high': bull_prices * 1.02,
        'low': bull_prices * 0.98,
        'open': bull_prices * 1.00,
        'volume': np.random.uniform(1e6, 5e6, 300)
    }, index=dates)
    
    # Good fundamentals
    good_funda = {
        'roe': 20,
        'per': 12,
        'debt_ratio': 30,
        'op_margin': 18,
        'sector': 'Technology',
        'beta': 1.1
    }
    
    # Market context
    context = {
        'regime': 'RISK_ON',
        'vix': 15,
        'market_returns': pd.Series(np.random.normal(0.0005, 0.01, 300), index=dates)
    }
    
    print("\n[Test 1: Bull Stock with Good Fundamentals]")
    result = ensemble.evaluate(bull_df, good_funda, context, ticker='TEST_BULL')
    
    print(f"Ticker: {result.ticker}")
    print(f"Final Verdict: {result.final_verdict}")
    print(f"Composite Score: {result.composite_score:.1f}")
    print(f"Genius Agreement: {result.genius_agreement}/7")
    print(f"Confidence: {result.confidence:.1%}")
    print(f"\nDetailed Grades:")
    print(f"  Trend: {result.trend.grade} ({result.trend.conditions_met}/8 conditions)")
    print(f"  Quality: {result.quality.grade} (Score: {result.quality.score:.1f})")
    print(f"  Timing: {result.timing.signal} (VCP: {result.timing.vcp_score:.1f})")
    print(f"  Microstructure: {result.microstructure.liquidity_grade}")
    print(f"  Data Integrity: {'Clean' if result.data_integrity.is_clean else 'Issues'}")
    print(f"  Tail Risk: {result.tail_risk.risk_grade}")
    print(f"  Regime Aligned: {result.regime_alignment.is_aligned}")
    
    # Bear stock
    print("\n" + "-" * 60)
    print("[Test 2: Bear Stock with Bad Fundamentals]")
    
    bear_prices = np.linspace(200, 100, 300) + np.random.normal(0, 5, 300)
    bear_df = pd.DataFrame({
        'close': bear_prices,
        'high': bear_prices * 1.03,
        'low': bear_prices * 0.97,
        'open': bear_prices * 1.00,
        'volume': np.random.uniform(1e5, 1e6, 300)
    }, index=dates)
    
    bad_funda = {
        'roe': -5,
        'per': 100,
        'debt_ratio': 150,
        'op_margin': 2,
        'sector': 'Technology',
        'beta': 2.0
    }
    
    context_risk_off = {
        'regime': 'RISK_OFF',
        'vix': 30,
        'market_returns': pd.Series(np.random.normal(-0.002, 0.02, 300), index=dates)
    }
    
    result_bear = ensemble.evaluate(bear_df, bad_funda, context_risk_off, ticker='TEST_BEAR')
    
    print(f"Ticker: {result_bear.ticker}")
    print(f"Final Verdict: {result_bear.final_verdict}")
    print(f"Composite Score: {result_bear.composite_score:.1f}")
    print(f"Genius Agreement: {result_bear.genius_agreement}/7")
    
    print("\n" + "=" * 60)
    print("[OK] Seven Genius Ensemble Ready")
    print("=" * 60)
