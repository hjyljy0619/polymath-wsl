# -*- coding: utf-8 -*-
"""
Alpha Experts v39
=================
다중 전문가 앙상블로 정교한 종목 선별

핵심:
- MomentumExpert: 추세 강도 기반
- ValueExpert: 가치 지표 기반
- QualityExpert: 품질 지표 기반
- DefenseExpert: 방어 성향 기반
- 레짐별 가중치 동적 조정
"""

import numpy as np
import pandas as pd
from typing import Dict, List, Tuple, Optional

class BaseExpert:
    """전문가 베이스 클래스"""
    
    def __init__(self, name: str, weight: float = 1.0):
        self.name = name
        self.base_weight = weight
        self.current_weight = weight
        
    def score(self, stock_data: dict) -> float:
        """점수 계산 (0-100)"""
        raise NotImplementedError
        
    def set_regime_weight(self, regime: str):
        """레짐별 가중치 조정"""
        pass


class MomentumExpert(BaseExpert):
    """
    모멘텀 전문가
    - 단기/중기/장기 모멘텀 종합
    - 가속도(모멘텀의 변화율) 고려
    """
    
    def __init__(self, weight: float = 1.0):
        super().__init__("Momentum", weight)
        
    def score(self, stock_data: dict) -> float:
        score = 50.0  # 기본점
        
        # 20일 모멘텀
        ret_20d = stock_data.get('ret_20d', 0)
        if ret_20d > 0.10:
            score += 20
        elif ret_20d > 0.05:
            score += 15
        elif ret_20d > 0.02:
            score += 10
        elif ret_20d > 0:
            score += 5
        elif ret_20d > -0.05:
            score -= 5
        else:
            score -= 15
        
        # 60일 모멘텀
        ret_60d = stock_data.get('ret_60d', 0)
        if ret_60d > 0.15:
            score += 15
        elif ret_60d > 0.05:
            score += 10
        elif ret_60d > 0:
            score += 5
        else:
            score -= 10
        
        # 모멘텀 가속도 (20d vs 60d)
        if ret_20d > ret_60d / 3 and ret_20d > 0:
            score += 10  # 가속 중
        elif ret_20d < 0 and ret_60d > 0:
            score -= 10  # 감속 중
        
        # RS (상대강도)
        rs = stock_data.get('rs', 0)
        if rs > 0.1:
            score += 10
        elif rs > 0:
            score += 5
        elif rs < -0.1:
            score -= 10
        
        return max(0, min(100, score))
    
    def set_regime_weight(self, regime: str):
        if regime == 'RISK_ON':
            self.current_weight = self.base_weight * 1.2
        elif regime in ['RISK_OFF', 'CRISIS']:
            self.current_weight = self.base_weight * 0.8
        else:
            self.current_weight = self.base_weight


class ValueExpert(BaseExpert):
    """
    가치 전문가
    - PER, PBR 기반 저평가 판단
    - 극단값 페널티
    """
    
    def __init__(self, weight: float = 1.0):
        super().__init__("Value", weight)
    
    def score(self, stock_data: dict) -> float:
        score = 50.0
        
        per = stock_data.get('per', 0)
        pbr = stock_data.get('pbr', 0)
        
        # PER 점수 (낮을수록 좋음, 단 음수/극단값 제외)
        if per <= 0:
            score -= 10  # 적자 기업
        elif per < 10:
            score += 15  # 저평가
        elif per < 15:
            score += 10
        elif per < 25:
            score += 5
        elif per < 50:
            score -= 5
        else:
            score -= 15  # 고평가
        
        # PBR 점수
        if pbr <= 0:
            score -= 10
        elif pbr < 1:
            score += 15  # 자산가치 대비 저평가
        elif pbr < 2:
            score += 10
        elif pbr < 4:
            score += 5
        elif pbr < 8:
            score -= 5
        else:
            score -= 15
        
        # 배당률 (있으면 보너스)
        div_yield = stock_data.get('dividend_yield', 0)
        if div_yield > 0.04:
            score += 10
        elif div_yield > 0.02:
            score += 5
        
        return max(0, min(100, score))
    
    def set_regime_weight(self, regime: str):
        if regime in ['RISK_OFF', 'CRISIS']:
            self.current_weight = self.base_weight * 1.3  # 하락장에서 가치주 선호
        else:
            self.current_weight = self.base_weight


class QualityExpert(BaseExpert):
    """
    품질 전문가
    - ROE, 부채비율 기반
    - 안정성 중시
    """
    
    def __init__(self, weight: float = 1.0):
        super().__init__("Quality", weight)
    
    def score(self, stock_data: dict) -> float:
        score = 50.0
        
        roe = stock_data.get('roe', 0)
        debt_ratio = stock_data.get('debt_equity', 0)
        
        # ROE 점수 (높을수록 좋음)
        if roe > 0.25:
            score += 20
        elif roe > 0.15:
            score += 15
        elif roe > 0.10:
            score += 10
        elif roe > 0.05:
            score += 5
        elif roe > 0:
            pass  # 중립
        else:
            score -= 15  # 음수 ROE
        
        # 부채비율 (낮을수록 좋음)
        if debt_ratio < 30:
            score += 15
        elif debt_ratio < 50:
            score += 10
        elif debt_ratio < 100:
            score += 5
        elif debt_ratio < 200:
            score -= 5
        else:
            score -= 15  # 과다 부채
        
        # 수익 안정성 (있으면)
        earnings_stability = stock_data.get('earnings_stability', None)
        if earnings_stability is not None:
            if earnings_stability > 0.8:
                score += 10
            elif earnings_stability < 0.5:
                score -= 10
        
        return max(0, min(100, score))
    
    def set_regime_weight(self, regime: str):
        if regime in ['RISK_OFF', 'CRISIS']:
            self.current_weight = self.base_weight * 1.2  # 하락장에서 품질 중시
        else:
            self.current_weight = self.base_weight


class DefenseExpert(BaseExpert):
    """
    방어 전문가
    - Crisis Alpha (하락장 성과)
    - 변동성, MDD 기반
    """
    
    def __init__(self, weight: float = 1.0):
        super().__init__("Defense", weight)
    
    def score(self, stock_data: dict) -> float:
        score = 50.0
        
        # Crisis Alpha
        has_crisis_alpha = stock_data.get('crisis_alpha', False)
        ca_score = stock_data.get('crisis_alpha_score', 0)
        
        if has_crisis_alpha:
            score += 15 + min(ca_score * 10, 15)  # 최대 +30
        
        # 변동성 (낮을수록 좋음)
        volatility = stock_data.get('volatility', 0.3)
        if volatility < 0.15:
            score += 15
        elif volatility < 0.25:
            score += 10
        elif volatility < 0.35:
            score += 5
        elif volatility > 0.50:
            score -= 15
        
        # MDD (낮을수록 좋음)
        mdd = stock_data.get('mdd', 0.2)
        if mdd < 0.10:
            score += 15
        elif mdd < 0.20:
            score += 10
        elif mdd < 0.30:
            score += 5
        elif mdd > 0.40:
            score -= 15
        
        # 베타 (낮을수록 방어적)
        beta = stock_data.get('beta', 1.0)
        if beta < 0.5:
            score += 10
        elif beta < 0.8:
            score += 5
        elif beta > 1.2:
            score -= 10
        
        return max(0, min(100, score))
    
    def set_regime_weight(self, regime: str):
        if regime == 'CRISIS':
            self.current_weight = self.base_weight * 2.0  # 위기 시 방어 전문가 2배
        elif regime == 'RISK_OFF':
            self.current_weight = self.base_weight * 1.5
        elif regime == 'RISK_ON':
            self.current_weight = self.base_weight * 0.7
        else:
            self.current_weight = self.base_weight


class AlphaExpertEnsemble:
    """
    전문가 앙상블
    - 4개 전문가 점수 가중 평균
    - 레짐별 가중치 동적 조정
    """
    
    def __init__(self):
        self.experts = [
            MomentumExpert(weight=1.0),
            ValueExpert(weight=0.8),
            QualityExpert(weight=0.9),
            DefenseExpert(weight=1.0)
        ]
        self.current_regime = 'RISK_ON'
    
    def set_regime(self, regime: str):
        """레짐 설정 및 가중치 조정"""
        self.current_regime = regime
        for expert in self.experts:
            expert.set_regime_weight(regime)
    
    def score_stock(self, stock_data: dict) -> dict:
        """
        개별 종목 점수 계산
        
        Args:
            stock_data: 종목 데이터 딕셔너리
            
        Returns:
            dict: {
                'total_score': float,
                'expert_scores': {expert_name: score},
                'weights': {expert_name: weight}
            }
        """
        expert_scores = {}
        weighted_sum = 0
        weight_sum = 0
        
        for expert in self.experts:
            score = expert.score(stock_data)
            weight = expert.current_weight
            
            expert_scores[expert.name] = score
            weighted_sum += score * weight
            weight_sum += weight
        
        total_score = weighted_sum / weight_sum if weight_sum > 0 else 50
        
        return {
            'total_score': round(total_score, 1),
            'expert_scores': expert_scores,
            'weights': {e.name: round(e.current_weight, 2) for e in self.experts},
            'regime': self.current_regime
        }
    
    def rank_stocks(self, stocks_data: List[dict]) -> List[dict]:
        """
        종목 리스트 점수 계산 및 순위화
        
        Args:
            stocks_data: [{'ticker': ..., 'ret_20d': ..., ...}, ...]
            
        Returns:
            list: 점수순 정렬된 결과
        """
        results = []
        
        for stock in stocks_data:
            score_result = self.score_stock(stock)
            results.append({
                'ticker': stock.get('ticker', 'Unknown'),
                **score_result
            })
        
        # 점수순 정렬
        results.sort(key=lambda x: x['total_score'], reverse=True)
        
        return results
    
    def get_expert_summary(self) -> dict:
        """전문가 현황 요약"""
        return {
            'regime': self.current_regime,
            'experts': [
                {
                    'name': e.name,
                    'base_weight': e.base_weight,
                    'current_weight': e.current_weight
                }
                for e in self.experts
            ]
        }


# === Standalone Test ===
if __name__ == "__main__":
    print("=" * 60)
    print("Alpha Experts v39 - Test")
    print("=" * 60)
    
    ensemble = AlphaExpertEnsemble()
    
    # 테스트 종목 데이터
    test_stocks = [
        {
            'ticker': 'AAPL',
            'ret_20d': 0.08, 'ret_60d': 0.15, 'rs': 0.05,
            'per': 28, 'pbr': 45, 'dividend_yield': 0.005,
            'roe': 0.85, 'debt_equity': 180,
            'crisis_alpha': False, 'volatility': 0.25, 'mdd': 0.15, 'beta': 1.2
        },
        {
            'ticker': 'JNJ',
            'ret_20d': 0.03, 'ret_60d': 0.05, 'rs': 0.02,
            'per': 15, 'pbr': 5, 'dividend_yield': 0.03,
            'roe': 0.20, 'debt_equity': 50,
            'crisis_alpha': True, 'crisis_alpha_score': 0.7, 'volatility': 0.15, 'mdd': 0.10, 'beta': 0.6
        },
        {
            'ticker': 'TSLA',
            'ret_20d': 0.15, 'ret_60d': 0.25, 'rs': 0.20,
            'per': 80, 'pbr': 15, 'dividend_yield': 0,
            'roe': 0.15, 'debt_equity': 30,
            'crisis_alpha': False, 'volatility': 0.55, 'mdd': 0.40, 'beta': 2.0
        }
    ]
    
    # RISK_ON 모드
    print("\n[1] RISK_ON Mode:")
    ensemble.set_regime('RISK_ON')
    results = ensemble.rank_stocks(test_stocks)
    for r in results:
        print(f"   {r['ticker']}: {r['total_score']:.1f}")
        for exp, score in r['expert_scores'].items():
            print(f"      {exp}: {score:.0f}")
    
    # RISK_OFF 모드
    print("\n[2] RISK_OFF Mode:")
    ensemble.set_regime('RISK_OFF')
    results = ensemble.rank_stocks(test_stocks)
    for r in results:
        print(f"   {r['ticker']}: {r['total_score']:.1f}")
    
    # CRISIS 모드
    print("\n[3] CRISIS Mode:")
    ensemble.set_regime('CRISIS')
    results = ensemble.rank_stocks(test_stocks)
    for r in results:
        print(f"   {r['ticker']}: {r['total_score']:.1f}")
    
    # 전문가 요약
    print("\n[4] Expert Summary (CRISIS):")
    summary = ensemble.get_expert_summary()
    for e in summary['experts']:
        print(f"   {e['name']}: base={e['base_weight']}, current={e['current_weight']}")
    
    print("\n[OK] Alpha Experts Ready")
