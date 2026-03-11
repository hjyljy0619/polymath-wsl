# -*- coding: utf-8 -*-
"""
Qualitative Learner v42
=======================
정성 데이터(뉴스/센티먼트) 유효성 학습기

[v42 개선]
- news_score 표준화 (z-score → sigmoid)
- 데이터 품질 경고 추가
- 자동 정규ed 적용

목표: "뉴스 점수가 높으면 실제로 수익이 나는가?"를 레짐별로 학습
"""

import os
import json
import numpy as np
import pandas as pd
from datetime import datetime, timedelta
from pathlib import Path

# 상태 파일 경로
LEARNER_STATE_PATH = Path('qualitative_learner_memory.json')

class QualitativeLearner:
    def __init__(self, memory_days: int = 90):
        self.memory_days = memory_days
        self.state = self._load_state()
        
        # 기본 가중치 (학습 데이터 없을 때 사용)
        self.BASE_WEIGHTS = {'RISK_ON': 1.0, 'CAUTION': 0.7, 'RISK_OFF': 0.4, 'CRISIS': 0.2}
        
    def _load_state(self) -> dict:
        """기록 로드"""
        if LEARNER_STATE_PATH.exists():
            try:
                with open(LEARNER_STATE_PATH, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except:
                pass
        return {'history': [], 'learned_weights': {}}

    def save_state(self):
        """기록 저장"""
        with open(LEARNER_STATE_PATH, 'w', encoding='utf-8') as f:
            json.dump(self.state, f, indent=2, ensure_ascii=False)

    def record_observation(self, ticker: str, regime: str, news_score: float, current_price: float):
        """
        오늘의 관측 기록 (나중에 수익률 업데이트용)
        
        [v42] news_score를 자동으로 0~1 범위로 정규ud654
        """
        today = datetime.now().strftime("%Y-%m-%d")
        
        # [v42] 점수 정규ud654
        normalized_score = self._normalize_news_score(news_score)
        
        entry = {
            'date': today,
            'ticker': ticker,
            'regime': regime,
            'news_score': normalized_score,
            'news_score_raw': news_score,  # 원본 보존
            'price_entry': current_price,
            'price_exit_1w': None,
            'return_1w': None
        }
        self.state['history'].append(entry)
        
        # 오래된 기록 정리
        cutoff = (datetime.now() - timedelta(days=self.memory_days)).strftime("%Y-%m-%d")
        self.state['history'] = [e for e in self.state['history'] if e['date'] > cutoff]
    
    def _normalize_news_score(self, score: float) -> float:
        """
        [v42] news_score 정규ud654: z-score → sigmoid 스케일링
        
        입력: 임의의 범위 (음수 포함)
        출력: 0~1 범위
        """
        import math
        
        # 현재 기록에서 통계를 계산하여 z-score 적용
        history_scores = [e.get('news_score_raw', e.get('news_score', 0)) 
                         for e in self.state['history'] 
                         if e.get('news_score_raw') is not None or e.get('news_score') is not None]
        
        if len(history_scores) >= 10:
            mean = sum(history_scores) / len(history_scores)
            variance = sum((x - mean) ** 2 for x in history_scores) / len(history_scores)
            std = math.sqrt(variance) if variance > 0 else 1.0
            
            if std > 0:
                z_score = (score - mean) / std
            else:
                z_score = 0
        else:
            # 데이터 부족 시 단순 클립
            z_score = max(-3, min(3, score))
        
        # Sigmoid 변환 (0~1 범위)
        sigmoid = 1 / (1 + math.exp(-z_score))
        
        return round(sigmoid, 4)
    
    def check_data_quality(self) -> dict:
        """
        [v42] 데이터 품질 경고 생성
        
        Returns:
            dict: {
                'warnings': [경고 메시지],
                'stats': {통계 정보}
            }
        """
        warnings = []
        history = self.state.get('history', [])
        
        if len(history) < 10:
            warnings.append(f"데이터 부족: {len(history)}개 기록 (최소 10개 권장)")
        
        # return_1w 결측률
        total = len(history)
        null_returns = sum(1 for e in history if e.get('return_1w') is None)
        if total > 0:
            null_rate = null_returns / total
            if null_rate > 0.8:
                warnings.append(f"return_1w 결측률 {null_rate*100:.0f}% - update_outcomes() 실행 필요")
        
        # news_score 0 편중
        scores = [e.get('news_score', 0) for e in history]
        if scores:
            zero_rate = sum(1 for s in scores if abs(s - 0.5) < 0.01) / len(scores)  # 0.5 = sigmoid(0)
            if zero_rate > 0.7:
                warnings.append(f"news_score 0편중 {zero_rate*100:.0f}% - 센티먼트 데이터 확인 필요")
        
        return {
            'warnings': warnings,
            'stats': {
                'total_records': total,
                'null_returns': null_returns,
                'null_rate': null_rate if total > 0 else 0
            }
        }

    def update_outcomes(self, current_prices: dict):
        """
        과거 기록에 대한 수익률 결과 업데이트
        current_prices: {ticker: price} 딕셔너리
        """
        today = datetime.now()
        updated_count = 0
        
        for entry in self.state['history']:
            if entry['return_1w'] is not None:
                continue
                
            entry_date = datetime.strptime(entry['date'], "%Y-%m-%d")
            days_passed = (today - entry_date).days
            
            # 약 1주일 (5~9일) 후의 가격으로 성과 측정
            if 5 <= days_passed <= 9:
                ticker = entry['ticker']
                if ticker in current_prices:
                    exit_price = current_prices[ticker]
                    ret = (exit_price - entry['price_entry']) / entry['price_entry']
                    
                    entry['price_exit_1w'] = exit_price
                    entry['return_1w'] = ret
                    updated_count += 1
                    
        if updated_count > 0:
            print(f"[QualitativeLearner] {updated_count}개 과거 기록의 성과 업데이트 완료")
            self._recalculate_weights()
            self.save_state()

    def _recalculate_weights(self):
        """
        레짐별 뉴스 스코어 효과성 분석 및 가중치 업데이트
        """
        df = pd.DataFrame(self.state['history'])
        if df.empty or 'return_1w' not in df.columns:
            return
            
        # 수익률이 기록된 데이터만 필터링
        valid_df = df.dropna(subset=['return_1w'])
        if valid_df.empty:
            return
            
        learned = {}
        
        for regime in ['RISK_ON', 'CAUTION', 'RISK_OFF', 'CRISIS']:
            regime_df = valid_df[valid_df['regime'] == regime]
            
            if len(regime_df) < 10:
                # 데이터 부족 시 기본값 사용
                learned[regime] = self.BASE_WEIGHTS.get(regime, 0.5)
                continue
                
            # [Stage 3-F] 이상치 제거 (Robust Correlation)
            # Winsorize both series (clip top/bottom 5%)
            clean_scores = self._winsorize_series(regime_df['news_score'])
            clean_returns = self._winsorize_series(regime_df['return_1w'])
            
            # 상관관계 분석: 뉴스 점수와 수익률의 상관계수
            correlation = clean_scores.corr(clean_returns)
            
            if pd.isna(correlation):
                correlation = 0
                
            # 상관관계가 양수(효과 있음)면 가중치 상향, 음수(역효과)면 하향
            # Base Weight에 Correlation 보정 (-0.5 ~ +0.5)
            # 예: Base 0.7, Corr 0.3 -> 0.7 + 0.15 = 0.85
            # 예: Base 0.7, Corr -0.2 -> 0.7 - 0.1 = 0.6
            
            adjustment = correlation * 0.5
            new_weight = self.BASE_WEIGHTS.get(regime, 0.5) + adjustment
            
            # 0.0 ~ 1.5 범위 제한 (Target Weight)
            target_weight = max(0.0, min(1.5, self.BASE_WEIGHTS.get(regime, 0.5) + adjustment))
            
            # [Stage 3-F Extra] EMA Soft Update (급변 방지)
            # Alpha = 0.2 (기존 80% 유지, 신규 20% 반영)
            prev_weight = self.state['learned_weights'].get(regime, self.BASE_WEIGHTS.get(regime, 0.5))
            new_weight = (prev_weight * 0.8) + (target_weight * 0.2)
            
            learned[regime] = new_weight
            print(f"  [Learner] {regime}: Eff={correlation:.2f} -> Target {target_weight:.2f} -> EMA {new_weight:.2f}")
            
        self.state['learned_weights'] = learned

    def _winsorize_series(self, series, limits=(0.05, 0.05)):
        """Winsorize helper (Clip outliers)"""
        lower = series.quantile(limits[0])
        upper = series.quantile(1.0 - limits[1])
        return series.clip(lower, upper)

    def get_dynamic_weight(self, regime: str) -> float:
        """
        현재 학습된 레짐별 가중치 반환
        """
        return self.state['learned_weights'].get(regime, self.BASE_WEIGHTS.get(regime, 0.5))

# === Test ===
if __name__ == "__main__":
    ql = QualitativeLearner()
    
    # 더미 데이터 입력 테스트
    print("--- Recording Observations ---")
    ql.record_observation("TEST", "RISK_ON", 0.8, 100)
    ql.save_state()
    
    # 7일 후 상황 시뮬레이션
    print("--- Updating Outcomes ---")
    
    # 과거 데이터 조작 (테스트용)
    ql.state['history'][-1]['date'] = (datetime.now() - timedelta(days=7)).strftime("%Y-%m-%d")
    
    # 가격 상승 (뉴스 효과 있음)
    current_prices = {"TEST": 105} # 5% 수익
    ql.update_outcomes(current_prices)
    
    print(f"Learned Risk-On Weight: {ql.get_dynamic_weight('RISK_ON')}")
