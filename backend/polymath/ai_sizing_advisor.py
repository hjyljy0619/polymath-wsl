# -*- coding: utf-8 -*-
"""
AI Sizing Advisor v1.0 (역할 5: 리스크/사이징 컨트롤러)
====================================================
"무엇을 사느냐"만큼 중요한 "얼마를 사느냐"를 자동화

목적:
- 레짐/변동성/상관 구조 기반으로 포지션 사이징
- 목표 변동성, 최대 낙폭 예산, 집중도 제한 적용
- 큰 손실을 피하면서 장기 생존

출력:
- target_vol: 목표 변동성
- max_position_pct: 단일 포지션 최대 비중
- max_sector_pct: 단일 섹터 최대 비중
- cash_reserve: 현금 보유 비율
- leverage: 레버리지 (보통 1.0)
- rationale: 권고 근거

사용:
    advisor = AISizingAdvisor()
    rec = advisor.recommend_sizing(regime='CAUTION', vix=25, portfolio_value=100000)
"""

import json
import os
from datetime import datetime
from pathlib import Path
from dataclasses import dataclass, field, asdict
from typing import Dict, Optional


@dataclass
class SizingRecommendation:
    """사이징 권고"""
    recommendation_date: str = field(default_factory=lambda: datetime.now().strftime('%Y-%m-%d'))
    regime: str = "NORMAL"
    vix: float = 20.0
    
    # 핵심 권고 값
    target_vol: float = 0.15  # 연간 목표 변동성
    max_position_pct: float = 0.10  # 단일 종목 최대 비중
    max_sector_pct: float = 0.35  # 단일 섹터 최대 비중
    cash_reserve: float = 0.10  # 현금 보유 비율
    leverage: float = 1.0  # 레버리지 (1.0 = no leverage)
    
    # 추가 제한
    max_stocks: int = 10  # 최대 보유 종목 수
    min_stock_weight: float = 0.02  # 최소 포지션 크기
    
    # 메타
    confidence: float = 0.7
    rationale: str = ""
    warnings: list = field(default_factory=list)
    
    def to_dict(self) -> dict:
        return asdict(self)


class AISizingAdvisor:
    """
    AI 사이징 어드바이저
    
    레짐/변동성 기반 동적 포지션 사이징 권고
    """
    
    # 레짐별 기본 설정
    REGIME_CONFIGS = {
        'RISK_ON': {
            'target_vol': 0.20,
            'max_position_pct': 0.15,
            'max_sector_pct': 0.40,
            'cash_reserve': 0.05,
            'max_stocks': 12,
            'leverage': 1.0
        },
        'NORMAL': {
            'target_vol': 0.15,
            'max_position_pct': 0.10,
            'max_sector_pct': 0.35,
            'cash_reserve': 0.10,
            'max_stocks': 10,
            'leverage': 1.0
        },
        'CAUTION': {
            'target_vol': 0.12,
            'max_position_pct': 0.08,
            'max_sector_pct': 0.30,
            'cash_reserve': 0.20,
            'max_stocks': 8,
            'leverage': 1.0
        },
        'RISK_OFF': {
            'target_vol': 0.08,
            'max_position_pct': 0.05,
            'max_sector_pct': 0.25,
            'cash_reserve': 0.40,
            'max_stocks': 5,
            'leverage': 1.0
        },
        'CRISIS': {
            'target_vol': 0.05,
            'max_position_pct': 0.03,
            'max_sector_pct': 0.20,
            'cash_reserve': 0.70,
            'max_stocks': 3,
            'leverage': 1.0
        }
    }
    
    # VIX 기반 조정
    VIX_ADJUSTMENTS = {
        # (min_vix, max_vix): adjustment_factor
        (0, 15): {'vol_mult': 1.2, 'position_mult': 1.1, 'cash_mult': 0.8},
        (15, 20): {'vol_mult': 1.0, 'position_mult': 1.0, 'cash_mult': 1.0},
        (20, 25): {'vol_mult': 0.9, 'position_mult': 0.9, 'cash_mult': 1.2},
        (25, 30): {'vol_mult': 0.75, 'position_mult': 0.8, 'cash_mult': 1.5},
        (30, 40): {'vol_mult': 0.6, 'position_mult': 0.6, 'cash_mult': 2.0},
        (40, 100): {'vol_mult': 0.4, 'position_mult': 0.4, 'cash_mult': 3.0},
    }
    
    def __init__(self, config_path: str = 'deployment_config.json'):
        self.config_path = Path(config_path)
        self.config = self._load_config()
    
    def _load_config(self) -> dict:
        if self.config_path.exists():
            try:
                with open(self.config_path, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except:
                pass
        return {}
    
    def recommend_sizing(self, regime: str = 'NORMAL', 
                         vix: float = None,
                         portfolio_value: float = None,
                         recent_mdd: float = None,
                         correlation_avg: float = None) -> SizingRecommendation:
        """
        사이징 권고 생성
        
        Args:
            regime: 현재 시장 레짐
            vix: 현재 VIX (없으면 자동 조회)
            portfolio_value: 포트폴리오 가치 (달러)
            recent_mdd: 최근 MDD
            correlation_avg: 보유 종목 평균 상관관계
            
        Returns:
            SizingRecommendation 객체
        """
        # VIX 자동 조회
        if vix is None:
            vix = self._get_current_vix()
        
        # 기본 레짐 설정 가져오기
        base_config = self.REGIME_CONFIGS.get(regime, self.REGIME_CONFIGS['NORMAL']).copy()
        
        # VIX 기반 조정
        vix_adj = self._get_vix_adjustment(vix)
        
        target_vol = base_config['target_vol'] * vix_adj['vol_mult']
        max_position = base_config['max_position_pct'] * vix_adj['position_mult']
        cash_reserve = min(0.8, base_config['cash_reserve'] * vix_adj['cash_mult'])
        
        # 상관관계 조정 (높은 상관 = 더 분산)
        if correlation_avg and correlation_avg > 0.6:
            max_position *= 0.8  # 20% 추가 제한
        
        # MDD 조정 (최근 손실 = 더 보수적)
        if recent_mdd and abs(recent_mdd) > 0.10:
            target_vol *= 0.8
            cash_reserve = min(0.8, cash_reserve * 1.3)
        
        warnings = []
        
        # 경고 생성
        if vix > 30:
            warnings.append(f"VIX {vix:.1f} is elevated - extreme caution advised")
        if regime == 'CRISIS':
            warnings.append("CRISIS regime - minimal exposure recommended")
        if cash_reserve > 0.5:
            warnings.append(f"High cash reserve {cash_reserve*100:.0f}% - check if appropriate")
        
        # Rationale 생성
        rationale = self._generate_rationale(regime, vix, target_vol, cash_reserve)
        
        rec = SizingRecommendation(
            regime=regime,
            vix=vix,
            target_vol=round(target_vol, 3),
            max_position_pct=round(max_position, 3),
            max_sector_pct=base_config['max_sector_pct'],
            cash_reserve=round(cash_reserve, 2),
            leverage=base_config['leverage'],
            max_stocks=base_config['max_stocks'],
            min_stock_weight=0.02,
            confidence=self._calculate_confidence(vix),
            rationale=rationale,
            warnings=warnings
        )
        
        # 저장
        self._save_recommendation(rec)
        
        return rec
    
    def _get_current_vix(self) -> float:
        """현재 VIX 조회"""
        try:
            import yfinance as yf
            vix_df = yf.download('^VIX', period='5d', progress=False, auto_adjust=True)
            if not vix_df.empty:
                return float(vix_df['Close'].iloc[-1])
        except:
            pass
        return 20.0  # 기본값
    
    def _get_vix_adjustment(self, vix: float) -> dict:
        """VIX 기반 조정 계수"""
        for (min_v, max_v), adj in self.VIX_ADJUSTMENTS.items():
            if min_v <= vix < max_v:
                return adj
        return {'vol_mult': 0.4, 'position_mult': 0.4, 'cash_mult': 3.0}
    
    def _generate_rationale(self, regime: str, vix: float, target_vol: float, cash: float) -> str:
        """권고 근거 생성"""
        vix_level = "낮음" if vix < 18 else ("보통" if vix < 25 else ("높음" if vix < 35 else "매우 높음"))
        
        return (f"레짐 {regime}, VIX {vix:.1f}({vix_level}) 기준 사이징 권고.\n"
                f"목표 변동성 {target_vol*100:.1f}%, 현금 비중 {cash*100:.0f}%.\n"
                f"시장 불확실성에 따라 포지션 크기 조정됨.")
    
    def _calculate_confidence(self, vix: float) -> float:
        """신뢰도 계산 (VIX 높을수록 불확실)"""
        if vix < 20:
            return 0.8
        elif vix < 30:
            return 0.7
        elif vix < 40:
            return 0.6
        else:
            return 0.5
    
    def _save_recommendation(self, rec: SizingRecommendation):
        """권고 저장"""
        try:
            path = Path('sizing_recommendation.json')
            with open(path, 'w', encoding='utf-8') as f:
                json.dump(rec.to_dict(), f, indent=2, ensure_ascii=False)
        except:
            pass
    
    def calculate_position_size(self, rec: SizingRecommendation, 
                                stock_volatility: float,
                                portfolio_value: float) -> float:
        """
        개별 종목 포지션 크기 계산
        
        Args:
            rec: 사이징 권고
            stock_volatility: 종목 연간 변동성
            portfolio_value: 포트폴리오 가치
            
        Returns:
            권장 포지션 크기 (달러)
        """
        if stock_volatility <= 0:
            return 0
        
        # 목표 변동성 기반 사이징
        # position_weight = target_vol / stock_vol (단순화)
        weight = rec.target_vol / stock_volatility
        
        # 최대/최소 제한
        weight = max(rec.min_stock_weight, min(rec.max_position_pct, weight))
        
        # 현금 보유 고려
        available_capital = portfolio_value * (1 - rec.cash_reserve)
        
        position_size = available_capital * weight
        
        return round(position_size, 2)
    
    def get_llm_sizing_advice(self, context: dict) -> Optional[str]:
        """LLM 기반 사이징 조언 (선택적)"""
        try:
            api_key = os.environ.get('OPENAI_API_KEY')
            if not api_key:
                return None
            
            from openai import OpenAI
            client = OpenAI(api_key=api_key)
            
            prompt = f"""As a risk management expert, provide brief sizing advice:

Context:
- Regime: {context.get('regime')}
- VIX: {context.get('vix')}
- Recent MDD: {context.get('recent_mdd')}
- Portfolio Value: ${context.get('portfolio_value', 'Unknown'):,}

Provide 2-3 sentences of specific, actionable sizing advice in Korean."""

            response = client.chat.completions.create(
                model="gpt-4-turbo",
                messages=[{"role": "user", "content": prompt}],
                max_tokens=200,
                temperature=0.3
            )
            
            return response.choices[0].message.content
            
        except Exception as e:
            print(f"[SizingAdvisor] LLM advice skipped: {e}")
            return None


# === Test ===
if __name__ == "__main__":
    print("=" * 60)
    print("AI Sizing Advisor v1.0 - Test")
    print("=" * 60)
    
    advisor = AISizingAdvisor()
    
    # 다양한 레짐 테스트
    test_cases = [
        ('RISK_ON', 15),
        ('NORMAL', 20),
        ('CAUTION', 28),
        ('RISK_OFF', 35),
        ('CRISIS', 50)
    ]
    
    print("\n[1] Testing sizing recommendations:")
    for regime, vix in test_cases:
        rec = advisor.recommend_sizing(regime=regime, vix=vix)
        print(f"\n   {regime} (VIX={vix}):")
        print(f"   - Target Vol: {rec.target_vol*100:.1f}%")
        print(f"   - Max Position: {rec.max_position_pct*100:.1f}%")
        print(f"   - Cash Reserve: {rec.cash_reserve*100:.0f}%")
        print(f"   - Max Stocks: {rec.max_stocks}")
    
    # 포지션 크기 계산 테스트
    print("\n[2] Position size calculation:")
    rec = advisor.recommend_sizing(regime='NORMAL', vix=22)
    position = advisor.calculate_position_size(rec, stock_volatility=0.35, portfolio_value=100000)
    print(f"   For stock with 35% vol, portfolio $100k: ${position:,.0f}")
    
    print("\n[OK] AI Sizing Advisor Ready")
