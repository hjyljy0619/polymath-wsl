# -*- coding: utf-8 -*-
"""
Liquidity & Concentration Filters v1.0
======================================
[P2-1,2,3,4 Fix] 유동성/섹터/턴오버 제약 강화

헌법 준수:
- 유동성 필터 (최소 거래대금)
- 섹터 쏠림 제한 (상위 섹터 비중 상한)
- 턴오버 제한 (점수 변화 작으면 유지)
- 다중 기준 개선폭 평가
"""

from dataclasses import dataclass
from typing import Dict, List, Tuple, Optional
import json
from pathlib import Path


@dataclass
class LiquidityThresholds:
    """
    [P2-1] 유동성 하드컷 기준
    달러 거래대금(Price×Volume) 최소치
    """
    # US 시장 (달러 기준)
    US_MIN_DOLLAR_VOLUME: float = 1_000_000  # 일평균 $1M 이상
    US_MIN_MARKET_CAP: float = 100_000_000  # 시가총액 $100M 이상
    
    # KR 시장 (원화 기준)
    KR_MIN_KRW_VOLUME: float = 500_000_000  # 일평균 5억원 이상
    KR_MIN_MARKET_CAP: float = 100_000_000_000  # 시가총액 1000억원 이상
    
    # 공통
    MIN_AVG_VOLUME_DAYS: int = 20  # 거래량 평균 산출 기간


@dataclass
class SectorLimits:
    """
    [P2-2] 섹터 쏠림 제한
    상위 1~2 섹터 비중 상한
    """
    MAX_SINGLE_SECTOR_PCT: float = 0.35  # 단일 섹터 최대 35%
    MAX_TOP2_SECTORS_PCT: float = 0.55   # 상위 2개 섹터 합계 최대 55%
    MIN_SECTORS_DIVERSIFIED: int = 3     # 최소 3개 섹터 분산


@dataclass
class TurnoverLimits:
    """
    [P2-3] 턴오버 제한
    점수 변화가 작으면 유지
    """
    MIN_SCORE_DELTA_FOR_SELL: float = 15.0   # 15점 이상 하락해야 매도 고려
    MIN_SCORE_DELTA_FOR_BUY: float = 10.0    # 10점 이상 상승해야 신규 매수
    MAX_WEEKLY_TURNOVER_PCT: float = 0.30    # 주간 최대 30% 교체
    HOLD_PRIORITY_BONUS: float = 5.0         # 기존 보유 종목 보너스 점수


class LiquiditySectorFilter:
    """
    유동성 및 섹터 필터 통합
    """
    
    def __init__(self, config_path: str = 'deployment_config.json'):
        self.liquidity = LiquidityThresholds()
        self.sector_limits = SectorLimits()
        self.turnover_limits = TurnoverLimits()
        
        self._load_config(config_path)
    
    def _load_config(self, config_path: str):
        """설정에서 임계값 로드"""
        try:
            with open(config_path, 'r', encoding='utf-8') as f:
                config = json.load(f)
            
            # liquidity_filters 섹션
            lf = config.get('liquidity_filters', {})
            if lf:
                self.liquidity.US_MIN_DOLLAR_VOLUME = lf.get('us_min_dollar_volume', 1_000_000)
                self.liquidity.KR_MIN_KRW_VOLUME = lf.get('kr_min_krw_volume', 500_000_000)
            
            # sector_limits 섹션
            sl = config.get('sector_limits', {})
            if sl:
                self.sector_limits.MAX_SINGLE_SECTOR_PCT = sl.get('max_single_sector', 0.35)
                self.sector_limits.MAX_TOP2_SECTORS_PCT = sl.get('max_top2_sectors', 0.55)
                
        except Exception as e:
            print(f"[LiquidityFilter] Config load failed: {e}, using defaults")
    
    def filter_by_liquidity(self, candidates: List[dict], market: str = 'US') -> List[dict]:
        """
        [P2-1] 유동성 필터 적용
        
        Args:
            candidates: 후보 종목 리스트 [{'ticker': ..., 'price': ..., 'avg_volume': ...}, ...]
            market: 'US' 또는 'KR'
            
        Returns:
            list: 필터 통과한 종목만
        """
        filtered = []
        removed_count = 0
        
        for stock in candidates:
            price = stock.get('price', 0)
            avg_volume = stock.get('avg_volume', 0)
            
            if price <= 0 or avg_volume <= 0:
                removed_count += 1
                continue
            
            dollar_volume = price * avg_volume
            
            if market == 'US':
                if dollar_volume >= self.liquidity.US_MIN_DOLLAR_VOLUME:
                    filtered.append(stock)
                else:
                    removed_count += 1
            else:  # KR
                if dollar_volume >= self.liquidity.KR_MIN_KRW_VOLUME:
                    filtered.append(stock)
                else:
                    removed_count += 1
        
        if removed_count > 0:
            print(f"[LiquidityFilter] Removed {removed_count} stocks due to low liquidity")
        
        return filtered
    
    def check_sector_concentration(self, portfolio: List[dict]) -> Tuple[bool, List[str]]:
        """
        [P2-2] 섹터 쏠림 검사
        
        Args:
            portfolio: 포트폴리오 [{'ticker': ..., 'sector': ..., 'weight': ...}, ...]
            
        Returns:
            (is_valid, warnings)
        """
        if not portfolio:
            return True, []
        
        # 섹터별 비중 집계
        sector_weights: Dict[str, float] = {}
        total_weight = 0
        
        for stock in portfolio:
            sector = stock.get('sector', 'Unknown')
            weight = stock.get('weight', 0)
            sector_weights[sector] = sector_weights.get(sector, 0) + weight
            total_weight += weight
        
        if total_weight == 0:
            return True, []
        
        # 비중 비율 계산
        warnings = []
        is_valid = True
        
        sorted_sectors = sorted(sector_weights.items(), key=lambda x: x[1], reverse=True)
        
        # 1. 단일 섹터 상한
        if sorted_sectors:
            top_sector, top_weight = sorted_sectors[0]
            top_pct = top_weight / total_weight
            
            if top_pct > self.sector_limits.MAX_SINGLE_SECTOR_PCT:
                warnings.append(f"섹터 쏠림: {top_sector} {top_pct:.1%} > {self.sector_limits.MAX_SINGLE_SECTOR_PCT:.0%}")
                is_valid = False
        
        # 2. 상위 2개 섹터 합계
        if len(sorted_sectors) >= 2:
            top2_weight = sorted_sectors[0][1] + sorted_sectors[1][1]
            top2_pct = top2_weight / total_weight
            
            if top2_pct > self.sector_limits.MAX_TOP2_SECTORS_PCT:
                warnings.append(f"상위 2섹터 집중: {top2_pct:.1%} > {self.sector_limits.MAX_TOP2_SECTORS_PCT:.0%}")
        
        # 3. 최소 분산
        if len(sorted_sectors) < self.sector_limits.MIN_SECTORS_DIVERSIFIED:
            warnings.append(f"섹터 분산 부족: {len(sorted_sectors)} < {self.sector_limits.MIN_SECTORS_DIVERSIFIED}")
        
        return is_valid, warnings
    
    def apply_turnover_control(self, 
                               current_holdings: List[str],
                               new_candidates: List[dict],
                               prev_scores: Dict[str, float]) -> List[dict]:
        """
        [P2-3] 턴오버 제어 적용
        
        점수 변화가 작으면 기존 보유 유지
        
        Args:
            current_holdings: 현재 보유 종목 리스트
            new_candidates: 신규 후보 리스트 [{'ticker': ..., 'score': ...}, ...]
            prev_scores: 이전 점수 {'ticker': score, ...}
            
        Returns:
            list: 조정된 후보 리스트
        """
        adjusted = []
        
        for candidate in new_candidates:
            ticker = candidate.get('ticker', '')
            new_score = candidate.get('score', 0)
            prev_score = prev_scores.get(ticker, 0)
            
            is_holding = ticker in current_holdings
            score_delta = new_score - prev_score
            
            # 보유 종목 보너스
            if is_holding:
                candidate['score'] = new_score + self.turnover_limits.HOLD_PRIORITY_BONUS
                candidate['hold_bonus_applied'] = True
            
            # 매도 임계값 체크
            if is_holding and score_delta < 0:
                if abs(score_delta) < self.turnover_limits.MIN_SCORE_DELTA_FOR_SELL:
                    # 점수 하락이 작으면 유지
                    candidate['turnover_blocked'] = 'keep'
            
            adjusted.append(candidate)
        
        return adjusted
    
    def evaluate_multi_criteria_improvement(self,
                                           new_result: dict,
                                           baseline_result: dict) -> Tuple[bool, Dict[str, float]]:
        """
        [P2-4] 다중 기준 개선폭 평가
        
        단일 값이 아닌 복합 기준으로 평가:
        - (a) 비용 포함 순성과
        - (b) MDD/회복기간
        - (c) 턴오버 포함
        
        Args:
            new_result: 신규 파라미터 결과
            baseline_result: 기준 파라미터 결과
            
        Returns:
            (is_improved, scores_breakdown)
        """
        improvements = {}
        is_improved = True
        
        # (a) 비용 포함 순성과
        new_net_return = new_result.get('total_return', 0) - new_result.get('total_cost', 0)
        base_net_return = baseline_result.get('total_return', 0) - baseline_result.get('total_cost', 0)
        improvements['net_return'] = new_net_return - base_net_return
        
        if improvements['net_return'] < 0.02:  # 2% 이상 개선 필요
            is_improved = False
        
        # (b) MDD 개선
        new_mdd = abs(new_result.get('mdd', 0))
        base_mdd = abs(baseline_result.get('mdd', 0))
        improvements['mdd'] = base_mdd - new_mdd  # 감소가 개선
        
        if new_mdd > base_mdd * 1.1:  # 10% 이상 악화 불가
            is_improved = False
        
        # (c) 회복기간 개선
        new_recovery = new_result.get('recovery_days', 999)
        base_recovery = baseline_result.get('recovery_days', 999)
        improvements['recovery'] = base_recovery - new_recovery
        
        # (d) 턴오버 (낮을수록 좋음)
        new_turnover = new_result.get('turnover', 0)
        base_turnover = baseline_result.get('turnover', 0)
        improvements['turnover'] = base_turnover - new_turnover
        
        if new_turnover > base_turnover * 1.5:  # 50% 이상 증가 불가
            is_improved = False
        
        # 종합 판정
        improvement_score = (
            improvements['net_return'] * 100 +  # 수익 가중치 높음
            improvements['mdd'] * 50 +
            improvements['recovery'] * 0.1 +
            improvements['turnover'] * 10
        )
        improvements['composite_score'] = improvement_score
        
        return is_improved, improvements


# =========================================================================
# 싱글톤 및 편의 함수
# =========================================================================

_filter: Optional[LiquiditySectorFilter] = None


def get_filter() -> LiquiditySectorFilter:
    """싱글톤 필터 반환"""
    global _filter
    if _filter is None:
        _filter = LiquiditySectorFilter()
    return _filter


# =========================================================================
# 테스트
# =========================================================================

if __name__ == "__main__":
    print("=" * 60)
    print("Liquidity & Sector Filters v1.0 - Test")
    print("=" * 60)
    
    f = LiquiditySectorFilter()
    
    # 1. 유동성 필터 테스트
    print("\n[1] Liquidity Filter Test:")
    mock_stocks = [
        {'ticker': 'AAPL', 'price': 180, 'avg_volume': 10_000_000},
        {'ticker': 'TINY', 'price': 5, 'avg_volume': 10_000},
    ]
    result = f.filter_by_liquidity(mock_stocks, 'US')
    print(f"   Input: 2, Output: {len(result)} (low liquidity removed)")
    
    # 2. 섹터 집중 테스트
    print("\n[2] Sector Concentration Test:")
    mock_portfolio = [
        {'ticker': 'AAPL', 'sector': 'Tech', 'weight': 0.4},
        {'ticker': 'MSFT', 'sector': 'Tech', 'weight': 0.3},
        {'ticker': 'JPM', 'sector': 'Finance', 'weight': 0.3},
    ]
    is_valid, warnings = f.check_sector_concentration(mock_portfolio)
    print(f"   Valid: {is_valid}, Warnings: {warnings}")
    
    # 3. 다중 기준 평가 테스트
    print("\n[3] Multi-criteria Improvement Test:")
    new_r = {'total_return': 0.15, 'total_cost': 0.01, 'mdd': 0.12, 'turnover': 1.5}
    base_r = {'total_return': 0.10, 'total_cost': 0.01, 'mdd': 0.15, 'turnover': 2.0}
    improved, scores = f.evaluate_multi_criteria_improvement(new_r, base_r)
    print(f"   Improved: {improved}, Composite: {scores['composite_score']:.2f}")
    
    print("\n[OK] Filters Ready")
