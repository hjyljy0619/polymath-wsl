# -*- coding: utf-8 -*-
"""
AI Shadow PnL Tracker v1.0
==========================
AI Deep-Dive 분석 결과의 Shadow 포트폴리오 성과 추적

목적:
- AI 분석의 장기 성능 검증 (실매매 없이)
- confidence/score 기반 선정 로직의 정확도 평가
- 스크리너 단독 vs 스크리너+AI 성과 비교
"""

import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional
import numpy as np

# 상태 파일
SHADOW_STATE_PATH = Path('ai_shadow_pnl_state.json')


class AIShadowTracker:
    """
    AI 분석 기반 Shadow 포트폴리오 추적기
    
    AI가 추천한 종목들의 수익률을 추적하여
    분석의 장기 정확도를 검증합니다.
    """
    
    def __init__(self, state_path: str = None):
        self.state_path = Path(state_path) if state_path else SHADOW_STATE_PATH
        self.state = self._load_state()
    
    def _load_state(self) -> dict:
        """상태 로드"""
        if self.state_path.exists():
            try:
                with open(self.state_path, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except (json.JSONDecodeError, IOError) as e:
                print(f"[ShadowTracker] ⚠️ State load failed: {e}")
        
        return {
            'portfolios': [],  # 각 AI 분석 시점의 포트폴리오 기록 (vintage)
            'daily_returns': [],  # 일별 수익률
            'vintage_performance': {},  # [Audit Fix] vintage별 누적 성과
            'created_at': datetime.now().isoformat(),
            'last_update': None
        }
    
    def _save_state(self):
        """상태 저장"""
        self.state['last_update'] = datetime.now().isoformat()
        try:
            with open(self.state_path, 'w', encoding='utf-8') as f:
                json.dump(self.state, f, indent=2, ensure_ascii=False)
        except Exception as e:
            print(f"[ShadowTracker] State save failed: {e}")
    
    def record_ai_portfolio(self, 
                            results: list,
                            date: str = None,
                            min_confidence: float = 0.6,
                            top_n: int = 5) -> dict:
        """
        AI 분석 결과를 Shadow 포트폴리오로 기록
        
        Args:
            results: DeepDiveResult 리스트
            date: 기록 날짜 (default: 오늘)
            min_confidence: 포함 최소 신뢰도
            top_n: 최대 종목 수
            
        Returns:
            기록된 포트폴리오 정보
        """
        date = date or datetime.now().strftime('%Y-%m-%d')
        
        # 신뢰도+점수 기준 필터링 및 정렬
        qualified = [
            r for r in results 
            if not r.abstain and r.confidence >= min_confidence
        ]
        qualified.sort(key=lambda x: x.score * x.confidence, reverse=True)
        selected = qualified[:top_n]
        
        if not selected:
            print(f"[ShadowTracker] No qualified picks for {date}")
            return None
        
        # 동일 가중치 포트폴리오
        weight = 1.0 / len(selected)
        holdings = {}
        
        for r in selected:
            entry_price = self._get_price_on_date(r.ticker, date)
            holdings[r.ticker] = {
                'weight': weight,
                'score': r.score,
                'confidence': r.confidence,
                'timing': r.timing,
                'entry_price': entry_price,
                'entry_date': date,
                'missing_data': entry_price == 0  # [Audit Fix] 결측 플래그
            }
        
        # [Audit Fix] Vintage ID 생성
        vintage_id = f"V_{date.replace('-', '')}_{len(self.state['portfolios'])+1:03d}"
        
        portfolio = {
            'vintage_id': vintage_id,
            'date': date,
            'holdings': holdings,
            'tickers': list(holdings.keys()),
            'recorded_at': datetime.now().isoformat(),
            'has_missing_data': any(h['missing_data'] for h in holdings.values())
        }
        
        self.state['portfolios'].append(portfolio)
        
        # [Audit Fix] Vintage 성과 초기화
        self.state['vintage_performance'][vintage_id] = {
            'entry_date': date,
            'week1': None, 'week2': None, 'week4': None, 'week12': None,
            'last_updated': None
        }
        
        self._save_state()
        
        print(f"[ShadowTracker] Recorded portfolio {vintage_id}: {list(holdings.keys())}")
        return portfolio
    
    def update_daily_return(self, date: str = None) -> dict:
        """
        최신 포트폴리오의 일일 수익률 업데이트
        
        Args:
            date: 기준 날짜 (default: 오늘)
            
        Returns:
            일일 수익률 정보
        """
        if not self.state['portfolios']:
            return {'error': 'No portfolios recorded'}
        
        date = date or datetime.now().strftime('%Y-%m-%d')
        latest_portfolio = self.state['portfolios'][-1]
        
        # 각 종목 수익률 계산
        returns = {}
        for ticker, info in latest_portfolio['holdings'].items():
            entry_price = info.get('entry_price', 0)
            current_price = self._get_current_price(ticker)
            
            if entry_price and current_price:
                returns[ticker] = (current_price / entry_price - 1)
            else:
                returns[ticker] = 0.0
        
        # 포트폴리오 수익률 (가중 평균)
        portfolio_return = sum(
            returns[t] * latest_portfolio['holdings'][t]['weight']
            for t in returns
        )
        
        daily_record = {
            'date': date,
            'portfolio_return': portfolio_return,
            'stock_returns': returns,
            'benchmark_return': self._get_benchmark_return(date)
        }
        
        self.state['daily_returns'].append(daily_record)
        self._save_state()
        
        return daily_record
    
    def get_performance_summary(self, days: int = 30) -> dict:
        """
        Shadow 포트폴리오 성과 요약
        
        Args:
            days: 분석 기간
            
        Returns:
            성과 요약 딕셔너리
        """
        returns = self.state.get('daily_returns', [])
        
        if not returns:
            return {
                'error': 'No performance data',
                'days_tracked': 0
            }
        
        # 최근 N일 필터
        cutoff = (datetime.now() - timedelta(days=days)).strftime('%Y-%m-%d')
        recent = [r for r in returns if r.get('date', '') > cutoff]
        
        if not recent:
            return {
                'error': 'No recent data',
                'days_tracked': 0
            }
        
        portfolio_rets = [r['portfolio_return'] for r in recent]
        benchmark_rets = [r.get('benchmark_return', 0) for r in recent]
        
        # 누적 수익률
        cumulative = np.prod([1 + r for r in portfolio_rets]) - 1
        bench_cumulative = np.prod([1 + r for r in benchmark_rets]) - 1
        
        # 알파
        alpha = cumulative - bench_cumulative
        
        # 승률
        win_rate = sum(1 for r in portfolio_rets if r > 0) / len(portfolio_rets)
        
        return {
            'days_tracked': len(recent),
            'cumulative_return': round(cumulative * 100, 2),
            'benchmark_return': round(bench_cumulative * 100, 2),
            'alpha': round(alpha * 100, 2),
            'win_rate': round(win_rate * 100, 1),
            'avg_daily': round(np.mean(portfolio_rets) * 100, 3),
            'volatility': round(np.std(portfolio_rets) * np.sqrt(252) * 100, 2),
            'sharpe': round(np.mean(portfolio_rets) / (np.std(portfolio_rets) + 1e-6) * np.sqrt(252), 2),
            'last_update': self.state.get('last_update')
        }
    
    def _get_current_price(self, ticker: str) -> float:
        """종목 현재가 조회"""
        return self._get_price_on_date(ticker, None)
    
    def _get_price_on_date(self, ticker: str, date: str = None) -> float:
        """
        [Audit Fix] 특정 날짜의 종가 조회 (정합성 개선)
        
        Args:
            ticker: 종목 코드
            date: 기준 날짜 (None이면 최신)
            
        Returns:
            종가 (0.0이면 결측)
        """
        try:
            import yfinance as yf
            stock = yf.Ticker(ticker)
            
            if date:
                # 특정 날짜 종가 조회
                from datetime import datetime, timedelta
                target = datetime.strptime(date, '%Y-%m-%d')
                start = (target - timedelta(days=5)).strftime('%Y-%m-%d')
                end = (target + timedelta(days=1)).strftime('%Y-%m-%d')
                hist = stock.history(start=start, end=end)
                
                if hist.empty:
                    return 0.0
                
                # 거래일 기준 가장 가까운 날짜
                hist.index = hist.index.tz_localize(None) if hist.index.tz else hist.index
                closest_idx = hist.index.get_indexer([target], method='nearest')[0]
                return float(hist['Close'].iloc[closest_idx])
            else:
                hist = stock.history(period='2d')
                if not hist.empty:
                    return float(hist['Close'].iloc[-1])
        except Exception as e:
            print(f"[ShadowTracker] Price fetch failed for {ticker}: {e}")
        return 0.0
    
    def _get_benchmark_return(self, date: str) -> float:
        """벤치마크(SPY) 일일 수익률"""
        try:
            import yfinance as yf
            spy = yf.Ticker('SPY')
            hist = spy.history(period='5d')
            if len(hist) >= 2:
                return float(hist['Close'].pct_change().iloc[-1])
        except Exception:
            pass
        return 0.0
    
    def update_vintage_performance(self):
        """
        [Audit Fix] Vintage별 누적 성과 업데이트
        
        각 vintage의 1주/2주/4주/12주 성과를 추적합니다.
        """
        today = datetime.now()
        
        for portfolio in self.state['portfolios']:
            vintage_id = portfolio.get('vintage_id')
            if not vintage_id:
                continue
            
            entry_date = datetime.strptime(portfolio['date'], '%Y-%m-%d')
            days_since = (today - entry_date).days
            
            perf = self.state['vintage_performance'].get(vintage_id, {})
            
            # 1주 (7일)
            if days_since >= 7 and perf.get('week1') is None:
                perf['week1'] = self._calc_portfolio_return(portfolio, days=7)
            
            # 2주 (14일)
            if days_since >= 14 and perf.get('week2') is None:
                perf['week2'] = self._calc_portfolio_return(portfolio, days=14)
            
            # 4주 (28일)
            if days_since >= 28 and perf.get('week4') is None:
                perf['week4'] = self._calc_portfolio_return(portfolio, days=28)
            
            # 12주 (84일)
            if days_since >= 84 and perf.get('week12') is None:
                perf['week12'] = self._calc_portfolio_return(portfolio, days=84)
            
            perf['last_updated'] = today.isoformat()
            self.state['vintage_performance'][vintage_id] = perf
        
        self._save_state()
        print(f"[ShadowTracker] Vintage performance updated for {len(self.state['portfolios'])} portfolios")
    
    def _calc_portfolio_return(self, portfolio: dict, days: int) -> float:
        """
        [P0-4 Fix] 포트폴리오 수익률 계산 (entry로부터 N일 후)
        
        [P0-4 수정사항]
        1. 캘린더일 → 거래일 기준 보정 (가장 가까운 거래일로 조정)
        2. 결측 제외 시 weight 재정규화 (합계 = 1)
        """
        try:
            entry_date = datetime.strptime(portfolio['date'], '%Y-%m-%d')
            # [P0-4 Fix] 거래일 기준 평가일 (trading_days 추정)
            # 대략 주 5일 거래 → days * 7/5 = 캘린더일 환산
            trading_day_estimate = int(days * 7 / 5) + 2  # 여유분
            eval_date_approx = (entry_date + timedelta(days=trading_day_estimate)).strftime('%Y-%m-%d')
            
            total_return = 0.0
            total_valid_weight = 0.0  # [P0-4 Fix] 유효 weight 합계
            
            for ticker, info in portfolio['holdings'].items():
                if info.get('missing_data'):
                    continue  # 결측 데이터 제외
                
                entry_price = info['entry_price']
                eval_price = self._get_price_on_date(ticker, eval_date_approx)
                
                if entry_price > 0 and eval_price > 0:
                    stock_return = (eval_price / entry_price - 1)
                    weight = info['weight']
                    total_return += stock_return * weight
                    total_valid_weight += weight  # [P0-4 Fix] 유효 weight 누적
            
            # [P0-4 Fix] weight 재정규화 - 결측 제외 후 남은 weight 합이 1 미만이면 조정
            if total_valid_weight > 0 and total_valid_weight < 1.0:
                # 재정규화: 실제 수익률 = 측정된 수익률 / 유효 weight 합
                total_return = total_return / total_valid_weight
                
            return round(total_return, 4) if total_valid_weight > 0 else None
        except Exception as e:
            print(f"[ShadowTracker] Return calc error: {e}")
            return None
    
    def get_vintage_summary(self) -> dict:
        """
        [Audit Fix] Vintage 성과 요약
        
        Returns:
            vintage별 1/2/4/12주 수익률 요약
        """
        vintages = self.state.get('vintage_performance', {})
        
        if not vintages:
            return {'error': 'No vintage data'}
        
        # 평균 성과 계산
        week1_rets = [v['week1'] for v in vintages.values() if v.get('week1') is not None]
        week4_rets = [v['week4'] for v in vintages.values() if v.get('week4') is not None]
        week12_rets = [v['week12'] for v in vintages.values() if v.get('week12') is not None]
        
        return {
            'total_vintages': len(vintages),
            'avg_week1': round(np.mean(week1_rets) * 100, 2) if week1_rets else None,
            'avg_week4': round(np.mean(week4_rets) * 100, 2) if week4_rets else None,
            'avg_week12': round(np.mean(week12_rets) * 100, 2) if week12_rets else None,
            'win_rate_week4': round(sum(1 for r in week4_rets if r > 0) / len(week4_rets) * 100, 1) if week4_rets else None
        }


def record_shadow_from_analysis(analysis_results: list,
                                 min_confidence: float = 0.6,
                                 top_n: int = 5) -> dict:
    """
    AI 분석 결과를 Shadow 포트폴리오로 기록하는 편의 함수
    
    Args:
        analysis_results: run_deep_dive_analysis()의 results
        min_confidence: 최소 신뢰도
        top_n: 최대 종목 수
        
    Returns:
        기록 결과
    """
    tracker = AIShadowTracker()
    return tracker.record_ai_portfolio(
        results=analysis_results,
        min_confidence=min_confidence,
        top_n=top_n
    )


# === Test ===
if __name__ == "__main__":
    print("=" * 60)
    print("AI Shadow PnL Tracker v1.0 - Test")
    print("=" * 60)
    
    tracker = AIShadowTracker()
    
    # Mock 데이터로 테스트
    print("\n[1] Performance Summary Test:")
    summary = tracker.get_performance_summary()
    print(f"  {summary}")
    
    print("\n[OK] AI Shadow Tracker Ready")
